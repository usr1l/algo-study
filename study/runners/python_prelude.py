"""Names supplied before a Python solution executes, including its annotations."""
import array
import bisect
import collections
import copy
import fractions
import functools
import heapq
import itertools
import math
import operator
import queue
import random
import re
import statistics
import string
import sys
import typing
import sortedcontainers


def names():
    modules = {
        array: "", bisect: "bisect_left bisect_right insort insort_left insort_right",
        collections: "Counter defaultdict deque OrderedDict namedtuple ChainMap", queue: "Queue PriorityQueue LifoQueue SimpleQueue",
        copy: "deepcopy", fractions: "Fraction", functools: "cache lru_cache reduce cmp_to_key partial",
        heapq: "heapify heappop heappush heappushpop heapreplace nlargest nsmallest",
        itertools: "accumulate chain combinations combinations_with_replacement count cycle groupby islice pairwise permutations product repeat zip_longest",
        math: "ceil comb factorial floor gcd inf isclose isqrt lcm log log2 perm prod sqrt",
        operator: "itemgetter attrgetter", random: "randint randrange choice shuffle", re: "",
        statistics: "", sys: "", string: "ascii_lowercase ascii_uppercase digits",
        typing: "Any Callable Counter DefaultDict Deque Dict FrozenSet Generator Iterable Iterator List Literal NamedTuple Optional Sequence Set Tuple TypeVar Union",
        sortedcontainers: "SortedList SortedKeyList SortedDict SortedSet",
    }
    result = {module.__name__: module for module in modules}
    for module, exports in modules.items():
        for name in exports.split():
            result.setdefault(name, getattr(module, name))
    return result
