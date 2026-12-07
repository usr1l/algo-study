"""Output rules for tasks that admit several correct answers."""
import math


# The input-dependent rules only apply to these exact positional signatures.
SIGNATURES = {
    "course-order": (["int", "int[][]"], "int[]"),
    "alien-order": (["string[]"], "string"),
    "longest-palindrome": (["string"], "string"),
    "deep-copy": (["int[][]"], "int[][]"),
    "reorder-list": (["ListNode"], "ListNode"),
    "reverse-k-group": (["ListNode", "int"], "ListNode"),
    "merge-linked": (["ListNode", "ListNode"], "ListNode"),
}


def validate_rule(problem):
    mode = problem["compare"]
    returns = problem["returns"]
    if mode == "exact":
        return
    if mode == "unordered" and returns.endswith("[]"):
        return
    if mode == "unordered-nested" and returns.endswith("[][]"):
        return
    if mode == "approximate" and returns.removesuffix("[]") == "double":
        return
    signature = [parameter["type"] for parameter in problem["parameters"]], returns
    if isinstance(mode, str) and SIGNATURES.get(mode) == signature:
        return
    raise ValueError(f"Unsupported comparison or incompatible function signature: {mode!r}")


def validate_input(mode, args):
    if mode == "course-order":
        count, edges = args
        if count < 0 or any(len(edge) != 2 or any(i < 0 or i >= count for i in edge) for edge in edges):
            raise ValueError("Each prerequisite must be a pair of valid course indices.")


def _course_order(candidate, count, edges):
    if len(candidate) != count:
        return False
    rank = {course: i for i, course in enumerate(candidate)}
    return (len(rank) == count and all(0 <= course < count for course in rank)
            and all(rank[prerequisite] < rank[course] for course, prerequisite in edges))


def _alien_order(candidate, words):
    letters = set().union(*words)
    if len(candidate) != len(letters) or set(candidate) != letters:
        return False
    rank = {letter: i for i, letter in enumerate(candidate)}
    # Native tuple comparison also enforces the proper-prefix rule.
    keys = [tuple(rank[ch] for ch in word) for word in words]
    return all(left <= right for left, right in zip(keys, keys[1:]))


def _as_tuple(value):
    if isinstance(value, list):
        return tuple(_as_tuple(item) for item in value)
    return value


def _unordered_rows(value):
    return sorted(tuple(sorted(_as_tuple(item) for item in row)) for row in value)


def _close(a, b):
    return math.isclose(a, b, rel_tol=1e-5, abs_tol=1e-5)


def matches(mode, actual, expected, args):
    if mode == "unordered":
        return sorted(map(_as_tuple, actual)) == sorted(map(_as_tuple, expected))
    if mode == "unordered-nested":
        return _unordered_rows(actual) == _unordered_rows(expected)
    if mode == 'deep-copy':
        # Rows identify labeled graph nodes; a node's neighbor order is immaterial.
        return [sorted(row) for row in actual] == [sorted(row) for row in expected]
    if mode == "approximate":
        if isinstance(expected, list):
            return len(actual) == len(expected) and all(_close(a, b) for a, b in zip(actual, expected))
        return _close(actual, expected)
    if mode == "course-order":
        return _course_order(actual, *args) if expected else actual == []
    if mode == "alien-order":
        return _alien_order(actual, args[0]) if expected else actual == ""
    if mode == "longest-palindrome":
        return len(actual) == len(expected) and actual in args[0] and actual == actual[::-1]
    # Deep-copy identity is checked inside the learner's runtime before serialization.
    return actual == expected
