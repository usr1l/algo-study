"""Build offline test cases from small independent calculations or answer-preserving changes to checked fixtures."""

import json
from itertools import combinations
from math import comb, prod
import random
import string

from . import judge


# Apply one transformation consistently to these arguments and, where indicated, the answer.
# Untouched entries include indices, counts, operation names and sentinels.
RULES = {}


def _register(transform, arguments, change_output, slugs):
    for slug in slugs.split():
        RULES[slug] = (transform, arguments, change_output)


_register(
    "shift",
    (0,),
    False,
    """
    longest-consecutive-sequence best-time-to-buy-and-sell-stock best-time-to-buy-and-sell-stock-with-cooldown
    longest-increasing-subsequence hand-of-straights maximum-depth-of-binary-tree diameter-of-binary-tree
    balanced-binary-tree count-good-nodes-in-binary-tree validate-binary-search-tree min-cost-to-connect-all-points
    pacific-atlantic-water-flow longest-increasing-path-in-a-matrix meeting-rooms meeting-rooms-ii non-overlapping-intervals
""",
)
_register(
    "shift",
    (0, 1),
    False,
    """
    binary-search search-in-rotated-sorted-array search-a-2d-matrix same-tree subtree-of-another-tree
    minimum-interval-to-include-each-query merge-triplets-to-form-target-triplet
""",
)
_register(
    "shift",
    (0,),
    True,
    """
    top-k-frequent-elements find-minimum-in-rotated-sorted-array reverse-linked-list reorder-list remove-nth-node-from-end-of-list
    reverse-nodes-in-k-group merge-k-sorted-lists kth-largest-element-in-an-array sliding-window-maximum invert-tree
    binary-tree-level-order-traversal binary-tree-right-side-view kth-smallest-element-in-a-bst single-number
    rotate-image spiral-matrix merge-intervals
""",
)
_register(
    "shift",
    (0, 1),
    True,
    """
    median-of-two-sorted-arrays merge-two-sorted-lists construct-binary-tree-from-preorder-and-inorder-traversal insert-interval
""",
)
_register("shift", (0, 1, 2), True, "lowest-common-ancestor-of-a-binary-search-tree")
_register("shift", (1, 2), True, "kth-largest-element-in-a-stream")
_register(
    "scale",
    (0,),
    True,
    """
    3sum container-with-most-water trapping-rain-water largest-rectangle-in-histogram last-stone-weight
    house-robber house-robber-ii min-cost-climbing-stairs maximum-subarray binary-tree-maximum-path-sum
    k-closest-points-to-origin set-matrix-zeroes
""",
)
_register("scale", (0,), False, "partition-equal-subset-sum")
_register("scale", (0, 1), False, "coin-change coin-change-ii target-sum")
_register("scale", (0, 1), True, "combination-sum combination-sum-ii")
_register(
    "letters",
    (0,),
    False,
    """
    valid-palindrome longest-unique-window longest-repeating-character-replacement task-scheduler
    palindromic-substrings partition-labels
""",
)
_register(
    "letters",
    (0,),
    True,
    "group-anagrams palindrome-partitioning longest-palindromic-substring alien-dictionary",
)
_register(
    "letters",
    (0, 1),
    False,
    """
    permutation-in-string word-search word-break longest-common-subsequence distinct-subsequences
    edit-distance regular-expression-matching
""",
)
_register("letters", (0, 1), True, "minimum-window-substring word-search-ii")
_register("letters", (0, 1, 2), False, "word-ladder interleaving-string")
_register(
    "letters",
    (1,),
    False,
    "implement-trie-prefix-tree design-add-and-search-words-data-structure",
)
_register("letters", (1, 2), True, "time-based-key-value-store")
_register("relabel", (0,), True, "subsets subsets-ii permutations")


def _map(value, change):
    if isinstance(value, list):
        return [_map(item, change) for item in value]
    return value if value is None else change(value)


def _transform(slug, case, rng):
    kind, indices, transform_answer = RULES[slug]
    args, answer = case["args"].copy(), case["expected"]
    if kind == "letters":
        lower = string.ascii_lowercase
        shuffled = "".join(rng.sample(lower, len(lower)))
        table = str.maketrans(lower + lower.upper(), shuffled + shuffled.upper())
        change = lambda text: text.translate(table)
    elif kind == "relabel":
        values = list(set(args[0]))
        mapping = dict(zip(values, rng.sample(range(-10, 11), len(values))))
        change = mapping.__getitem__
    elif kind == "shift":
        offset = rng.randint(1, 24)
        change = lambda value: value + offset
    else:
        maximum = 3
        if slug == 'combination-sum':
            maximum = min(maximum, 30 // max([args[1], *args[0]]))
        elif slug == 'min-cost-climbing-stairs':
            maximum = min(maximum, 100 // max([1, *args[0]]))
        factor = rng.randint(2, maximum) if maximum >= 2 else 1
        change = lambda value: value * factor
    for i in indices:
        args[i] = _map(args[i], change)
    return args, _map(answer, change) if transform_answer else answer


def _anagram(rng):
    s = "".join(rng.choices("abcdef", k=rng.randint(1, 20)))
    chars = list(s)
    rng.shuffle(chars)
    if rng.randrange(2):
        chars[rng.randrange(len(chars))] = "z"
    return [s, "".join(chars)], "z" not in chars


def _two_sum(rng, sorted_input):
    # One positive pair makes the positive target. Negative distractors cannot make it.
    a, b = rng.randint(1, 60), rng.randint(1, 60)
    values = [a, b, *rng.choices(range(-40, 0), k=rng.randrange(10))]
    if sorted_input:
        values.sort()
    else:
        rng.shuffle(values)
    start = int(sorted_input)
    return [values, a + b], [i for i, n in enumerate(values, start) if n > 0]


def _board(rng, slug):
    height, width = rng.randint(1, 6), rng.randint(1, 6)
    if slug == "swim-in-rising-water":
        n = rng.randint(2, 6)
        # A path on the first row and last column has the lowest 2n-1 elevations.
        coast = rng.sample(range(2 * n - 2), 2 * n - 2) + [2 * n - 2]
        inside = iter(rng.sample(range(2 * n - 1, n * n), (n - 1) ** 2))
        matrix = [
            [
                coast[c] if r == 0 else coast[n + r - 1] if c == n - 1 else next(inside)
                for c in range(n)
            ]
            for r in range(n)
        ]
        return [matrix], matrix[-1][-1]
    # One-dimensional boards still exercise the same boundary and propagation rules.
    if slug == "clone-graph":
        n = rng.randint(2, 8)
        adj = [[] for _ in range(n)]
        for i in range(1, n):
            parent = rng.randrange(i)
            adj[parent].append(i + 1)
            adj[i].append(parent + 1)
        return [adj], adj
    if slug == "surrounded-regions":
        board = [rng.choices("XO", k=width) for _ in range(height)]
        keep = {
            (r, c)
            for r in range(height)
            for c in range(width)
            if board[r][c] == "O" and (r in (0, height - 1) or c in (0, width - 1))
        }
        todo = list(keep)
        while todo:
            r, c = todo.pop()
            for i, j in ((r + 1, c), (r - 1, c), (r, c + 1), (r, c - 1)):
                if (
                    0 <= i < height
                    and 0 <= j < width
                    and board[i][j] == "O"
                    and (i, j) not in keep
                ):
                    keep.add((i, j))
                    todo.append((i, j))
        return [board], [
            ["O" if (r, c) in keep else "X" for c in range(width)]
            for r in range(height)
        ]
    if slug == "walls-and-gates":
        infinity = 2**31 - 1
        row = rng.choices([infinity, -1, 0], k=rng.randint(3, 12))
        result = row.copy()
        for i, cell in enumerate(row):
            if cell != infinity:
                continue
            gates = [
                abs(i - j)
                for j, n in enumerate(row)
                if n == 0 and -1 not in row[min(i, j) : max(i, j) + 1]
            ]
            result[i] = min(gates, default=infinity)
        return [[row]], [result]
    if slug == "rotting-oranges":
        row = rng.choices([0, 1, 2], k=rng.randint(2, 10))
        cells, minutes = row.copy(), 0
        while 1 in cells:
            next_cells = [
                2 if v == 1 and 2 in cells[max(0, i - 1) : i + 2] else v
                for i, v in enumerate(cells)
            ]
            if cells == next_cells:
                return [[row]], -1
            cells, minutes = next_cells, minutes + 1
        return [[row]], minutes
    row = "".join(rng.choices("01", k=rng.randint(2, 18)))
    runs = [len(run) for run in row.split("0") if run]
    if slug == "number-of-islands":
        return [[list(row)]], len(runs)
    return [[[int(c) for c in row]]], max(runs, default=0)


def _graph(rng, slug):
    n = rng.randint(3, 12)
    nodes = rng.sample(range(n), n)
    path = [list(edge) for edge in zip(nodes, nodes[1:])]
    if slug == "redundant-connection":
        edges = [[min(a, b) + 1, max(a, b) + 1] for a, b in path]
        extra = sorted([nodes[0] + 1, nodes[-1] + 1])
        return [edges + [extra]], extra
    if slug in {"course-schedule", "course-schedule-ii"}:
        cyclic = rng.choice([False, True])
        if cyclic:
            path.append([nodes[-1], nodes[0]])
        rng.shuffle(path)
        return [n, path], (not cyclic) if slug == "course-schedule" else (
            [] if cyclic else nodes[::-1]
        )
    if slug in {
        "graph-valid-tree",
        "number-of-connected-components-in-an-undirected-graph",
    }:
        minimum = int(slug == 'number-of-connected-components-in-an-undirected-graph')
        edges = rng.sample(path, rng.randint(minimum, n - 1))
        return [n, edges], (
            len(edges) == n - 1
        ) if slug == "graph-valid-tree" else n - len(edges)
    weights = [rng.randint(1, 20) for _ in path]
    if slug == "network-delay-time":
        return [
            [[a + 1, b + 1, w] for (a, b), w in zip(path, weights)],
            n,
            nodes[0] + 1,
        ], sum(weights)
    flights = [[a, b, w] for (a, b), w in zip(path, weights)]
    stops = rng.randrange(n)
    return [n, flights, nodes[0], nodes[-1], stops], sum(
        weights
    ) if stops >= n - 2 else -1


def _balanced_strings(n):
    result = []

    def visit(s, opens, closes):
        if closes == n:
            result.append(s)
        if opens < n:
            visit(s + "(", opens + 1, closes)
        if closes < opens:
            visit(s + ")", opens, closes + 1)

    visit("", 0, 0)
    return result


def _queens(n):
    result = []

    def visit(columns, occupied, rising, falling):
        row = len(columns)
        if row == n:
            result.append(["." * col + "Q" + "." * (n - col - 1) for col in columns])
            return
        for col in range(n):
            if (
                col not in occupied
                and row + col not in rising
                and row - col not in falling
            ):
                visit(
                    columns + [col],
                    occupied | {col},
                    rising | {row + col},
                    falling | {row - col},
                )

    visit([], set(), set(), set())
    return result


def _anagram_input(_slug, rng, _seed):
    return _anagram(rng)


def _pair_sum(slug, rng, _seed):
    return _two_sum(rng, slug != "two-sum")


def _board_input(slug, rng, _seed):
    return _board(rng, slug)


def _graph_input(slug, rng, _seed):
    return _graph(rng, slug)


def _contains_duplicate(_slug, rng, _seed):
    nums = rng.choices(range(-8, 9), k=rng.randint(1, 14))
    return [nums], len(nums) != len(set(nums))


def _product_of_array_except_self(_slug, rng, _seed):
    nums = rng.choices(range(-3, 4), k=rng.randint(2, 10))
    return [nums], [prod(nums[:i] + nums[i + 1 :]) for i in range(len(nums))]


def _encode_and_decode_strings(_slug, rng, _seed):
    words = [
        "".join(rng.choices("abc#123", k=rng.randrange(14)))
        for _ in range(rng.randrange(1, 7))
    ]
    wire = ["".join(f"{len(w)}#{w}" for w in words)]
    return (["encode", words], wire) if rng.randrange(2) else (["decode", wire], words)


def _valid_sudoku(_slug, rng, seed):
    args = seed["args"]
    answer = seed["expected"]
    digits = "123456789"
    table = str.maketrans(digits, "".join(rng.sample(digits, 9)))
    board = [row.translate(table) for row in args[0]]
    if rng.randrange(2):
        board = ["".join(column) for column in zip(*board)]
    return [board], answer


def _koko_eating_bananas(_slug, rng, _seed):
    piles = rng.choices(range(1, 50), k=rng.randint(1, 8))
    hours = rng.randint(len(piles), sum(piles))
    return [piles, hours], next(
        k
        for k in range(1, max(piles) + 1)
        if sum((p + k - 1) // k for p in piles) <= hours
    )


def _linked_list_cycle(_slug, rng, _seed):
    n = rng.randint(1, 15)
    path = rng.sample(range(n), n)
    tail = rng.choice([-1, *path])
    links = [-1] * n
    for a, b in zip(path, path[1:] + [tail]):
        links[a] = b
    return [links, path[0]], tail != -1


def _copy_list_with_random_pointer(_slug, rng, seed):
    args = seed["args"]
    answer = seed["expected"]
    values = [row[1] for row in args[0]]
    offset = rng.randint(-100 - min(values, default=0), 100 - max(values, default=0))
    translated = [[i, value + offset, link, rand] for i, value, link, rand in args[0]]
    return [translated, args[1]], [
        [i, value + offset, link, rand] for i, value, link, rand in answer
    ]


def _add_two_numbers(_slug, rng, _seed):
    a, b = rng.randrange(1000000), rng.randrange(1000000)

    def digits(value):
        return [int(c) for c in str(value)[::-1]]

    return [digits(a), digits(b)], digits(a + b)


def _find_the_duplicate_number(_slug, rng, _seed):
    n = rng.randint(2, 30)
    duplicate = rng.randint(1, n)
    nums = [*range(1, n + 1), duplicate]
    rng.shuffle(nums)
    return [nums], duplicate


def _lru_cache(_slug, rng, seed):
    args = seed["args"]
    answer = seed["expected"]
    offset = rng.randint(1, 45)
    return [args[0], args[1], [key + offset for key in args[2]], args[3]], answer


def _min_stack(_slug, rng, seed):
    args = seed["args"]
    answer = seed["expected"]
    offset = rng.randint(1, 40)
    return [args[0], [v + offset if op == "push" else v for op, v in zip(*args)]], [
        v + offset for v in answer
    ]


def _brackets(slug, rng, _seed):
    if slug == "valid-brackets":
        pairs = ["()", "[]", "{}"]
        s = "".join(rng.choices(pairs, k=rng.randint(1, 12)))
        return ([s], True) if rng.randrange(2) else ([s + rng.choice("([{")], False)
    s = "".join(rng.choices("()*", k=rng.randint(1, 16)))
    counts = {0}
    for ch in s:
        steps = (0, 1, -1) if ch == "*" else (1,) if ch == "(" else (-1,)
        counts = {n + step for n in counts for step in steps if n + step >= 0}
    return [s], 0 in counts


def _evaluate_reverse_polish_notation(_slug, rng, _seed):
    a, b, c = (rng.randint(-15, 15) for _ in range(3))
    return [[str(a), str(b), "+", str(c), "*"]], (a + b) * c


def _daily_temperatures(_slug, rng, _seed):
    nums = rng.choices(range(30, 101), k=rng.randint(1, 15))
    return [nums], [
        next((j - i for j in range(i + 1, len(nums)) if nums[j] > v), 0)
        for i, v in enumerate(nums)
    ]


def _car_fleet(_slug, rng, seed):
    args = seed["args"]
    answer = seed["expected"]
    shift = rng.randint(1, 50)
    return [args[0] + shift, [n + shift for n in args[1]], args[2]], answer


def _serialize_and_deserialize_binary_tree(_slug, rng, seed):
    args = seed["args"]
    answer = seed["expected"]
    offset = rng.randint(1, 50)

    def codec(s):
        return ",".join(
            str(int(n) + offset) if n not in ("", "#") else n for n in s.split(",")
        )

    return [args[0], codec(args[1])], codec(answer)


def _enumerated_boards(slug, rng, _seed):
    n = rng.randint(1, 7 if slug == "generate-parentheses" else 8)
    return [n], _balanced_strings(n) if slug == "generate-parentheses" else _queens(n)


def _letter_combinations_of_a_phone_number(_slug, rng, _seed):
    from itertools import product

    keys = dict(
        zip("23456789", ("abc", "def", "ghi", "jkl", "mno", "pqrs", "tuv", "wxyz"))
    )
    digits = "".join(rng.choices(list(keys), k=rng.randint(1, 3)))
    return [digits], ["".join(word) for word in product(*(keys[d] for d in digits))]


def _design_twitter(_slug, rng, seed):
    args = seed["args"]
    answer = seed["expected"]
    shift = rng.randint(1, 60)
    return [[[row[0], *(v + shift for v in row[1:])] for row in args[0]]], [
        [v + shift for v in feed] for feed in answer
    ]


def _command_coordinates(slug, rng, seed):
    args = seed["args"]
    answer = seed["expected"]
    shift = rng.randint(1, 50)
    ops = [[row[0], *(v + shift for v in row[1:])] for row in args[0]]
    return [ops], [
        v + shift for v in answer
    ] if slug == "find-median-from-data-stream" else answer


def _reconstruct_itinerary(_slug, rng, _seed):
    codes = sorted(
        {"".join(rng.choices(string.ascii_uppercase, k=3)) for _ in range(6)} - {"JFK"}
    )
    route = ["JFK"] + rng.sample(codes, rng.randint(1, len(codes)))
    tickets = [list(pair) for pair in zip(route, route[1:])]
    rng.shuffle(tickets)
    return [tickets], route


def _climbing_stairs(_slug, rng, _seed):
    n = rng.randint(1, 45)
    return [n], sum(comb(n - k, k) for k in range(n // 2 + 1))


def _decode_ways(_slug, rng, _seed):
    s = "".join(rng.choices("0123456789", k=rng.randint(1, 14)))
    a, b = 1, int(s[0] != "0")
    for i in range(1, len(s)):
        a, b = b, b * int(s[i] != "0") + a * int(10 <= int(s[i - 1 : i + 1]) <= 26)
    return [s], b


def _product_input(slug, rng, _seed):
    if slug == "burst-balloons":
        a, b = rng.randint(0, 20), rng.randint(0, 20)
        return [[a, b]], a * b + max(a, b)
    nums = rng.choices(range(-4, 5), k=rng.randint(1, 8))
    return [nums], max(
        prod(nums[a:b]) for a, b in combinations(range(len(nums) + 1), 2)
    )


def _unique_paths(_slug, rng, _seed):
    m, n = rng.randint(1, 10), rng.randint(1, 10)
    return [m, n], comb(m + n - 2, m - 1)


def _jump_game(slug, rng, _seed):
    nums = rng.choices(
        range(1 if slug == "jump-game-ii" else 0, 5), k=rng.randint(1, 16)
    )
    distance = [0] + [len(nums)] * (len(nums) - 1)
    for i, step in enumerate(nums):
        for j in range(i + 1, min(i + step + 1, len(nums))):
            distance[j] = min(distance[j], distance[i] + 1)
    return [nums], distance[-1] < len(nums) if slug == "jump-game" else distance[-1]


def _gas_station(_slug, rng, seed):
    args = seed["args"]
    answer = seed["expected"]
    extra = [rng.randint(1, 10) for _ in args[0]]
    return [[n + v for n, v in zip(row, extra)] for row in args], answer


def _bits(slug, rng, _seed):
    if slug == "counting-bits":
        n = rng.randint(0, 60)
        return [n], [i.bit_count() for i in range(n + 1)]
    n = rng.getrandbits(31 if slug == "number-of-1-bits" else 32)
    return [n], n.bit_count() if slug == "number-of-1-bits" else int(
        f"{n:032b}"[::-1], 2
    )


def _missing_number(_slug, rng, _seed):
    n = rng.randint(1, 30)
    missing = rng.randint(0, n)
    nums = list(set(range(n + 1)) - {missing})
    rng.shuffle(nums)
    return [nums], missing


def _sum_of_two_integers(_slug, rng, _seed):
    a, b = rng.randint(-1000, 1000), rng.randint(-1000, 1000)
    return [a, b], a + b


def _reverse_integer(_slug, rng, _seed):
    n = rng.randint(-(2**31), 2**31 - 1)
    reverse = int(str(abs(n))[::-1]) * (-1 if n < 0 else 1)
    return [n], reverse if -(2**31) <= reverse < 2**31 else 0


def _happy_number(_slug, rng, _seed):
    n = rng.randint(1, 1000)
    cur, seen = n, set()
    while cur not in seen and cur != 1:
        seen.add(cur)
        cur = sum(int(c) ** 2 for c in str(cur))
    return [n], cur == 1


def _plus_one(_slug, rng, _seed):
    n = rng.randrange(10**9)
    return [[int(c) for c in str(n)]], [int(c) for c in str(n + 1)]


def _powx_n(_slug, rng, _seed):
    x = rng.choice([-3.0, -2.0, -0.5, 0.5, 2.0, 3.0])
    n = rng.choice([value for value in range(-12, 13) if abs(x**value) <= 10000])
    return [x, n], x**n


def _multiply_strings(_slug, rng, _seed):
    a, b = rng.randrange(10**8), rng.randrange(10**8)
    return [str(a), str(b)], str(a * b)


GENERATORS = {
    "valid-anagram": _anagram_input,
    "two-sum": _pair_sum,
    "two-sum-ii-input-array-is-sorted": _pair_sum,
    "clone-graph": _board_input,
    "max-area-of-island": _board_input,
    "number-of-islands": _board_input,
    "rotting-oranges": _board_input,
    "surrounded-regions": _board_input,
    "swim-in-rising-water": _board_input,
    "walls-and-gates": _board_input,
    "cheapest-flights-within-k-stops": _graph_input,
    "course-schedule": _graph_input,
    "course-schedule-ii": _graph_input,
    "graph-valid-tree": _graph_input,
    "network-delay-time": _graph_input,
    "number-of-connected-components-in-an-undirected-graph": _graph_input,
    "redundant-connection": _graph_input,
    "contains-duplicate": _contains_duplicate,
    "product-of-array-except-self": _product_of_array_except_self,
    "encode-and-decode-strings": _encode_and_decode_strings,
    "valid-sudoku": _valid_sudoku,
    "koko-eating-bananas": _koko_eating_bananas,
    "linked-list-cycle": _linked_list_cycle,
    "copy-list-with-random-pointer": _copy_list_with_random_pointer,
    "add-two-numbers": _add_two_numbers,
    "find-the-duplicate-number": _find_the_duplicate_number,
    "lru-cache": _lru_cache,
    "min-stack": _min_stack,
    "valid-brackets": _brackets,
    "valid-parenthesis-string": _brackets,
    "evaluate-reverse-polish-notation": _evaluate_reverse_polish_notation,
    "daily-temperatures": _daily_temperatures,
    "car-fleet": _car_fleet,
    "serialize-and-deserialize-binary-tree": _serialize_and_deserialize_binary_tree,
    "generate-parentheses": _enumerated_boards,
    "n-queens": _enumerated_boards,
    "letter-combinations-of-a-phone-number": _letter_combinations_of_a_phone_number,
    "design-twitter": _design_twitter,
    "detect-squares": _command_coordinates,
    "find-median-from-data-stream": _command_coordinates,
    "reconstruct-itinerary": _reconstruct_itinerary,
    "climbing-stairs": _climbing_stairs,
    "decode-ways": _decode_ways,
    "burst-balloons": _product_input,
    "maximum-product-subarray": _product_input,
    "unique-paths": _unique_paths,
    "jump-game": _jump_game,
    "jump-game-ii": _jump_game,
    "gas-station": _gas_station,
    "counting-bits": _bits,
    "number-of-1-bits": _bits,
    "reverse-bits": _bits,
    "missing-number": _missing_number,
    "sum-of-two-integers": _sum_of_two_integers,
    "reverse-integer": _reverse_integer,
    "happy-number": _happy_number,
    "plus-one": _plus_one,
    "powx-n": _powx_n,
    "multiply-strings": _multiply_strings,
}


def _fresh(slug, rng, seed):
    if slug in RULES:
        return _transform(slug, seed, rng)
    generate_input = GENERATORS.get(slug)
    return generate_input(slug, rng, seed) if generate_input else None


def generate(root, slug, kind="random", seen=(), *, rng=None):
    if kind not in ("random", "edge"):
        raise ValueError("Choose a random case or an edge case.")
    if not isinstance(seen, (list, tuple)) or len(seen) > 24:
        raise ValueError("Supply at most 24 previous inputs.")
    problem = judge.get_problem(root, slug)
    checks = judge.case_bank(root, problem)
    rng = rng or random.SystemRandom()
    saved = {json.dumps(c["args"]) for c in problem["cases"]}
    recent = {json.dumps(args) for args in seen}
    pool = [
        c
        for c in checks
        if json.dumps(c["args"]) not in saved
        and (kind == "random" or c.get("kind") == "edge")
    ]

    def draw(cases):
        options = [c for c in cases if json.dumps(c["args"]) not in recent]
        return rng.choice(options) if options else None

    if kind == "edge":
        if pool:
            return draw(pool) or rng.choice(pool)
        raise ValueError(
            "No unused, labeled edge cases are available for this exercise."
        )
    if rng.randrange(4) == 0:
        if edge := draw([c for c in pool if c.get("kind") == "edge"]):
            return edge
    # Only bundled fixtures seed transformations; custom examples remain learner-owned.
    if checks and slug in judge.curriculum(root):
        for _ in range(45):
            pair = _fresh(slug, rng, rng.choice(checks))
            if pair is None:
                break
            args, answer = pair
            if json.dumps(args) not in saved | recent:
                case = {"args": args, "expected": answer, "name": "Random case"}
                judge.validate_cases(problem, [case])
                return case
    if candidate := draw(pool):
        return candidate
    if pool:
        return rng.choice(pool)
    raise ValueError(
        "No unused verified cases are available. Enter a case manually or provide a checks.json file for this exercise."
    )
