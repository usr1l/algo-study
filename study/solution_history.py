"""Personal read-only snapshots of solutions that passed a complete local suite."""
from contextlib import closing, contextmanager
from datetime import datetime, timezone
from hashlib import sha256
from pathlib import Path
import sqlite3


@contextmanager
def _database(root, *, create=False):
    path = Path(root) / ".algo-study" / "solutions.sqlite3"
    if not create and not path.is_file():
        yield None
        return
    try:
        if create:
            path.parent.mkdir(mode=0o700, exist_ok=True)
            path.touch(mode=0o600, exist_ok=True)
        with closing(sqlite3.connect(path, timeout=10)) as db, db:
            db.row_factory = sqlite3.Row
            db.execute("""CREATE TABLE IF NOT EXISTS passing (
                    id INTEGER PRIMARY KEY, slug TEXT NOT NULL, language TEXT NOT NULL,
                    digest TEXT NOT NULL, source BLOB NOT NULL, passed_at TEXT NOT NULL,
                    case_count INTEGER NOT NULL, UNIQUE(slug, language, digest)
                )""")
            yield db
    except sqlite3.Error as error:
        raise RuntimeError(f"Could not access passing solution history: {error}") from error


def record(root, slug, language, source, case_count):
    digest = sha256(source).hexdigest()
    now = datetime.now(timezone.utc).isoformat(timespec="microseconds")
    with _database(root, create=True) as db:
        row = db.execute("""INSERT INTO passing(slug, language, digest, source, passed_at, case_count)
            VALUES (?, ?, ?, ?, ?, ?) ON CONFLICT(slug, language, digest) DO UPDATE
            SET passed_at=excluded.passed_at, case_count=excluded.case_count
            RETURNING id, language, passed_at, case_count""", (slug, language, digest, source, now, case_count)).fetchone()
        return dict(row)


def versions(root, slug):
    with _database(root) as db:
        if db is None:
            return []
        return [dict(row) for row in db.execute("""SELECT id, language, passed_at, case_count FROM passing
            WHERE slug=? ORDER BY passed_at DESC, id DESC""", (slug,))]


def read(root, slug, version):
    with _database(root) as db:
        row = db.execute("SELECT source FROM passing WHERE slug=? AND id=?", (slug, version)).fetchone() if db else None
    if row is None:
        raise LookupError("Unknown passing solution for this problem.")
    return row["source"].decode("utf-8")
