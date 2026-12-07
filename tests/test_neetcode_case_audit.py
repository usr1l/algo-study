"""Behavioral regressions for contracts verified against current NeetCode questions."""
from pathlib import Path
import shutil
import tempfile
import unittest

from study import judge


ROOT = Path(__file__).resolve().parents[1]


def languages():
    yield 'python'
    if shutil.which('node'):
        yield 'javascript'
        yield 'typescript'
    try:
        judge._jdk('javac')
    except RuntimeError:
        return
    yield 'java'


def constant_source(language, name, params, result, returns):
    if language == 'python':
        return f'class Solution:\n    def {name}(self, {params[0]}):\n        return {result!r}\n'
    if language == 'java':
        def array(value):
            if returns == 'int[][]':
                return 'new int[][] {' + ','.join('{' + ','.join(map(str, row)) + '}' for row in value) + '}'
            return 'new int[] {' + ','.join(map(str, value)) + '}'
        return f'class Solution {{ public {returns} {name}({params[2]}) {{ return {array(result)}; }} }}'
    annotation = ': ' + ('number[][]' if returns == 'int[][]' else 'number[]') if language == 'typescript' else ''
    parameters = params[1] if language == 'typescript' else params[0]
    return f'export function {name}({parameters}){annotation} {{ return {result!r}; }}'


def linked_source(language, slug, behavior):
    merge = slug == 'merge-two-sorted-lists'
    reorder = slug == 'reorder-list'
    name = 'mergeTwoLists' if merge else 'reorderList' if reorder else 'reverseKGroup'
    expected = [1, 4, 2, 3] if reorder else [1, 2, 3, 4] if merge else [2, 1, 4, 3]
    positions = [0, 3, 1, 2] if reorder else [0, 2, 1, 3] if merge else [1, 0, 3, 2]
    names = ['list1', 'list2'] if merge else ['head']
    params = names + ([] if merge or reorder else ['k'])
    if language == 'python':
        lines = ['nodes = []']
        for head in names:
            lines += [f'node = {head}', 'while node is not None:', '    nodes.append(node)', '    node = node.next']
        if behavior == 'new-nodes':
            lines += ['result = None', f'for value in reversed({expected!r}):', '    result = ListNode(value, result)']
            if reorder:
                lines += ['head.next = result.next', 'return None']
            else:
                lines += ['return result']
        else:
            if behavior == 'rewrite-values':
                lines += [f'for node, value in zip(nodes, {expected!r}):', '    node.val = value']
                positions = [0, 1, 2, 3]
            lines += [f'ordered = [nodes[i] for i in {positions!r}]',
                      'for left, right in zip(ordered, ordered[1:] + [None]):', '    left.next = right',
                      'return None' if reorder else 'return ordered[0]']
        return 'class Solution:\n    def ' + name + '(self, ' + ', '.join(params) + '):\n' + '\n'.join('        ' + line for line in lines) + '\n'
    if language == 'java':
        lines = ['ArrayList<ListNode> nodes = new ArrayList<>();']
        for head in names:
            lines.append(f'for (ListNode node = {head}; node != null; node = node.next) nodes.add(node);')
        if behavior == 'new-nodes':
            lines += ['ListNode result = null;', f'int[] values = {str(expected).replace("[", "{").replace("]", "}")};',
                      'for (int i = values.length - 1; i >= 0; i--) result = new ListNode(values[i], result);']
            if reorder:
                lines += ['head.next = result.next;', 'return head;']
            else:
                lines += ['return result;']
        else:
            if behavior == 'rewrite-values':
                lines += [f'int[] values = {str(expected).replace("[", "{").replace("]", "}")};',
                          'for (int i = 0; i < values.length; i++) nodes.get(i).val = values[i];']
                positions = [0, 1, 2, 3]
            lines += [f'int[] order = {str(positions).replace("[", "{").replace("]", "}")};',
                      'for (int i = 0; i < order.length; i++) nodes.get(order[i]).next = i + 1 < order.length ? nodes.get(order[i + 1]) : null;',
                      'return nodes.get(order[0]);']
        declaration = ', '.join(('int ' if p == 'k' else 'ListNode ') + p for p in params)
        return f'class Solution {{ public ListNode {name}({declaration}) {{ ' + '\n'.join(lines) + ' } }'
    typed = language == 'typescript'
    lines = ['const nodes' + (': ListNode[]' if typed else '') + ' = [];']
    for head in names:
        lines.append(f'for (let node = {head}; node !== null; node = node.next) nodes.push(node);')
    if behavior == 'new-nodes':
        lines += ['let result' + (': ListNode | null' if typed else '') + ' = null;',
                  f'for (const value of {expected!r}.reverse()) result = new ListNode(value, result);']
        if reorder:
            lines += ['head.next = result.next;', 'return head;']
        else:
            lines += ['return result;']
    else:
        if behavior == 'rewrite-values':
            lines.append(f'{expected!r}.forEach((value, index) => {{ nodes[index].val = value; }});')
            positions = [0, 1, 2, 3]
        lines += [f'const order = {positions!r}.map(index => nodes[index]);',
                  'order.forEach((node, index) => { node.next = order[index + 1] ?? null; });', 'return order[0];']
    declaration = ', '.join(p + (': number' if p == 'k' else ': ListNode | null') for p in params) if typed else ', '.join(params)
    # Every audit input is nonempty. Narrow the known heads for strict TS source.
    if typed and behavior == 'new-nodes' and reorder:
        lines = [line.replace('head.next = result.next;', 'head!.next = result!.next;') for line in lines]
    return f'export function {name}({declaration})' + (': ListNode | null' if typed else '') + ' {\n' + '\n'.join(lines) + '\n}'


class NeetCodeCaseAuditTests(unittest.TestCase):
    def test_equal_valued_nodes_still_have_to_move_to_the_required_positions(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for slug, mode, args in [('reorder-list', 'reorder-list', [[1, 1, 1, 1]]),
                                     ('reverse-nodes-in-k-group', 'reverse-k-group', [[1, 1, 1, 1], 2])]:
                spec = judge.get_problem(ROOT, slug)
                spec.update(compare=mode, cases=[{'args': args, 'expected': [1, 1, 1, 1]}])
                judge.create_problem(root, spec)
                method = 'reorderList' if slug == 'reorder-list' else 'reverseKGroup'
                for language in languages():
                    with self.subTest(slug=slug, language=language):
                        if language == 'python':
                            source = f'class Solution:\n    def {method}(self, head' + (', k' if len(args) == 2 else '') + '):\n        return head\n'
                        elif language == 'java':
                            source = f'class Solution {{ public ListNode {method}(ListNode head' + (', int k' if len(args) == 2 else '') + ') { return head; } }'
                        else:
                            params = ('head: ListNode | null' if language == 'typescript' else 'head')
                            if len(args) == 2:
                                params += ', k: number' if language == 'typescript' else ', k'
                            source = f'export function {method}({params}) {{ return head; }}'
                        judge.solution_path(root, slug, language).write_text(source)
                        result = judge.run_probe(root, slug, language, args)
                        self.assertIn('required position order', result.get('error', ''), result)

    def test_graph_neighbor_order_is_immaterial_but_topology_and_copy_identity_matter(self):
        case = {'args': [[[2, 3], [1], [1]]], 'expected': [[2, 3], [1], [1]]}
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            spec = judge.get_problem(ROOT, 'clone-graph')
            judge.create_problem(root, {**spec, 'cases': [case]})
            for language in languages():
                for behavior in ('reverse-neighbors', 'remove-edge', 'reuse-original'):
                    with self.subTest(language=language, behavior=behavior):
                        if language == 'python':
                            source = '''class Solution:
    def cloneGraph(self, node):
        copies, originals, pending = {}, [], [node]
        while pending:
            current = pending.pop()
            if current in copies:
                continue
            copies[current] = Node(current.val)
            originals.append(current)
            pending.extend(current.neighbors)
        for current in originals:
            copies[current].neighbors = [copies[n] for n in reversed(current.neighbors)]
        RETURN
'''
                            ending = ('return node' if behavior == 'reuse-original' else
                                      'copies[node].neighbors.pop()\n        return copies[node]' if behavior == 'remove-edge' else
                                      'return copies[node]')
                            source = source.replace('RETURN', ending)
                        elif behavior != 'reuse-original':
                            answer = [[3, 2], [1], [1]] if behavior == 'reverse-neighbors' else [[3], [1], [1]]
                            source = constant_source(language, 'cloneGraph', ('neighbors', 'neighbors: number[][]', 'int[][] neighbors'), answer, 'int[][]')
                        elif language == 'java':
                            source = 'class Solution { public int[][] cloneGraph(int[][] neighbors) { return neighbors; } }'
                        else:
                            source = 'export function cloneGraph(neighbors' + (': number[][]' if language == 'typescript' else '') + ') { return neighbors; }'
                        judge.solution_path(root, 'clone-graph', language).write_text(source)
                        report = judge.run_problem(root, 'clone-graph', language)
                        self.assertEqual(report['passed'], behavior == 'reverse-neighbors', report)

    def test_two_sum_requires_the_smaller_index_first_in_every_runtime(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            spec = judge.get_problem(ROOT, 'two-sum')
            spec['compare'] = 'exact'
            case = {'args': [[3, 3], 6], 'expected': [0, 1]}
            judge.create_problem(root, {**spec, 'cases': [case]})
            for language in languages():
                for answer, passed in [([0, 1], True), ([1, 0], False)]:
                    with self.subTest(language=language, answer=answer):
                        source = constant_source(language, 'twoSum', ('nums, target', 'nums: number[], target: number', 'int[] nums, int target'), answer, 'int[]')
                        judge.solution_path(root, 'two-sum', language).write_text(source)
                        report = judge.run_problem(root, 'two-sum', language)
                        self.assertEqual(report['passed'], passed, report)

    def test_merge_intervals_allows_outer_order_but_preserves_interval_endpoints(self):
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            spec = judge.get_problem(ROOT, 'merge-intervals')
            spec['compare'] = 'unordered'
            case = {'args': [[[1, 3], [5, 7]]], 'expected': [[1, 3], [5, 7]]}
            judge.create_problem(root, {**spec, 'cases': [case]})
            for language in languages():
                for answer, passed in [([[5, 7], [1, 3]], True), ([[5, 7], [3, 1]], False)]:
                    with self.subTest(language=language, answer=answer):
                        source = constant_source(language, 'mergeIntervals', ('intervals', 'intervals: number[][]', 'int[][] intervals'), answer, 'int[][]')
                        if language == 'python':
                            source = source.replace('def mergeIntervals(', 'def merge(')
                        judge.solution_path(root, 'merge-intervals', language).write_text(source)
                        report = judge.run_problem(root, 'merge-intervals', language)
                        self.assertEqual(report['passed'], passed, report)

    def test_linked_node_contracts_accept_relinking_and_reject_value_rewrites_or_replacements(self):
        scenarios = [('reorder-list', 'reorder-list', [[1, 2, 3, 4]], [1, 4, 2, 3]),
                     ('reverse-nodes-in-k-group', 'reverse-k-group', [[1, 2, 3, 4], 2], [2, 1, 4, 3]),
                     ('merge-two-sorted-lists', 'merge-linked', [[1, 3], [2, 4]], [1, 2, 3, 4])]
        with tempfile.TemporaryDirectory() as directory:
            root = Path(directory)
            for slug, mode, args, expected in scenarios:
                spec = judge.get_problem(ROOT, slug)
                spec.update(compare=mode, cases=[{'args': args, 'expected': expected}])
                judge.create_problem(root, spec)
                for language in languages():
                    for behavior in ('relink', 'rewrite-values', 'new-nodes'):
                        with self.subTest(slug=slug, language=language, behavior=behavior):
                            judge.solution_path(root, slug, language).write_text(linked_source(language, slug, behavior))
                            result = judge.run_probe(root, slug, language, args)
                            if behavior == 'relink':
                                self.assertEqual(result.get('actual'), expected, result)
                                self.assertNotIn('error', result)
                            else:
                                self.assertIn('original nodes', result.get('error', ''), result)
