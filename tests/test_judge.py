import copy
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

from study import judge


ROOT = Path(__file__).resolve().parents[1]
LANGUAGES = {
    "python3": """def twoSum(nums, target):
    print("checked")
    return next([j, i] for j in range(len(nums)) for i in range(j) if nums[i] + nums[j] == target)
""",
    "javascript": """export function twoSum(nums, target) {
    console.log("checked");
    for (let j = 0; j < nums.length; j++)
        for (let i = 0; i < j; i++) if (nums[i] + nums[j] === target) return [j, i];
}""",
    "typescript": """export function twoSum(nums: number[], target: number): number[] {
    console.log("checked");
    for (let j = 0; j < nums.length; j++)
        for (let i = 0; i < j; i++) if (nums[i] + nums[j] === target) return [j, i];
    throw new Error("missing pair");
}""",
    "java": """class Solution {
    public int[] twoSum(int[] nums, int target) {
        System.out.println("checked");
        for (int j = 0; j < nums.length; j++)
            for (int i = 0; i < j; i++) if (nums[i] + nums[j] == target) return new int[]{j, i};
        throw new IllegalArgumentException("missing pair");
    }
}""",
}


class JudgeTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        self.problem = judge.get_problem(ROOT, "two-sum")
        judge.create_problem(self.root, self.problem)

    def test_leetcode_preloads_in_real_solutions(self):
        sources = {
            "python": """from sortedcontainers import SortedDict
def twoSum(nums: List[int], target: int) -> List[int]:
    assert Counter(nums) == collections.Counter(nums)
    assert deque(nums)[0] == SortedList(nums)[0]
    assert SortedDict({nums[0]: 1}).peekitem()[0] == nums[0]
    return [bisect_left(sorted(nums), nums[0]), len(SortedSet(nums)) - 1]
""",
            "javascript": """export function twoSum(nums) {
    const { Graph } = require('@datastructures-js/graph');
    const heap = new MinPriorityQueue();
    nums.forEach(n => heap.enqueue(n));
    const q = new Queue();
    q.enqueue(_.min(nums));
    if (heap.dequeue() !== q.dequeue() || !new Graph()) throw Error('preload');
    return [0, 1];
}""",
            "typescript": """import { Graph } from '@datastructures-js/graph';
export function twoSum(nums: number[], target: number): number[] {
    const heap: MinPriorityQueue<number> = new MinPriorityQueue<number>();
    nums.forEach(n => heap.enqueue(n));
    const q: Queue<number> = new Queue<number>();
    q.enqueue(_.min(nums)!);
    if (heap.dequeue() !== q.dequeue() || !new Graph()) throw Error('preload');
    return [0, 1];
}""",
            "java": """class Solution {
    public int[] twoSum(int[] nums, int target) {
        TreeMap<Integer, Integer> sorted = new TreeMap<>();
        sorted.put(nums[0], 0);
        Pair<Integer, Integer> result = new Pair<>(sorted.firstEntry().getValue(), 1);
        if (IntStream.of(nums).sum() != target) throw new AssertionError();
        return new int[]{result.getKey(), result.getValue()};
    }
}""",
        }
        for language, code in sources.items():
            with self.subTest(language=language):
                if language == "java":
                    try:
                        judge._jdk("javac")
                    except RuntimeError:
                        continue
                path = judge.solution_path(self.root, "two-sum", language)
                path.write_text(code)
                result = judge.run_probe(self.root, "two-sum", language, [[2, 7], 9])
                self.assertEqual(result.get("actual"), [0, 1], result.get("error"))
                self.assertEqual(path.read_text(), code)

    def test_catalog_and_missing_starter(self):
        self.assertEqual(judge.list_problems(self.root)[0]["title"], "Two Sum")
        path = judge.solution_path(self.root, "two-sum", "js")
        path.unlink()
        self.assertIn("export function twoSum", judge.solution_path(self.root, "two-sum", "javascript").read_text())
        with self.assertRaisesRegex(ValueError, "already exists"):
            judge.create_problem(self.root, self.problem)
        with self.assertRaises(ValueError):
            judge.solution_path(self.root, "../", "python")

    def test_catalog_reports_malformed_files(self):
        path = self.root / "problems" / "unfinished" / "problem.json"
        path.parent.mkdir()
        path.write_text("{")
        with self.assertRaises(ValueError):
            judge.list_problems(self.root)
        errors = []
        catalog = judge.list_problems(self.root, on_error=errors.append)
        self.assertEqual([item["slug"] for item in catalog], ["two-sum"])
        self.assertEqual(len(errors), 1)
        self.assertIn("unfinished", str(errors[0]))

    def test_real_runners(self):
        # Java/Node checks are optional on machines where only Python is installed.
        for language, source in LANGUAGES.items():
            with self.subTest(language=language):
                if language in ("javascript", "typescript") and not shutil.which("node"):
                    continue
                if language == "java":
                    try:
                        judge._jdk("javac")
                    except RuntimeError:
                        continue
                judge.solution_path(self.root, "two-sum", language).write_text(source)
                report = judge.run_problem(self.root, "two-sum", language)
                self.assertNotIn("error", report, report)
                self.assertEqual([row["passed"] for row in report["results"]], [True] * 3, report)
                self.assertTrue(report["passed"])
                self.assertEqual(report["results"][1]["output"], "checked")
                probe = judge.run_probe(self.root, "two-sum", language, [[17, -1], 16])
                self.assertEqual(probe.get("actual"), [1, 0], probe)

    def test_typescript_compiles_enum_and_rejects_type_errors(self):
        path = judge.solution_path(self.root, "two-sum", "typescript")
        path.write_text("""
enum Position { First, Second }
class Pair { constructor(public indices: Position[]) {} }
export function twoSum(nums: number[], target: number): number[] {
    return new Pair([Position.Second, Position.First]).indices;
}
""")
        result = judge.run_probe(self.root, "two-sum", "typescript", [[5, 5], 10])
        self.assertEqual(result.get("actual"), [1, 0], result)
        path.write_text('throw new Error("executed");\n'
                        'export function twoSum(nums: number[], target: number): number[] { return "wrong"; }')
        report = judge.run_problem(self.root, "two-sum", "typescript")
        self.assertFalse(report["passed"])
        self.assertIn("TS2322", report["error"])
        self.assertEqual(report["results"], [])
        self.assertFalse(path.with_suffix(".js").read_text().startswith('throw new Error'))

    def test_title_escaping(self):
        invalid = dict(self.problem, slug="title-test", title="Line one\nLine two")
        with self.assertRaisesRegex(ValueError, "single line"):
            judge.create_problem(self.root, invalid)
        java_text = dict(self.problem, slug="title-test", title=r"Literal \u000a in a title")
        judge.create_problem(self.root, java_text)
        self.assertIn(r"\ u000a", judge.solution_path(self.root, "title-test", "java").read_text())

    def test_java_nested_unicode_and_primitive_round_trip(self):
        try:
            judge._jdk("javac")
        except RuntimeError as error:
            self.skipTest(str(error))
        problem = {
            "slug": "echo", "title": "Echo", "statement": "Echo inputs.",
            "entrypoint": "echo", "parameters": [
                {"name": "words", "type": "string[][]"}, {"name": "count", "type": "long"},
                {"name": "flag", "type": "boolean"}, {"name": "ratio", "type": "double"}],
            "returns": "string[][]", "cases": [{"args": [[['"\n🐈', 'a\\b']], 2**45, True, 0.5],
                                               "expected": [['"\n🐈', 'a\\b']]}]}
        judge.create_problem(self.root, problem)
        judge.solution_path(self.root, "echo", "java").write_text("""
class Solution {
    public String[][] echo(String[][] words, long count, boolean flag, double ratio) {
        if (!flag || count != (1L << 45) || ratio != 0.5) throw new AssertionError();
        return words;
    }
}
""")
        result = judge.run_problem(self.root, "echo", "java")
        self.assertTrue(result["passed"], result)

    def test_negative_paths(self):
        for value in (True, 1.0, 2**32):
            with self.assertRaisesRegex(ValueError, "target must match int"):
                judge.run_probe(self.root, "two-sum", "python", [[1, 2], value])
        for key, value in (("parameters", [{"name": "class", "type": "int"}]),
                           ("returns", "dictionary"), ("cases", []), ("compare", "sort")):
            invalid = copy.deepcopy(self.problem)
            invalid[key] = value
            with self.assertRaises(ValueError):
                judge.validate_problem(invalid)
        path = judge.solution_path(self.root, "two-sum", "py")
        for source, expected_error in (
                ("def twoSum(a, b): return True", "does not match"),
                ("def twoSum(a, b): raise RuntimeError('deliberate')", "deliberate"),
                ("def twoSum(a, b): print('a' * 90000)", "output exceeded"),
                ("def twoSum(a, b):\n while True: pass", "Timed out")):
            path.write_text(source)
            with patch.object(judge, "CASE_TIMEOUT", 0.6):
                result = judge.run_probe(self.root, "two-sum", "python", [[1, 2], 3])
                self.assertIn(expected_error, result["error"])

    def test_custom_cases_and_duplicates(self):
        path = judge.solution_path(self.root, "two-sum", "python")
        path.write_text("def twoSum(a,b): return [1,1,2]")
        result = judge.run_problem(self.root, "two-sum", "python", [
            {"args": [[1, 2], 3], "expected": [2, 1, 1]},
            {"args": [[1, 2], 3], "expected": [1, 2, 2]}])
        self.assertEqual([row["passed"] for row in result["results"]], [True, False])
        actual_cases = json.loads((path.parent / "problem.json").read_text())["cases"]
        self.assertEqual(actual_cases, self.problem["cases"])

    def test_node_codecs_in_all_runtimes(self):
        tree = judge.get_problem(ROOT, "invert-tree")
        judge.create_problem(self.root, tree)
        linked = dict(tree, slug="list-test", entrypoint="shiftHead",
                      parameters=[{"name": "head", "type": "ListNode"}], returns="ListNode",
                      cases=[{"args": [[5, 6, 7]], "expected": [6, 7, 5]},
                             {"args": [None], "expected": None}, {"args": [[]], "expected": []}])
        judge.create_problem(self.root, linked)
        implementations = {
            "python": ("""def invertTree(root):
    if root is None: return None
    return TreeNode(root.val, invertTree(root.right), invertTree(root.left))
""", """def shiftHead(head):
    if head is None: return None
    node = head
    while node.next is not None: node = node.next
    node.next = ListNode(head.val)
    return head.next
"""),
            "javascript": ("""export function invertTree(root) {
    return root === null ? null : new TreeNode(root.val, invertTree(root.right), invertTree(root.left));
}""", """export function shiftHead(head) {
    if (head === null) return null;
    let node = head;
    while (node.next !== null) node = node.next;
    node.next = new ListNode(head.val);
    return head.next;
}"""),
            "typescript": ("""export function invertTree(root: TreeNode | null): TreeNode | null {
    return root === null ? null : new TreeNode(root.val, invertTree(root.right), invertTree(root.left));
}""", """export function shiftHead(head: ListNode | null): ListNode | null {
    if (head === null) return null;
    let node = head;
    while (node.next !== null) node = node.next;
    node.next = new ListNode(head.val);
    return head.next;
}"""),
            "java": ("""class Solution {
    public TreeNode invertTree(TreeNode root) {
        return root == null ? null : new TreeNode(root.val, invertTree(root.right), invertTree(root.left));
    }
}""", """class Solution {
    public ListNode shiftHead(ListNode head) {
        if (head == null) return null;
        ListNode node = head;
        while (node.next != null) node = node.next;
        node.next = new ListNode(head.val);
        return head.next;
    }
}""")}
        for language, sources in implementations.items():
            for problem, source in zip([tree, linked], sources):
                with self.subTest(language=language, problem=problem["slug"]):
                    path = judge.solution_path(self.root, problem["slug"], language)
                    path.write_text(source)
                    report = judge.run_problem(self.root, problem["slug"], language)
                    self.assertTrue(report["passed"], report)

    def test_node_fixture_validation_and_cycle_handling(self):
        tree = judge.get_problem(ROOT, "invert-tree")
        judge.create_problem(self.root, tree)
        for invalid in ([1, None, None, 2], [None, 1], [True], [2**32], "1"):
            with self.assertRaisesRegex(ValueError, "TreeNode"):
                judge.validate_args(tree, [invalid])
        for encoded in (None, [], [None], [1, None], [1, None, 3, 4, None, None]):
            judge.validate_args(tree, [encoded])
        path = judge.solution_path(self.root, "invert-tree", "python")
        path.write_text("def invertTree(root): return root")
        report = judge.run_problem(self.root, "invert-tree", "python",
                                   [{"args": [[1]], "expected": [1, None, None]}])
        self.assertTrue(report["passed"], report)
        path.write_text("def invertTree(root):\n root.left = root\n return root")
        probe = judge.run_probe(self.root, "invert-tree", "python", [[1]])
        self.assertIn("cycle", probe["error"])
        path.write_text("def invertTree(root): return [1]")
        probe = judge.run_probe(self.root, "invert-tree", "python", [[1]])
        self.assertIn("TreeNode or None", probe["error"])
