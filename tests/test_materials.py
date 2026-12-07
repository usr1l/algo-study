import json
from contextlib import redirect_stdout
import io
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

from study import judge, materials, tutor, workspace


ROOT = Path(__file__).resolve().parents[1]


class StudyMaterialsTests(unittest.TestCase):
    def test_cli_reference_notes_describe_native_python_fixture_conversion(self):
        output = io.StringIO()
        with redirect_stdout(output):
            materials.print_methods(ROOT, 'clone-graph', 1)
        self.assertIn('judge passes node 1', output.getvalue())
        self.assertNotIn('Local input and output are adjacency tables', output.getvalue())

    def test_offline_hint_sequence_for_each_catalog_problem(self):
        catalog = json.loads((ROOT / "catalog/neetcode150.json").read_text())
        for entry in catalog["problems"]:
            slug = entry["slug"]
            with self.subTest(problem=slug):
                question, approach, pseudocode = materials.offline_hints(ROOT, slug)
                self.assertTrue(question.endswith("?"))
                self.assertTrue(approach.strip())
                self.assertGreater(len(pseudocode.splitlines()), 1)
        self.assertEqual(materials.offline_hints(ROOT, "unbundled-exercise"), [])
        with tempfile.TemporaryDirectory() as root:
            self.assertEqual(materials.offline_hints(root, "two-sum"), [])

    def test_reference_coverage_and_checks(self):
        catalog = json.loads((ROOT / "catalog/neetcode150.json").read_text())
        for entry in catalog["problems"]:
            slug = entry["slug"]
            with self.subTest(problem=slug):
                spec = judge.get_problem(ROOT, slug)
                pack = materials.read(ROOT, slug)
                self.assertEqual(pack["slug"], slug)
                self.assertRegex(pack["video"], r"^https://www\.youtube\.com/watch\?v=[\w-]{11}$")
                self.assertIn("/articles/" + entry["url"].split("/")[-2] + ".md", pack["source"])
                self.assertIn(len(pack["methods"]), (3, 4))
                self.assertIn(pack["suggested_method"], range(1, len(pack["methods"]) + 1))
                for method in pack["methods"]:
                    compile(method["python"], slug, "exec")
                    self.assertIn(method["origin"], ("NeetCode", "LeetCode Practice"))
                    self.assertTrue(method["complexity"])
                checks = judge.internal_cases(ROOT, spec)
                self.assertGreaterEqual(len(checks), 4)
                self.assertGreaterEqual(sum(c.get("kind") == "edge" for c in checks), 2)
                inputs = [json.dumps(item["args"]) for item in checks]
                self.assertEqual(len(inputs), len(set(inputs)))

    def test_default_judge_runs_internal_checks_and_probe_remains_single_input(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            slug = "two-sum"
            shutil.copytree(ROOT / "problems" / slug, root / "problems" / slug)
            spec = judge.get_problem(root, slug)
            # A solution that memorizes all visible examples must fail internal checks.
            lookup = {repr(case["args"]): case["expected"] for case in spec["cases"]}
            judge.solution_path(root, slug, "python").write_text(
                f"def twoSum(nums, target):\n    return {lookup!r}.get(repr([nums, target]), [])\n")
            opened = workspace.open_solution(root, slug, "python")
            self.assertEqual(opened["internal_case_count"], len(judge.internal_cases(root, spec)))
            self.assertEqual(opened["problem"]["cases"], spec["cases"])
            report = judge.run_problem(root, slug, "python")
            self.assertEqual([r["passed"] for r in report["results"]], [True] * len(spec["cases"]) + [False] * opened["internal_case_count"])
            self.assertTrue(judge.run_problem(root, slug, "python", cases=spec["cases"])["passed"])
            self.assertEqual(judge.run_probe(root, slug, "python", [[7, 2, 7], 14])["actual"], [])

    def test_local_tutor_gets_scoped_guidance_without_all_code(self):
        with tempfile.TemporaryDirectory() as name, patch("study.tutor._qode_reply", return_value="Hint") as reply:
            root = Path(name)
            judge.create_problem(root, judge.get_problem(ROOT, "two-sum"))
            destination = root / materials.DIRECTORY
            destination.mkdir(parents=True)
            shutil.copy2(ROOT / materials.DIRECTORY / "two-sum.json", destination)
            tutor.ask(root, "two-sum", "python", "qode", None, "Compare method 2 with method 4", [])
        prompt = reply.call_args.args[1]
        self.assertIn('"reference_methods"', prompt)
        self.assertIn("./practice methods two-sum --method N", prompt)
        self.assertNotIn('"python_reference"', prompt)
        guidance = materials.tutor_reference(ROOT, "two-sum", "Compare method 2 with method 4")
        self.assertEqual([m["name"] for m in guidance["guidance"]], ["Sorting", "Hash Map (One Pass)"])
        self.assertEqual(len(materials.tutor_reference(ROOT, "two-sum", "A hint please")["guidance"]), 1)
        requested = materials.tutor_reference(ROOT, "two-sum", "Show the implementation for method 4")
        self.assertIn("def twoSum", requested["python_reference"]["code"])
        limited = materials.tutor_reference(ROOT, "two-sum", "Give me a hint. Do not show the code for method 4.")
        self.assertNotIn("python_reference", limited)
