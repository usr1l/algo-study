# Practice problem
#
# Contains Duplicate
#
# Determine whether two different positions in the array contain equal integers.
#
# Example: {"args": [[4, -2, 7, 4]], "expected": true}

class Solution:
    def hasDuplicate(self, nums: List[int]) -> bool:
        map = {}
        for num in nums:
            if num in map:
                return True
            else:
                map[num] = True
        return False
