import io
import json
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

from study import importer, tutor


class TutorProcessTests(unittest.TestCase):
    """Use fake executable CLIs; these tests make zero model requests."""

    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.root = Path(self.tmp.name)
        env = patch.dict(os.environ, {"PATH": str(self.root) + os.pathsep + os.environ["PATH"]})
        env.start()
        self.addCleanup(env.stop)

    def executable(self, name, code):
        target = self.root / name
        target.write_text("#!/usr/bin/env python3\n" + code)
        target.chmod(0o700)

    def test_codex_stdin_last_message_and_image(self):
        self.executable("codex", """import pathlib,sys
args = sys.argv[1:]
assert args[args.index('--sandbox') + 1] == 'read-only'
assert args[args.index('--image') + 1].endswith('sample.png')
assert '--model=example' in args
assert sys.stdin.read() == 'a prompt with "quotes" and a newline\\n'
pathlib.Path(args[args.index('-o') + 1]).write_text('```python\\nprint(1)\\n```')
print('status event')
""")
        answer = tutor.codex_reply(self.root, 'a prompt with "quotes" and a newline\n',
                                   image=self.root / "sample.png", model="example")
        self.assertEqual(answer, "```python\nprint(1)\n```")

    def test_codex_executes_in_disposable_problem_copy(self):
        (self.root / "study").mkdir()
        (self.root / "practice").write_text("runner")
        problem = self.root / "problems" / "example"
        problem.mkdir(parents=True)
        (problem / "solution.py").write_text("original")
        (problem / "problem.json").write_text("{}")
        self.executable("codex", """import pathlib,sys
args = sys.argv[1:]
assert args[args.index('--sandbox') + 1] == 'workspace-write'
solution = pathlib.Path('problems/example/solution.py')
assert solution.read_text() == 'original'
solution.write_text('scratch edit')
report = pathlib.Path('problems/example/problem.json').resolve()
pathlib.Path(args[args.index('-o') + 1]).write_text(f'checked {report}')
""")
        answer = tutor.codex_reply(self.root, "Try a trace", exercise="example")
        self.assertEqual(answer, "checked " + str(problem / "problem.json"))
        self.assertEqual((problem / "solution.py").read_text(), "original")

    def test_qode_selection_skill_and_event_stream(self):
        self.executable("qode", """import json,sys
cmd = sys.argv[1]
if cmd == 'models':
    print('Example family\\n    Key: qwen\\n    Weight key: qwen')
elif cmd == 'load':
    assert sys.argv[2:] == ['--', 'qwen']
    print('succeeded')
else:
    assert sys.argv[2:5] == ['--json', '--no-web', '--']
    print(json.dumps({'type':'tool_result','result':'internal log'}))
    print(json.dumps({'type':'final','text':cmd + ': ' + sys.argv[-1]}))
""")
        self.assertEqual(tutor.list_models(self.root), ["qwen"])
        self.assertEqual(tutor.load_model(self.root, "qwen"), "succeeded")
        self.assertEqual(tutor._qode_reply(self.root, "Give a hint", "qwen", None), "tutor: Give a hint")
        self.assertIn("Use the test-skill skill.", tutor._qode_reply(self.root, "help", None, "test-skill"))
        with self.assertRaisesRegex(ValueError, "Load other"):
            tutor._qode_reply(self.root, "No switch", "other", None)

    def test_provider_failure_surfaces(self):
        self.executable("qode", """import json
print(json.dumps({'type':'error','message':'No model loaded'}))
""")
        with self.assertRaisesRegex(RuntimeError, "No model loaded"):
            tutor._qode_reply(self.root, "help", None, None)

    def test_current_code_history_and_report(self):
        path = self.root / "solution.py"
        path.write_text("return 42")
        with patch("study.judge.get_problem", return_value={"title": "Exercise"}), \
                patch("study.judge.solution_path", return_value=path), patch.object(tutor, "codex_reply") as reply:
            reply.return_value = "A hint"
            answer = tutor.ask(self.root, "example", "python", "codex", None, "Why?",
                               [{"role": "user", "content": "Earlier turn"}], report={"error": "IndexError"})
        self.assertEqual(answer, "A hint")
        for part in ("return 42", "Earlier turn", "Why?", "Exercise", "IndexError"):
            self.assertIn(part, reply.call_args.args[1])


class TerminalFormattingTests(unittest.TestCase):
    def test_code_rendering_on_terminal_and_in_pipe(self):
        answer = "Here is the loop.\n```python\nfor x in seq:\n    print(x)\n```"
        for is_tty in (True, False):
            with patch("sys.stdout", new_callable=io.StringIO) as stream, patch.object(stream, "isatty", return_value=is_tty):
                tutor.print_answer(answer)
                expected = ("Here is the loop.\n[python]\n    for x in seq:\n        print(x)" if is_tty else answer)
                self.assertEqual(stream.getvalue(), expected + "\n")


class ScreenshotTests(unittest.TestCase):
    def test_webp_uses_riff_form_type(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "s.webp"
            path.write_bytes(b"RIFF0000WAVE")
            with self.assertRaisesRegex(ValueError, "WebP"):
                importer.draft_image(Path(tmp), path)
            path.write_bytes(b"RIFF0000WEBP")
            with patch.object(importer, "_ocr_text", return_value="X"):
                self.assertEqual(importer.draft_image(Path(tmp), path, "ocr")["title"], "X")


    def test_ocr_examples(self):
        text = '1. Find two indices\nEasy\nInput: nums = [1, 2], target = 3\nOutput: [0, 1]\n'
        draft = importer._ocr_draft(text)
        self.assertEqual(draft["slug"], "find-two-indices")
        self.assertEqual(draft["statement"], text)
        self.assertEqual(draft["difficulty"], "Easy")
        self.assertEqual(draft["parameters"], [{"name": "nums", "type": "int[]"}, {"name": "target", "type": "int"}])
        self.assertEqual(draft["cases"], [{"args": [[1, 2], 3], "expected": [0, 1]}])

    def test_unreadable_example_stays_in_statement(self):
        text = "Is Sorted\nInput: damaged text\nOutput: yes\n"
        draft = importer._ocr_draft(text)
        self.assertEqual(draft["cases"], [])
        self.assertEqual(draft["statement"], text)

    def test_image_validation_and_bad_response(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "s.png"
            path.write_text("oops")
            with self.assertRaisesRegex(ValueError, "PNG, JPEG, or WebP"):
                importer.draft_image(Path(tmp), path)
            path.write_bytes(b"\x89PNG\r\n\x1a\nfixture")
            with patch.object(importer, "codex_reply", return_value="invalid"):
                with self.assertRaisesRegex(RuntimeError, "JSON draft"):
                    importer.draft_image(Path(tmp), path)


if __name__ == "__main__":
    unittest.main()
