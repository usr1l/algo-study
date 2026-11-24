import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
import shutil
import tempfile
import threading
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import Request, urlopen

from study import conversations, tutor
from study.server import StudyServer


class ConversationTests(unittest.TestCase):
    def setUp(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        self.root = Path(temporary.name)
        problem = Path(__file__).resolve().parents[1] / "problems" / "two-sum"
        shutil.copytree(problem, self.root / "problems" / "two-sum")
        shutil.copytree(problem.parent / "valid-anagram", self.root / "problems" / "valid-anagram")
        self.scope = {"slug": "two-sum", "language": "python"}
        self.turn = {**self.scope, "provider": "codex", "model": "first", "question": "Give me a hint",
                     "request_id": "first-request", "revision": 0}

    def test_browser_migration_is_idempotent_and_isolated(self):
        reference = {"type": "code", "file": "problems/two-sum/solution.py", "start": 1, "end": 1, "text": "# one"}
        old = [{"role": "user", "content": "Why?", "references": [reference]}, {"role": "assistant", "content": "First"}]
        key = "algo-study:chat:" + json.dumps(["two-sum", "python", "qode", "sample", "programming-tutor"])
        def migrate(rows):
            return conversations.import_history(self.root, **self.scope, imports=[{"key": key, "messages": rows}])
        saved = migrate(old)
        self.assertEqual(migrate(old), saved)
        self.assertEqual(saved["messages"][0]["references"], [reference])
        self.assertEqual(saved["messages"][1]["model"], "sample")
        later = [{"role": "user", "content": "And next?"}, {"role": "assistant", "content": "Second"}]
        self.assertEqual(migrate(old + later)["revision"], 4)
        self.assertEqual(migrate(old)["revision"], 4)
        other = [{"role": "user", "content": "Different browser"}, {"role": "assistant", "content": "Third"}]
        self.assertEqual(migrate(other)["revision"], 6)
        self.assertEqual(migrate(other)["revision"], 6)
        self.assertEqual(conversations.read(self.root, "two-sum", "java")["revision"], 6)
        self.assertEqual(conversations.read(self.root, "two-sum", "python3")["revision"], 6)
        mismatch = conversations.import_history(self.root, "valid-anagram", "java", [{"key": key, "messages": old}])
        self.assertEqual(mismatch["revision"], 0)
        self.assertIn("must match", mismatch["import_errors"][0]["error"])

    def test_migration_reports_damaged_data_and_preserves_readable_history(self):
        state_directory = self.root / ".algo-study"
        state_directory.mkdir(mode=0o755, exist_ok=True)
        key = json.dumps(["two-sum", "python", "qode", "", ""])
        missing_image = {"type": "image", "name": "old.png", "id": "0" * 64}
        turns = [{"role": "user", "content": "Picture", "references": [missing_image]},
                 {}, {"role": "user", "content": "Still readable", "references": [{"type": "obsolete"}]}]
        sources = [{"key": key, "messages": turns}, {"key": "not a storage key", "messages": ["broken"]}]
        snapshot = conversations.import_history(self.root, **self.scope, imports=sources)
        self.assertEqual(snapshot["revision"], 2)
        self.assertEqual(snapshot["messages"][0]["references"], [missing_image])
        self.assertEqual(snapshot["messages"][1]["content"], "Still readable")
        self.assertEqual({item["key"] for item in snapshot["import_errors"]}, {entry["key"] for entry in sources})
        self.assertEqual(conversations.import_history(self.root, **self.scope, imports=sources), snapshot)
        self.assertEqual((state_directory / "conversations.sqlite3").stat().st_mode & 0o777, 0o600)

    def test_retry_replays_only_its_recorded_answer_and_failure_leaves_no_partial_exchange(self):
        with patch("study.tutor.ask", side_effect=[RuntimeError("offline"), "First answer", "Second answer"]) as ask:
            with self.assertRaisesRegex(RuntimeError, "offline"):
                conversations.send(self.root, **self.turn)
            self.assertEqual(conversations.read(self.root, **self.scope)["revision"], 0)
            first = conversations.send(self.root, **self.turn)
            second = conversations.send(self.root, **{**self.turn, "revision": first["revision"], "request_id": "second",
                                                       "provider": "qode", "question": "What next?"})
            self.assertEqual(ask.call_args.args[6], first["messages"])
            replay = conversations.send(self.root, **self.turn)
            self.assertEqual(replay["messages"], second["messages"])
            self.assertEqual(replay["answer"], "First answer")
            with self.assertRaisesRegex(conversations.Conflict, "different message"):
                conversations.send(self.root, **{**self.turn, "question": "Wrong retry"})
            with self.assertRaisesRegex(conversations.Conflict, "newer"):
                conversations.send(self.root, **{**self.turn, "request_id": "third"})
            self.assertEqual(ask.call_count, 3)

    def test_clear_scopes_block_legacy_reimports_and_allow_new_turns(self):
        def migrate(language, slug="two-sum"):
            source = json.dumps([slug, language, "codex", "", ""])
            return conversations.import_history(self.root, slug, language, [
                {"key": source, "messages": [{"role": "user", "content": "Old " + language}]}
            ])
        migrate("python")
        original = migrate("java")
        other = migrate("java", "valid-anagram")
        with self.assertRaises(ValueError):
            conversations.clear(self.root, **self.scope, scope="everything")
        self.assertEqual(conversations.clear(self.root, **self.scope, scope="others"), original)
        self.assertEqual(migrate("python"), original)
        for language in ("java", "typescript"):
            blocked = migrate(language, "valid-anagram")
            self.assertTrue(blocked["legacy_cleared"])
            self.assertEqual(blocked["messages"], [])
            self.assertGreater(blocked["revision"], other["revision"])
        fresh = conversations.clear(self.root, "two-sum", "python3", "current")
        self.assertEqual(migrate("python")["messages"], [])
        self.assertGreater(fresh["revision"], original["revision"])
        with patch("study.tutor.ask", return_value="New reply") as ask:
            with self.assertRaises(conversations.Conflict):
                conversations.send(self.root, **{**self.turn, "revision": original["revision"]})
            sent = conversations.send(self.root, **{**self.turn, "revision": fresh["revision"]})
            self.assertEqual(ask.call_args.args[6], [])
            self.assertEqual(ask.call_count, 1)
        self.assertEqual(conversations.clear(self.root, **self.scope, scope="others"), {
            "messages": sent["messages"], "revision": sent["revision"]})
        wiped = conversations.clear(self.root, **self.scope, scope="all")
        self.assertGreater(wiped["revision"], sent["revision"])
        self.assertEqual(wiped["messages"], [])
        for language in ("python", "java", "javascript"):
            self.assertEqual(migrate(language)["messages"], [])

    def test_clear_during_inference_discards_only_affected_reply(self):
        for scope in ("others", "current", "all"):
            with self.subTest(scope=scope):
                entered, release = threading.Event(), threading.Event()
                def slow_reply(*args, **kwargs):
                    entered.set()
                    self.assertTrue(release.wait(5))
                    return "Finished"
                snapshot = conversations.read(self.root, **self.scope)
                turn = {**self.turn, "revision": snapshot["revision"], "request_id": scope}
                with patch("study.tutor.ask", side_effect=slow_reply), ThreadPoolExecutor(1) as pool:
                    pending = pool.submit(conversations.send, self.root, **turn)
                    try:
                        self.assertTrue(entered.wait(5))
                        cleared = conversations.clear(self.root, **self.scope, scope=scope)
                    finally:
                        release.set()
                    if scope == "others":
                        self.assertEqual(pending.result()["answer"], "Finished")
                    else:
                        with self.assertRaisesRegex(conversations.Conflict, "discarded"):
                            pending.result()
                        self.assertEqual(conversations.read(self.root, **self.scope), cleared)

    def test_terminal_clear_requires_confirmation(self):
        with patch("study.tutor.ask", return_value="Existing"):
            conversations.send(self.root, **self.turn)
        for answer, expected in [("", 2), ("yes", 0)]:
            with patch("builtins.input", side_effect=["/clear", answer, "/quit"]), patch("builtins.print"):
                tutor.terminal_chat(self.root, "two-sum", "python", "codex", None)
            self.assertEqual(len(conversations.read(self.root, **self.scope)["messages"]), expected)

    def test_busy_thread_allows_reads_and_other_threads_but_rejects_parallel_send(self):
        server = StudyServer(self.root, 0)
        self.addCleanup(server.server_close)
        serving = threading.Thread(target=server.serve_forever, daemon=True)
        serving.start()
        self.addCleanup(serving.join)
        self.addCleanup(server.shutdown)
        def api(path, data=None):
            body = json.dumps(data).encode() if data is not None else None
            request = Request(f"http://127.0.0.1:{server.server_port}/api/" + path, data=body,
                              headers={"Content-Type": "application/json"})
            with urlopen(request, timeout=5) as response:
                return json.load(response)
        entered, release = threading.Event(), threading.Event()
        def reply(root, slug, language, *args, **kwargs):
            if language == "python":
                entered.set()
                self.assertTrue(release.wait(5))
            return language
        with patch("study.tutor.ask", return_value="Already answered"):
            conversations.send(self.root, **self.turn)
        pending = {**self.turn, "request_id": "second", "revision": 2}
        with patch("study.tutor.ask", side_effect=reply) as ask, ThreadPoolExecutor(1) as pool:
            future = pool.submit(api, "ask", pending)
            try:
                self.assertTrue(entered.wait(5))
                self.assertEqual(api("conversation?slug=two-sum&language=python")["revision"], 2)
                self.assertEqual(api("ask", self.turn)["answer"], "Already answered")
                with self.assertRaises(HTTPError) as conflict:
                    api("ask", {**self.turn, "language": "python3", "request_id": "other-tab"})
                self.assertEqual(conflict.exception.code, 409)
                with self.assertRaises(HTTPError) as alternate_language:
                    api("ask", {**pending, "language": "java", "request_id": "java-tab"})
                self.assertEqual(alternate_language.exception.code, 409)
                self.assertEqual(api("ask", {**self.turn, "slug": "valid-anagram", "language": "java"})["answer"], "java")
            finally:
                release.set()
            self.assertEqual(future.result()["answer"], "python")
            self.assertEqual(api("ask", self.turn)["revision"], 4)
            self.assertEqual(ask.call_count, 2)
