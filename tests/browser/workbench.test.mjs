import assert from "node:assert/strict";
import { spawn } from "node:child_process";
import { once } from "node:events";
import { after, before, test } from "node:test";
import { chromium } from "playwright-core";

let browser;
before(async () => {
  browser = await chromium.launch(process.env.CHROME_PATH
    ? { executablePath: process.env.CHROME_PATH } : { channel: "chrome" });
});
after(async () => { await browser?.close(); });

async function workbench(t, slugs = []) {
  const server = spawn("python3", ["-u", "tests/browser/workbench.py", ...slugs], { stdio: ["ignore", "pipe", "inherit"] });
  t.after(() => server.kill());
  const [output] = await once(server.stdout, "data");
  const url = "http://127.0.0.1:" + output.toString().trim();
  const ctx = await browser.newContext({ baseURL: url, permissions: ["clipboard-read", "clipboard-write"] });
  t.after(() => ctx.close());
  const page = await ctx.newPage();
  const errors = [];
  page.on("pageerror", e => errors.push(e.message));
  page.on("console", m => { if (/Content Security Policy/i.test(m.text())) errors.push(m.text()); });
  t.after(() => assert.deepEqual(errors, []));
  await page.route("**/api/codex-models", route => route.fulfill({ json: { models: [] } }));
  await page.route("**/api/codex-usage", route => route.fulfill({ json: { rateLimits: {}, checked_at: 1900000000 } }));
  await page.route(/^https?:\/\/(?!127\.0\.0\.1:)/, route => route.abort());
  await page.goto(url);
  await page.waitForFunction(() => document.getElementById("title").textContent === "Two Sum");
  return page;
}

async function replaceCode(page, text) {
  const editor = page.getByRole("textbox", { name: "Solution code" });
  await editor.focus();
  await page.keyboard.press("Control+a");
  await page.keyboard.press("Backspace");
  if (text) await page.keyboard.insertText(text);
}

const code = page => page.evaluate(() => solutionEditor.value);

test('examples and test details separate named arguments and retain real nested array values', async t => {
  const p = await workbench(t, ['group-anagrams', 'design-twitter']);
  const firstExample = p.locator('#examples .example').first().locator('code');
  assert.equal(await firstExample.nth(0).textContent(), 'nums = [4,11,2,6], target = 10');
  assert.equal(await firstExample.nth(1).textContent(), '[0,3]');
  assert.equal(await p.locator('#results .case-details pre').first().textContent(), 'nums = [4,11,2,6], target = 10');
  const snapshot = await (await p.request.get('/api/problem?slug=two-sum&language=python')).json();
  assert.deepEqual(snapshot.problem.cases[0].args, [[4, 11, 2, 6], 10]);
  await p.evaluate(() => openProblem('valid-anagram', 'python'));
  assert.equal(await firstExample.nth(0).textContent(), 's = "drawer", t = "reward"');
  assert.equal(await firstExample.nth(1).textContent(), 'true');
  await p.evaluate(() => openProblem('group-anagrams', 'python'));
  const words = await p.evaluate(() => JSON.stringify(state.problem.cases[0].args[0]));
  assert.equal(await firstExample.nth(0).textContent(), 'strs = ' + words);
  await p.selectOption('#language', 'javascript');
  await p.waitForFunction(() => state.language === 'javascript' && !state.busy);
  assert.equal(await firstExample.nth(0).textContent(), 'words = ' + words);
  await p.evaluate(() => openProblem('design-twitter', 'python'));
  const operations = await p.evaluate(() => JSON.stringify(state.problem.cases[0].args[0]));
  assert.equal(await firstExample.nth(0).textContent(), 'operations = ' + operations);
  assert.match(operations, /^\[\[/);
});

test('native Python interfaces appear in starters and problem panels, with fixture notes for special classes', async t => {
  const p = await workbench(t, ['design-twitter', 'clone-graph', 'surrounded-regions']);
  assert.match(await code(p), /^class Solution:\n    def twoSum\(self, nums: List\[int\], target: int\)/);
  assert.match(await p.locator('#signature').textContent(), /class Solution:/);
  await p.evaluate(() => openProblem('design-twitter', 'python'));
  assert.match(await code(p), /^class Twitter:/);
  assert.match(await p.locator('#signature').textContent(), /def postTweet\(self, userId: int, tweetId: int\)/);
  assert.match(await p.locator('#fixture-note').textContent(), /JSON fixtures/);
  assert.doesNotMatch(await p.locator('#statement').textContent(), /operation list/);
  await p.selectOption('#language', 'javascript');
  await p.waitForFunction(() => state.language === 'javascript' && !state.busy);
  assert.match(await code(p), /export function twitterFeeds/);
  assert.match(await p.locator('#signature').textContent(), /^twitterFeeds\(/);
  assert.equal(await p.locator('#fixture-note').isVisible(), false);
  await p.evaluate(() => openProblem('clone-graph', 'python'));
  assert.match(await code(p), /def cloneGraph\(self, node: Optional\['Node'\]\)/);
  assert.match(await p.locator('#fixture-note').textContent(), /adjacency rows/);
  await p.evaluate(() => openProblem('surrounded-regions', 'python'));
  assert.match(await code(p), /def solve\(self, board: List\[List\[str\]\]\) -> None:/);
  assert.match(await p.locator('#statement').textContent(), /in place/);
});

async function mockVoiceInput(page) {
  await page.addInitScript(() => {
    window.voiceSessions = [];
    window.SpeechRecognition = undefined;
    window.webkitSpeechRecognition = class {
      constructor() { window.voiceSessions.push(this); }
      start() {
        if (window.voiceStartError) throw Error('Microphone unavailable');
        this.onstart();
      }
      stop() { this.stopped = true; queueMicrotask(() => this.onend()); }
      abort() { this.aborted = true; queueMicrotask(() => this.onend()); }
      emit(rows) {
        const results = rows.map(([text, final]) => Object.assign([{transcript: text}], {isFinal: final}));
        this.onresult({results});
      }
    };
  });
  await page.reload();
  await page.waitForFunction(() => Boolean(state.problem && conversation));
}

test('voice input previews interim speech, inserts final text once and leaves sending to the user', async t => {
  const p = await workbench(t);
  await mockVoiceInput(p);
  let sends = 0;
  p.on('request', req => { if (req.url().endsWith('/api/ask')) sends++; });
  const q = p.locator('#question');
  await q.fill('Explain');
  await q.evaluate(input => input.setSelectionRange(input.value.length, input.value.length));
  await p.getByRole('button', {name: 'Start voice input', exact: true}).click();
  await p.evaluate(() => voiceSessions[0].emit([['hash maps', false]]));
  assert.equal(await q.inputValue(), 'Explain');
  assert.match(await p.locator('#voice-status').textContent(), /Listening: hash maps/);
  await p.evaluate(() => voiceSessions[0].emit([['hash maps', true]]));
  assert.equal(await q.inputValue(), 'Explain hash maps');
  await p.evaluate(() => voiceSessions[0].emit([['hash maps', true], ['and sets', false]]));
  assert.equal(await q.inputValue(), 'Explain hash maps');
  await p.evaluate(() => voiceSessions[0].emit([['hash maps', true], ['and sets', true]]));
  assert.equal(await q.inputValue(), 'Explain hash maps and sets');
  await p.getByRole('button', {name: 'Stop voice input', exact: true}).click();
  await p.getByRole('button', {name: 'Start voice input', exact: true}).waitFor();
  assert.equal(await p.evaluate(() => voiceSessions[0].stopped), true);
  assert.equal(sends, 0);
  await p.reload();
  await p.waitForFunction(() => document.getElementById('question').value === 'Explain hash maps and sets');
});

test('voice input handles permission and start failures, draft edits, size limits and exercise changes', async t => {
  const p = await workbench(t);
  await mockVoiceInput(p);
  const q = p.locator('#question');
  const start = () => p.getByRole('button', {name: 'Start voice input', exact: true}).click();
  await q.fill('Keep my draft');
  await start();
  await p.evaluate(() => voiceSessions.at(-1).onerror({error: 'not-allowed'}));
  assert.match(await p.locator('#voice-status').textContent(), /Microphone access denied/);
  assert.equal(await q.inputValue(), 'Keep my draft');
  await p.evaluate(() => { window.voiceStartError = true; });
  await start();
  assert.match(await p.locator('#voice-status').textContent(), /Could not start voice input/);
  await p.evaluate(() => { window.voiceStartError = false; });
  await start();
  await q.fill('Edited while listening');
  await p.evaluate(() => voiceSessions.at(-1).emit([['late result', true]]));
  assert.equal(await q.inputValue(), 'Edited while listening');
  assert.equal(await p.evaluate(() => voiceSessions.at(-1).aborted), true);
  await q.fill('a'.repeat(16000));
  await start();
  await p.evaluate(() => voiceSessions.at(-1).emit([['overflow', true]]));
  assert.equal((await q.inputValue()).length, 16000);
  assert.match(await p.locator('#voice-status').textContent(), /exceed 16,000/);
  await q.fill('Original exercise draft');
  await start();
  await p.locator('#next-problem').click();
  await p.waitForFunction(() => state.problem.slug === 'valid-anagram');
  await p.evaluate(() => voiceSessions.at(-1).emit([['wrong exercise', true]]));
  assert.equal(await q.inputValue(), '');
  assert.equal(await p.evaluate(() => voiceSessions.at(-1).aborted), true);
});

test('voice input is unavailable when the browser lacks speech recognition', async t => {
  const p = await workbench(t);
  await p.addInitScript(() => {
    window.SpeechRecognition = undefined;
    window.webkitSpeechRecognition = undefined;
  });
  await p.reload();
  const button = p.locator('#voice-input');
  assert.equal(await button.isDisabled(), true);
  assert.match(await button.getAttribute('aria-label'), /unavailable in this browser/);
});

test('voice input stops on Send and when the tab is hidden, and ignores late transcripts', async t => {
  const p = await workbench(t);
  await mockVoiceInput(p);
  await p.selectOption('#provider', 'qode');
  const q = p.locator('#question');
  const start = () => p.getByRole('button', {name: 'Start voice input', exact: true}).click();
  await q.fill('Give me a hint');
  await start();
  await p.locator('#ask').click();
  await p.waitForFunction(() => conversation?.messages.length === 2);
  assert.equal(await p.evaluate(() => voiceSessions.at(-1).aborted), true);
  await p.evaluate(() => voiceSessions.at(-1).emit([['late speech', true]]));
  assert.equal(await q.inputValue(), '');
  await start();
  await p.evaluate(() => {
    Object.defineProperty(document, 'hidden', {configurable: true, value: true});
    document.dispatchEvent(new Event('visibilitychange'));
    voiceSessions.at(-1).emit([['hidden speech', true]]);
  });
  assert.equal(await p.evaluate(() => voiceSessions.at(-1).aborted), true);
  assert.equal(await q.inputValue(), '');
});

test("pairs, selections, context-aware indentation and formatting are undoable in the solution editor", async t => {
  const p = await workbench(t);
  const k = p.keyboard;
  await replaceCode(p, "");
  for (const [opener, closer] of [["(", ")"], ["[", "]"], ["{", "}"], ['"', '"'], ["'", "'"]]) {
    await k.type(opener);
    assert.equal(await code(p), opener + closer);
    await k.press("Backspace");
    assert.equal(await code(p), "");
    await k.type(opener + closer);
    assert.equal(await code(p), opener + closer);
    await replaceCode(p, "");
  }
  await replaceCode(p, "score");
  await k.press("Control+a");
  await k.type("(");
  assert.equal(await code(p), "(score)");
  await replaceCode(p, "def f(x):");
  await k.press("Enter");
  assert.equal(await code(p), "def f(x):\n    ");
  await k.insertText("if x:");
  await k.press("Enter");
  await k.insertText("x += 1");
  await k.press("Enter");
  assert.ok((await code(p)).endsWith("        x += 1\n        "));
  await replaceCode(p, "    x = 1");
  await k.press("Enter");
  assert.equal(await code(p), "    x = 1\n    ");
  await replaceCode(p, "a = 1\nb = 2");
  await k.press("Control+a");
  await k.press("Tab");
  assert.equal(await code(p), "    a = 1\n    b = 2");
  await k.press("Shift+Tab");
  await k.press("Control+/");
  assert.equal(await code(p), "# a = 1\n# b = 2");
  await k.press("Control+/");
  assert.equal(await code(p), "a = 1\nb = 2");
  await replaceCode(p, "def f(a,b):\n return a+b");
  await k.press("Alt+Shift+f");
  await p.waitForFunction(() => solutionEditor.value === "def f(a, b):\n    return a + b\n");
  await k.press("Control+z");
  assert.equal(await code(p), "def f(a,b):\n return a+b");
  await k.press("Control+s");
  await p.waitForFunction(() => !state.busy && !dirty());
  assert.equal(await code(p), "def f(a, b):\n    return a + b\n");
  await replaceCode(p, "def unfinished(");
  await k.press("Control+s");
  await p.waitForFunction(() => document.querySelector("#notice").textContent.includes("Draft saved without formatting"));
  assert.equal(await code(p), "def unfinished(");
  await p.selectOption("#language", "javascript");
  await p.waitForFunction(() => !state.busy && state.language === "javascript");
  await replaceCode(p, "function f() ");
  await k.type("{");
  await k.press("Enter");
  assert.equal(await code(p), "function f() {\n  \n}");
  await k.insertText("const localAnswer = 5;");
  await k.press("Enter");
  await k.type("localAn");
  await k.press("Control+Space");
  await p.getByRole("option", { name: /localAnswer/ }).waitFor();
  await k.press("Tab");
  assert.ok((await code(p)).includes("\n  localAnswer\n}"));
});

test("local formatters handle all supported languages and reject incomplete syntax without saving", async t => {
  const p = await workbench(t);
  for (const [language, source, expected] of [
    ["python3", "def f(a,b):\n return a+b", "def f(a, b):\n    return a + b\n"],
    ["javascript", "const x={a:1}", "const x = { a: 1 };\n"],
    ["typescript", "const x:number=1", "const x: number = 1;\n"],
    ["java", "class Solution{int f(){return 4;}}", "class Solution {\n\n    int f() {\n        return 4;\n    }\n}\n"],
  ]) {
    const send = code => p.request.post("/api/format", { data: { language, code } });
    const good = await send(source);
    assert.equal(good.status(), 200);
    assert.equal((await good.json()).code, expected);
    assert.equal((await (await send(expected)).json()).code, expected);
    assert.equal((await send("def ?? {")).status(), 400);
  }
});

test("format preference persists, while the judge shortcuts keep the draft exactly as typed", async t => {
  const p = await workbench(t);
  const k = p.keyboard;
  await p.locator("#editor-options-toggle").click();
  await p.getByRole("checkbox", { name: "Format on Save" }).uncheck();
  await k.press("Escape");
  const source = "def twoSum(nums,target):\n for i,x in enumerate(nums):\n  for j in range(i):\n   if x+nums[j]==target: return [j,i]";
  await replaceCode(p, source);
  await k.press("Control+s");
  await p.waitForFunction(() => !state.busy && !dirty());
  assert.equal(await code(p), source);
  await p.reload();
  await p.waitForFunction(() => Boolean(state.problem));
  assert.equal(await p.locator("#format-on-save").isChecked(), false);
  await p.getByRole("textbox", { name: "Solution code" }).focus();
  await k.press("Control+'");
  await p.waitForFunction(() => !state.busy && state.results?.scope === "visible");
  await k.press("Control+Enter");
  await p.waitForFunction(() => !state.busy && state.results?.scope === "all");
  assert.equal(await p.evaluate(() => state.results.passed), true);
  assert.equal(await code(p), source);
});

test("format once and toggle Format on Save are independent editor shortcuts", async t => {
  const p = await workbench(t);
  const editor = p.getByRole("textbox", { name: "Solution code" });
  const setting = p.locator("#format-on-save");
  const status = p.locator("#save-state");
  const raw = "def f(a,b):\n return a+b";
  const formatted = "def f(a, b):\n    return a + b\n";
  await replaceCode(p, raw);
  await p.keyboard.press("Control+Alt+Shift+f");
  assert.equal(await setting.isChecked(), false);
  assert.match(await status.textContent(), /Format on Save off/);
  assert.equal(await code(p), raw);
  await editor.dispatchEvent("keydown", { key: "F", code: "KeyF", ctrlKey: true, altKey: true, shiftKey: true, repeat: true });
  assert.equal(await setting.isChecked(), false);

  await p.keyboard.press("Control+Alt+f");
  await p.waitForFunction(expected => !state.busy && solutionEditor.value === expected, formatted);
  assert.equal(await setting.isChecked(), false);
  assert.match(await status.textContent(), /Unsaved edits/);
  await p.keyboard.press("Control+z");
  assert.equal(await code(p), raw);
  await p.keyboard.press("Control+Alt+Shift+f");
  assert.equal(await setting.isChecked(), true);
  assert.match(await status.textContent(), /Format on Save on/);
  assert.equal(await code(p), raw);
  await p.keyboard.press("Control+s");
  await p.waitForFunction(() => !state.busy && !dirty());
  assert.equal(await code(p), formatted);
});

function latch() {
  let resolve;
  const promise = new Promise(done => { resolve = done; });
  return { promise, resolve };
}

test('autosave waits three seconds after the latest edit, writes the exact draft and keeps manual formatting available', async t => {
  const p = await workbench(t);
  const saves = [];
  p.on('request', req => { if (req.url().endsWith('/api/save')) saves.push(req.postDataJSON().code); });
  await replaceCode(p, 'def f(a,b):\n return a');
  await p.waitForTimeout(1200);
  await p.keyboard.insertText('+b');
  const raw = 'def f(a,b):\n return a+b';
  await p.waitForTimeout(2200);
  assert.deepEqual(saves, []);
  await p.waitForFunction(() => document.getElementById('save-state').textContent === 'Autosaved');
  assert.deepEqual(saves, [raw]);
  const onDisk = async () => (await (await p.request.get('/api/problem?slug=two-sum&language=python')).json()).code;
  assert.equal(await onDisk(), raw);
  await p.keyboard.press('Control+s');
  await p.waitForFunction(() => !state.busy && solutionEditor.value.includes('a + b'));
  assert.equal(await onDisk(), 'def f(a, b):\n    return a + b\n');
});

test('typing during autosave and switching before the next pause writes only to the original solution', async t => {
  const p = await workbench(t);
  const gate = latch(), writing = latch(), requests = [];
  await p.route('**/api/save', async route => {
    requests.push(route.request().postDataJSON());
    if (requests.length === 1) { writing.resolve(); await gate.promise; }
    await route.continue();
  });
  await replaceCode(p, '# first');
  await writing.promise;
  const editor = p.getByRole('textbox', {name: 'Solution code'});
  assert.equal(await editor.getAttribute('aria-readonly'), 'false');
  await p.keyboard.insertText(' and latest');
  await p.selectOption('#language', 'javascript');
  gate.resolve();
  await p.waitForFunction(() => state.language === 'javascript' && !state.busy);
  assert.deepEqual(requests.map(r => [r.language, r.code]), [['python', '# first'], ['python', '# first and latest']]);
  assert.notEqual(requests[0].revision, requests[1].revision);
  await p.selectOption('#language', 'python');
  await p.waitForFunction(() => state.language === 'python' && !state.busy);
  assert.equal(await code(p), '# first and latest');
});

test('an external edit pauses autosave and keeps the browser draft until an explicit reload', async t => {
  const p = await workbench(t);
  const {revision} = await (await p.request.get('/api/problem?slug=two-sum&language=python')).json();
  const external = '# changed in the IDE';
  assert.ok((await p.request.post('/api/save', {data:{slug:'two-sum',language:'python',code:external,revision}})).ok());
  await replaceCode(p, '# my browser draft');
  await p.waitForFunction(() => document.getElementById('save-state').textContent === 'Autosave paused');
  assert.match(await p.locator('#notice').textContent(), /file changed on disk/);
  await p.locator('#next-problem').click();
  await p.waitForFunction(() => !state.busy);
  assert.equal(await code(p), '# my browser draft');
  assert.equal(await p.evaluate(() => state.problem.slug), 'two-sum');
  p.once('dialog', dialog => dialog.accept());
  await p.locator('#reload').click();
  await p.waitForFunction(disk => !state.busy && solutionEditor.value === disk, external);
});

test('autosave recovers its revision after the acknowledgement is lost', async t => {
  const p = await workbench(t);
  let attempts = 0;
  await p.route('**/api/save', async route => {
    if (++attempts > 1) return route.continue();
    await route.fetch();
    await route.abort('failed');
  });
  await replaceCode(p, '# draft');
  const saved = () => p.waitForFunction(() => !autosave.writing && !dirty());
  await saved();
  assert.equal(attempts, 2);
  await p.keyboard.insertText(' two');
  await saved();
  assert.equal(attempts, 3);
  assert.equal((await (await p.request.get('/api/problem?slug=two-sum&language=python')).json()).code, '# draft two');
});

test('switching tutors or models prepares the saved problem before typing and only Send starts a turn', async t => {
  const p = await workbench(t);
  const prepares = [], localPrepares = [], asks = [];
  const options = {efforts:['xhigh'], speeds:['standard'], default_effort:'xhigh', default_speed:'standard'};
  await p.route('**/api/codex-models', r => r.fulfill({json:{default_model:'sol',models:[
    {id:'sol', label:'Sol', ...options}, {id:'astra', label:'Astra', ...options},
  ]}}));
  await p.route('**/api/codex-prepare', r => { prepares.push(r.request().postDataJSON()); return r.fulfill({json:{available:true}}); });
  await p.route('**/api/qode-prepare', r => { localPrepares.push(r.request().postDataJSON()); return r.fulfill({json:{available:true}}); });
  p.on('request', req => { if (req.url().endsWith('/api/ask')) asks.push(req.postDataJSON()); });
  await p.reload();
  await p.waitForFunction(() => conversation && document.querySelector('#tutor-model-name').textContent === 'Sol');
  assert.deepEqual(prepares, []);
  const q = p.locator('#question');
  const prepared = endpoint => p.waitForResponse(r => r.url().endsWith('/api/' + endpoint));
  await Promise.all([prepared('qode-prepare'), p.selectOption('#provider', 'qode')]);
  assert.deepEqual(localPrepares, [{slug:'two-sum',language:'python'}]);
  await Promise.all([prepared('codex-prepare'), p.selectOption('#provider', 'codex')]);
  assert.deepEqual(prepares, [{model:'sol',slug:'two-sum'}]);
  await p.locator('#tutor-settings-toggle').click();
  await Promise.all([prepared('codex-prepare'), p.selectOption('#codex-model', 'astra')]);
  assert.deepEqual(prepares[1], {model:'astra',slug:'two-sum'});
  assert.equal(await q.inputValue(), '');
  assert.deepEqual(asks, []);
  await p.locator('#tutor-settings-toggle').click();
  await q.pressSequentially('My first question');
  assert.equal(prepares.length, 2);
  await Promise.all([prepared('qode-prepare'), p.selectOption('#provider', 'qode')]);
  assert.equal(await q.inputValue(), 'My first question');
  await Promise.all([prepared('codex-prepare'), p.selectOption('#provider', 'codex')]);
  assert.equal(await q.inputValue(), 'My first question');
  assert.deepEqual(localPrepares.at(-1), {slug:'two-sum',language:'python'});
  assert.deepEqual(prepares.at(-1), {model:'astra',slug:'two-sum'});
  assert.deepEqual(asks, []);
  await q.press('Enter');
  await p.waitForFunction(() => conversation?.messages.length === 2);
  assert.deepEqual(asks.map(a => [a.model,a.reasoning_effort,a.speed,a.question]), [['astra','xhigh','standard','My first question']]);
});

test('Codex usage loads when settings open, refreshes limits and preserves readings on errors', async t => {
  const p = await workbench(t);
  let reads = 0, asks = 0, fail = false;
  p.on('request', request => { if (request.url().endsWith('/api/ask')) asks++; });
  await p.route('**/api/codex-usage', async route => {
    reads++;
    if (fail) return route.fulfill({status: 502, json: {error: 'Sign in with codex login to check usage.'}});
    const primary = {usedPercent: reads === 1 ? 25 : 100, windowDurationMins: 300, resetsAt: 2000000000};
    const bucket = {primary, secondary: {usedPercent: 32, windowDurationMins: 10080, resetsAt: null},
      credits: {balance: '42', unlimited: false}};
    const json = reads === 1
      ? {rateLimits: bucket, rateLimitsByLimitId: {codex: bucket,
        extra: {limitName: '<b>Other limit</b>', primary: {usedPercent: 10, windowDurationMins: 60}}}}
      : {rateLimits: bucket};
    return route.fulfill({json: {...json, checked_at: 1900000000}});
  });
  assert.equal(reads, 0);
  await p.locator('#tutor-settings-toggle').click();
  const details = p.locator('#codex-usage-details');
  await details.getByText('5-hour: 75% left', {exact: true}).waitFor();
  assert.equal(await details.getByRole('meter').count(), 3);
  assert.equal(await details.getByRole('meter').first().getAttribute('aria-label'), '5-hour: 75% left');
  assert.match(await details.textContent(), /Weekly: 68% left/);
  assert.match(await details.textContent(), /Resets /);
  assert.match(await details.textContent(), /Credits remaining: 42/);
  assert.equal(await details.locator('b').count(), 0);
  await p.getByRole('button', {name: 'Refresh usage', exact: true}).click();
  await details.getByText('5-hour: 0% left', {exact: true}).waitFor();
  assert.equal(reads, 2);
  fail = true;
  await p.getByRole('button', {name: 'Refresh usage', exact: true}).click();
  await p.waitForFunction(() => document.getElementById('codex-usage-status').textContent.includes('Showing previous reading'));
  assert.match(await p.locator('#codex-usage-status').textContent(), /Sign in with codex login/);
  assert.match(await details.textContent(), /5-hour: 0% left/);
  fail = false;
  await p.getByRole('button', {name: 'Refresh usage', exact: true}).click();
  await details.getByText('5-hour: 0% left', {exact: true}).waitFor();
  assert.equal(asks, 0);
});

test('Codex usage polls while visible, pauses for closed or hidden settings and avoids overlapping requests', async t => {
  const p = await workbench(t);
  await p.clock.install();
  let reads = 0, hold = false;
  const pending = latch();
  await p.route('**/api/codex-usage', async route => {
    reads++;
    if (hold) await pending.promise;
    await route.fulfill({json: {checked_at: 1900000000,
      rateLimits: {primary: {usedPercent: reads, windowDurationMins: 10080}}}});
  });
  const reading = count => p.waitForFunction(n =>
    document.getElementById('codex-usage-details').textContent.includes(`Weekly: ${100 - n}% left`), count);
  await p.locator('#tutor-settings-toggle').click();
  await reading(1);
  await p.clock.fastForward(30_000);
  await reading(2);
  await p.locator('#tutor-settings-toggle').click();
  await p.clock.fastForward(90_000);
  assert.equal(reads, 2);
  await p.locator('#tutor-settings-toggle').click();
  await reading(3);
  const visibility = hidden => p.evaluate(value => {
    Object.defineProperty(document, 'hidden', {configurable: true, value});
    document.dispatchEvent(new Event('visibilitychange'));
  }, hidden);
  await visibility(true);
  await p.clock.fastForward(90_000);
  assert.equal(reads, 3);
  await visibility(false);
  await reading(4);
  await p.selectOption('#provider', 'qode');
  await p.clock.fastForward(90_000);
  assert.equal(reads, 4);
  await p.route('**/api/codex-prepare', route => route.fulfill({json: {available: true}}));
  await p.selectOption('#provider', 'codex');
  await reading(5);
  hold = true;
  await p.clock.fastForward(30_000);
  await p.waitForFunction(() => document.getElementById('codex-usage-check').disabled);
  assert.equal(reads, 6);
  await p.clock.fastForward(90_000);
  await p.evaluate(() => window.dispatchEvent(new Event('focus')));
  assert.equal(reads, 6);
  hold = false;
  pending.resolve();
  await reading(6);
  await p.clock.fastForward(30_000);
  await reading(7);
});

test('one chat follows the problem across languages, navigation and reload', async t => {
  const p = await workbench(t);
  await p.selectOption('#provider', 'qode');
  const submitted = latch(), release = latch();
  await p.route('**/api/ask', async route => {
    submitted.resolve();
    await release.promise;
    await route.continue();
  }, {times: 1});
  const draft = p.locator('#question');
  await draft.fill('Explain lookup order.');
  await draft.press('Enter');
  await submitted.promise;
  await p.selectOption('#language', 'javascript');
  await p.waitForFunction(() => state.language === 'javascript');
  assert.match(await p.locator('#conversation').innerText(), /Explain lookup order/);
  release.resolve();
  await p.waitForFunction(() => conversation?.messages.length === 2 && !state.asking);
  await draft.fill('Show that in JavaScript.');
  await draft.press('Enter');
  await p.waitForFunction(() => conversation?.messages.length === 4 && !state.asking);
  await p.locator('#prev-problem:enabled, #next-problem:enabled').first().click();
  await p.waitForFunction(() => state.problem?.slug === 'valid-anagram' && conversation?.messages.length === 0);
  await p.locator('#prev-problem:enabled, #next-problem:enabled').first().click();
  await p.waitForFunction(() => state.problem?.slug === 'two-sum' && conversation?.messages.length === 4);
  await p.reload();
  await p.waitForFunction(() => conversation?.messages.length === 4);
  const labels = await p.locator('#conversation .turn-header').allTextContents();
  assert.match(labels[0], /Python/);
  assert.match(labels[2], /JavaScript/);
});

test("triple backticks switch the tutor draft to live code editing and preserve pasted solution text", async t => {
  const p = await workbench(t);
  const q = p.locator('#question');
  const source = 'def probe(x):\n    return x + 1';
  await p.selectOption('#provider', 'qode');
  await replaceCode(p, source);
  await p.keyboard.press('Control+a');
  await p.keyboard.press('Control+c');
  await q.fill('Can you trace this?');
  await q.press('Shift+Enter');
  await q.pressSequentially('```');
  await p.getByRole('button', { name: 'Finish block' }).waitFor();
  assert.equal(await q.getAttribute('enterkeyhint'), 'enter');
  await q.pressSequentially('python');
  await q.press('Enter');
  await q.press('Control+v');
  assert.equal(await p.locator('#pending-references .reference-chip').count(), 0);
  assert.equal(await p.locator('#draft-highlight .draft-code-body').textContent(), source);
  assert.equal(await p.locator('#draft-highlight .t-key').first().textContent(), 'def');
  await q.press('Enter');
  assert.ok((await q.inputValue()).endsWith('return x + 1\n    '));
  await p.keyboard.insertText('pass');
  const draft = await q.inputValue();
  assert.equal(await p.locator('.turn[data-role=user]').count(), 0);
  await p.reload();
  await p.waitForFunction(() => Boolean(state.problem));
  assert.equal(await q.inputValue(), draft);
  await p.getByRole('button', { name: 'Finish block' }).click();
  assert.equal(await q.inputValue(), draft + '\n```\n');
  assert.equal(await q.getAttribute('enterkeyhint'), 'send');
  await p.keyboard.insertText('Why?');
  await q.press('Enter');
  await p.waitForFunction(() => conversation?.messages.length === 2);
  const turn = p.locator('.turn[data-role=user]');
  assert.equal(await turn.locator('.chat-code pre code').textContent(), source + '\n    pass\n');
  assert.equal(await turn.locator('.chat-code .code-toolbar span').textContent(), 'python');
  assert.equal(await p.evaluate(() => conversation.messages[0].content), draft + '\n```\nWhy?');
  assert.equal(await q.inputValue(), '');
  assert.ok(await p.locator('#draft-highlight').isHidden());
});

test("inline ticks keep prose behavior and an explicit send closes only the unfinished block", async t => {
  const p = await workbench(t);
  const q = p.locator('#question');
  await p.selectOption('#provider', 'qode');
  await q.fill('Use ```inline``` here.');
  assert.ok(await p.locator('#draft-code-tools').isHidden());
  await q.press('Shift+Enter');
  await q.pressSequentially('```');
  await p.evaluate(() => navigator.clipboard.writeText('print(1)'));
  await q.press('Control+v');
  assert.ok((await q.inputValue()).endsWith('```\nprint(1)'));
  await q.press('Enter');
  await q.pressSequentially('```');
  await q.press('Enter');
  assert.equal(await q.getAttribute('enterkeyhint'), 'send');
  await q.pressSequentially('````js');
  await q.press('Enter');
  await p.keyboard.insertText('```\nconst answer = 42;');
  const draft = await q.inputValue();
  assert.equal(await p.locator('.turn[data-role=user]').count(), 0);
  await q.press('Control+Enter');
  await p.waitForFunction(() => conversation?.messages.length === 2);
  assert.equal(await p.evaluate(() => conversation.messages[0].content), draft + '\n````');
  const code = p.locator('.turn[data-role=user] .chat-code pre code');
  assert.deepEqual(await code.allTextContents(), ['print(1)\n', '```\nconst answer = 42;\n']);
  const fullLength = '```\n' + 'x'.repeat(15996);
  await q.fill(fullLength);
  await p.getByRole('button', { name: 'Send', exact: true }).click();
  await p.waitForFunction(() => conversation?.messages.length === 4);
  assert.equal(await p.evaluate(() => conversation.messages[2].content), fullLength);
});

test("the outgoing question appears before model discovery and a new draft survives a slow answer", async t => {
  const p = await workbench(t);
  const discover = latch(), reply = latch(), asked = latch();
  await p.route("**/api/models", async route => { await discover.promise; await route.continue(); });
  let requests = 0;
  await p.route("**/api/ask", async route => {
    requests++;
    asked.resolve();
    await reply.promise;
    await route.continue();
  });
  await p.selectOption("#provider", "qode");
  await replaceCode(p, "first\nsecond");
  await p.keyboard.press("Control+a");
  await p.keyboard.press("Control+c");
  const q = p.locator("#question");
  await q.focus();
  await p.keyboard.press("Control+v");
  await p.locator("#pending-references .reference-chip").waitFor();
  await q.fill("Part one");
  await q.press("Shift+Enter");
  await p.keyboard.insertText("Part two");
  assert.equal(await q.inputValue(), "Part one\nPart two");
  await q.dispatchEvent("keydown", { key: "Enter", isComposing: true, bubbles: true });
  assert.equal(await p.locator(".turn[data-role=user]").count(), 0);
  await q.press("Enter");
  const sent = p.locator(".turn[data-role=user]");
  await sent.waitFor();
  const indicator = p.locator(".live-header");
  await indicator.waitFor();
  assert.equal(await indicator.locator(".live-author").textContent(), "Qode");
  assert.ok(await indicator.locator("[role=timer]").isVisible());
  const statusBox = await indicator.boundingBox();
  const composer = await p.locator(".composer-box").boundingBox();
  assert.ok(statusBox.height < 30);
  assert.ok(composer.y - statusBox.y - statusBox.height < 45);
  assert.match(await sent.textContent(), /Part one/);
  assert.equal(await sent.locator(".reference-chip").count(), 1);
  assert.equal(await q.inputValue(), "");
  assert.equal(await p.locator("#pending-references .reference-chip").count(), 0);
  assert.equal(requests, 0);
  await q.fill("Another idea");
  await q.press("Enter");
  discover.resolve();
  await asked.promise;
  reply.resolve();
  await p.getByRole("button", { name: "Copy reply as Markdown" }).waitFor();
  assert.equal(requests, 1);
  assert.equal(await sent.count(), 1);
  assert.equal(await q.inputValue(), "Another idea");
  await p.getByRole("button", { name: "Copy reply as Markdown" }).click();
  assert.equal(await p.evaluate(() => navigator.clipboard.readText()), "Keep a set.");
  assert.equal(await p.locator('.turn[data-role=assistant] .message-actions button svg').count(), 3);
  await p.evaluate(() => {
    window.SpeechSynthesisUtterance = class { constructor(text) { this.text = text; } };
    speechSynthesis.getVoices = () => [{ lang: "en-US", localService: true }];
    speechSynthesis.speak = utterance => { window.spokenReply = utterance.text; };
    speechSynthesis.cancel = () => { window.spokenReply = ""; };
  });
  await p.getByRole("button", { name: "Read reply aloud" }).click();
  assert.equal(await p.evaluate(() => window.spokenReply.trim()), "Keep a set.");
  await p.getByRole("button", { name: "Stop reading" }).click();
  assert.equal(await p.evaluate(() => window.spokenReply), "");
  await p.locator('.turn[data-role=assistant] button[aria-label^="Quote"]').click();
  assert.match(await q.inputValue(), /^Another idea[\s\S]+> Keep a set\./);
  await sent.getByRole("button", { name: "Add this question and its attachments to your draft" }).click();
  assert.ok((await q.inputValue()).includes("Part two"));
  assert.equal(await p.locator("#pending-references .reference-chip").count(), 1);
});

test("a failed send restores the question or offers recovery alongside a newer draft", async t => {
  const p = await workbench(t);
  await p.selectOption("#provider", "qode");
  const q = p.locator("#question");
  let wait = Promise.resolve();
  await p.route("**/api/ask", async route => {
    await wait;
    await route.fulfill({ status: 502, json: { error: "Provider unavailable" } });
  });
  await q.fill("Help with this case");
  await q.press("Control+Enter");
  await p.waitForFunction(() => !state.asking && document.querySelector("#ask-status").textContent === "Provider unavailable");
  assert.equal(await q.inputValue(), "Help with this case");
  const gate = latch();
  wait = gate.promise;
  await q.press("Enter");
  await q.fill("My next idea");
  gate.resolve();
  await p.waitForFunction(() => !state.asking);
  assert.equal(await q.inputValue(), "My next idea");
  await p.getByText("Delivery unconfirmed").waitFor();
  await p.reload();
  await p.getByText("Delivery unconfirmed").waitFor();
  await p.getByRole("button", { name: "Add this question and its attachments to your draft" }).click();
  assert.ok((await q.inputValue()).includes("My next idea\n\nHelp with this case"));
  assert.equal(await p.getByText("Delivery unconfirmed").count(), 0);
});

test("a lost stream acknowledgment reconciles the saved reply without duplicating the question", async t => {
  const p = await workbench(t);
  await p.selectOption("#provider", "qode");
  await p.route("**/api/ask", async route => {
    await route.fetch(); // SQLite commits, but the browser loses the final NDJSON frame.
    await route.fulfill({ contentType: "application/x-ndjson", body: '{"type":"status","text":"Working"}\n' });
  });
  const q = p.locator("#question");
  await q.fill("Where can I start?");
  await q.press("Enter");
  await p.waitForFunction(() => !state.asking && conversation?.messages.length === 2);
  assert.equal(await q.inputValue(), "");
  assert.equal(await p.locator('.turn[data-role=user]').count(), 1);
  assert.equal(await p.locator("#ask-status").textContent(), "");
  await p.reload();
  await p.waitForFunction(() => conversation?.messages.length === 2);
  assert.equal(await p.getByText("Delivery unconfirmed").count(), 0);
});

test("generated cases preview both fields, promote an edge case once, and leave the solution draft intact", async t => {
  const p = await workbench(t);
  const originalCount = await p.evaluate(() => state.problem.cases.length);
  const originalTotal = await p.locator("#test-summary").textContent();
  const draft = "def twoSum(nums, target):\n    return []";
  await replaceCode(p, draft);
  await p.locator("#add-open").click();
  await p.locator("#generate-case").click();
  await p.waitForFunction(() => !!document.querySelector("#expected").value);
  const checkPair = async () => {
    const [nums, target] = JSON.parse(await p.locator("#case-args").inputValue());
    const [a, b] = JSON.parse(await p.locator("#expected").inputValue());
    assert.notEqual(a, b);
    assert.equal(nums[a] + nums[b], target);
  };
  await checkPair();
  await p.locator("#edge-case").click();
  await p.waitForFunction(() => document.querySelector("#case-preview").textContent.startsWith("Edge case"));
  await checkPair();
  const name = await p.locator("#case-preview").textContent();
  const args = JSON.parse(await p.locator("#case-args").inputValue());
  assert.equal(await p.evaluate(() => state.problem.cases.length), originalCount);
  await p.locator("#save-case").click();
  await p.waitForFunction(() => !document.querySelector("#case-dialog").open);
  assert.equal(await code(p), draft);
  assert.equal(await p.evaluate(() => state.problem.cases.length), originalCount + 1);
  assert.equal(await p.locator("#test-summary").textContent().then(text => text.split(" (")[0]), originalTotal.split(" (")[0]);
  assert.deepEqual(await p.evaluate(() => state.problem.cases.at(-1).args), args);
  assert.equal(await p.evaluate(() => state.problem.cases.at(-1).name), name);
  await p.locator("#add-open").click();
  await p.locator("#generate-case").click();
  await p.waitForFunction(() => !!document.querySelector("#expected").value);
  await p.keyboard.press("Escape");
  assert.equal(await p.evaluate(() => state.problem.cases.length), originalCount + 1);
});

test("independent tabs split and stack by pointer or keyboard and keep their sizes, content and layout", async t => {
  const p = await workbench(t);
  const tab = id => p.locator("#" + id + "-tab");
  const body = id => p.locator('[data-panel="' + id + '"]');
  const tabsWith = id => tab(id).locator("..").getByRole("tab").allTextContents();
  const active = id => tab(id).getAttribute("aria-selected");
  assert.deepEqual(await tabsWith("problem"), ["Problem", "Solutions", "Video"]);
  assert.deepEqual(await tabsWith("tests"), ["Tests", "Scratchpad"]);
  for (const width of [1100, 390]) {
    await p.setViewportSize({width, height: 850});
    let first;
    for (const id of ["problem", "solutions", "video", "problem"]) {
      await tab(id).click();
      const header = await body(id).locator(".section-bar").boundingBox();
      first ??= header;
      assert.ok(Math.abs(header.height - first.height) < 1, id + " header height");
      assert.ok(Math.abs(header.y - first.y) < 1, id + " header position");
    }
  }
  await p.setViewportSize({width: 1300, height: 900});
  await tab("solutions").click();
  await p.locator("#reference-list summary").first().click();
  assert.ok((await p.locator("#reference-list pre code").first().textContent()).includes("def twoSum"));
  await p.selectOption("#reference-language","java");
  assert.match(await p.locator("#reference-list pre code").first().textContent(), /class Solution/);
  await tab("scratch").click();
  await p.locator("#scratch").fill("[[1,2],3]");
  await tab("scratch").focus();
  await p.keyboard.press("Shift+F10");
  await p.selectOption("#dock-target", "solution");
  await p.selectOption("#dock-side", "tab");
  await p.locator('#dock-form [type="submit"]').click();
  assert.equal(await active("scratch"), "true");
  assert.deepEqual(await tabsWith("tests"), ["Tests"]);
  assert.deepEqual(await tabsWith("scratch"), ["Solution", "Scratchpad"]);
  assert.equal(await p.locator("#scratch").inputValue(), "[[1,2],3]");
  await tab("solution").click();
  const scratch = await tab("scratch").boundingBox();
  const target = await body("tests").boundingBox();
  await p.mouse.move(scratch.x + scratch.width / 2, scratch.y + scratch.height / 2);
  await p.mouse.down();
  await p.mouse.move(target.x + target.width / 2, target.y + target.height / 2, {steps: 14});
  await p.mouse.up();
  assert.deepEqual(await tabsWith("scratch"), ["Tests", "Scratchpad"]);
  assert.deepEqual(await tabsWith("solution"), ["Solution"]);
  await p.reload();
  await p.waitForFunction(() => Boolean(state.problem));
  assert.equal(await active("scratch"), "true");
  await tab("scratch").focus();
  await p.keyboard.press("Shift+F10");
  await p.selectOption("#dock-target", "tests");
  await p.selectOption("#dock-side", "right");
  await p.locator('#dock-form [type="submit"]').click();
  assert.deepEqual(await tabsWith("scratch"), ["Scratchpad"]);
  assert.equal(await body("tests").isVisible(), true);
});

test("a full pass is immediately available to read in Solutions and survives a later failed run", async t => {
  const p = await workbench(t);
  const source = "def twoSum(nums, target):\n    seen = {}\n    for i,n in enumerate(nums):\n        if target-n in seen: return [seen[target-n],i]\n        seen[n]=i";
  await p.locator("#solutions-tab").click();
  await p.locator("#passing-history > summary").click();
  await p.getByText("Your first full-suite pass will appear here.").waitFor();
  await replaceCode(p, source);
  await p.keyboard.press("Control+'");
  await p.waitForFunction(() => !state.busy && state.results?.passed);
  assert.equal(await p.locator("#passing-versions details").count(), 0);
  await p.keyboard.press("Control+Enter");
  await p.waitForFunction(() => Boolean(state.results?.history_entry));
  await p.locator("#passing-versions summary").click();
  assert.equal(await p.locator("#passing-versions pre").textContent(), source);
  await replaceCode(p, "def twoSum(nums, target): return []");
  await p.keyboard.press("Control+Enter");
  await p.waitForFunction(() => !state.busy && state.results?.passed === false);
  await p.reload();
  await p.waitForFunction(() => Boolean(state.problem));
  await p.locator("#passing-history > summary").click();
  await p.locator("#passing-versions summary").click();
  assert.equal(await p.locator("#passing-versions details").count(), 1);
  assert.equal(await p.locator("#passing-versions pre").textContent(), source);
});
