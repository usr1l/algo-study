"""Derive Python starter interfaces from the bundled, pinned NeetCode sources.

Run with --write to migrate descriptors and Python files. Existing function bodies
are retained; this script never installs an editorial solution as a learner draft.
"""
import argparse
import ast
import json
from pathlib import Path
import sys
import textwrap

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))
from study import python_interfaces


SPECIAL = {
    'design-add-and-search-words-data-structure': ('WordDictionary', 'dictionary', ['__init__', 'addWord', 'search']),
    'design-twitter': ('Twitter', 'twitter', ['__init__', 'postTweet', 'getNewsFeed', 'follow', 'unfollow']),
    'detect-squares': ('CountSquares', 'squares', ['__init__', 'add', 'count']),
    'encode-and-decode-strings': ('Solution', 'string-codec', ['encode', 'decode']),
    'find-median-from-data-stream': ('MedianFinder', 'median', ['__init__', 'addNum', 'findMedian']),
    'implement-trie-prefix-tree': ('PrefixTree', 'trie', ['__init__', 'insert', 'search', 'startsWith']),
    'kth-largest-element-in-a-stream': ('KthLargest', 'kth-largest', ['__init__', 'add']),
    'lru-cache': ('LRUCache', 'lru', ['__init__', 'get', 'put']),
    'min-stack': ('MinStack', 'min-stack', ['__init__', 'push', 'pop', 'top', 'getMin']),
    'serialize-and-deserialize-binary-tree': ('Codec', 'tree-codec', ['serialize', 'deserialize']),
    'time-based-key-value-store': ('TimeMap', 'time-map', ['__init__', 'set', 'get']),
}
RENAMES = {'alien-dictionary': 'foreignDictionary', 'contains-duplicate': 'hasDuplicate',
           'insert-interval': 'insert', 'longest-unique-window': 'lengthOfLongestSubstring',
           'merge-intervals': 'merge', 'reverse-integer': 'reverse',
           'surrounded-regions': 'solve', 'valid-brackets': 'isValid', 'walls-and-gates': 'islandsAndTreasure'}
ADAPTERS = {'reorder-list': 'mutate', 'surrounded-regions': 'mutate', 'walls-and-gates': 'mutate',
            'rotate-image': 'mutate', 'set-matrix-zeroes': 'mutate',
            'merge-k-sorted-lists': 'list-array', 'lowest-common-ancestor-of-a-binary-search-tree': 'ancestor',
            'linked-list-cycle': 'cycle', 'clone-graph': 'graph', 'copy-list-with-random-pointer': 'random-list',
            'valid-sudoku': 'character-grid', 'word-search': 'character-grid', 'word-search-ii': 'character-grid',
            'meeting-rooms': 'intervals', 'meeting-rooms-ii': 'intervals'}

STATEMENTS = {
    'rotate-image': 'Rotate a square integer matrix 90 degrees clockwise in place. Modify the original matrix; rotate returns None.',
    'set-matrix-zeroes': 'Given an integer matrix, set every row and column containing an original zero entirely to zero. Modify the matrix in place; setZeroes returns None.',
    'valid-sudoku': 'Given a 9-by-9 character matrix containing digits 1 through 9 and dots for empty squares, check the filled digits for repetition in each row, column, and 3-by-3 box. A valid partial board may still have no completion.',
    'word-search': 'Given a character matrix and a word, determine whether the word can be traced one letter per cell using horizontal or vertical moves. A cell may be used at most once within a path. Letter case matters.',
    'word-search-ii': 'Given a matrix of lowercase letters and a dictionary, return all distinct dictionary words traceable along paths of horizontally or vertically adjacent cells. A path cannot revisit a cell. Return the answers in any order.',
    'design-add-and-search-words-data-structure': 'Implement WordDictionary. addWord stores a lowercase word. search returns whether a stored word matches the query, where a dot matches exactly one letter.',
    'design-twitter': 'Implement Twitter with postTweet, getNewsFeed, follow, and unfollow. A feed contains at most 10 tweets, newest first, posted by the user or anyone they follow. Repeated follow and unfollow calls have no extra effect.',
    'detect-squares': 'Implement CountSquares. add stores one occurrence of a point. count returns how many ways three stored points and the query point form an axis-aligned square of positive area. Duplicate points count separately; the query point need not be stored.',
    'encode-and-decode-strings': 'Implement encode and decode for a list of strings. encode returns a string, and decode must recover every original string, including empty strings and delimiter characters. Choose your own encoding format.',
    'find-median-from-data-stream': 'Implement MedianFinder. addNum inserts an integer. findMedian returns the median of the numbers inserted so far, averaging the two middle values for an even count. Queries occur only on nonempty streams.',
    'implement-trie-prefix-tree': 'Implement PrefixTree. insert stores a lowercase word. search tests for a complete stored word. startsWith tests whether any stored word begins with the supplied prefix.',
    'kth-largest-element-in-a-stream': 'Implement KthLargest. Initialize it with k and nums. Each add inserts a value and returns the kth largest value seen so far, counting duplicates. At least k values exist by the first query.',
    'lru-cache': 'Implement LRUCache with the supplied capacity. get returns a value or -1 for a miss. put inserts or updates a value. Both successful get and put mark a key as recently used. Evict the least recently used key when needed. Each operation requires constant average time.',
    'min-stack': 'Implement MinStack with push, pop, top, and getMin, each in constant time. Operations that inspect or remove a value occur only on a nonempty stack.',
    'serialize-and-deserialize-binary-tree': 'Implement Codec.serialize and Codec.deserialize for a binary tree. Serialization returns a string; deserialization reconstructs the original tree structure and values. Choose your own encoding format.',
    'time-based-key-value-store': 'Implement TimeMap. set stores a key and value at an increasing timestamp. get returns the latest value for that key at or before its timestamp, or an empty string if none exists.',
    'reorder-list': 'Relink a linked list in place by alternating its first and last remaining nodes, starting at the front. Modify the existing nodes; reorderList returns None.',
    'surrounded-regions': 'Capture each four-connected region of O cells with no path to the board edge. Change captured cells to X in place. solve returns None.',
    'walls-and-gates': 'A grid contains walls (-1), gates (0), and empty rooms (2147483647). Update empty rooms in place with their shortest four-direction distance to a gate. Keep unreachable rooms, walls, and gates unchanged. islandsAndTreasure returns None.',
    'merge-k-sorted-lists': 'Merge an array of nondecreasing linked lists. Return the ListNode head of a single sorted chain containing all input values, including duplicates.',
    'lowest-common-ancestor-of-a-binary-search-tree': 'Given a binary search tree with unique keys and two nodes p and q from that tree, return their lowest common ancestor node. A node may be its own ancestor. Both nodes exist.',
    'linked-list-cycle': 'Given the head of a linked list, return whether following next pointers eventually revisits a node. Use constant auxiliary space.',
    'clone-graph': 'Given a node in a connected undirected graph, return a deep copy of the graph with independent nodes and neighbor lists. Preserve values and adjacency. An empty graph has a None root.',
    'copy-list-with-random-pointer': 'Given the head of a linked list whose nodes have next and random pointers, return a deep copy. Every copied pointer must refer to the corresponding copied node or None, and no copied node may be shared with the original list.',
}
FIXTURES = {
    'character-grid': 'JSON fixtures store the board as an array of row strings. The judge converts each row to a mutable list of characters before calling the Python method.',
    'intervals': 'JSON fixtures store meetings as [start, end] pairs. The judge converts each pair to an Interval object with start and end attributes.',
    'mutate': 'Tests pass JSON representations of the inputs, call the method, and inspect the mutated first argument. The method returns None.',
    'list-array': 'Each JSON row becomes a ListNode chain before mergeKLists is called. The result is displayed as an array of values.',
    'ancestor': 'JSON fixtures use [root, pValue, qValue]. The judge resolves p and q to nodes in root and displays the returned ancestor value.',
    'cycle': 'JSON fixtures use [nextIndex, headIndex]. The judge builds the linked nodes, including cycles, and passes the head to hasCycle.',
    'graph': 'JSON adjacency rows describe nodes 1 through n. The judge passes node 1 to cloneGraph and verifies an independent copy of its nodes and neighbor lists.',
    'random-list': 'JSON fixtures use [[id, value, nextId, randomId], ...] and a head ID, with -1 for None. The judge builds Node objects and displays the copied chain with sequential IDs.',
    'string-codec': 'JSON fixtures retain the legacy mode and length-prefixed strings for test storage. Python tests exercise encode and decode on separate instances and check a round trip; your wire format is unrestricted.',
    'tree-codec': 'JSON fixtures retain the legacy mode, level-order input and preorder wire strings for test storage. Python tests exercise serialize and deserialize on separate instances and check tree structure and values; your wire format is unrestricted.',
    'trie': 'JSON fixtures store aligned operations and words. Tests call the named methods on one PrefixTree and collect search and startsWith results.',
    'dictionary': 'JSON fixtures store aligned operations and words. Tests call the named methods on one WordDictionary and collect search results.',
    'twitter': 'JSON fixtures use [0,user,tweet] for postTweet, [1,user] for getNewsFeed, [2,reader,author] for follow, and [3,reader,author] for unfollow. Tests collect feed results.',
    'squares': 'JSON fixtures use [0,x,y] for add and [1,x,y] for count. Tests call the methods on one CountSquares and collect counts.',
    'median': 'JSON fixtures use [0,value] for addNum and [1] for findMedian. Tests call the methods on one MedianFinder and collect medians.',
    'kth-largest': 'JSON fixtures use [k, initial, additions]. Tests construct KthLargest(k, initial), call add for each addition, and collect the results.',
    'lru': 'JSON fixtures use [capacity, operations, keys, values]. Tests call put and get on one LRUCache and collect get results.',
    'min-stack': 'JSON fixtures store aligned operations and values. Tests call the methods on one MinStack and collect top and getMin results.',
    'time-map': 'JSON fixtures use [operations, keys, values, times]. Tests call set and get on one TimeMap and collect get results.',
}


def signature(method):
    result = f'def {method.name}({ast.unparse(method.args)})'
    if method.returns is not None:
        result += ' -> ' + ast.unparse(method.returns)
    return result + ':'


def interface_for(problem, pack):
    slug = problem['slug']
    cls, adapter, required = SPECIAL.get(slug, ('Solution', ADAPTERS.get(slug, 'call'),
                                               [RENAMES.get(slug, problem['entrypoint'])]))
    for row in pack['methods']:
        if row['origin'] != 'NeetCode':
            continue
        for node in ast.parse(row['python']).body:
            if not isinstance(node, ast.ClassDef) or node.name != cls:
                continue
            methods = {m.name: m for m in node.body if isinstance(m, ast.FunctionDef)}
            if all(name in methods for name in required):
                result = {'class': cls, 'methods': [signature(methods[name]) for name in required],
                          'adapter': adapter, 'source': pack['source']}
                if slug in STATEMENTS:
                    result['statement'] = STATEMENTS[slug]
                if adapter in FIXTURES:
                    result['fixture_note'] = FIXTURES[adapter]
                python_interfaces.validate(result)
                return result
    raise ValueError(f'{slug}: no upstream interface matching {cls}.{required}')


def migrate_source(source, problem, interface):
    tree = ast.parse(source)
    if any(isinstance(node, ast.ClassDef) and node.name == interface['class'] for node in tree.body):
        return source
    functions = [n for n in tree.body if isinstance(n, ast.FunctionDef) and n.name == problem['entrypoint']]
    if len(functions) != 1:
        raise ValueError(f"{problem['slug']}: review this draft manually before migrating")
    function = functions[0]
    if len(function.body) == 1 and isinstance(function.body[0], (ast.Raise, ast.Pass)):
        return python_interfaces.starter(interface)
    if interface['adapter'] != 'call':
        raise ValueError(f"{problem['slug']}: an implemented custom interface needs manual migration")
    # Move the existing body verbatim, adding only its new class indentation.
    lines = source.splitlines(keepends=True)
    body = ''.join(lines[function.body[0].lineno - 1:function.end_lineno])
    before = ''.join(lines[:function.lineno - 1])
    after = ''.join(lines[function.end_lineno:])
    return (before + 'class ' + interface['class'] + ':\n    ' + interface['methods'][0] + '\n' +
            textwrap.indent(body, '    ').rstrip('\n') + '\n' + after)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--write', action='store_true')
    args = parser.parse_args()
    updates = []
    for row in json.loads((ROOT / 'catalog/neetcode150.json').read_text())['problems']:
        folder = ROOT / 'problems' / row['slug']
        path = folder / 'problem.json'
        problem = json.loads(path.read_text())
        pack = json.loads((ROOT / 'catalog/neetcode-references' / (row['slug'] + '.json')).read_text())
        interface = interface_for(problem, pack)
        source = migrate_source((folder / 'solution.py').read_text(), problem, interface)
        problem['python_interface'] = interface
        updates.extend([(path, json.dumps(problem, indent=2, ensure_ascii=False) + '\n'),
                        (folder / 'solution.py', source)])
    changed = [(path, text) for path, text in updates if path.read_text() != text]
    if args.write:
        for path, text in changed:
            path.write_text(text)
    print(f'{len(updates) // 2} Python interfaces checked; {len(changed)} files ' + ('updated.' if args.write else 'need migration.'))


if __name__ == '__main__':
    main()
