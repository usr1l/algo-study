import fs from "node:fs";
import { pathToFileURL } from "node:url";

import { preload } from "./js_prelude.mjs";
import { ListNode, TreeNode, fromFixture, toFixture } from "./nodes.mjs";

Object.assign(globalThis, { ListNode, TreeNode });
const [source, entrypoint, result, returns, compare, ...parameters] = process.argv.slice(2);
preload(source);
const module = await import(pathToFileURL(source));
const args = JSON.parse(fs.readFileSync(0, "utf8"));
const fn = module[entrypoint] ?? module.default?.[entrypoint];
if (typeof fn !== "function") throw new TypeError(`Export a function named ${entrypoint}.`);
const inputs = args.map((value, i) => fromFixture(value, parameters[i]));
const identities = compare === "deep-copy" ? new Set([inputs[0], ...inputs[0]]) : null;
const answer = await fn(...inputs);
if (identities) {
  if (!Array.isArray(answer) || !answer.every(Array.isArray)) throw new TypeError("Return an adjacency array containing arrays.");
  for (const item of [answer, ...answer]) {
    if (identities.has(item)) throw new Error("Return a new adjacency list with a separate copy of every row.");
    identities.add(item);
  }
}
fs.writeFileSync(result, JSON.stringify(toFixture(answer, returns)));
