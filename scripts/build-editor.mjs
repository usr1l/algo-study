import { build } from "esbuild";
import { readFile, writeFile } from "node:fs/promises";
import path from "node:path";

// Ship the browser bundle with the app so opening an offline exercise does not
// need a build step. The editor integration itself is an ordinary live JS asset.
const result = await build({
  stdin: { resolveDir: process.cwd(), contents: `
    export { Compartment, EditorState, Transaction, countColumn } from "@codemirror/state";
    export { EditorView, keymap, lineNumbers, tooltips } from "@codemirror/view";
    export { defaultKeymap, history, historyKeymap, indentWithTab, insertNewlineKeepIndent, isolateHistory } from "@codemirror/commands";
    export { acceptCompletion, autocompletion, closeBrackets, closeBracketsKeymap, completeAnyWord, completionStatus, ifNotIn, selectedCompletion, setSelectedCompletion } from "@codemirror/autocomplete";
    export { bracketMatching, getIndentation, IndentContext, indentOnInput, indentUnit, syntaxHighlighting } from "@codemirror/language";
    export { classHighlighter } from "@lezer/highlight";
    export { javascript } from "@codemirror/lang-javascript";
    export { java } from "@codemirror/lang-java";
    export { python } from "@codemirror/lang-python";
    export { diff } from "@codemirror/merge";
  ` },
  bundle: true,
  minify: true,
  format: "iife",
  globalName: "StudyEditorKit",
  target: "es2020",
  outfile: "web/vendor/editor-kit.min.js",
  banner: { js: "/*! CodeMirror and dependencies. See editor-kit-LICENSE.txt. */" },
  metafile: true,
});

const packages = new Set();
for (const file of Object.keys(result.metafile.inputs)) {
  const match = file.match(/^(.*node_modules\/(?:@[^/]+\/)?[^/]+)\//);
  if (match) packages.add(match[1]);
}
const notices = [];
for (const dir of [...packages].sort()) {
  const { name, version } = JSON.parse(await readFile(path.join(dir, "package.json"), "utf8"));
  const license = await readFile(path.join(dir, "LICENSE"), "utf8");
  notices.push(name + " " + version + "\n" + license.trim());
}
await writeFile("web/vendor/editor-kit-LICENSE.txt", notices.join("\n\n") + "\n");
