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

    def test_model_inventory_distinguishes_weights_on_disk_from_loaded_instances(self):
        report = "    Key: a\n    Key: b\n    Key: b\n    Instance: slot-1\n    Weight key: b\n"
        with patch.object(tutor, "_run", return_value=report) as read:
            self.assertEqual(tutor.model_inventory(self.root), {"models": ["a", "b"], "loaded_models": ["b"]})
            read.assert_called_once_with(["qode", "models", "--details"], self.root, timeout=45)
            read.return_value = "    Key: a\n"
            self.assertEqual(tutor.model_inventory(self.root)["loaded_models"], [])
            read.return_value = report + "    Instance: slot-2\n    Weight key: b\n"
            self.assertEqual(tutor.model_inventory(self.root)["loaded_models"], ["b", "b"])

    def test_qode_selection_skill_and_event_stream(self):
        self.executable("qode", """import json,pathlib,sys
cmd = sys.argv[1]
if cmd == 'models':
    print('Example family\\n    Key: qwen\\n    Weight key: qwen')
elif cmd == 'load':
    assert sys.argv[2:] == ['--', 'qwen']
    print('succeeded')
elif cmd == 'skills':
    _, _, sub, name, flag = sys.argv
    assert sub == 'check' and flag == '--json'
    directory = pathlib.Path(name).resolve()
    path = directory / 'SKILL.md'
    if not path.is_file():
        print(json.dumps({'status':'not-found','skill':None}))
        sys.exit(1)
    print(json.dumps({'status':'limited','skill':{'name':name,'path':str(path),
        'resourceBase':{'kind':'directory','path':str(directory)},
        'invocation':{'userInvocable': not (directory/'disabled').exists()}}}))
else:
    assert sys.argv[2:4] == ['--json', '--']
    assert '--no-web' not in sys.argv
    print(json.dumps({'type':'tool_result','result':'internal log'}))
    print(json.dumps({'type':'final','text':cmd + ': ' + sys.argv[-1]}))
""")
        self.assertEqual(tutor.list_models(self.root), ["qwen"])
        self.assertEqual(tutor.load_model(self.root, "qwen"), "succeeded")
        self.assertEqual(tutor._qode_reply(self.root, "Give a hint", "qwen", None), "tutor: Give a hint")
        for name, requested in (("programming-tutor", None), ("test-skill", "test-skill")):
            directory = self.root / name
            directory.mkdir()
            source = directory / "SKILL.md"
            source.write_text("---\nname: hidden-frontmatter\n---\nFollow practice rules.")
            answer = tutor._qode_reply(self.root, "One hint only.", None, requested)
            self.assertTrue(answer.startswith("chat: "))
            self.assertNotIn("hidden-frontmatter", answer)
            self.assertIn("Follow practice rules.", answer)
            self.assertIn(str(directory), answer)
            self.assertTrue(answer.endswith("One hint only."))
            source.write_text("Revised practice rules.")
            self.assertIn("Revised practice rules.", tutor._qode_reply(self.root, "Why?", None, requested))
        (directory / "disabled").touch()
        with self.assertRaisesRegex(ValueError, "Cannot use Qode skill 'test-skill'"):
            tutor._qode_reply(self.root, "Why?", None, "test-skill")
        with self.assertRaisesRegex(ValueError, "Cannot use Qode skill 'missing-skill'"):
            tutor._qode_reply(self.root, "Why?", None, "missing-skill")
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

    def test_long_handoff_recalls_preferences_and_requested_or_relevant_turns(self):
        path = self.root / "solution.py"
        path.write_text("print(1)")
        history = [{"role": "user", "content": "Hints only, please."}]
        for number in range(2, 43):
            row = {"role": "assistant" if number % 2 == 0 else "user",
                   "content": f"Earlier discussion {number} " + "表" * 700}
            if row["role"] == "assistant":
                row["provider"] = "qode" if number % 4 == 0 else "codex"
            history.append(row)
        history[7]["content"] = "Empty arrays break the original sentinel."
        history[14]["content"] = 'Try exactly this: seen["中"] = 1\nThen run the tests.'
        preference = "From now on, please explain without loops."
        history[18]["content"] = "many cases " * 60 + preference + " trailing cases" * 60
        for provider, target in (("codex", "codex_reply"), ("qode", "_qode_reply")):
            with self.subTest(provider=provider), patch("study.judge.get_problem", return_value={}), \
                    patch("study.judge.solution_path", return_value=path), patch.object(tutor, target) as reply:
                tutor.ask(self.root, "example", "python", provider, None,
                          "Compare the sentinel with message #15.", history)
                prompt = reply.call_args.args[1]
                context = json.loads(prompt.split("exercise data.\n")[1].split("\nLearner question:")[0])
                self.assertEqual(context["earlier_chat"]["excerpts"][0]["content"], "Hints only, please.")
                excerpts = {r["number"]: r["content"] for r in context["earlier_chat"]["excerpts"]}
                self.assertIn(preference, excerpts[19])
                self.assertEqual(context["history"][-1]["content"], history[-1]["content"])
                recalled = {row["number"]: row["content"] for row in context["recalled_messages"]}
                self.assertEqual(recalled[8], history[7]["content"])
                self.assertEqual(recalled[15], history[14]["content"])
                self.assertEqual(reply.call_args.kwargs["transcript"], history)
                self.assertLess(prompt.index('"history"'), prompt.index('"solution"'))

    def test_compact_handoff_keeps_a_long_previous_answer_for_followups(self):
        from study.chat_context import LOCAL_RECENT_HISTORY_BYTES, conversation_context
        history = [{"role": "assistant", "content": "earlier " * 1200},
                   {"role": "user", "content": "Trace both loops."},
                   {"role": "assistant", "content": "cycle details " * 800}]
        selected, archived = conversation_context(history, "Why that line?", None,
                                                  recent_bytes=LOCAL_RECENT_HISTORY_BYTES)
        self.assertTrue(archived)
        self.assertEqual([row["content"] for row in selected["history"]],
                         [history[1]["content"], history[2]["content"]])

    def test_large_local_fixtures_and_code_remain_available_by_path(self):
        from study.chat_context import local_exercise
        short = {"args": [[1], 2], "expected": [0]}
        spec = {"statement": "Solve it.", "cases": [{"args": ["x" * 12_000]}, short]}
        source = "line\n" * 6_000
        problem, code = local_exercise(spec, "problems/sample/solution.py", source)
        self.assertEqual(problem["cases"], [short])
        self.assertEqual(problem["all_cases_file"], "problems/sample/problem.json")
        self.assertEqual(code["file"], "problems/sample/solution.py")
        self.assertEqual(len(spec["cases"]), 2)
        self.assertIn("line", code["excerpt"])

    def test_large_numbered_lookup_quotes_the_matching_row_and_keeps_question_last(self):
        from study.chat_context import QUESTION_BOUNDARY, conversation_context, transcript_prompt
        rows = [f"row {i} repair label unique-{i} witness indices [2,7]" for i in range(700)]
        rows[510] = "target-row QAZ9H2 repair label MINT-X81 witness indices [2,5]"
        history = [{"role": "user", "content": "\n".join(rows)}]
        question = "In message #1 what repair label matches QAZ9H2?"
        chat, archived = conversation_context(history, question, None, recent_bytes=6000)
        self.assertTrue(archived)
        snippet = chat["recalled_messages"][0]["matching_excerpt"]
        self.assertIn(rows[510], snippet)
        self.assertIn(snippet, history[0]["content"])
        implicit, _ = conversation_context(history, "What was the repair label for QAZ9H2?", None,
                                           recent_bytes=6000)
        self.assertIn(rows[510], implicit["recalled_messages"][0]["matching_excerpt"])
        question += QUESTION_BOUNDARY + "Copy its indices too."
        prompt = transcript_prompt(self.root, history, "data" + QUESTION_BOUNDARY + question, relative_to=self.root)
        self.assertTrue(prompt.endswith(QUESTION_BOUNDARY + question))

    def test_provider_tools_can_read_exact_oversized_messages(self):
        history = [{"role": "user", "content": "please trace this"},
                   {"role": "assistant", "content": "line一\n" * 24_000, "provider": "qode"}]
        (self.root / "study").mkdir()
        (self.root / "practice").write_text("runner")
        problem = self.root / "problems" / "example"
        problem.mkdir(parents=True)
        (problem / "problem.json").write_text("{}")
        paths = []

        def provider(command, root, **options):
            if command[:2] == ["qode", "skills"]:
                return '{"status": "not-found", "skill": null}'
            if command[0] == "codex":
                prompt = options["prompt"]
                Path(command[command.index("-o") + 1]).write_text("ok")
            else:
                prompt = command[-1]
                self.assertLess(len(prompt.encode("utf-8")), 96_000)
                # A multibyte current question that is too large for argv stays lossless on disk.
                path = next(Path(root).glob(".algo-study/turn-*/question.txt"))
                self.assertIn(path.relative_to(root).as_posix(), prompt)
                self.assertEqual(path.parent.stat().st_mode & 0o777, 0o700)
                prompt = path.read_text()
                self.assertIn("界" * 40_000, prompt)
            path = next(Path(root).rglob("chat-history.jsonl"))
            self.assertIn(path.relative_to(root).as_posix(), prompt)
            self.assertEqual(json.loads(path.read_text().splitlines()[1])["content"], history[1]["content"])
            paths.append(path)
            return '{"type":"final","text":"ok"}'

        with patch.object(tutor, "_run", side_effect=provider):
            self.assertEqual(tutor.codex_reply(self.root, "Read message #2", exercise="example", transcript=history), "ok")
            self.assertEqual(tutor._qode_reply(self.root, "界" * 40_000, None, None, transcript=history), "ok")
        self.assertTrue(all(not path.exists() for path in paths))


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
