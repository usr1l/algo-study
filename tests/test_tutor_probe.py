import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

from study import conversations, judge, tutor, tutor_probe


INSERT_FIRST = """def twoSum(nums, target):
    seen = {}
    for index, value in enumerate(nums):
        seen[value] = index
        if target - value in seen:
            return [seen[target - value], index]
"""


class TutorProbeTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.root = Path(temp.name)
        self.slug = "two-sum"
        directory = self.root / "problems" / self.slug
        directory.mkdir(parents=True)
        shutil.copy(Path(__file__).resolve().parents[1] / "problems/two-sum/problem.json", directory)
        self.problem = judge.get_problem(self.root, self.slug)
        self.solution = directory / "solution.py"
        self.solution.write_text(INSERT_FIRST)

    def observe(self, question, history=()):
        return tutor_probe.observe(self.root, self.problem, "python", question, history,
                                   self.solution, self.solution.read_text())

    def test_probe_reports_buggy_saved_result_and_exact_args(self):
        for request in ("Trace my current draft on [7,2,7] with target 14.",
                        "Trace my code on [7,2,7] with target 14. Do not show code.",
                        "Please run `twoSum([7, 2, 7], 14)`."):
            with self.subTest(request=request):
                result = self.observe(request)
                self.assertEqual(result["args"], [[7, 2, 7], 14])
                self.assertEqual(result["status"], "executed")
                self.assertEqual(result["actual"], [0, 0])
                self.assertNotIn("expected", result)
                self.assertNotEqual(result["actual"], [0, 2])

    def test_hints_and_ambiguous_or_manual_requests_do_not_execute(self):
        requests = (
            "Give me a hint about twoSum([7,2,7], 14).",
            "Review my approach to twoSum([7,2,7], 14).",
            "Do not run twoSum([7,2,7], 14).",
            "Trace twoSum([7,2,7], 14) by hand.",
            "Trace my saved solution on [7,2,7] with target 14. No tools.",
            "Trace my saved solution on [7,2,7] with target 14. You must not use any tools.",
            "Run my solution on [7,2,7] with target 14 or 9.",
            "Run twoSum([7,2,7], 14 + 0).",
            "Run twoSum([7,2,7], true).",
            "Run twoSum([7,2,7]).",
            "Run aDifferentFunction([7,2,7], 14).",
        )
        with patch.object(judge, "run_probe") as run:
            for request in requests:
                with self.subTest(request=request):
                    self.assertIsNone(self.observe(request))
            run.assert_not_called()

    def test_native_method_names_and_parameter_names_resolve_to_json_fixture_args(self):
        root = Path(__file__).resolve().parents[1]
        spec = judge.get_problem(root, 'longest-unique-window')
        for call in ('lengthOfLongestSubstring', 'Solution.lengthOfLongestSubstring',
                     'Solution().lengthOfLongestSubstring', 'longestUnique'):
            self.assertEqual(tutor_probe._arguments(spec, f'Run {call}("abc").'), ['abc'])
        spec = judge.get_problem(root, 'task-scheduler')
        self.assertEqual(tutor_probe._arguments(spec, 'Trace my draft on ["A", "A"] with n 2.'), [['A', 'A'], 2])

    def test_historical_excerpt_scope_and_changed_line(self):
        question = "Trace my original draft on [7,2,7] with target 14. See the line in message #1."
        ref = {"type": "code", "file": "problems/two-sum/solution.py", "start": 4, "end": 4,
               "text": "        seen[value] = index"}
        history = [{"role": "user", "content": "My first draft.", "references": [ref]}]
        result = self.observe(question, history)
        self.assertIn("saved solution", result["source"])
        self.assertEqual(result["actual"], [0, 0])
        self.assertIn("unverified", result["historical_comparison"])
        self.solution.write_text(INSERT_FIRST.replace("seen[value] = index", "seen.setdefault(value, index)"))
        with patch.object(judge, "run_probe") as run:
            for previous in (history, []):
                result = self.observe(question, previous)
                self.assertEqual(result["status"], "not run")
                self.assertNotIn("actual", result)
            run.assert_not_called()

    def test_crashing_solution_reports_its_error(self):
        self.solution.write_text("def twoSum(nums, target):\n    raise ValueError('duplicate marker')\n")
        result = self.observe("Run twoSum([7,2,7], 14).")
        self.assertEqual(result["status"], "error")
        self.assertIn("duplicate marker", result["error"])
        self.assertNotIn("expected", result)
        self.assertNotIn("actual", result)

    def test_verified_trace_survives_provider_switch_and_retry(self):
        first = dict(provider="qode", model="", question="Trace twoSum([7,2,7], 14).",
                     request_id="trace-once", revision=0)
        with patch.object(tutor, "_qode_reply", return_value="I checked the draft.") as local, \
             patch.object(tutor, "codex_reply", return_value="Here is what happened.") as cloud, \
             patch.object(judge, "run_probe", wraps=judge.run_probe) as run:
            saved = conversations.send(self.root, self.slug, "python", **first)
            observation = saved["messages"][0]["execution_observation"]
            self.assertEqual(observation["actual"], [0, 0])
            self.assertEqual(observation["args"], [[7, 2, 7], 14])
            conversations.send(self.root, self.slug, "python", provider="codex", model="",
                               question="What did that run return?", request_id="follow-up",
                               revision=saved["revision"])
            prompt = cloud.call_args.args[1]
            raw_context = prompt.split("\n", 1)[1].split(tutor.QUESTION_BOUNDARY, 1)[0]
            self.assertEqual(json.loads(raw_context)["history"][0]["execution_observation"], observation)
            replay = conversations.send(self.root, self.slug, "python", **first)
            self.assertEqual(replay["messages"][0]["execution_observation"], observation)
            self.assertEqual(run.call_count, 1)
            self.assertEqual(local.call_count, 1)
            self.assertEqual(cloud.call_count, 1)
