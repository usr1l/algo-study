# Algo Study

A local workspace for coding interview practice. Edit a solution in your IDE or in the browser. Both use the same source file, test cases, and judge. Ask a tutor about your current attempt through ChatGPT with Codex or a local model with Qode.

## Start here

From Linux, macOS, or a WSL terminal:

```bash
git clone https://github.com/usr1l/algo-study.git
cd algo-study
./practice web
```

Open [the workbench](http://127.0.0.1:8787). Pick a problem and language, replace the starter body, and click **Run tests**. Each failed case shows its input and expected output, along with the actual return value or error. **Scratchpad** calls the same function with arguments of your choice. **Add case** saves an input and expected answer for future runs. To use another port, run `./practice web --port 8788`.

The CLI and web server use Python 3.10 or newer. Python solutions run with that interpreter. JavaScript uses Node.js (tested with 22.20). TypeScript also needs the pinned compiler, installed by running `npm ci` in the repo. Java needs JDK 17 or newer on `PATH` or in `JAVA_HOME`. On Windows, open the folder through VS Code's WSL extension and run the commands in WSL. Solutions run as your local user. Use the judge for code you trust.

For live work on the app, run `npm ci` and start it with `npm run dev`. CSS changes appear in your open tab. HTML, JavaScript, and server edits refresh the page when the editor is clear. If you have unsaved work, the workbench waits. To use another port, run `npm run dev -- --port 8788`.

## Library and layout

The repo includes the **NeetCode 150**, in its published topic order as of November 20, 2026. Search **Problem library** by name or topic, or use **Previous** and **Next**. Each exercise has a local statement, examples, tests, language starters, and a link to the upstream question. Stateful problems use a documented sequence of operations, and some in-place problems return the result for inspection. Your own imported problems follow the curriculum. [NeetCode 150](https://neetcode.io/practice/practice/neetcode150)

Drag a panel’s dotted grip to an edge of another panel to dock it there. Click the grip for the same choices by keyboard or touch. Drag a divider to resize adjoining panels, or focus it and use the arrow keys. The browser remembers the layout. **Reset layout** in the panel menu restores the default.

## Practice in VS Code or another IDE

```bash
code .
./practice list
./practice open two-sum --language typescript --code
```

Every solution file includes the statement, an example, and the function to implement. Save the file and press **Ctrl+Shift+B** in VS Code to check the active solution. The task infers the problem and language from the file path. Under **Tasks: Run Task**, you can also open a scratch session or a tutor for that file.

Any other editor can use these commands from a terminal:

```bash
./practice check problems/two-sum/solution.ts
./practice check two-sum --language python3
./practice case two-sum --args '[[3,3],6]' --expected '[0,1]'
./practice repl problems/two-sum/solution.py
```

At the `args>` prompt, enter `[[3,3],6]` to see what your function actually returns. Enter `:check` to run all saved cases or `:quit` to leave. Each call reads the current file, so you can leave the prompt open as you edit. The arguments and results use JSON. Each test runs in a fresh process with a five-second execution limit. The judge compiles Java and TypeScript once per run. TypeScript uses strict type checking.

`./practice check` exits with 0 on success, 1 for a failed check, and 2 for an invalid command or problem. Add `--json` for the full result. The starters intentionally fail until you implement them.

## Ask a tutor

Select code in the solution and choose **Attach lines** in the **Study tutor** panel, or copy the selection and paste it into your question. For code copied from an IDE, the workbench also recognizes a uniquely matching full line or multi-line selection in the open solution. Click the abbreviated line range to see the exact text you attached, even after the file changes.

Paste a screenshot into the question or choose **Attach image**. Codex receives the image. Qode receives text extracted locally with OCR. Attached images are stored under the Git-ignored `.algo-study/tutor-images/` directory so you can reopen them from chat history.

For terminal tutoring:

```bash
./practice chat problems/two-sum/solution.py --provider codex
./practice ask two-sum --provider codex "Give me one hint about duplicate values."
./practice chat problems/two-sum/solution.ts --provider qode
```

**ChatGPT via Codex.** Install the Codex CLI and run `codex login` to sign in with ChatGPT. Check the account with `codex login status`. Algo Study invokes the installed CLI with the selected problem, saved solution, and recent conversation. The tutor gets a temporary copy of the active exercise. It can run the judge there, experiment with a fix, and search the web. When you ask after a browser test run, the tutor also receives that run’s results. The model field is optional. Screenshot import through this provider sends the selected image to Codex. [Codex authentication](https://developers.openai.com/codex/auth/) · [Codex non-interactive mode](https://developers.openai.com/codex/noninteractive/)

**Local via Qode.** Install your local LLM harness and put `qode` on `PATH`. Leave the model field empty to use Qode's active model. **List local models** reads the inventory. **Load selected model** changes the shared Qode runtime, including the one used by other threads. Opening Algo Study or selecting the provider does not start a model request.

```bash
./practice models
./practice load-model 'your-model-key'
./practice chat two-sum --provider qode --model 'your-model-key'
```

The default local tutor uses `qode tutor` and requests the harness's `programming-tutor` skill. Run `qode skills list` from this checkout to see which skills your installation discovers. Use the optional skill field or `--skill NAME` to request another discovered skill. Qode manages its own tools and model runtime. Browser conversations are stored in that browser by problem, language, and provider settings. Terminal chat retains recent turns until you leave with `/quit`.

## Add a problem

In the browser, choose **Import problem**. Select or paste a screenshot, choose ChatGPT via Codex or local OCR, and click **Read file**. Review the editable JSON, especially the function signature and expected results, then click **Import to library**. Local OCR reads text with Tesseract or the installed Qode WSL OCR helper. It recognizes simple `Input:` and `Output:` examples. You can also paste a problem definition directly into the JSON editor.

The terminal offers the same two steps:

```bash
./practice image question.png --provider ocr --output draft.json
# Review draft.json in your editor.
./practice import draft.json
```

For a hand-authored problem, save this as `sum-pair.json` and run `./practice import sum-pair.json`. Import creates four starter files. Alternatively, place the descriptor at `problems/sum-pair/problem.json` yourself. Opening or checking a language creates its missing starter.

```json
{
  "slug": "sum-pair",
  "title": "Sum a Pair",
  "difficulty": "Easy",
  "tags": ["Arithmetic"],
  "statement": "Return the sum of the two integers.",
  "entrypoint": "sumPair",
  "parameters": [{"name": "a", "type": "int"}, {"name": "b", "type": "int"}],
  "returns": "int",
  "cases": [{"args": [2, 3], "expected": 5}]
}
```

Use `int`, `long`, `double`, `boolean`, or `string`, plus arrays such as `int[]` or `int[][]`. To keep integer inputs exact across languages, `long` values must fit JavaScript's safe-integer range. For order-insensitive array answers, add `"compare": "unordered"`. That ignores ordering at the top level while preserving duplicates. The default is exact comparison. For a linked-list parameter or return value, declare `ListNode` and write values like `[4,8,2]` in the cases. For a binary tree, declare `TreeNode` and use level order with missing-child markers, such as `[1,null,2,3]`. The judge supplies the node classes to your solution. Use `[]` or `null` for an empty root.

Each case checks the function's return value. Exercises requiring a custom validator, a sequence of object-method calls, or an in-place mutation need to be adapted to a function that returns a testable value. The supplied cases run locally and success applies to those cases only.

## Verify this checkout

```bash
npm ci
python3 -m unittest discover -s tests -v
```

The suite checks actual language execution, failure paths, shared editor/browser files, and provider routing. Provider tests use stand-ins and can run while a local model is busy.
