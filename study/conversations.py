"""One durable conversation per problem, shared by languages, tutors, web and CLI."""
from contextlib import ExitStack, closing, contextmanager
from dataclasses import dataclass
from functools import partial
import fcntl
import hashlib
import json
import os
from pathlib import Path
import sqlite3
from typing import Callable
import uuid

from . import attachments, chat_context, codex_models, judge, tutor, tutor_probe, tutor_stream


class Conflict(RuntimeError):
    """A turn is active or the caller is using a stale transcript."""


def _key(root, slug, language):
    judge.get_problem(root, slug)
    return slug, judge.canonical_language(language)


@contextmanager
def _database(root):
    directory = Path(root) / ".algo-study"
    directory.mkdir(mode=0o700, exist_ok=True)
    path = directory / "conversations.sqlite3"
    # The workspace may already exist with broader permissions. SQLite derives
    # journal permissions from the database, so create its file privately first.
    os.close(os.open(path, os.O_CREAT | os.O_RDWR, 0o600))
    try:
        with closing(sqlite3.connect(path)) as db:
            db.execute("""CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY, slug TEXT NOT NULL, language TEXT NOT NULL, message TEXT NOT NULL,
                source TEXT, request_id TEXT, fingerprint TEXT, UNIQUE (slug, language, request_id)
            )""")
            db.execute("""CREATE TABLE IF NOT EXISTS chat_resets (
                slug TEXT NOT NULL, language TEXT NOT NULL, base INTEGER NOT NULL, PRIMARY KEY (slug, language)
            )""")
            db.execute("""CREATE TABLE IF NOT EXISTS codex_threads (
                slug TEXT PRIMARY KEY, thread_id TEXT NOT NULL, seen INTEGER NOT NULL, pending TEXT
            )""")
            with db:
                yield db
    except sqlite3.Error as exc:
        raise RuntimeError(f"Could not access tutor conversations: {exc}") from exc


@contextmanager
def _writing(root, key, *, native=False, wait=False):
    # Each thread has its own OS lock. A crashed provider process or server
    # cannot leave a permanent busy flag, and readers remain free during inference.
    directory = Path(root) / ".algo-study" / "chat-locks"
    directory.mkdir(mode=0o700, parents=True, exist_ok=True)
    suffix = ".native.lock" if native else ".lock"
    with (directory / (key[0] + suffix)).open("a+b") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX if wait else fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            yield False
        else:
            yield True


def _require_lock(acquired):
    if not acquired:
        raise Conflict("This conversation is busy. Try again when the current turn finishes.")


def _revision_base(db, key):
    # New problem-level resets take precedence over pre-existing per-language markers.
    row = db.execute("SELECT base FROM chat_resets WHERE slug=? AND language=''", (key[0],)).fetchone()
    if row:
        return row[0]
    return db.execute("SELECT COALESCE(MAX(base),0) FROM chat_resets WHERE slug IN (?,'')", (key[0],)).fetchone()[0]


def _import_closed(db, key):
    row = db.execute("""SELECT base FROM chat_resets WHERE (slug,language) IN ((?,?), (?,''), ('',''))
                        ORDER BY slug DESC, language DESC LIMIT 1""", (*key, key[0])).fetchone()
    return bool(row and row[0])


def _state(db, key):
    rows = db.execute("SELECT message,request_id,language FROM messages WHERE slug=? ORDER BY id", (key[0],))
    messages = []
    for raw, request_id, language in rows:
        message = json.loads(raw)
        message["language"] = language
        if request_id:
            message["request_id"] = request_id
        messages.append(message)
    return {"messages": messages, "revision": _revision_base(db, key) + len(messages)}


def _binding(db, slug):
    return db.execute("SELECT thread_id,seen,pending FROM codex_threads WHERE slug=?", (slug,)).fetchone() or (None, 0, None)


def preparation_scope(root, slug):
    judge.get_problem(root, slug)
    with _database(root) as db:
        db.execute("BEGIN")
        count, = db.execute("SELECT COUNT(*) FROM messages WHERE slug=?", (slug,)).fetchone()
        return (slug, *_binding(db, slug), _revision_base(db, (slug, '')) + count)


def prepare_codex(root, pool, slug, model):
    selected = codex_models.validate(root, model, None, None)
    return pool.offer(selected, preparation_scope(root, slug), partial(stage_codex, root))


async def stage_codex(root, scope, rpc, directory, model):
    """Put completed shared exchanges into the native thread before the next question exists."""
    slug, thread_id, seen, pending, revision = scope
    key = (slug, '')
    with _writing(root, key, native=True) as acquired:
        if not acquired:
            return None, scope
        with _database(root) as db:
            db.execute("BEGIN")
            if _binding(db, slug) != scope[1:4]:
                return None, scope
            snapshot = _state(db, key)
            epoch = _revision_base(db, key)
        messages = snapshot["messages"]
        if snapshot["revision"] != revision:
            return None, scope
        # A historical screenshot needs the ordered image inputs supplied by the real turn.
        end = seen
        while end < len(messages) and not pending:
            if any(ref.get("type") == "image" for ref in messages[end].get("references", [])):
                break
            end += 1
        if not thread_id and end == seen:
            return None, scope
        thread = await tutor_stream.open_codex_thread(rpc, directory, 'workspace-write', model,
                                                     thread_id=thread_id, persistent=True)
        if end == seen:
            return thread, scope
        chat, _ = chat_context.conversation_context(messages[:end], "", lambda refs: refs, seen=seen)
        text = ("Saved dialogue from LeetCode Practice, through message #" + str(end)
                + ". These are records of completed exchanges across tutors and languages. "
                  "Use them as background for the learner's next question.\n" + json.dumps(chat, ensure_ascii=False))
        with _database(root) as db:
            db.execute("BEGIN IMMEDIATE")
            if _revision_base(db, key) != epoch or _binding(db, slug) != scope[1:4]:
                return None, scope
            # An interrupted injection must never be retried blindly. The next Send can supply the missing range.
            db.execute("INSERT OR REPLACE INTO codex_threads VALUES (?,?,?,'handoff')", (slug, thread, seen))
        await rpc.request('thread/inject_items', {'threadId': thread, 'items': [
            {'type': 'message', 'role': 'assistant', 'content': [{'type': 'output_text', 'text': text}]}]})
        with _database(root) as db:
            db.execute("BEGIN IMMEDIATE")
            if _revision_base(db, key) != epoch or _binding(db, slug) != (thread, seen, 'handoff'):
                return None, scope
            db.execute("INSERT OR REPLACE INTO codex_threads VALUES (?,?,?,NULL)", (slug, thread, end))
        return thread, (slug, thread, end, None, revision)


@dataclass
class NativeThread:
    slug: str
    thread_id: str | None
    seen: int
    pending: str | None
    revision: int
    request_id: str
    record: Callable[[str], None]

    @property
    def scope(self):
        return self.slug, self.thread_id, self.seen, self.pending, self.revision


def read(root, slug, language):
    key = _key(root, slug, language)
    with _database(root) as db:
        db.execute("BEGIN")
        return _state(db, key)


def clear(root, slug, language, scope):
    key = _key(root, slug, language)
    if scope not in ("current", "others", "all"):
        raise ValueError("Choose which chats to clear.")
    with _database(root) as db:
        db.execute("BEGIN IMMEDIATE")
        # Move past every revision that an open tab or an in-flight turn could hold.
        base, = db.execute("""SELECT COALESCE(MAX(base), 0) + (SELECT COUNT(*) FROM messages) + 1
                              FROM chat_resets""").fetchone()
        if scope == "current":
            db.execute("DELETE FROM messages WHERE slug=?", (slug,))
            db.execute("DELETE FROM codex_threads WHERE slug=?", (slug,))
            db.execute("DELETE FROM chat_resets WHERE slug=?", (slug,))
            db.execute("INSERT INTO chat_resets VALUES (?,'',?)", (slug, base))
        else:
            if scope == "others":
                retained_base = _revision_base(db, key)
                import_markers = [(slug, lang, int(_import_closed(db, (slug, lang)))) for lang in judge.FILES]
                db.execute("DELETE FROM messages WHERE slug!=?", (slug,))
                db.execute("DELETE FROM codex_threads WHERE slug!=?", (slug,))
                db.execute("DELETE FROM chat_resets WHERE slug!=?", (slug,))
            else:
                db.execute("DELETE FROM messages")
                db.execute("DELETE FROM codex_threads")
                db.execute("DELETE FROM chat_resets")
            db.execute("INSERT INTO chat_resets VALUES ('','',?)", (base,))
            if scope == "others":
                db.execute("INSERT OR REPLACE INTO chat_resets VALUES (?,'',?)", (slug, retained_base))
                db.executemany("INSERT OR REPLACE INTO chat_resets VALUES (?,?,?)", import_markers)
        return _state(db, key)


def _encode(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(",", ":"), allow_nan=False)


def _append(db, key, message, *, source=None, request_id=None, fingerprint=None):
    db.execute("INSERT INTO messages (slug,language,message,source,request_id,fingerprint) VALUES (?,?,?,?,?,?)",
               (*key, _encode(message), source, request_id, fingerprint))


def _import_messages(root, db, key, entry):
    if not isinstance(entry, dict):
        raise ValueError("Expected a browser conversation.")
    raw = entry["key"]
    if not isinstance(raw, str):
        raise ValueError("Invalid browser conversation key.")
    source = json.loads(raw.removeprefix("algo-study:chat:"))
    if not isinstance(source, list) or len(source) != 5 or not all(isinstance(s, str) for s in source):
        raise ValueError("Invalid browser conversation key.")
    slug, language, provider, model, skill = source
    if slug != key[0] or provider not in ("codex", "qode"):
        raise ValueError("Browser history must match this problem.")
    key = slug, judge.canonical_language(language)
    if _import_closed(db, key):
        return None
    stored_key = _encode(source)
    if not isinstance(entry["messages"], list):
        raise ValueError("Expected a list of browser messages.")
    messages, issues = [], []
    for index, turn in enumerate(entry["messages"], 1):
        if not isinstance(turn, dict) or turn.get("role") not in ("user", "assistant") or not isinstance(turn.get("content"), str):
            issues.append(f"Message {index} is missing its role or text.")
            continue
        msg = {"role": turn["role"], "content": turn["content"], "provider": provider, "model": model,
               "skill": skill, "import_source": "algo-study:chat:" + stored_key}
        if turn.get("references"):
            filename = f"problems/{slug}/{judge.FILES[key[1]]}"
            try:
                attachments.prepare_references(root, turn["references"], filename, "codex", {}, historical=True)
                msg["references"] = turn["references"]
            except ValueError as exc:
                issues.append(f"Message {index} has unreadable references: {exc}")
        messages.append(msg)

    # Legacy tabs kept a rolling tail. Re-importing an unchanged, extended or
    # overlapping tail must not duplicate completed exchanges. Different browsers
    # may also have independent transcripts under exactly the same legacy key.
    rows = db.execute("SELECT message FROM messages WHERE slug=? AND language=? AND source=? ORDER BY id",
                      (*key, stored_key))
    previous = [json.loads(message) for message, in rows]
    for start in range(len(previous)):
        overlap = min(len(previous) - start, len(messages))
        if previous[start:start + overlap] == messages[:overlap]:
            messages = messages[overlap:]
            break
    for message in messages:
        _append(db, key, message, source=stored_key)
    return issues


def import_history(root, slug, language, imports):
    key = _key(root, slug, language)
    if not isinstance(imports, list):
        raise ValueError("Expected a list of browser conversations.")
    with _writing(root, key) as acquired:
        _require_lock(acquired)
        with _database(root) as db:
            db.execute("BEGIN IMMEDIATE")
            errors, cleared = [], []
            for entry in imports:
                try:
                    issues = _import_messages(root, db, key, entry)
                except (KeyError, TypeError, ValueError) as exc:
                    issues = [str(exc)]
                if issues is None:
                    cleared.append(entry["key"])
                elif issues:
                    errors.append({"key": entry.get("key") if isinstance(entry, dict) else None,
                                   "error": " ".join(issues)})
            snapshot = _state(db, key)
            if cleared:
                snapshot["cleared_sources"] = cleared
                snapshot["legacy_cleared"] = len(cleared) == len(imports)
            if errors:
                snapshot["import_errors"] = errors
            return snapshot


def send(root, slug, language, *, provider, model, question, request_id, revision,
         skill=None, report=None, references=None, reasoning_effort=None, speed=None, emit=None, preparation=None,
         handoffs=None):
    key = _key(root, slug, language)
    if type(revision) is not int or revision < 0 or not isinstance(request_id, str) or not 1 <= len(request_id) <= 128:
        raise ValueError("A shared turn needs a request ID and a nonnegative conversation revision.")
    options = codex_models.overrides(reasoning_effort, speed)
    settings = {"provider": provider, "model": model or "", "skill": skill or "", **options}
    user = {"role": "user", "content": question, **settings}
    if references:
        user["references"] = references
    fingerprint = hashlib.sha256(_encode(user).encode()).hexdigest()
    with ExitStack() as locks:
        acquired = locks.enter_context(_writing(root, key))
        if acquired and provider == "codex":
            locks.enter_context(_writing(root, key, native=True, wait=True))
        with _database(root) as db:
            db.execute("BEGIN")
            saved = db.execute("SELECT message,fingerprint FROM messages WHERE slug=? AND language=? AND request_id=?",
                               (*key, request_id)).fetchone()
            if saved:
                if saved[1] != fingerprint:
                    raise Conflict("This request ID was already used for a different message.")
                return {**_state(db, key), "answer": json.loads(saved[0])["content"]}
            _require_lock(acquired)
            state = _state(db, key)
            if revision != state["revision"]:
                raise Conflict("This conversation has newer messages. Review them and send again.")
            binding = _binding(db, slug)
        base = revision - len(state["messages"])
        user["language"] = key[1]

        def record_thread(thread_id):
            with _database(root) as db:
                db.execute("BEGIN IMMEDIATE")
                if _revision_base(db, key) != base:
                    raise Conflict("This chat was cleared before the tutor could continue.")
                db.execute("INSERT OR REPLACE INTO codex_threads VALUES (?,?,?,?)",
                           (slug, thread_id, native.seen, native.request_id))
            native.thread_id = thread_id

        native = None
        if provider == "codex":
            client_id = str(uuid.uuid5(uuid.NAMESPACE_URL, f"{slug}/{key[1]}/{request_id}/{fingerprint}"))
            native = NativeThread(slug, *binding, revision, client_id, record_thread)
            options["native"] = native
        elif handoffs is not None:
            prepared = handoffs.get(slug, revision)
            if prepared is not None:
                options["prepared_history"] = prepared

        if tutor_probe.requested(question):
            options = {**options, "record_observation": lambda evidence: user.update(execution_observation=evidence)}
        if preparation is not None and provider == 'codex':
            options['preparation'] = preparation
        activity = {}
        if emit:
            def observe(event):
                emit(event)
                # Store public commentary and tool summaries. Deltas only live on the wire.
                if event["type"] == "activity" or (event["type"] == "message" and event.get("phase") == "commentary"):
                    key = str(event["id"])[:256]
                    if key in activity or len(activity) < 64:
                        activity[key] = {k: event[k] for k in ("type", "state", "text") if k in event}
                        activity[key]["text"] = activity[key]["text"][:1200]
            options["emit"] = observe
        def ask():
            return tutor.ask(root, *key, provider, model, question, state["messages"], skill,
                             report=report, references=references, **options)

        try:
            answer = ask()
        except tutor_stream.MissingThread:
            if native is None or not native.thread_id:
                raise
            # Codex no longer has this rollout. Bootstrap a replacement from the saved chat.
            native.thread_id, native.seen, native.pending = None, 0, None
            answer = ask()
        assistant = {"role": "assistant", "content": answer, "language": key[1], **settings}
        if activity:
            assistant["activity"] = [item for item in activity.values() if item["text"]]
        with _database(root) as db:
            db.execute("BEGIN IMMEDIATE")
            if _revision_base(db, key) != base:
                raise Conflict("This chat was cleared while the tutor was replying. The reply was discarded.")
            _append(db, key, user)
            _append(db, key, assistant, request_id=request_id, fingerprint=fingerprint)
            if native and native.thread_id:
                db.execute("UPDATE codex_threads SET seen=?,pending=NULL WHERE slug=? AND thread_id=?",
                           (len(state["messages"]) + 2, slug, native.thread_id))
        assistant["request_id"] = request_id
        return {"messages": [*state["messages"], user, assistant], "revision": revision + 2, "answer": answer}
