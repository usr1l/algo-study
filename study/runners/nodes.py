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
