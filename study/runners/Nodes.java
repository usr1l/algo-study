import java.io.*;
import java.util.*;

class ListNode {
    public int val;
    public ListNode next;

    public ListNode() { this(0); }
    public ListNode(int val) { this(val, null); }
    public ListNode(int val, ListNode next) { this.val = val; this.next = next; }
}

class TreeNode {
    public int val;
    public TreeNode left;
    public TreeNode right;

    public TreeNode() { this(0); }
    public TreeNode(int val) { this(val, null, null); }
    public TreeNode(int val, TreeNode left, TreeNode right) {
        this.val = val; this.left = left; this.right = right;
    }
}

class Nodes {
    record ListSnapshot(List<ListNode> nodes, List<Integer> values) {}

    static ListSnapshot snapshotList(Object head) {
        List<ListNode> nodes = new ArrayList<>();
        List<Integer> values = new ArrayList<>();
        for (ListNode node = (ListNode) head; node != null; node = node.next) {
            nodes.add(node);
            values.add(node.val);
        }
        return new ListSnapshot(nodes, values);
    }

    static void validateList(Object head, ListSnapshot original, String mode, int groupSize) {
        ListNode current = (ListNode) head;
        int count = original.nodes().size();
        List<Integer> order = new ArrayList<>();
        Map<ListNode, Integer> values = new IdentityHashMap<>();
        Set<ListNode> seen = Collections.newSetFromMap(new IdentityHashMap<>());
        for (int i = 0; i < count; i++) {
            order.add(mode.equals("reorder-list") ? (i % 2 == 0 ? i / 2 : count - 1 - i / 2) : i);
            values.put(original.nodes().get(i), original.values().get(i));
        }
        if (mode.equals("reverse-k-group")) {
            if (groupSize <= 0) throw new IllegalArgumentException("k must be positive.");
            for (int start = 0; start + groupSize <= count; start += groupSize)
                Collections.reverse(order.subList(start, start + groupSize));
        }
        for (int index : order) {
            if (!values.containsKey(current) || !seen.add(current) || current.val != values.get(current))
                throw new IllegalArgumentException("Relink the original nodes without changing node values.");
            if (!mode.equals("merge-linked") && current != original.nodes().get(index))
                throw new IllegalArgumentException("Relink the original nodes in the required position order.");
            current = current.next;
        }
        if (current != null) throw new IllegalArgumentException("The result contains extra nodes or a cycle.");
    }

    static ListNode readList(DataInputStream in) throws IOException {
        int count = in.readInt();
        ListNode sentinel = new ListNode(), tail = sentinel;
        for (int i = 0; i < count; i++) {
            tail.next = new ListNode(in.readInt());
            tail = tail.next;
        }
        return sentinel.next;
    }

    static TreeNode readTree(DataInputStream in) throws IOException {
        int count = in.readInt();
        if (count == 0) return null;
        if (!in.readBoolean()) throw new IOException("Expected a root value");
        TreeNode root = new TreeNode(in.readInt());
        Queue<TreeNode> queue = new ArrayDeque<>();
        queue.add(root);
        int index = 1;
        while (index < count) {
            TreeNode parent = queue.remove();
            for (int side = 0; side < 2 && index < count; side++, index++) {
                if (in.readBoolean()) {
                    TreeNode child = new TreeNode(in.readInt());
                    if (side == 0) parent.left = child;
                    else parent.right = child;
                    queue.add(child);
                }
            }
        }
        return root;
    }

    static List<Integer> toFixture(Object root, String kind) {
        Set<Object> seen = Collections.newSetFromMap(new IdentityHashMap<>());
        List<Integer> result = new ArrayList<>();
        List<Object> queue = new ArrayList<>();
        queue.add(root);
        for (int i = 0; i < queue.size(); i++) {
            Object node = queue.get(i);
            if (node == null) {
                if (kind.equals("TreeNode")) result.add(null);
                continue;
            }
            if (!seen.add(node)) throw new IllegalArgumentException(kind + " contains a cycle or shared node");
            if (kind.equals("ListNode")) {
                ListNode list = (ListNode) node;
                result.add(list.val);
                queue.add(list.next);
            } else {
                TreeNode tree = (TreeNode) node;
                result.add(tree.val);
                queue.add(tree.left);
                queue.add(tree.right);
            }
        }
        while (!result.isEmpty() && result.get(result.size() - 1) == null) result.remove(result.size() - 1);
        return result;
    }
}
