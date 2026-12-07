# Practice problem
#
# Valid Anagram
#
# Two lowercase English strings are anagrams if rearranging all the letters of one produces the other. Return whether that holds, including repeated letters.
#
# Example: {"args": ["drawer", "reward"], "expected": true}
from collections import defaultdict 
class Solution:
    def isAnagram(self, s: str, t: str) -> bool:
        map1, map2 = defaultdict(int), defaultdict(int)
        if len(s) != len(t):
            return False

        count = len(s)
        frequency = 26 *

        for i in range

