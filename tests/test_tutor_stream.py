import json
from pathlib import Path
import shutil
import sys
import tempfile
import threading
import unittest
from unittest.mock import patch
from urllib.request import Request, urlopen

from study import tutor_stream
from study.server import StudyServer


class TutorStreamTests(unittest.TestCase):
    def test_qode_replaces_interrupted_attempt_and_keeps_final_authoritative(self):
        events = [
            {"type": "qode_stream", "phase": "start", "attempt": "old"},
            {"type": "qode_stream", "phase": "delta", "attempt": "old", "text": "partial"},
            {"type": "qode_stream", "phase": "end", "attempt": "old", "committed": False},
            {"type": "qode_stream", "phase": "delta", "attempt": "old", "text": "late"},
            {"type": "tool_call", "callId": "t1", "tool": "read_file"},
            {"type": "tool_result", "callId": "t1", "status": "success"},
            {"type": "qode_stream", "phase": "start", "attempt": "new"},
            {"type": "qode_stream", "phase": "delta", "attempt": "new", "text": "answer"},
            {"type": "final", "text": "Final answer."},
        ]
        command = [sys.executable, "-c", "print(" + repr("\n".join(map(json.dumps, events))) + ")"]
        observed = []
        answer = tutor_stream.run(tutor_stream.qode(command, ".", observed.append))
        self.assertEqual(answer, "Final answer.")
        self.assertIn({"type": "remove", "id": "old"}, observed)
        self.assertEqual([e["text"] for e in observed if e["type"] == "delta"], ["partial", "answer"])
        self.assertEqual([e["state"] for e in observed if e["type"] == "activity"], ["running", "done"])

    def test_live_http_then_atomic_save_and_retry(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            shutil.copytree(Path(__file__).resolve().parents[1] / "problems/two-sum", root / "problems/two-sum")
            server = StudyServer(root, 0)
            self.addCleanup(server.server_close)
            thread = threading.Thread(target=server.serve_forever, daemon=True)
            thread.start()
            self.addCleanup(server.shutdown)
            permit = threading.Event()
            payload = {"slug": "two-sum", "language": "python", "provider": "codex", "revision": 0,
                       "request_id": "stream-test", "question": "Explain."}
            base = f"http://127.0.0.1:{server.server_port}/api/"
            def send():
                return urlopen(Request(base + "ask", json.dumps(payload).encode(),
                                       {"Content-Type": "application/json", "Accept": "application/x-ndjson"}), timeout=5)
            def reply(*args, emit, **kwargs):
                emit({"type": "activity", "id": "1", "text": "Read solution", "state": "done"})
                emit({"type": "delta", "id": "2", "text": "First words"})
                if not permit.wait(4):
                    raise RuntimeError("The client did not receive the live delta")
                return "Final answer"
            with patch("study.tutor.ask", side_effect=reply) as provider:
                with send() as response:
                    self.assertEqual(json.loads(response.readline())["type"], "status")
                    self.assertEqual(json.loads(response.readline())["type"], "activity")
                    self.assertEqual(json.loads(response.readline())["text"], "First words")
                    with urlopen(base + "conversation?slug=two-sum&language=python", timeout=2) as history:
                        self.assertEqual(json.load(history)["messages"], [])
                    permit.set()
                    done = json.loads(response.readline())
                self.assertEqual(done["type"], "done")
                assistant = done["snapshot"]["messages"][-1]
                self.assertEqual(assistant["content"], "Final answer")
                self.assertEqual(assistant["activity"][0]["text"], "Read solution")
                with send() as retry:
                    self.assertEqual(json.loads(retry.readlines()[-1])["snapshot"]["revision"], 2)
                self.assertEqual(provider.call_count, 1)
                payload["request_id"] = "another"
                with send() as stale:
                    self.assertEqual(json.loads(stale.readlines()[-1])["status"], 409)
