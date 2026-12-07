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
            'merge-k-sorted-lists': 'list-array', 'lowest-common-ancestor-of-a-binary-search-tree': 'ancestor',
            'linked-list-cycle': 'cycle', 'clone-graph': 'graph', 'copy-list-with-random-pointer': 'random-list'}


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
