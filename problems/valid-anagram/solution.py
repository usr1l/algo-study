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
        if len(s) != len(t):
            return False

        frequency = 26 * [0]

        for i in range(len(s)):
            s_index = ord(s[i]) - ord("a")
            t_index = ord(t[i]) - ord("a") 
            frequency[s_index] += 1
            frequency[t_index] -= 1

        return not any(frequency)
