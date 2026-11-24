// Keep names that conflict with common exercises (Graph, Trie, BST) as explicit imports.
import { createRequire } from 'node:module';
const require = createRequire(import.meta.url);
const packages = ['deque', 'heap', 'linked-list', 'priority-queue', 'queue', 'set', 'stack'];

export function preload(source) {
  const solutionRequire = createRequire(source);
  const libraries = packages.map(name => require('@datastructures-js/' + name));
  Object.assign(globalThis, ...libraries, { _: require('lodash') });
  globalThis.require = name => {
    if (name === 'lodash' || name.startsWith('@datastructures-js/')) return require(name);
    return solutionRequire(name);
  };
}
