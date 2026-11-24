"""Serve two disposable exercises with test tutors for the browser regression suite."""
import json
from pathlib import Path
import shutil
import signal
import sys
import tempfile

REPO = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO))

from study import judge, tutor
from study.server import StudyServer


def reply(*args, emit, **kwargs):
    emit({"type": "delta", "id": "answer", "text": "Keep a set."})
    return "Keep a set."


tutor.ask = reply
tutor.model_inventory = lambda root: {"models": ["offline-test"], "loaded_models": ["offline-test"]}
signal.signal(signal.SIGTERM, lambda *_: sys.exit())
with tempfile.TemporaryDirectory() as directory:
    root = Path(directory)
    for slug in ("two-sum", "valid-anagram"):
        judge.create_problem(root, judge.get_problem(REPO, slug))
        shutil.copy2(REPO / "problems" / slug / "checks.json", root / "problems" / slug / "checks.json")
    catalog = root / "catalog"
    (catalog / "neetcode-references").mkdir(parents=True)
    (catalog / "solutions").mkdir()
    for slug in ("two-sum", "valid-anagram"):
        shutil.copy2(REPO / "catalog/solutions" / (slug + ".json"), catalog / "solutions")
        shutil.copy2(REPO / "catalog/neetcode-references" / (slug + ".json"), catalog / "neetcode-references")
    exercises = judge.curriculum(REPO)
    (catalog / "neetcode150.json").write_text(json.dumps({"problems": [exercises[s] for s in ("two-sum", "valid-anagram")]}))
    with StudyServer(root, 0) as server:
        print(server.server_port, flush=True)
        server.serve_forever()
