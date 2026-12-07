"""Invoke native NeetCode Python interfaces using the existing JSON fixtures."""
from copy import deepcopy

from study.python_interfaces import method_name
from study.runners.nodes import (GraphNode, Interval, RandomNode, TreeNode, cycle_from_fixture, from_fixture,
                                 graph_from_fixture, graph_to_fixture, random_from_fixture,
                                 random_to_fixture, to_fixture)


def node_type(interface):
    return RandomNode if interface['adapter'] == 'random-list' else GraphNode


def _operations(cls, adapter, args):
    answers = []
    if adapter == 'kth-largest':
        instance = cls(args[0], args[1])
        return [instance.add(value) for value in args[2]]
    instance = cls(args[0]) if adapter == 'lru' else cls()
    if adapter in ('trie', 'dictionary'):
        writes = {'insert', 'addWord'}
        for operation, word in zip(*args):
            result = getattr(instance, operation)(word)
            if operation not in writes:
                answers.append(result)
    elif adapter == 'min-stack':
        for operation, value in zip(*args):
            result = getattr(instance, operation)(*([value] if operation == 'push' else []))
            if operation in ('top', 'getMin'):
                answers.append(result)
    elif adapter == 'lru':
        for operation, key, value in zip(*args[1:]):
            if operation == 'put':
                instance.put(key, value)
            else:
                answers.append(instance.get(key))
    elif adapter == 'time-map':
        for operation, key, value, time in zip(*args):
            if operation == 'set':
                instance.set(key, value, time)
            else:
                answers.append(instance.get(key, time))
    elif adapter == 'twitter':
        methods = ('postTweet', 'getNewsFeed', 'follow', 'unfollow')
        for operation, *values in args[0]:
            result = getattr(instance, methods[operation])(*values)
            if operation == 1:
                answers.append(result)
    elif adapter in ('squares', 'median'):
        for operation, *values in args[0]:
            if adapter == 'squares':
                result = instance.add(values) if operation == 0 else instance.count(values)
            else:
                result = instance.addNum(values[0]) if operation == 0 else instance.findMedian()
            if operation == 1:
                answers.append(result)
    return answers


def _tree_from_wire(wire):
    tokens = iter(wire.split(','))
    def read():
        value = next(tokens)
        if value == '#':
            return None
        return TreeNode(int(value), read(), read())
    return read()


def _tree_wire(root):
    if root is None:
        return '#'
    return f'{root.val},{_tree_wire(root.left)},{_tree_wire(root.right)}'


def _string_values(wire):
    values = []
    offset = 0
    while offset < len(wire):
        marker = wire.index('#', offset)
        end = marker + 1 + int(wire[offset:marker])
        values.append(wire[marker + 1:end])
        offset = end
    return values


def _codec(cls, adapter, args):
    mode, data = args
    if adapter == 'string-codec':
        values = data if mode == 'encode' else _string_values(data[0])
        wire = cls().encode(deepcopy(values))
        if not isinstance(wire, str):
            raise TypeError('encode must return a string.')
        decoded = cls().decode(wire)
        if decoded != values:
            raise ValueError('decode(encode(strings)) must reproduce every original string.')
        return [''.join(f'{len(value)}#{value}' for value in decoded)] if mode == 'encode' else decoded
    root = (from_fixture([None if v == '#' else int(v) for v in data.split(',')], 'TreeNode')
            if data else None) if mode == 'serialize' else _tree_from_wire(data)
    expected = to_fixture(root, 'TreeNode')
    wire = cls().serialize(root)
    if not isinstance(wire, str):
        raise TypeError('serialize must return a string.')
    decoded = cls().deserialize(wire)
    actual = to_fixture(decoded, 'TreeNode')
    if actual != expected:
        raise ValueError('deserialize(serialize(tree)) must reproduce the original tree.')
    if mode == 'serialize':
        return _tree_wire(decoded)
    return ','.join('#' if value is None else str(value) for value in actual)


def invoke(module, interface, args):
    cls = getattr(module, interface['class'])
    adapter = interface['adapter']
    if adapter in {'trie', 'dictionary', 'twitter', 'squares', 'median', 'kth-largest', 'lru', 'min-stack', 'time-map'}:
        return _operations(cls, adapter, args)
    if adapter in ('string-codec', 'tree-codec'):
        return _codec(cls, adapter, args)
    method = getattr(cls(), method_name(interface))
    if adapter == 'character-grid':
        return method([list(row) for row in args[0]], *args[1:])
    if adapter == 'intervals':
        return method([Interval(start, end) for start, end in args[0]])
    if adapter == 'mutate':
        method(*args)
        return args[0]
    if adapter == 'list-array':
        return method([from_fixture(values, 'ListNode') for values in args[0]])
    if adapter == 'cycle':
        return method(cycle_from_fixture(*args))
    if adapter == 'ancestor':
        root, p, q = args
        def find(value):
            node = root
            while node is not None and node.val != value:
                node = node.left if value < node.val else node.right
            return node
        answer = method(root, find(p), find(q))
        if answer is None or answer is not find(answer.val):
            raise ValueError('Return the ancestor node from the original tree.')
        return answer.val
    if adapter == 'graph':
        nodes = graph_from_fixture(args[0])
        original_ids = {id(item) for node in nodes for item in (node, node.neighbors)}
        answer = method(nodes[0] if nodes else None)
        # Capture the identities before the learner can replace any neighbor list.
        return graph_to_fixture(answer, len(nodes), original_ids)
    if adapter == 'random-list':
        head, nodes = random_from_fixture(*args)
        return random_to_fixture(method(head), nodes)
    return method(*args)
