export class ListNode {
  constructor(val = 0, next = null) { this.val = val; this.next = next; }
}

export class TreeNode {
  constructor(val = 0, left = null, right = null) {
    this.val = val; this.left = left; this.right = right;
  }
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
