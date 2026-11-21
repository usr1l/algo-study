// Practice problem
//
// Time Based Key Value Store
//
// Implement a time-indexed key-value store. Replay aligned operation, key, value and timestamp arrays. A set stores its value with that timestamp. A get requests the latest value at or before its time, or the empty string if none exists. Set timestamps increase. The local function returns just the get results, in order.
//
// Example: {"args": [["set", "set", "get", "get", "get"], ["x", "x", "x", "x", "x"], ["a", "b", "", "", ""], [2, 5, 4, 5, 1]], "expected": ["a", "b", ""]}

import java.util.*;

class Solution {
    public String[] timeMap(String[] operations, String[] keys, String[] values, int[] times) {
        throw new UnsupportedOperationException("Write your solution here");
    }
}
