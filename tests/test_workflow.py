"""Exercise the editor, terminal and HTTP paths against an isolated practice workspace."""
import base64
from concurrent.futures import ThreadPoolExecutor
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

    def test_completion_is_shared_and_persists_independently(self):
        def read():
            return self.api("/api/problems")["problems"][0]["completed"]

        self.assertFalse(read())
        for value in (True, True, False):
            self.assertEqual(self.api("/api/completion", {"slug": SPEC["slug"], "completed": value}),
                             {"completed": value})
            self.assertEqual(read(), value)
        with self.assertRaises(HTTPError):
            self.api("/api/completion", {"slug": SPEC["slug"], "completed": "true"})
        self.assertFalse(read())

    def test_flight_queue_orders_and_persists_idempotent_star_actions(self):
        slugs = ["second-echo", "third-echo", "fourth-echo"]
        for slug in slugs:
            judge.create_problem(self.root, {**SPEC, "slug": slug})

        def star(slug, value=True):
            return self.api("/api/flight-queue", {"slug": slug, "starred": value})["flight_queue"]

        first = SPEC["slug"]
        self.assertEqual(star(first), [first])
        self.assertEqual(star(slugs[0]), [first, slugs[0]])
        self.assertEqual(star(first), [first, slugs[0]])
        self.assertEqual(star(first, False), [slugs[0]])
        self.assertEqual(star(first), [slugs[0], first])
        with ThreadPoolExecutor() as pool:
            list(pool.map(star, slugs[1:]))
        queue = self.api("/api/problems")["flight_queue"]
        self.assertEqual(queue[:2], [slugs[0], first])
        self.assertCountEqual(queue, [first, *slugs])
        self.assertEqual(json.loads((self.root / ".algo-study/flight-queue.json").read_text()), queue)
        with self.assertRaises(HTTPError):
            star("unknown")
        with self.assertRaises(HTTPError):
            star(first, "false")

    def test_flight_readiness_checks_actual_cases_runner_and_local_video(self):
        slug = SPEC["slug"]
        payload = {"slugs": [slug], "language": "python3"}
        def check():
            return self.api("/api/flight-check", payload)["items"][0]

        source = self.root / "problems" / slug / "solution.py"
        source.write_text("raise AssertionError('must never execute the learner file')\n")
        checks = source.with_name("checks.json")
        checks.write_text(json.dumps([{"args": [[3]], "expected": [3]}]))
        archive = self.root / ".algo-study/videos"
        archive.mkdir(parents=True)
        pack = self.root / "catalog/neetcode-references" / (slug + ".json")
        pack.parent.mkdir(parents=True)
        pack.write_text(json.dumps({"video": "https://www.youtube.com/watch?v=KLlXCFG5TnA"}))
        movie = archive / f"001 - {slug} [KLlXCFG5TnA].mp4"
        movie.with_suffix(".mp4.part").write_bytes(b"partial")
        with patch.dict("os.environ", ALGO_STUDY_VIDEO_DIR=str(archive)):
            row = check()
            self.assertTrue(row["tests"]["ready"])
            self.assertEqual(row["tests"]["count"], 2)
            self.assertFalse(row["video"]["ready"])
            movie.write_bytes(b"")
            self.assertFalse(check()["ready"])
            movie.write_bytes(b"\x00\x00\x00\x18ftypisom")
            self.assertTrue(check()["ready"])
            with patch("study.flight._cloud_only_files", return_value={movie.name}):
                self.assertIn("Cloud-only", check()["video"]["detail"])
            with patch("study.flight._runner_error", return_value="Compiler missing"):
                self.assertEqual(check()["tests"], {"ready": False, "count": 2, "detail": "Compiler missing"})
            checks.write_text("{")
            row = check()
            self.assertFalse(row["tests"]["ready"])
            self.assertTrue(row["video"]["ready"])
            checks.unlink()
            self.assertEqual(check()["tests"]["count"], 1)
            (self.root / "catalog/neetcode150.json").write_text(json.dumps({"problems": [{"slug": slug}]}))
            self.assertIn("Bundled test cases are missing", check()["tests"]["detail"])
        self.assertIn("must never execute", source.read_text())

    def test_cli_and_web_continue_the_same_conversation(self):
        key = {"slug": SPEC["slug"], "language": "python"}
        query = "/api/conversation?slug=echo-values&language=python"
        output = io.StringIO()
        with patch("study.tutor.ask", side_effect=["First hint", "Follow-up", "Third hint"]) as ask, \
             contextlib.redirect_stdout(output):
            revision = self.api(query)["revision"]
            self.api("/api/ask", {**key, "provider": "codex", "question": "Give a hint",
                                  "request_id": "17b81073-7e40-42dc-8843-43a582725208", "revision": revision})
            with patch("builtins.input", side_effect=["/history", "/provider qode", "/model local-test",
                                                       "Explain that hint", "/quit"]):
                self.assertEqual(cli.main(self.root, ["chat", key["slug"], "-l", "python3"]), 0)
            self.assertEqual(cli.main(self.root, ["ask", key["slug"], "Show an example"]), 0)
        transcript = self.api(query)["messages"]
        self.assertEqual([m["content"] for m in transcript],
                         ["Give a hint", "First hint", "Explain that hint", "Follow-up",
                          "Show an example", "Third hint"])
        self.assertEqual([m["provider"] for m in transcript if m["role"] == "assistant"],
                         ["codex", "qode", "codex"])
        self.assertEqual(transcript[3]["model"], "local-test")
        self.assertEqual(ask.call_count, 3)
        self.assertIn("First hint", output.getvalue())
        self.assertEqual(self.api(query.replace("language=python", "language=java"))["messages"], transcript)

    def test_terminal_restores_reasoning_and_speed_per_codex_model(self):
        models = {"default_model": "sol", "models": [
            {"id": "sol", "efforts": ["low", "high"], "speeds": ["standard", "priority"]},
            {"id": "astra", "efforts": ["medium"], "speeds": ["standard"]},
        ]}
        commands = ["/model sol", "/effort low", "/speed fast", "First", "/model astra",
                    "/speed fast", "/effort medium", "Second", "/model sol", "Third", "/quit"]
        with patch("study.codex_models.catalog", return_value=models), \
             patch("study.conversations.prepare_codex") as prepare, \
             patch("study.tutor.codex_reply", return_value="Saved"), \
             patch("builtins.input", side_effect=commands), contextlib.redirect_stdout(io.StringIO()), \
             contextlib.redirect_stderr(io.StringIO()) as errors:
            self.assertEqual(cli.main(self.root, ["chat", SPEC["slug"]]), 0)
        self.assertIn("speed", errors.getvalue())
        self.assertTrue(prepare.called)
        messages = self.api("/api/conversation?slug=echo-values&language=python")["messages"]
        choices = [(m["model"], m.get("reasoning_effort"), m.get("speed"))
                   for m in messages if m["role"] == "assistant"]
        self.assertEqual(choices, [("sol", "low", "priority"), ("astra", "medium", None),
                                   ("sol", "low", "priority")])

    def test_tutor_dispatch_and_model_load_are_explicit(self):
        with patch("study.tutor.ask", return_value="Try a smaller input.") as ask, \
             patch("study.tutor.load_model", return_value="Loaded") as load, \
             patch("study.tutor.model_inventory", return_value={"models": ["sample-model"],
                                                       "loaded_models": ["sample-model"]}) as models:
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
            self.assertEqual(self.api("/api/models"), {"models": ["sample-model"], "loaded_models": ["sample-model"]})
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
