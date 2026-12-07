import java.io.*;
import java.lang.reflect.Array;
import java.lang.reflect.Method;
import java.nio.charset.StandardCharsets;
import java.nio.file.*;
import java.util.*;

public class StudyRunner {
    // The judge encodes input using the declared signature, so this bridge needs no JSON library.
    private static Class<?> runtimeType(String type) {
        if (type.endsWith("[]")) return runtimeType(type.substring(0, type.length() - 2)).arrayType();
        return switch (type) {
            case "int" -> int.class;
            case "long" -> long.class;
            case "double" -> double.class;
            case "boolean" -> boolean.class;
            case "string" -> String.class;
            case "TreeNode" -> TreeNode.class;
            case "ListNode" -> ListNode.class;
            default -> throw new IllegalArgumentException(type);
        };
    }

    private static Object read(DataInputStream in, Class<?> type) throws IOException {
        if (type.isArray()) {
            int length = in.readInt();
            Object value = Array.newInstance(type.getComponentType(), length);
            for (int i = 0; i < length; i++) Array.set(value, i, read(in, type.getComponentType()));
            return value;
        }
        if (type == ListNode.class) return Nodes.readList(in);
        if (type == TreeNode.class) return Nodes.readTree(in);
        if (type == int.class) return in.readInt();
        if (type == long.class) return in.readLong();
        if (type == double.class) return in.readDouble();
        if (type == boolean.class) return in.readBoolean();
        return new String(in.readNBytes(in.readInt()), StandardCharsets.UTF_8);
    }

    private static String quote(String text) {
        StringBuilder out = new StringBuilder("\"");
        for (char c : text.toCharArray()) {
            if (c == '"' || c == '\\') out.append('\\').append(c);
            else if (c < 32 || Character.isSurrogate(c)) out.append(String.format("\\u%04x", (int)c));
            else out.append(c);
        }
        return out.append('"').toString();
    }

    private static String encode(Object value) {
        if (value == null) return "null";
        if (value instanceof String s) return quote(s);
        if (value instanceof Number || value instanceof Boolean) return value.toString();
        StringJoiner json = new StringJoiner(",", "[", "]");
        if (value.getClass().isArray()) {
            for (int i = 0; i < Array.getLength(value); i++) json.add(encode(Array.get(value, i)));
        } else if (value instanceof Iterable<?> values) {
            for (Object item : values) json.add(encode(item));
        } else throw new IllegalArgumentException("Unsupported return type: " + value.getClass());
        return json.toString();
    }

    public static void main(String[] args) throws Exception {
        Class<?>[] types = Arrays.stream(args).skip(4).map(StudyRunner::runtimeType).toArray(Class<?>[]::new);
        Object[] values = new Object[types.length];
        DataInputStream in = new DataInputStream(new BufferedInputStream(System.in));
        for (int i = 0; i < types.length; i++) values[i] = read(in, types[i]);
        Method method = Solution.class.getDeclaredMethod(args[0], types);
        boolean checkCopy = args[3].equals("deep-copy");
        Set<Object> identities = Collections.newSetFromMap(new IdentityHashMap<>());
        if (checkCopy) {
            int[][] graph = (int[][]) values[0];
            identities.add(graph);
            Collections.addAll(identities, graph);
        }
        boolean linkedRule = Set.of("reorder-list", "reverse-k-group", "merge-linked").contains(args[3]);
        Nodes.ListSnapshot linked = linkedRule ? Nodes.snapshotList(values[0]) : null;
        if (args[3].equals("merge-linked")) {
            Nodes.ListSnapshot second = Nodes.snapshotList(values[1]);
            linked.nodes().addAll(second.nodes());
            linked.values().addAll(second.values());
        }
        Object result = method.invoke(new Solution(), values);
        if (linked != null) Nodes.validateList(result, linked, args[3], args[3].equals("reverse-k-group") ? (Integer) values[1] : 0);
        if (checkCopy) {
            if (!(result instanceof int[][] graph) || !identities.add(graph))
                throw new IllegalArgumentException("Return a new adjacency list.");
            for (int[] row : graph) {
                if (row == null || !identities.add(row))
                    throw new IllegalArgumentException("Return a separate copy of every row.");
            }
        }
        if (args[2].equals("ListNode") || args[2].equals("TreeNode")) result = Nodes.toFixture(result, args[2]);
        Files.writeString(Path.of(args[1]), encode(result), StandardCharsets.UTF_8);
    }
}
