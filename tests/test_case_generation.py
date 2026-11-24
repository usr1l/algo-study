import json
from pathlib import Path
from random import Random
import tempfile
import unittest

from study import case_generation, judge, materials, workspace


ROOT = Path(__file__).resolve().parents[1]


class GeneratedCaseTests(unittest.TestCase):
    def test_entire_curriculum_has_generators_edges_and_sourced_python(self):
        for slug in judge.curriculum(ROOT):
            with self.subTest(slug=slug):
                problem = judge.get_problem(ROOT, slug)
                bank = judge.case_bank(ROOT, problem)
                inputs = {json.dumps(case["args"]) for case in problem["cases"]}
                generated = set()
                for seed in range(8):
                    rng = Random(seed)
                    args, expected = case_generation._fresh(slug, rng, rng.choice(bank))
                    judge.validate_cases(problem, [{"args": args, "expected": expected}])
                    generated.add(json.dumps(args))
                self.assertGreater(len(generated), 1)
                sample = case_generation.generate(ROOT, slug, "edge", rng=Random(5))
                self.assertEqual(sample["kind"], "edge")
                self.assertNotIn(json.dumps(sample["args"]), inputs)
                pack = materials.solutions(ROOT, slug)
                shelf = pack["selections"]
                self.assertEqual(shelf["walkthrough"]["video"], pack["video"])
                self.assertIn("/python/", shelf["walkthrough"]["source"])
                compile(shelf["walkthrough"]["python"], slug, "exec")
                self.assertIn(len(shelf["methods"]), range(1, 5))
                for method in shelf["methods"]:
                    self.assertEqual(set(method["code"]), {"python", "typescript", "java", "javascript"})
                    compile(method["code"]["python"], slug, "exec")
                    self.assertTrue(method["source"].startswith(pack["source"] + "#"))
                    self.assertTrue(method["complexity"])

    def test_imported_exercises_draw_only_checked_cases_and_promoting_keeps_a_single_copy(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            problem = judge.get_problem(ROOT, "valid-anagram")
            problem["slug"] = "custom-words"
            judge.create_problem(root, problem)
            edge = {"kind": "edge", "name": "Single letter", "args": ["q","q"], "expected": True}
            with self.assertRaisesRegex(ValueError, "verified cases"):
                case_generation.generate(root, "custom-words")
            (root / "problems/custom-words/checks.json").write_text(json.dumps([edge]))
            self.assertEqual(case_generation.generate(root, "custom-words", "edge"), edge)
            for _ in range(2):
                workspace.add_case(root, "custom-words", edge["args"], True, edge["name"])
            fresh = judge.get_problem(root, "custom-words")
            self.assertEqual(len(fresh["cases"]), len(problem["cases"]) + 1)
            self.assertEqual(judge.internal_cases(root, fresh), [])
            with self.assertRaisesRegex(ValueError, "unused"):
                case_generation.generate(root, "custom-words", "edge")
            with self.assertRaisesRegex(ValueError, "boolean"):
                workspace.add_case(root, "custom-words", edge["args"], 1)
