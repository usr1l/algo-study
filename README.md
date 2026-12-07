# LeetCode Practice

Practice the NeetCode 150 in Python, JavaScript, TypeScript, or Java. The browser workbench and command-line judge read the same files, so you can edit in your IDE and run the attempt from either place. Each exercise includes named examples, test cases, and offline hints. An optional tutor can discuss your current attempt through Codex or a local model with Qode.

## Start here

From a Linux, macOS, or WSL terminal with Python 3.10+ and Node.js with npm installed, run:

```bash
git clone https://github.com/usr1l/algo-study.git
cd algo-study
npm ci
./practice web
```

For a terminal-only Python session, open an exercise, edit the solution file it names, and run the judge:

```bash
./practice open two-sum --language python3
./practice check two-sum --language python3
```

Solution files live under `problems/<slug>/` and can be committed to Git. Completion marks, saved passing attempts, and tutor conversations live under the Git-ignored `.algo-study/` directory. You can practice and run tests without signing in to a tutor.

Open [the workbench](http://127.0.0.1:8787). Pick a problem and language, replace the starter body, and click **Run tests**. Each failed case shows its input and expected output, along with the actual return value or error. **Scratchpad** calls the same function with arguments of your choice. **Add case** saves an input and expected answer for future runs. **Solutions → My passing solutions** shows your prior full-suite passes with their language, timestamp, and case count. Browser, CLI, and VS Code checks share the same local history. Identical source is stored once. To use another port, run `./practice web --port 8788`.

The CLI and web server use Python 3.10 or newer. Python solutions run with that interpreter. JavaScript uses Node.js (tested with 22.20). Run `npm ci` for the JavaScript and TypeScript judge libraries and the pinned TypeScript compiler. Java needs JDK 17 or newer on `PATH` or in `JAVA_HOME`. On Windows, open the folder through VS Code's WSL extension and run the commands in WSL. Solutions run as your local user. Use the judge for code you trust.

The browser, terminal, and VS Code checks use the same language defaults.

- Python and Python 3 share a runner. New Python starters use typed `Solution` methods with `self`. The runner also accepts existing top-level functions. Common names such as `Counter`, `defaultdict`, `deque`, `heappush`, `bisect_left`, `cache`, `inf`, `List`, and `Optional` are available immediately. `SortedList`, `SortedDict`, and `SortedSet` also work, with or without an explicit import. The judge includes the upstream sortedcontainers 2.4.0 wheel. [Full Python preloads](study/runners/python_prelude.py)
- JavaScript and TypeScript preload Lodash as `_`, heaps, queues, priority queues, deques, stacks, linked lists, and `EnhancedSet`. Import graphs, tries, and binary search trees from their `@datastructures-js` packages. The package versions match LeetCode’s list for datastructures-js. LeetCode Practice uses the patched Lodash 4.18.1 release.
- Java supplies `java.util`, streams, functional interfaces, regular expressions, `java.math`, `java.io`, and the OpenJFX `javafx.util.Pair` when compiling the exercise. Your source file keeps its original text and line numbers. [OpenJFX 17.0.18 sources](https://repo.maven.apache.org/maven2/org/openjfx/javafx-base/17.0.18/javafx-base-17.0.18-sources.jar)

These defaults cover common interview problems. LeetCode publishes examples of implicit Python and Java imports and the JavaScript package versions. LeetCode Practice uses its installed language runtimes. [LeetCode language environments](https://support.leetcode.com/hc/en-us/articles/360011833974-What-are-the-environments-for-the-programming-languages)

For live work on the app, run `npm ci` and start it with `npm run dev`. CSS changes appear in your open tab. HTML, JavaScript, and server edits refresh the page when the editor is clear. If you have unsaved work, the workbench waits. To use another port, run `npm run dev -- --port 8788`.

## Library and layout

The repo includes the **NeetCode 150**, in its published topic order as of November 20, 2026. Search **Problem library** by name or topic, or use **Previous** and **Next**. Each exercise has a local statement, examples, tests, language starters, and a link to the upstream question. All 150 Python starters match the class names, method names, parameters, and annotations in the bundled NeetCode editorial snapshot. Ordinary problems use `class Solution` and `self`; stateful problems use their specified classes, such as `Twitter`, `PrefixTree`, or `LRUCache`. Your own imported problems follow the curriculum. [NeetCode 150](https://neetcode.io/practice/practice/neetcode150)

All 150 question descriptions and their constraints were checked against the current NeetCode question pages on December 7, 2026. The descriptions use independent wording. [Audit provenance and corrections](catalog/neetcode-audit.json) record the source URL for each question, fixture and generator corrections, and known runtime limits. Two Sum requires the smaller index first; Merge Intervals permits any output interval order. Linked-list identity checks enforce original-node reuse for Merge Two Sorted Lists, Reorder List, and Reverse Nodes in K Group. Algorithmic complexity requirements and prohibited built-ins remain learner obligations rather than automated proofs. The current numeric schema still uses signed-32-bit `int` and JavaScript-safe `long`; this limits some otherwise valid large outputs where the source page omits an answer-size guarantee.

Python methods receive the native node objects and mutable inputs their signatures specify. The judge supplies `ListNode`, `TreeNode`, problem-specific `Node`, and `Interval`. In-place methods return `None`; the judge inspects the modified input. Codecs choose their own wire format and must round-trip through separate encoder and decoder instances. Scratchpad and saved cases still use JSON: the **Interface** panel explains how those values become nodes or calls on a stateful object. JavaScript, TypeScript, and Java retain their existing local interfaces. Existing Python top-level functions remain runnable.

Examples and test details display named inputs, such as `nums = [4,11,2,6], target = 10`. Python examples use the method's parameter names when the fixture arguments map directly to them. Inputs for stateful classes and other adapted fixtures use the names explained in the **Interface** panel.

Open the **Video** tab beside **Problem** and **Solutions** for the current walkthrough and its published Python code. The player supports seeking and fullscreen and saves your position when you switch tabs. If a download is pending, use **Retry** or open the original YouTube video.

The server reads videos from `.algo-study/videos/`. This can be a symlink to your archive. You can also set `ALGO_STUDY_VIDEO_DIR` to the archive directory when starting the server. The filename format is `003 - two-sum [KLlXCFG5TnA].mp4`. The player matches the exercise slug and the catalog video ID. Media stays outside Git.

**Other courses** in the top bar opens the course player. The **Data Structures & Algorithms** tab contains four local videos: Introduction, RAM, Singly Linked Lists, and Kadane’s Algorithm. The **System Design** tab keeps the public walkthroughs and **Course outlines**, with official links for all 31 lessons. The player remembers your lesson and playback position for each collection. Put the files in the archive’s `Data Structures and Algorithms/` and `System Design/` subfolders. [DSA for Beginners](https://neetcode.io/courses/dsa-for-beginners/0) · [Advanced Algorithms](https://neetcode.io/courses/advanced-algorithms/0) · [System Design Foundations](https://neetcode.io/courses/system-design-for-beginners/0) · [System Design Interview](https://neetcode.io/courses/system-design-interview/0)

Check **Completed** in a problem to update your personal progress. **Problem library** marks completed problems with a filled check and remaining problems with an empty circle. Each topic shows its completion count. Click a topic to fold it, or use **Collapse all**. Searching or filtering opens matching topics and preserves your usual layout when cleared. The server stores these marks in `.algo-study/completed.json` so all browsers using the workspace see the same progress. Test runs and clearing tutor chats preserve these marks.

Open **Offline hints** in the Problem panel for a guiding question. Reveal the approach and then the pseudocode when you want more help. All 150 bundled exercises include these hints on disk, so they work with the local server running, Wi-Fi off, and both tutors closed. The terminal uses the same hints. Run `./practice hint two-sum` for the question, or add `--level 2` for the approach or `--level 3` for pseudocode.

Star problems in the library or the Problem panel to build a **Flight queue** in the order you select them. Under **Problem library → Flight queue**, choose **Practice queue** to make Previous and Next follow your selections. **Check offline readiness** checks the selected language's judge, saved test cases, and local walkthrough files before you disconnect. You can practice and reveal hints even if a video is missing.

The **Solutions** tab opens offline and shows up to four distinct approaches selected from the pinned NeetCode editorial by running time and auxiliary space. Every method includes Python, JavaScript, TypeScript, and Java. Python is the default. Select another reference language independently of the editor. A **Walkthrough** label identifies matching original Python code. The **Video** tab always includes the published companion file. Source links point to the editorial section. The video ID is matched to its companion Python file through the [NeetCode index](https://github.com/neetcode-gh/leetcode/blob/2736633bf3d8a81115b10f299306be91cf822f39/.problemSiteData.json). Local interface notes describe any differences from the published class-based examples.

In the terminal, `./practice methods two-sum` lists the choices. `./practice methods two-sum --method 4` prints one. Both tutor providers receive a compact method index and guidance for the current problem. Asking about a numbered method or comparing approaches selects the relevant guidance. The full references stay on disk under [catalog/neetcode-references](catalog/neetcode-references/). The imported NeetCode material includes its [MIT license](catalog/neetcode-references/LICENSE). [Upstream source](https://github.com/neetcode-gh/leetcode/tree/2736633bf3d8a81115b10f299306be91cf822f39/articles)

**Run tests**, `./practice check`, and `:check` include the bundled boundary cases automatically. They live in each exercise's `checks.json`. **Add case → Generate random** previews arguments and a matching expected result. **Edge case** picks a labeled boundary case. Choose **Add case** to save it to your visible cases. Promoting an existing fixture runs it once in the full suite. These are LeetCode Practice fixtures with expected results cross-checked against the reference implementations. The browser reveals their inputs and outputs after a run. Extra cases that you add still go into `problem.json`. In the solution editor, **Ctrl+'** runs visible cases (including your own) and **Ctrl+Enter** runs the full local suite. **Ctrl+Enter** in the scratchpad evaluates its arguments. Use **Cmd** on macOS.

The browser saves the solution to its exercise file after three seconds without typing. It saves incomplete code as typed and keeps the cursor and undo history in place. Switching problems or languages saves pending edits first. If the file changes in your IDE, autosave pauses and keeps your browser draft available to copy. **Reload** opens the current disk copy. Explicit **Save** or **Ctrl+S** still applies your **Format on Save** setting.

The solution editor closes matching brackets and quotes as you type. Type the closer to move past it, or press Backspace between a fresh pair to remove both. Enter indents the next line using the current language. Tab and Shift+Tab indent and outdent selected lines. Ctrl+/ (Cmd+/ on macOS) toggles a line comment. Ctrl+Space opens completion suggestions. Alt+Up/Down moves a line and Shift+Alt+Up/Down duplicates it. Press Escape to leave the editor after closing any suggestions.

With the cursor in the solution editor, **Ctrl+Alt+F** formats the draft once and supports Undo. **Ctrl+Alt+Shift+F** toggles **Format on Save**, which starts enabled. On Mac, use Control and Option. The arrow beside **Format** shows the setting and editor shortcuts. Shift+Alt+F also formats once. If the formatter cannot parse unfinished code, Save keeps your draft as typed and reports the error. Running tests and sending a tutor question use the code as typed. Formatting uses the local npm installation of Ruff for Python and Prettier for JavaScript, TypeScript, and Java. The offline CodeMirror bundle ships with the workbench. To rebuild it after changing editor dependencies, run `npm run build:editor`.

Drag any tab onto another panel’s center or tab strip to stack it there. Drop it at an edge to split it off independently. For example, move **Scratchpad** beside your editor while **Tests** stays in place. The dotted grip opens the placement menu for the active tab. A focused tab opens the same menu with **Shift+F10**. Drag a divider or use its arrow keys to resize. The browser remembers tab groups, selections, and panel sizes.

From 640 through 1120 pixels wide, the default layout puts Problem above Tests on the left and Solution above Tutor on the right. A left or right drop puts the two panels beside each other and moves the other panels to a separate row if needed. Below 640 pixels, panels start stacked. Use the panel links to jump between them or dock two side by side yourself. You can resize panels at each screen size without losing your desktop proportions. **Reset layout** in the panel menu restores the default.

## Practice in VS Code or another IDE

```bash
code .
./practice list
./practice open two-sum --language typescript --code
```

Python starter files begin with the class and methods to implement. The **Problem** panel and `problem.json` contain the statement and examples. Save the file and press **Ctrl+Shift+B** in VS Code to check the active solution. The task infers the problem and language from the file path. Under **Tasks: Run Task**, you can also open a scratch session or a tutor for that file.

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

Choose **Codex** or **Qode** beside **Send** in the **Study tutor** composer. Each problem has one conversation across all languages, models, the browser, and the terminal. Switching from Python to JavaScript on Two Sum keeps the Two Sum chat and uses the JavaScript solution for your next question. Each saved message shows its language. Existing language-specific chats appear together in the order they were saved.

Click the microphone beside **Tools** to dictate into your draft using your browser's language. Interim speech appears above the composer; finalized text enters the draft at the cursor. Click the microphone again to stop, review the text, then **Send**. Typing, sending, switching exercises, or hiding the tab stops dictation. This works with either tutor when the browser supports speech recognition on localhost or HTTPS. Microphone permission is required, and the browser may send audio to its speech service for processing. Unsupported browsers show a disabled microphone. [Browser speech recognition](https://developer.mozilla.org/en-US/docs/Web/API/SpeechRecognition)

The full transcript lives on this machine in `.algo-study/conversations.sqlite3`, which Git ignores. When you open an exercise, the app imports previously saved chats from that browser. The old format had no timestamps, so it keeps each old chat together and labels its source.

Under **+ Tools**, choose **Clear this chat** to erase the open problem’s saved messages across all languages. **Clear previous chats** clears the other problems. Check **Include this chat too** to clear them all. Each action asks for confirmation. Terminal chat offers the same scopes with `/clear`, `/clear-others`, and `/clear-all`. Clearing also disconnects each affected native Codex thread, so the next question starts fresh. Provider-side records, drafts, and uploaded images are stored separately.

For long conversations, the tutor receives recent messages verbatim plus excerpts from older turns. Both providers can look up the full numbered transcript for that exercise. Ask “Revisit message #7” to refer to an earlier explanation or code selection. This also works when a different model wrote the original answer.

Qode usually receives up to 6,000 bytes of recent messages. A new Codex thread can receive up to 24,000 bytes to pick up existing chats. A resumed Codex thread receives intervening messages from Qode and the current exercise and solution. These limits apply to recent history only. Qode can retain a longer last exchange for follow-ups. For a question about a distinctive identifier in an older message, the app can include a matching passage or provide the exact transcript.

For a verified trace, ask something like `Trace twoSum([7,2,7],14).` LeetCode Practice runs a recognized input through the existing judge and records the arguments and observed result in the conversation. Expand the result beneath your question to see the input, what the saved code returned, and which source was checked. The next tutor can reuse that observation. An older excerpt can establish which cited lines still match the saved solution. Full historical source identity requires the full earlier source. A request to trace by hand keeps execution off.

Open **+ Tools** in the message box to request a hint or an approach review. The tool adds the request to your draft and keeps your attachments. You can edit the message before sending. **Alt+/** opens the same menu while typing. **Enter** sends prose and **Shift+Enter** inserts a newline. To write code, type three backticks on their own line. You can add a language name such as `python`, then press **Enter** or paste a snippet. The composer highlights the code as you type. Inside the block, **Enter** adds a line and keeps its indentation. **Finish block** returns to prose. **Ctrl+Enter** (Cmd+Enter on Mac) sends from anywhere in the message. Your message and attachments move into the conversation immediately, and you can write your next draft while the tutor works. A failed send restores the question when your draft is empty. If you have started another draft, the unconfirmed message stays in the chat with an action to recover it.

Under a message, the copy icon copies its Markdown. The quote icon adds selected text or the whole message to a follow-up. The pencil on your own messages adds the question and attachments to your draft. The speaker on replies reads them aloud with an installed browser voice and switches to Stop during playback. Click a message number to refer to it without quoting the text. Copy buttons on individual code blocks copy just the code. The shared renderer supports tables, nested lists, block quotes, links, and labeled code blocks for both tutors. The browser shows public text as it arrives and updates tool activity in place. While you wait, the status shows the current step and elapsed time. After 20 seconds without an update it also shows how long the tutor has been quiet. Expand the activity beneath a completed turn to revisit tool summaries and public commentary. Only a completed exchange enters chat history. A retry with the same request can recover the saved answer after a disconnect.

Select code in the solution, then choose **+ Tools** and **Attach selected code**, or copy the selection and paste it into your question. For code copied from an IDE, the workbench also recognizes a uniquely matching full line or multi-line selection in the open solution. Click the abbreviated line range to see the exact text you attached, even after the file changes.

Paste a screenshot with **Ctrl+V** (**Cmd+V** on macOS), or drop image files anywhere in the tutor panel. Click a thumbnail to preview it. **+ Tools → Add images or text files** also opens the file picker. You can select multiple files. Plain-text and source files are inserted into your editable draft as fenced blocks. A question, including file text, can contain up to 16,000 characters. Sending only an image or a code reference asks the tutor to explain the attachment. Codex receives the image. Qode receives text extracted locally with OCR. Attached images are stored under the Git-ignored `.algo-study/tutor-images/` directory so you can reopen them from chat history.

For terminal tutoring:

```bash
./practice chat problems/two-sum/solution.py --provider codex
./practice ask two-sum --provider codex "Give me one hint about duplicate values."
./practice chat problems/two-sum/solution.ts --provider qode
```

`chat` and `ask` use the same transcript as the browser for that problem across all supported languages. In terminal chat, `/history` prints the numbered messages and their languages. Use `/provider qode` or `/provider codex` to switch for the next reply, `/model NAME` to select a model, and `/model default` to reset that provider's selection. Closing the terminal leaves the conversation on disk.

**ChatGPT via Codex.** Install the Codex CLI and run `codex login` to sign in with ChatGPT. Check the account with `codex login status`. LeetCode Practice invokes the installed CLI with the selected problem, saved solution, and recent conversation. The tutor gets a temporary copy of the active exercise. It can run the judge there, experiment with a fix, and search the web. When you ask after a browser test run, the tutor also receives that run’s results. The model field is optional. Screenshot import through this provider sends the selected image to Codex. [Codex authentication](https://developers.openai.com/codex/auth/) · [Codex non-interactive mode](https://developers.openai.com/codex/noninteractive/)

**Local via Qode.** Install your local LLM harness and put `qode` on `PATH`. Selecting Qode or opening its settings detects the loaded model and displays its weight key in the composer and model field. Clear a manual choice to follow the loaded model again. **Refresh models** rereads the inventory. **Load model** changes the shared Qode runtime, including the one used by other threads. Opening LeetCode Practice or selecting the provider does not start a model request.

```bash
./practice models
./practice load-model 'your-model-key'
./practice chat two-sum --provider qode --model 'your-model-key'
```

On each local send, LeetCode Practice resolves the active `programming-tutor` skill through `qode skills check` and gives Qode its current instructions. Edits to the winning skill take effect on the next local turn. If the default skill is unavailable, the app uses Qode's built-in tutor. An explicitly selected skill must be available. Run `qode skills list` to see your options.

Open the model picker beside the agent selector in the composer to change the Codex model, reasoning effort, or speed. The picker uses the models and choices advertised for your signed-in account and remembers your choices for each model. A change applies to the next Send in the same conversation. In terminal chat, use `/models` to list choices, `/model MODEL`, `/effort LEVEL`, and `/speed MODE`. For example, `./practice ask two-sum --provider codex --model gpt-6.2-sol --reasoning-effort low --speed fast "Give me a hint"` uses Fast when the account offers that combination.

In the same Codex settings, usage loads automatically and shows the percentage remaining in each account quota window, its reset time in your browser's timezone, and credit balances when available. It refreshes every 30 seconds while Codex settings are open in a visible tab, and immediately when you reopen them or return to the tab. **Refresh usage** fetches a new snapshot manually. A failed refresh keeps the previous reading and labels its age. Checking usage reads your signed-in account without starting a tutor turn. API-key logins do not expose ChatGPT subscription limits. [Codex account rate limits](https://learn.chatgpt.com/docs/app-server#6-rate-limits-chatgpt)

Selecting Codex or switching Codex models starts the handoff immediately, even with an empty draft. The app resumes the problem’s native Codex thread and adds any intervening text dialogue to its history. For a problem with only Qode history, it creates the Codex thread during the switch. For a new conversation, the first **Send** creates it. The app saves the thread ID in SQLite and reuses it across models, programming languages, the browser, the CLI and server restarts. If the native thread is missing, the next **Send** rebuilds from the shared transcript. An unused Codex client closes after 45 seconds. [Codex thread history](https://learn.chatgpt.com/docs/app-server#inject-items-into-a-thread)

Selecting Qode prepares a compact transcript and an index of older messages on this machine. Qode processes that context when you send. With either tutor, your unsent question stays in the composer. **Send** supplies the question, current solution and attachments, and starts the reply. The terminal commands `/provider` and `/model` also start preparation when you switch.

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

Each case checks the result through its problem's adapter. Bundled Python descriptors include `python_interface`, which records the upstream signatures, source, and adapter. It supports native object-method calls, nodes, mutations, and codec round trips. Other language interfaces use the existing return-value fixtures. The supplied cases run locally and success applies to those cases only.

Run `python3 scripts/match-python-interfaces.py` to compare the bundled Python interface metadata with its pinned sources. Adding `--write` updates descriptors and unimplemented starters and migrates implemented top-level functions while retaining their bodies and audited question prose. Existing class implementations are preserved. Run `python3 scripts/check-python-interfaces.py` to audit all 150 interfaces against every visible and internal fixture using bundled reference code in a disposable workspace. Optional problem slugs restrict the audit. Some pinned references retain optional guards for inputs outside the current question constraints; those inputs are excluded from saved tests.

## Verify this checkout

```bash
npm ci
python3 -m unittest discover -s tests -v
```

The suite checks actual language execution, failure paths, shared editor/browser files, and provider routing. Provider tests use stand-ins and can run while a local model is busy.

Run `npm run test:browser` for keyboard editing, formatting, and chat delivery tests in a disposable workspace. It uses installed Chrome, or the Chrome/Chromium executable set in `CHROME_PATH`.
