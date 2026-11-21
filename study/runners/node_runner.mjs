import fs from "node:fs";
import { pathToFileURL } from "node:url";

import { ListNode, TreeNode, fromFixture, toFixture } from "./nodes.mjs";

Object.assign(globalThis, { ListNode, TreeNode });
const [source, entrypoint, result, returns, ...parameters] = process.argv.slice(2);
const module = await import(pathToFileURL(source));
const args = JSON.parse(fs.readFileSync(0, "utf8"));
const fn = module[entrypoint] ?? module.default?.[entrypoint];
if (typeof fn !== "function") throw new TypeError(`Export a function named ${entrypoint}.`);
const answer = toFixture(await fn(...args.map((value, i) => fromFixture(value, parameters[i]))), returns);
fs.writeFileSync(result, JSON.stringify(answer));
