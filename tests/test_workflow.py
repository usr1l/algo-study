"""Exercise the editor, terminal and HTTP paths against an isolated practice workspace."""
import base64
import contextlib
import io
import json
from pathlib import Path
import tempfile
import threading
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from unittest.mock import patch

from study import cli, judge
from study.server import StudyServer

SPEC = {
    "slug": "echo-values", "title": "Echo values", "statement": "Return the input values.",
    "entrypoint": "echoValues", "parameters": [{"name": "values", "type": "int[]"}],
    "returns": "int[]", "cases": [{"args": [[1, 2]], "expected": [1, 2]}]
}


class WorkflowTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name).resolve()
        judge.create_problem(self.root, SPEC)
        self.server = StudyServer(self.root, 0)
        self.addCleanup(self.server.server_close)
        thread = threading.Thread(target=self.server.serve_forever, daemon=True)
        thread.start()
        self.addCleanup(thread.join)
        self.addCleanup(self.server.shutdown)
        self.url = f"http://127.0.0.1:{self.server.server_port}"

    def api(self, path, data=None, headers=None):
        payload = None if data is None else json.dumps(data).encode()
        request = Request(self.url + path, data=payload,
                          headers={"Content-Type": "application/json", **(headers or {})})
        with urlopen(request, timeout=10) as result:
            return json.load(result)

    def test_editor_browser_and_cases_share_disk(self):
        key = {"slug": SPEC["slug"], "language": "python"}
        file = self.root / "problems/echo-values/solution.py"
        initial = self.api("/api/problem?slug=echo-values&language=python")
        code = "def echoValues(values):\n    return values\n"
        with self.assertRaises(HTTPError) as invalid:
            self.api("/api/probe", {**key, "args": [False], "code": code, "revision": initial["revision"]})
        self.assertEqual(invalid.exception.code, 400)
        self.assertEqual(file.read_text(), initial["code"])
        self.assertTrue(self.api("/api/run", {**key, "code": code, "revision": initial["revision"]})["passed"])
        self.assertEqual(file.read_text(), code)
        self.assertEqual(self.api("/api/probe", {**key, "args": [[9]]})["actual"], [9])
        self.api("/api/case", {**key, "args": [[1]], "expected": [2]})
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            self.assertEqual(cli.main(self.root, ["check", str(file), "--json"]), 1)
        results = json.loads(out.getvalue())["results"]
        self.assertEqual([case["passed"] for case in results], [True, False])
        file.write_text(code + "# changed in editor\n")
        with self.assertRaises(HTTPError) as caught:
            self.api("/api/save", {**key, "code": code, "revision": initial["revision"]})
        self.assertEqual(caught.exception.code, 409)
        self.assertIn("# changed", file.read_text())

    def test_tutor_dispatch_and_model_load_are_explicit(self):
        with patch("study.tutor.ask", return_value="Try a smaller input.") as ask, \
             patch("study.tutor.load_model", return_value="Loaded") as load, \
             patch("study.tutor.list_models", return_value=["sample-model"]) as models:
            self.assertEqual(self.api("/api/problems")["problems"][0]["slug"], SPEC["slug"])
            load.assert_not_called()
            models.assert_not_called()
            settings = {"slug": SPEC["slug"], "language": "java", "provider": "qode",
                        "model": "sample-model", "question": "Give a hint", "history": [],
                        "skill": "programming-tutor"}
            png = b"\x89PNG\r\n\x1a\nexample"
            ref = self.api("/api/tutor-image", {"filename": "sample.png", "data": base64.b64encode(png).decode()})
            with urlopen(self.url + "/api/tutor-image?id=" + ref["id"]) as preview:
                self.assertEqual(preview.headers.get_content_type(), "image/png")
                self.assertEqual(preview.read(), png)
            settings["references"] = [ref]
            self.assertEqual(self.api("/api/ask", settings)["answer"], "Try a smaller input.")
            ask.assert_called_once_with(self.root, SPEC["slug"], "java", "qode", "sample-model",
                                        "Give a hint", [], "programming-tutor", report=None, references=[ref])
            load.assert_not_called()
            self.assertEqual(self.api("/api/models")["models"], ["sample-model"])
            self.api("/api/load-model", {"model": "sample-model"})
            load.assert_called_once_with(self.root, "sample-model")

    def test_import_and_reject_invalid_writes(self):
        bad = self.root / "problems" / "in-progress"
        bad.mkdir()
        (bad / "problem.json").write_text("{")
        library = self.api("/api/problems")
        self.assertEqual(len(library["problems"]), 1)
        self.assertIn("in-progress", library["warnings"][0])
        copied = {**SPEC, "slug": "another"}
        self.assertEqual(self.api("/api/import", {"problem": copied})["problem"]["slug"], "another")
        for path, data, extra, status in (
            ("/api/import", {"problem": copied}, {}, 400),
            ("/api/import", {"problem": {**copied, "slug": "../oops"}}, {}, 400),
            ("/api/case", {"slug": SPEC["slug"], "args": [5], "expected": []}, {}, 400),
            ("/api/save", {}, {"Origin": "https://example.org"}, 403),
            ("/api/save", {}, {"Host": "example.org"}, 403),
        ):
            with self.subTest(path=path, status=status):
                with self.assertRaises(HTTPError) as caught:
                    self.api(path, data, extra)
                self.assertEqual(caught.exception.code, status)
        self.assertEqual(len(judge.get_problem(self.root, SPEC["slug"])["cases"]), 1)
