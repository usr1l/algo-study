from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from study import judge, solution_history

SPEC = {"slug": "double-it", "title": "Double it", "statement": "Double an integer.", "entrypoint": "doubleIt",
        "parameters": [{"name": "n", "type": "int"}], "returns": "int", "cases": [{"args": [1], "expected": 2}]}


class PassingHistoryTests(unittest.TestCase):
    def test_only_full_passes_store_the_exact_source_and_deduplicate(self):
        with TemporaryDirectory() as name:
            root = Path(name)
            judge.create_problem(root, SPEC)
            source = judge.solution_path(root, SPEC["slug"], "python")
            (source.parent / "checks.json").write_text('[{"args":[3],"expected":6}]')
            wrong = b"def doubleIt(n):\n    return 2\n"
            source.write_bytes(wrong)
            judge.run_probe(root, SPEC["slug"], "python", [1])
            self.assertTrue(judge.run_problem(root, SPEC["slug"], "python", SPEC["cases"])["passed"])
            self.assertFalse(judge.run_problem(root, SPEC["slug"], "python")["passed"])
            self.assertEqual(solution_history.versions(root, SPEC["slug"]), [])
            good = b"from helper import twice\r\ndef doubleIt(n):\r\n    return twice(n)\r\n"
            (source.parent / "helper.py").write_text("def twice(n): return 2*n")
            source.write_bytes(good)
            invoke = judge._invoke
            def edit_while_running(*args, **kwargs):
                source.write_bytes(wrong)
                return invoke(*args, **kwargs)
            with patch.object(judge, "_invoke", side_effect=edit_while_running):
                report = judge.run_problem(root, SPEC["slug"], "python3")
            self.assertTrue(report["passed"], report)
            first = report["history_entry"]
            self.assertEqual(first["case_count"], 2)
            self.assertEqual(solution_history.read(root, SPEC["slug"], first["id"]).encode(), good)
            self.assertEqual(source.read_bytes(), wrong)
            source.write_bytes(good)
            self.assertEqual(judge.run_problem(root, SPEC["slug"], "python")["history_entry"]["id"], first["id"])
            source.write_bytes(b"def doubleIt(n): return n+n")
            with ThreadPoolExecutor(2) as workers:
                copies = list(workers.map(lambda _: judge.run_problem(root, SPEC["slug"], "py"), range(2)))
            self.assertEqual(copies[0]["history_entry"]["id"], copies[1]["history_entry"]["id"])
            self.assertEqual(len(solution_history.versions(root, SPEC["slug"])), 2)
            with self.assertRaises(LookupError):
                solution_history.read(root, "another-problem", first["id"])
