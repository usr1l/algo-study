import json
import shutil
import tempfile
import unittest
from collections import Counter
from pathlib import Path

from study import comparison, judge


ROOT = Path(__file__).resolve().parents[1]


class CurriculumTests(unittest.TestCase):
    def test_local_curriculum_matches_snapshot(self):
        manifest = json.loads((ROOT / "catalog/neetcode150.json").read_text())
        problems = manifest["problems"]
        self.assertEqual(len(problems), 150)
        self.assertEqual(len({row["slug"] for row in problems}), 150)
        self.assertEqual(len({row["url"] for row in problems}), 150)
        self.assertEqual(len({row["topic"] for row in problems}), 18)
        self.assertEqual(Counter(row["difficulty"] for row in problems),
                         {"Easy": 28, "Medium": 101, "Hard": 21})
        # Only the bundled exercises are required. Local imports may coexist.
        actual = judge.list_problems(ROOT)[:150]
        self.assertEqual([{key: row[key] for key in ("slug", "title", "url", "topic", "difficulty")}
                          for row in actual], problems)
        for row in problems:
            with self.subTest(slug=row["slug"]):
                spec = judge.get_problem(ROOT, row["slug"])
                self.assertGreaterEqual(len(spec["cases"]), 2)
                self.assertTrue(row["url"].startswith("https://neetcode.io/problems/"))
                for case in spec["cases"]:
                    self.assertTrue(comparison.matches(spec["compare"], case["expected"],
                                                       case["expected"], case["args"]))

    def test_equivalent_outputs(self):
        examples = [
            ('deep-copy', [[3, 2], [1], [1]], [[2, 3], [1], [1]], [], True),
            ('deep-copy', [[2, 2], [1], [1]], [[2, 3], [1], [1]], [], False),
            ('deep-copy', [[1], [2, 3], [1]], [[2, 3], [1], [1]], [], False),
            ("unordered-nested", [[2, 1], [3]], [[3], [1, 2]], [], True),
            ("unordered-nested", [[2, 1], [3], [3]], [[3], [1, 2]], [], False),
            ("approximate", 0.500001, 0.5, [], True),
            ("approximate", [0.5, 2.000001], [0.5, 2.0], [], True),
            ("approximate", 0.52, 0.5, [], False),
            ("course-order", [1, 0, 2], [0, 1, 2], [3, [[2, 0], [2, 1]]], True),
            ("course-order", [1, 2, 0], [0, 1, 2], [3, [[2, 0], [2, 1]]], False),
            ("course-order", [0, 0], [0, 1], [2, []], False),
            ("course-order", [1, 0], [], [2, [[0, 1], [1, 0]]], False),
            ("alien-order", "zabc", "abzc", [["za", "zb", "ca", "cb"]], True),
            ("alien-order", "abcz", "abzc", [["za", "zb", "ca", "cb"]], False),
            ("alien-order", "zzabc", "abzc", [["za", "zb", "ca", "cb"]], False),
            ("alien-order", "ba", "", [["ab", "a"]], False),
            ("longest-palindrome", "cdc", "aba", ["abacdc"], True),
            ("longest-palindrome", "aaa", "aba", ["abacdc"], False),
        ]
        for mode, actual, expected, args, result in examples:
            with self.subTest(mode=mode, actual=actual):
                self.assertEqual(comparison.matches(mode, actual, expected, args), result)

    def test_comparator_signature_and_case_validation(self):
        graph = judge.get_problem(ROOT, "course-schedule-ii")
        for mode in ("alien-order", "longest-palindrome", "approximate", "unordered-nested",
                     "deep-copy", "not-a-rule"):
            with self.subTest(mode=mode), self.assertRaisesRegex(ValueError, "comparison"):
                judge.validate_problem({**graph, "compare": mode})
        with self.assertRaisesRegex(ValueError, "prerequisite"):
            judge.validate_cases(graph, [{"args": [2, [[1, 9]]], "expected": [0, 1]}])

    def test_clone_requires_independent_rows_across_runtimes(self):
        # The fixture's last two rows are equal. Reusing either reference is still wrong.
        spec = judge.get_problem(ROOT, "clone-graph")
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            judge.create_problem(root, spec)
            for language, template, good, shallow in [
                ("python", "def cloneGraph(a):\n    return EXPR\n",
                 "[r.copy() for r in a]", "a.copy()"),
                ("javascript", "export function cloneGraph(a) { return EXPR; }",
                 "a.map(r => [...r])", "[...a]"),
                ("typescript", "export function cloneGraph(a: number[][]): number[][] { return EXPR; }",
                 "a.map(r => [...r])", "[...a]"),
                ("java", "class Solution { public int[][] cloneGraph(int[][] a) { return EXPR; } }",
                 "java.util.Arrays.stream(a).map(r -> r.clone()).toArray(int[][]::new)", "a.clone()"),
            ]:
                if language in ("javascript", "typescript") and not shutil.which("node"):
                    continue
                if language == "typescript" and not (ROOT / "node_modules/typescript/bin/tsc").exists():
                    continue
                if language == "java":
                    try:
                        judge._jdk("javac")
                    except RuntimeError:
                        continue
                for body, success in [(good, True), (shallow, False)]:
                    with self.subTest(language=language, body=body):
                        judge.solution_path(root, spec["slug"], language).write_text(template.replace("EXPR", body))
                        result = judge.run_problem(root, spec["slug"], language)
                        self.assertEqual(result["passed"], success, result)
                        if not success:
                            self.assertIn("copy", result["results"][0]["error"])
