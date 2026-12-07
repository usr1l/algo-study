import ast
import json
from pathlib import Path
import runpy
import tempfile
import unittest

from study import judge, python_interfaces


ROOT = Path(__file__).resolve().parents[1]
migration = runpy.run_path(str(ROOT / 'scripts/match-python-interfaces.py'))


class PythonInterfaceTests(unittest.TestCase):
    def exercise(self, root, slug):
        spec = judge.get_problem(ROOT, slug)
        pack = json.loads((ROOT / 'catalog/neetcode-references' / (slug + '.json')).read_text())
        spec['python_interface'] = migration['interface_for'](spec, pack)
        judge.create_problem(root, spec)
        return spec, pack

    def test_upstream_interfaces_generate_unimplemented_starters_for_all_150(self):
        for row in judge.curriculum(ROOT).values():
            with self.subTest(slug=row['slug']):
                spec = judge.get_problem(ROOT, row['slug'])
                pack = json.loads((ROOT / 'catalog/neetcode-references' / (row['slug'] + '.json')).read_text())
                interface = migration['interface_for'](spec, pack)
                tree = ast.parse(python_interfaces.starter(interface))
                self.assertEqual(tree.body[0].name, interface['class'])
                for method in tree.body[0].body:
                    self.assertEqual(method.args.args[0].arg, 'self')
                    self.assertIsInstance(method.body[0], ast.Pass)
                if 'python_interface' in spec:
                    self.assertEqual(spec['python_interface'], interface)

    def test_native_classes_and_legacy_functions_both_run(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            spec, _ = self.exercise(root, 'two-sum')
            path = judge.solution_path(root, 'two-sum', 'python')
            self.assertIn('class Solution:', path.read_text())
            for header in ['class Solution:\n    def twoSum(self, nums: List[int], target: int) -> List[int]:\n',
                           'def twoSum(nums, target):\n']:
                indent = '        ' if header.startswith('class') else '    '
                path.write_text(header + indent + 'return [0, 1]\n')
                self.assertEqual(judge.run_probe(root, 'two-sum', 'python', [[3, 3], 6])['actual'], [0, 1])

    def test_special_interfaces_run_unmodified_upstream_code(self):
        slugs = set(migration['SPECIAL']) | set(migration['ADAPTERS']) | set(migration['RENAMES'])
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for slug in sorted(slugs):
                with self.subTest(slug=slug):
                    spec, pack = self.exercise(root, slug)
                    # Codec encodings belong to the learner; do not require our old wire format.
                    method = next(row for row in pack['methods'] if row['origin'] == 'NeetCode')
                    if slug == 'merge-intervals':
                        method = json.loads((ROOT / 'catalog/solutions/merge-intervals.json').read_text())['methods'][0]
                        source = method['code']['python']
                    else:
                        source = method['python']
                    judge.solution_path(root, slug, 'python').write_text(source)
                    report = judge.run_problem(root, slug, 'python')
                    self.assertTrue(report['passed'], report)

    def test_shallow_node_copies_bad_codecs_and_wrong_ancestor_identity_fail(self):
        bad = [
            ('clone-graph', 'class Solution:\n    def cloneGraph(self, node): return node\n', 'deep copy'),
            ('copy-list-with-random-pointer', 'class Solution:\n    def copyRandomList(self, head): return head\n', 'deep copy'),
            ('lowest-common-ancestor-of-a-binary-search-tree',
             'class Solution:\n    def lowestCommonAncestor(self, root, p, q): return TreeNode(root.val)\n', 'original tree'),
            ('encode-and-decode-strings',
             'class Solution:\n    def encode(self, strs): return ""\n    def decode(self, s): return []\n', 'reproduce'),
            ('serialize-and-deserialize-binary-tree',
             'class Codec:\n    def serialize(self, root): return ""\n    def deserialize(self, data): return None\n', 'reproduce'),
        ]
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for slug, source, message in bad:
                with self.subTest(slug=slug):
                    spec, _ = self.exercise(root, slug)
                    judge.solution_path(root, slug, 'python').write_text(source)
                    result = judge.run_probe(root, slug, 'python', spec['cases'][0]['args'])
                    self.assertIn(message, result['error'])

    def test_interface_metadata_rejects_executable_bodies_and_invalid_methods(self):
        interface = {'class': 'Solution', 'adapter': 'call', 'methods': ['def solve(self, n: int) -> int:']}
        for change in [{'methods': ['def solve(n):']}, {'adapter': 'unknown'},
                       {'methods': ['def solve(self): return 42 #']},
                       {'methods': ['def solve(self, n=print(42)):']}]:
            with self.subTest(change=change), self.assertRaises(ValueError):
                python_interfaces.validate({**interface, **change})

    def test_migration_preserves_learner_function_body(self):
        source = '# My notes\nfrom collections import Counter\ndef count(nums):\n    counts = Counter(nums)\n    return len(counts)\n'
        interface = {'class': 'Solution', 'adapter': 'call', 'methods': ['def distinct(self, nums: List[int]) -> int:']}
        updated = migration['migrate_source'](source, {'slug': 'example', 'entrypoint': 'count'}, interface)
        before = ast.parse(source).body[-1]
        after = ast.parse(updated).body[-1].body[0]
        self.assertEqual([ast.dump(n) for n in before.body], [ast.dump(n) for n in after.body])
        self.assertIn('# My notes', updated)
