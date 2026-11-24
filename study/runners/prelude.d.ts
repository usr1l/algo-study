import type * as deque from '@datastructures-js/deque';
import type * as heap from '@datastructures-js/heap';
import type * as linked_list from '@datastructures-js/linked-list';
import type * as priority_queue from '@datastructures-js/priority-queue';
import type * as queue from '@datastructures-js/queue';
import type * as set from '@datastructures-js/set';
import type * as stack from '@datastructures-js/stack';

declare global {
    const _: typeof import('lodash');
    const Deque: typeof deque.Deque;
    type Deque<T> = deque.Deque<T>;
    const Heap: typeof heap.Heap;
    type Heap<T> = heap.Heap<T>;
    const MinHeap: typeof heap.MinHeap;
    type MinHeap<T> = heap.MinHeap<T>;
    const MaxHeap: typeof heap.MaxHeap;
    type MaxHeap<T> = heap.MaxHeap<T>;
    const LinkedListNode: typeof linked_list.LinkedListNode;
    type LinkedListNode = linked_list.LinkedListNode;
    const LinkedList: typeof linked_list.LinkedList;
    type LinkedList<T> = linked_list.LinkedList<T>;
    const DoublyLinkedListNode: typeof linked_list.DoublyLinkedListNode;
    type DoublyLinkedListNode = linked_list.DoublyLinkedListNode;
    const DoublyLinkedList: typeof linked_list.DoublyLinkedList;
    type DoublyLinkedList<T> = linked_list.DoublyLinkedList<T>;
    const PriorityQueue: typeof priority_queue.PriorityQueue;
    type PriorityQueue<T> = priority_queue.PriorityQueue<T>;
    const MinPriorityQueue: typeof priority_queue.MinPriorityQueue;
    type MinPriorityQueue<T> = priority_queue.MinPriorityQueue<T>;
    const MaxPriorityQueue: typeof priority_queue.MaxPriorityQueue;
    type MaxPriorityQueue<T> = priority_queue.MaxPriorityQueue<T>;
    const Queue: typeof queue.Queue;
    type Queue<T> = queue.Queue<T>;
    const EnhancedSet: typeof set.EnhancedSet;
    type EnhancedSet<T> = set.EnhancedSet<T>;
    const Stack: typeof stack.Stack;
    type Stack<T> = stack.Stack<T>;
}
