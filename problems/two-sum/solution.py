class Solution:
    def twoSum(self, nums: List[int], target: int) -> List[int]:
        seen = {}
        for i, val in enumerate(nums):
            match = target - val

            if match in seen:
                return [seen[match], i]

            seen[val] = i

        return []
            
            
