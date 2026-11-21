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
