"""LeetCode-style node classes and their JSON fixture representations."""
from collections import deque


class ListNode:
    def __init__(self, val=0, next=None):
        self.val = val
        self.next = next


class TreeNode:
    def __init__(self, val=0, left=None, right=None):
        self.val = val
        self.left = left
        self.right = right


class GraphNode:
    def __init__(self, val=0, neighbors=None):
        self.val = val
        self.neighbors = neighbors if neighbors is not None else []


class RandomNode:
    def __init__(self, x, next=None, random=None):
        self.val = x
        self.next = next
        self.random = random


class Interval:
    def __init__(self, start=0, end=0):
        self.start = start
        self.end = end


def snapshot_list(head):
    nodes = []
    while head is not None:
        nodes.append((head, head.val))
        head = head.next
    return nodes


def validate_list(head, original, mode, group_size=0):
    count = len(original)
    order = list(range(count))
    if mode == 'reorder-list':
        order = [i // 2 if i % 2 == 0 else count - 1 - i // 2 for i in range(count)]
    elif mode == 'reverse-k-group':
        if group_size <= 0:
            raise ValueError('k must be positive.')
        for start in range(0, count - group_size + 1, group_size):
            order[start:start + group_size] = reversed(order[start:start + group_size])
    values = {id(node): value for node, value in original}
    seen = set()
    for position in order:
        if head is None or id(head) not in values or id(head) in seen or head.val != values[id(head)]:
            raise ValueError('Relink the original nodes without changing node values.')
        if mode != 'merge-linked' and head is not original[position][0]:
            raise ValueError('Relink the original nodes in the required position order.')
        seen.add(id(head))
        head = head.next
    if head is not None:
        raise ValueError('The result contains extra nodes or a cycle.')


def cycle_from_fixture(next_indices, head):
    nodes = [ListNode(i) for i in range(len(next_indices))]
    for node, successor in zip(nodes, next_indices):
        node.next = nodes[successor] if successor != -1 else None
    return nodes[head] if head != -1 else None


def graph_from_fixture(rows):
    nodes = [GraphNode(i + 1) for i in range(len(rows))]
    for node, neighbors in zip(nodes, rows):
        node.neighbors = [nodes[index - 1] for index in neighbors]
    return nodes


def graph_to_fixture(root, count, source_ids):
    if root is None:
        return []
    seen = set()
    by_value = {}
    pending = [root]
    while pending:
        node = pending.pop()
        if id(node) in seen:
            continue
        seen.add(id(node))
        if id(node) in source_ids or id(node.neighbors) in source_ids:
            raise ValueError('Return a deep copy with new graph nodes and neighbor lists.')
        if type(node.val) is not int or not 1 <= node.val <= count or node.val in by_value:
            raise ValueError('Copied graph nodes must retain their distinct original values.')
        by_value[node.val] = [neighbor.val for neighbor in node.neighbors]
        pending.extend(node.neighbors)
    if len(by_value) != count:
        raise ValueError('The copied graph is missing nodes.')
    return [by_value[index] for index in range(1, count + 1)]


def random_from_fixture(rows, head):
    nodes = {row[0]: RandomNode(row[1]) for row in rows}
    for identity, _, next_id, random_id in rows:
        nodes[identity].next = nodes.get(next_id)
        nodes[identity].random = nodes.get(random_id)
    return nodes.get(head), list(nodes.values())


def random_to_fixture(head, originals):
    source_ids = {id(node) for node in originals}
    nodes = []
    indices = {}
    node = head
    while node is not None:
        if id(node) in source_ids:
            raise ValueError('Return a deep copy with new random-list nodes.')
        if id(node) in indices:
            raise ValueError('The copied next chain contains a cycle.')
        indices[id(node)] = len(nodes)
        nodes.append(node)
        node = node.next
    def identity(node):
        if node is None:
            return -1
        if id(node) not in indices:
            raise ValueError('A copied pointer refers outside the copied list.')
        return indices[id(node)]
    return [[i, node.val, identity(node.next), identity(node.random)] for i, node in enumerate(nodes)]


def from_fixture(value, kind):
    if kind == "ListNode":
        head = None
        for item in reversed(value or []):
            head = ListNode(item, head)
        return head
    if kind != "TreeNode":
        return value
    if not value or value[0] is None:
        return None
    root = TreeNode(value[0])
    queue = deque([root])
    children = iter(value[1:])
    while queue:
        parent = queue.popleft()
        for side in ("left", "right"):
            item = next(children, None)
            if item is not None:
                child = TreeNode(item)
                setattr(parent, side, child)
                queue.append(child)
    return root


def to_fixture(value, kind):
    if kind not in ("ListNode", "TreeNode"):
        return value
    nodes = deque([value])
    seen = set()
    result = []
    cls = ListNode if kind == "ListNode" else TreeNode
    while nodes:
        node = nodes.popleft()
        if node is None:
            if cls is TreeNode:
                result.append(None)
            continue
        if not isinstance(node, cls):
            raise TypeError(f"Expected {kind} or None")
        if id(node) in seen:
            raise ValueError(f"{kind} contains a cycle or shared node")
        seen.add(id(node))
        if type(node.val) is not int or not -(2**31) <= node.val < 2**31:
            raise ValueError(f"{kind}.val must be a 32-bit integer")
        result.append(node.val)
        nodes.extend([node.next] if cls is ListNode else [node.left, node.right])
    while result and result[-1] is None:
        result.pop()
    return result
