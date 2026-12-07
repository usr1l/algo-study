export class ListNode {
  constructor(val = 0, next = null) { this.val = val; this.next = next; }
}

export class TreeNode {
  constructor(val = 0, left = null, right = null) {
    this.val = val; this.left = left; this.right = right;
  }
}

export function snapshotList(head) {
  const nodes = [];
  for (let node = head; node !== null; node = node.next) nodes.push([node, node.val]);
  return nodes;
}

export function validateList(head, original, mode, groupSize = 0) {
  const count = original.length;
  const order = Array.from({length: count}, (_, i) => mode === 'reorder-list'
    ? (i % 2 === 0 ? i / 2 : count - 1 - Math.floor(i / 2)) : i);
  if (mode === 'reverse-k-group') {
    if (groupSize <= 0) throw new Error('k must be positive.');
    for (let start = 0; start + groupSize <= count; start += groupSize)
      order.splice(start, groupSize, ...order.slice(start, start + groupSize).reverse());
  }
  const values = new Map(original), seen = new Set();
  for (const position of order) {
    if (!values.has(head) || seen.has(head) || head.val !== values.get(head))
      throw new Error('Relink the original nodes without changing node values.');
    if (mode !== 'merge-linked' && head !== original[position][0])
      throw new Error('Relink the original nodes in the required position order.');
    seen.add(head);
    head = head.next;
  }
  if (head !== null) throw new Error('The result contains extra nodes or a cycle.');
}

export function fromFixture(value, kind) {
  if (kind === "ListNode") {
    let head = null;
    for (let i = (value?.length ?? 0) - 1; i >= 0; i--) head = new ListNode(value[i], head);
    return head;
  }
  if (kind !== "TreeNode") return value;
  if (value?.[0] == null) return null;
  const root = new TreeNode(value[0]);
  const queue = [root];
  let item = 1;
  for (let parent = 0; parent < queue.length && item < value.length; parent++) {
    for (const side of ["left", "right"]) {
      const val = value[item++];
      if (val != null) {
        const child = new TreeNode(val);
        queue[parent][side] = child;
        queue.push(child);
      }
    }
  }
  return root;
}

export function toFixture(value, kind) {
  if (kind !== "TreeNode" && kind !== "ListNode") return value;
  const cls = kind === "ListNode" ? ListNode : TreeNode;
  const queue = [value], result = [], seen = new Set();
  for (let i = 0; i < queue.length; i++) {
    const node = queue[i];
    if (node === null) {
      if (cls === TreeNode) result.push(null);
      continue;
    }
    if (!(node instanceof cls)) throw new TypeError(`Expected ${kind} or null`);
    if (seen.has(node)) throw new TypeError(`${kind} contains a cycle or shared node`);
    seen.add(node);
    if (!Number.isInteger(node.val) || node.val < -(2 ** 31) || node.val >= 2 ** 31)
      throw new TypeError(`${kind}.val must be a 32-bit integer`);
    result.push(node.val);
    if (cls === ListNode) queue.push(node.next);
    else queue.push(node.left, node.right);
  }
  while (result.length && result.at(-1) === null) result.pop();
  return result;
}
