'use strict';

const $ = (id) => document.getElementById(id);
const appName = document.title;
const storage = {
  get(key, fallback) {
    try {
      return JSON.parse(localStorage.getItem('algo-study:' + key)) ?? fallback;
    } catch {
      return fallback;
    }
  },
  set(key, value) {
    try {
      localStorage.setItem('algo-study:' + key, JSON.stringify(value));
    } catch {
      /* Storage may be disabled in private browsing. */
    }
  },
};
const state = {
  problems: [],
  problem: null,
  language: 'python',
  saved: '',
  revision: null,
  busy: false,
  results: null,
  references: null,
  internalCaseCount: 0,
  asking: false,
  formatStatus: '',
};
const flightQueue = createFlightQueue();
const passingSolutions = createPassingSolutions();
const languages = ['python', 'javascript', 'typescript', 'java'];
const questionLimit = 16000;
const template = {
  slug: 'sum-pair',
  title: 'Sum a Pair',
  difficulty: 'Easy',
  tags: ['Arithmetic'],
  statement: 'Return the sum of two integers.',
  entrypoint: 'sumPair',
  parameters: [
    { name: 'a', type: 'int' },
    { name: 'b', type: 'int' },
  ],
  returns: 'int',
  cases: [{ args: [2, 3], expected: 5 }],
};

function element(tag, content, className) {
  const node = document.createElement(tag);
  if (content !== undefined) node.textContent = content;
  if (className) node.className = className;
  return node;
}

async function api(path, data) {
  const options =
    data === undefined
      ? {}
      : {
          method: 'POST',
          headers: { 'Content-Type': 'application/json' },
          body: JSON.stringify(data),
        };
  const response = await fetch('/api/' + path, options);
  const json = await response.json();
  if (!response.ok) {
    const error = Error(json.error || 'Request failed (' + response.status + ')');
    error.status = response.status;
    throw error;
  }
  return json;
}

function notice(message = '') {
  $('notice').textContent = message;
  $('notice').hidden = !message;
}

function showDialog(id) {
  const dialog = $(id);
  const error = dialog.querySelector('.error');
  if (error) error.textContent = '';
  if (!dialog.open) dialog.showModal();
}

function handle(button, handler, errorElement) {
  $(button).addEventListener('click', async (event) => {
    const control = event.currentTarget;
    control.disabled = true;
    try {
      await handler();
    } catch (e) {
      if (errorElement) errorElement.textContent = e.message;
      else notice(e.message);
    } finally {
      control.disabled = false;
      refreshControls();
    }
  });
}

const solutionEditor = createSolutionEditor($('code'), () => {
  state.formatStatus = '';
  autosave.edited();
  if (state.results) {
    state.results = null;
    renderResults();
  }
  refreshControls();
}, (line, column) => {
  $('cursor').textContent = 'Ln ' + line + ', Col ' + column;
}, () => $('reload').focus());
const dirty = () => Boolean(state.problem) && solutionEditor.value !== state.saved;
const identity = () => ({ slug: state.problem.slug, language: state.language });
const prettify = (value) => JSON.stringify(value, null, 2);
function formatArguments(args) {
  const problem = state.problem;
  const native = state.language === 'python' ? problem.python_interface : null;
  const direct = native && ['call', 'mutate', 'character-grid', 'intervals', 'list-array'].includes(native.adapter);
  const names = direct && native.argument_names?.length === problem.parameters.length
    ? native.argument_names : problem.parameters.map(parameter => parameter.name);
  return args.map((value, index) => names[index] + ' = ' + JSON.stringify(value)).join(', ');
}
const currentCode = () => ({ ...identity(), revision: state.revision, code: solutionEditor.value });
const autosave = createSolutionAutosave();

function refreshControls() {
  const disabled = !state.problem || state.busy;
  for (const id of ['run', 'run-cases', 'reload', 'format', 'evaluate', 'add-open', 'problem-completed']) $(id).disabled = disabled;
  $('save').disabled = disabled || (!dirty() && !(autosave.lastWasAutomatic && $('format-on-save').checked));
  const sequence = flightQueue.navigation();
  const index = sequence.findIndex((item) => item.slug === state.problem?.slug);
  $('prev-problem').disabled = disabled || index <= 0;
  $('next-problem').disabled = disabled || index < 0 || index + 1 >= sequence.length;
  $('problem-position').textContent = index < 0 ? '' : (flightQueue.active ? 'Queue ' : '') + (index + 1) + ' / ' + sequence.length;
  $('problem-star').disabled = disabled || flightQueue.pending(state.problem?.slug);
  $('library-open').disabled = state.busy;
  $('import-open').disabled = state.busy;
  $('language').disabled = state.busy;
  solutionEditor.setReadOnly(disabled);
  $('save-state').textContent = state.problem ? [autosave.status(), state.formatStatus].filter(Boolean).join(' · ') : '';
  $('ask').disabled = Boolean(state.asking) || disabled || TutorReferences.uploading(tutorKey()) ||
    !($('question').value.trim() || TutorReferences.get(tutorKey()).length);
  for (const id of ['clear-current', 'clear-previous']) $(id).disabled = Boolean(state.asking) || !state.problem;
}

async function exclusive(operation) {
  if (state.busy) return;
  state.busy = true;
  notice();
  refreshControls();
  try {
    await autosave.pause();
    return await operation();
  } finally {
    state.busy = false;
    autosave.schedule();
    refreshControls();
  }
}

function highlightCode(code) {
  const tokens =
    /(#.*|\/\/.*|\/\*[\s\S]*?\*\/)|("(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*'|\x60(?:\\.|[^\x60\\])*\x60)|\b(\d+(?:\.\d+)?)\b|\b(def|class|public|private|static|void|int|long|double|boolean|String|if|elif|else|for|while|return|from|import|in|and|or|not|None|True|False|raise|pass|function|export|const|let|var|new|throw|try|catch|except|break|continue|null|false|true|async|await|type|interface|number|string)\b|\b([A-Za-z_]\w*)(?=\s*\()/g;
  const fragment = document.createDocumentFragment();
  let end = 0;
  for (const m of code.matchAll(tokens)) {
    fragment.append(code.slice(end, m.index));
    const kind = ['note', 'str', 'num', 'key', 'fn'][m.slice(1).findIndex(Boolean)];
    fragment.append(element('span', m[0], 't-' + kind));
    end = m.index + m[0].length;
  }
  fragment.append(code.slice(end));
  return fragment;
}

function renderProblem() {
  const p = state.problem;
  const catalog = state.problems.find((item) => item.slug === p.slug);
  $('problem-completed').checked = Boolean(catalog?.completed);
  flightQueue.refreshCurrentStar();
  const title = catalog?.title || p.title;
  document.title = title + ' | ' + appName;
  $('title').textContent = title;
  $('difficulty').textContent = p.difficulty;
  $('difficulty').dataset.level = String(p.difficulty).toLowerCase();
  $('topic').textContent = catalog?.topic || p.tags.join(' · ');
  const source = $('problem-source');
  source.hidden = !catalog?.url;
  if (catalog?.url) source.href = catalog.url;
  else source.removeAttribute('href');
  const python = state.language === 'python' ? p.python_interface : null;
  $('statement').replaceChildren(markdown(python?.statement || p.statement));
  $('signature').textContent = python
    ? ['class ' + python.class + ':', ...python.methods.map(method => '    ' + method)].join('\n')
    : p.entrypoint + '(' + p.parameters.map((v) => v.name + ': ' + v.type).join(', ') + ') → ' + p.returns;
  $('fixture-note').textContent = python?.fixture_note || '';
  $('fixture-note').hidden = !python?.fixture_note;
  $('signature-block').hidden = false;
  $('examples').replaceChildren();
  for (const c of p.cases.slice(0, 2)) {
    const box = element('div', undefined, 'example');
    for (const [label, value] of [
      ['Input', formatArguments(c.args)],
      ['Output', JSON.stringify(c.expected)],
    ]) {
      const row = element('div');
      row.append(element('span', label), element('code', value));
      box.append(row);
    }
    $('examples').append(box);
  }
  $('examples-block').hidden = !p.cases.length;
  const pack = state.references;
  walkthroughPlayer.select(p.slug, title, pack?.video);
  renderSolutions(pack, title);
  renderResults();
}

function renderSolutions(pack, title) {
  const selection = pack?.selections;
  $('solutions-title').textContent = title;
  const native = state.problem?.python_interface;
  const interfaceNote = $('reference-language').value === 'python' && native ? native.fixture_note : pack?.local_note;
  $('solutions-note').textContent = selection ? interfaceNote || '' : 'This exercise has no bundled solutions.';
  $('solutions-note').hidden = !$('solutions-note').textContent;
  $('reference-language').hidden = !selection;
  const list = $('reference-list');
  list.replaceChildren();
  const language = $('reference-language').value;
  for (const method of selection?.methods || []) {
    const details = element('details');
    const fromVideo = language === 'python' && method.walkthrough;
    details.append(element('summary', method.name + (fromVideo ? ' · Walkthrough' : '')));
    const body = element('div', undefined, 'prose');
    body.append(markdown(method.idea), markdown(method.complexity));
    const note = fromVideo ? selection.walkthrough.note : method.adaptation;
    if (note) body.append(element('small', note, 'muted'));
    const pre = element('pre'), snippet = element('code');
    snippet.append(highlightCode(fromVideo ? selection.walkthrough.python : method.code[language]));
    pre.append(snippet);
    const source = element('a', fromVideo ? 'NeetCode walkthrough source' : 'NeetCode editorial');
    source.href = fromVideo ? selection.walkthrough.source : method.source;
    source.target = '_blank';
    source.rel = 'noopener noreferrer';
    body.append(pre, source);
    details.append(body);
    list.append(details);
  }
  const walkthrough = selection?.walkthrough;
  $('walkthrough-code').hidden = $('show-walkthrough-code').hidden = !walkthrough;
  $('video-code-source').textContent = walkthrough?.python || '';
  $('video-code-note').textContent = walkthrough?.note || '';
  $('video-code-note').hidden = !walkthrough?.note;
  if (walkthrough) $('video-code-link').href = walkthrough.source;
  else $('video-code-link').removeAttribute('href');
}
$('reference-language').value = storage.get('reference-language', 'python');
$('reference-language').onchange = () => {
  storage.set('reference-language', $('reference-language').value);
  renderSolutions(state.references, $('solutions-title').textContent);
};
$('show-walkthrough-code').onclick = () => {
  StudyLayout.activate('video');
  $('walkthrough-code').open = true;
  $('walkthrough-code').querySelector('summary').focus();
};

function renderResults() {
  const rows = state.results?.results || [];
  const examples = state.problem.cases;
  const cases = [...examples, ...rows.slice(examples.length)];
  const visibleOnly = state.results?.scope === 'visible';
  const total = examples.length + (visibleOnly ? 0 : state.internalCaseCount);
  $('test-summary').textContent = state.results
    ? rows.filter((r) => r.passed).length + ' of ' + total + (visibleOnly ? ' visible cases passed' : ' passed') + (state.results.history_entry ? ' · Saved to history' : '')
    : total + ' test ' + (total === 1 ? 'case' : 'cases') +
      (state.internalCaseCount ? ' (' + state.internalCaseCount + ' internal)' : '');
  $('results').replaceChildren();
  if (state.results?.error) $('results').append(element('pre', state.results.error, 'signature fail'));
  cases.forEach((c, i) => {
    const result = rows[i];
    const details = element('details');
    const summary = element('summary', c.name || 'Case ' + (i + 1));
    summary.append(
      element(
        'span',
        result ? (result.passed ? 'Passed' : 'Failed') : 'Ready',
        'case-state ' + (result ? (result.passed ? 'pass' : 'fail') : '')
      )
    );
    const body = element('div', undefined, 'case-details');
    body.append(element('label', 'Arguments'), element('pre', formatArguments(c.args)));
    const pairs = [
      ['Expected', c.expected],
    ];
    if (result && Object.hasOwn(result, 'actual')) pairs.push(['Actual', result.actual]);
    for (const [label, value] of pairs)
      body.append(element('label', label), element('pre', prettify(value)));
    if (result?.error) body.append(element('pre', result.error, 'fail'));
    if (result?.output) body.append(element('label', 'Program output'), element('pre', result.output));
    details.open = Boolean(result && !result.passed && !rows.slice(0, i).some((r) => !r.passed));
    details.append(summary, body);
    $('results').append(details);
  });
}

async function openProblem(slug, language, inQueue = flightQueue.active, {discard = false} = {}) {
  await exclusive(async () => {
    voiceInput.cancel();
    if (dirty() && !discard) await save();
    const data = await api('problem?' + new URLSearchParams({ slug, language }));
    state.problem = data.problem;
    flightQueue.setActive(inQueue && flightQueue.has(slug));
    offlineHints.select(slug, data.hints);
    $('walkthrough-code').open = false;
    passingSolutions.select(slug);
    state.references = data.references;
    state.internalCaseCount = data.internal_case_count || 0;
    state.language = language;
    state.revision = data.revision;
    state.saved = data.code;
    autosave.accepted();
    state.results = null;
    storage.set('selection', { slug, language });
    $('language').value = language;
    state.formatStatus = '';
    solutionEditor.open(data.code, language);
    $('filepath').textContent = data.path;
    $('scratch').value = JSON.stringify(data.problem.cases[0]?.args ?? []);
    $('scratch-history').replaceChildren();
    renderProblem();
    $('tutor-context').textContent =
      $('title').textContent + ' · ' + $('language').selectedOptions[0].textContent;
    openConversation();
  });
}

async function library() {
  await flightQueue.settled();
  const data = await api('problems');
  state.problems = data.problems;
  flightQueue.load(data.flight_queue || []);
  const warnings = data.warnings || [];
  $('library-errors').textContent = warnings.join('\n');
  $('library-errors').hidden = !warnings.length;
}
const collapsedTopics = new Set(storage.get('collapsed-topics', []));
function updateTopicToggle() {
  const topics = [...$('problem-list').querySelectorAll('details')];
  $('toggle-topics').hidden = !topics.length;
  $('toggle-topics').textContent = topics.some(topic => topic.open) ? 'Collapse all' : 'Expand all';
}
$('toggle-topics').onclick = () => {
  const topics = [...$('problem-list').querySelectorAll('details')];
  const expand = !topics.some(topic => topic.open);
  for (const topic of topics) topic.open = expand;
  updateTopicToggle();
};

function libraryRow(problem, inQueue = false) {
  const button = element('button', undefined, 'library-problem');
  const done = Boolean(problem.completed);
  const status = element('span', done ? '✓' : '', 'completion-mark');
  status.dataset.done = String(done);
  status.title = done ? 'Completed' : 'Remaining';
  status.setAttribute('aria-hidden', 'true');
  const difficulty = element('small', problem.difficulty, 'difficulty');
  difficulty.dataset.level = problem.difficulty.toLowerCase();
  button.append(status, element('span', problem.title), difficulty);
  button.setAttribute('aria-label', [problem.title, status.title, problem.difficulty].join(', '));
  button.setAttribute('aria-current', String(problem.slug === state.problem?.slug));
  button.onclick = async () => {
    if (state.busy) return;
    try {
      if (problem.slug !== state.problem?.slug) await openProblem(problem.slug, state.language, inQueue);
      else {
        flightQueue.setActive(inQueue);
        refreshControls();
      }
      $('library').close();
    } catch (error) {
      $('library').close();
      notice(error.message);
    }
  };
  const row = element('div', undefined, 'library-row');
  row.append(button, flightQueue.starButton(problem));
  return row;
}

function renderLibrary() {
  if (flightQueue.showing) {
    flightQueue.render();
    return;
  }
  const filter = $('filter').value.trim().toLowerCase();
  const scope = $('completion-filter').value;
  const filtered = Boolean(filter || scope !== 'all');
  const count = state.problems.filter(p => p.completed).length;
  $('completed-count').textContent = count + ' of ' + state.problems.length + ' completed';
  $('completed-meter').max = state.problems.length || 1;
  $('completed-meter').value = count;
  const groups = new Map();
  for (const problem of state.problems) {
    const name = problem.topic || 'My problems';
    if (!groups.has(name)) groups.set(name, []);
    groups.get(name).push(problem);
  }
  const list = $('problem-list');
  list.replaceChildren();
  list.scrollTop = 0;
  for (const [name, problems] of groups) {
    const matches = problems.filter(p => (scope === 'all' || (scope === 'completed') === Boolean(p.completed)) &&
      [p.title, p.slug, p.difficulty, name, ...p.tags].join(' ').toLowerCase().includes(filter));
    if (!matches.length) continue;
    const details = element('details', undefined, 'library-topic');
    details.open = filtered || !collapsedTopics.has(name);
    const done = problems.filter(p => p.completed).length;
    const summary = element('summary');
    const progress = element('small', done + ' / ' + problems.length);
    progress.setAttribute('aria-label', done + ' of ' + problems.length + ' completed');
    if (done === problems.length) progress.className = 'topic-finished';
    summary.append(element('span', name), progress);
    details.append(summary, ...matches.map(problem => libraryRow(problem)));
    details.ontoggle = () => {
      if (!details.isConnected) return;
      if (!filtered) {
        if (details.open) collapsedTopics.delete(name);
        else collapsedTopics.add(name);
        storage.set('collapsed-topics', [...collapsedTopics]);
      }
      updateTopicToggle();
    };
    list.append(details);
  }
  if (!list.childElementCount) list.append(element('p', 'No matching problems.'));
  updateTopicToggle();
}
async function browse() {
  await library();
  if (state.problem) $('problem-completed').checked = Boolean(state.problems.find(p => p.slug === state.problem.slug)?.completed);
  $('filter').value = '';
  if (!$('library').open) $('library').showModal();
  flightQueue.show(flightQueue.active);
  (flightQueue.showing ? $('flight-queue-view') : $('filter')).focus();
}

$('completion-filter').addEventListener('change', renderLibrary);
handle('problem-completed', () => exclusive(async () => {
  const item = state.problems.find(p => p.slug === state.problem.slug);
  try {
    const saved = await api('completion', { slug: item.slug, completed: $('problem-completed').checked });
    item.completed = saved.completed;
  } finally {
    $('problem-completed').checked = Boolean(item.completed);
  }
}));

function saved(response, payload, automatic = false) {
  state.saved = payload.code;
  state.revision = response.revision;
  autosave.accepted(automatic);
}
async function formattedDraft(payload) {
  state.formatStatus = 'Formatting…';
  refreshControls();
  try {
    const result = await api('format', { language: payload.language, code: payload.code });
    return result.code;
  } finally {
    state.formatStatus = '';
  }
}

async function save(formatOnSave = false, automatic = false) {
  const payload = currentCode();
  let formatError;
  if (formatOnSave) {
    try {
      payload.code = await formattedDraft(payload);
    } catch (error) {
      // Learners must be able to save incomplete programs between attempts.
      formatError = error.message;
    }
  }
  try {
    const response = await api('save', payload).catch(error => {
      if (error.status) throw error;
      // Repeating the exact snapshot is idempotent if the server saved it before the connection dropped.
      return api('save', payload);
    });
    saved(response, payload, automatic);
  } catch (error) {
    autosave.failed(error);
    throw error;
  }
  if (formatError) notice('Draft saved without formatting. ' + formatError);
  else if (formatOnSave && solutionEditor.applyFormat(payload.code)) state.formatStatus = 'Formatted';
}

function parseField(id, label, arrayRequired = false) {
  let value;
  try {
    value = JSON.parse($(id).value);
  } catch {
    throw Error('Enter valid JSON for ' + label + '.');
  }
  if (arrayRequired && !Array.isArray(value)) throw Error(label + ' must be a JSON array.');
  return value;
}



handle('library-open', browse);
for (const [id, offset] of [
  ['prev-problem', -1],
  ['next-problem', 1],
]) {
  handle(id, async () => {
    const sequence = flightQueue.navigation();
    const index = sequence.findIndex((item) => item.slug === state.problem?.slug);
    const target = sequence[index + offset];
    if (target) await openProblem(target.slug, state.language);
  });
}
$('filter').oninput = renderLibrary;
$('language').onchange = async () => {
  const lang = $('language').value;
  if (state.problem) {
    try {
      await openProblem(state.problem.slug, lang);
    } catch (e) {
      notice(e.message);
    }
  }
  $('language').value = state.language;
};
handle('reload', async () => {
  if (!dirty() || window.confirm('Discard unsaved edits and reload this file from disk?')) {
    await openProblem(state.problem.slug, state.language, flightQueue.active, {discard: true});
  }
});
$('format-on-save').checked = storage.get('format-on-save', true);
$('format-on-save').onchange = event => {
  const enabled = event.target.checked;
  storage.set('format-on-save', enabled);
  state.formatStatus = 'Format on Save ' + (enabled ? 'on' : 'off');
  refreshControls();
};
handle('save', () => exclusive(() => save($('format-on-save').checked)));
handle('format', () => exclusive(async () => {
  const code = await formattedDraft(currentCode());
  state.formatStatus = solutionEditor.applyFormat(code) ? 'Formatted' : 'Already formatted';
  if (document.activeElement === document.body || document.activeElement === $('format')) solutionEditor.focus();
}));
function runTests(visibleOnly = false) {
  return exclusive(async () => {
    StudyLayout.activate('tests');
    $('test-summary').textContent = 'Running tests…';
    const payload = currentCode();
    if (visibleOnly) payload.cases = state.problem.cases;
    try {
      state.results = { ...await api('run', payload), scope: visibleOnly ? 'visible' : 'all' };
      saved(state.results, payload);
      if (state.results.history_entry) passingSolutions.refresh();
      if (state.results.history_error) notice('Tests passed. Could not archive this version. ' + state.results.history_error);
    } finally {
      renderResults();
    }
  });
}
handle('run', () => runTests());
handle('run-cases', () => runTests(true));
handle('evaluate', () =>
  exclusive(async () => {
    const args = parseField('scratch', 'Arguments', true);
    const payload = { ...currentCode(), args };
    const result = await api('probe', payload);
    saved(result, payload);
    const entry = element('div', undefined, 'scratch-entry');
    entry.append(
      element(
        'small',
        (state.language === 'python' && state.problem.python_interface ? 'JSON fixture' : state.problem.entrypoint) +
          '(' + args.map((a) => JSON.stringify(a)).join(', ') + ')'
      )
    );
    entry.append(element('pre', result.error || prettify(result.actual), result.error ? 'fail' : ''));
    if (result.output) entry.append(element('small', 'Program output'), element('pre', result.output));
    $('scratch-history').prepend(entry);
  })
);
const caseDialog = $('case-dialog');
let caseDraft = null;
function caseControls(disabled) {
  for (const id of ['generate-case', 'edge-case', 'save-case']) $(id).disabled = disabled;
}
handle('add-open', () => {
  caseDraft = {slug: state.problem.slug, seen: [], name: null, request: 0};
  $('case-args').value = JSON.stringify(state.problem.cases[0]?.args ?? []);
  $('expected').value = '';
  $('case-preview').textContent = '';
  caseControls(false);
  showDialog('case-dialog');
});
caseDialog.addEventListener('close', () => { caseDraft = null; });
$('case-form').oninput = () => {
  if (!caseDraft) return;
  caseDraft.request++;
  caseDraft.name = null;
  $('case-preview').textContent = '';
  caseDialog.querySelector('.error').textContent = '';
  if (!caseDraft.saving) caseControls(false);
};
async function generateCase(kind) {
  const draft = caseDraft, request = ++draft.request;
  const current = () => draft === caseDraft && draft.request === request && caseDialog.open;
  const error = caseDialog.querySelector('.error');
  caseControls(true);
  error.textContent = '';
  $('case-preview').textContent = 'Generating…';
  try {
    const result = await api('generate-case', {slug: draft.slug, kind, seen: draft.seen});
    if (!current()) return;
    const sample = result.case;
    $('case-args').value = JSON.stringify(sample.args);
    $('expected').value = JSON.stringify(sample.expected);
    draft.seen = [...draft.seen.slice(-23), sample.args];
    draft.name = sample.name;
    $('case-preview').textContent = sample.name || 'Generated case';
  } catch (err) {
    if (current()) {
      $('case-preview').textContent = '';
      error.textContent = err.message;
    }
  } finally {
    if (current()) caseControls(false);
  }
}
$('generate-case').onclick = () => generateCase('random');
$('edge-case').onclick = () => generateCase('edge');
$('case-form').onsubmit = async e => {
  e.preventDefault();
  const draft = caseDraft;
  if (!draft || $('save-case').disabled) return;
  draft.saving = true;
  caseControls(true);
  try {
    const args = parseField('case-args', 'Arguments', true);
    const expected = parseField('expected', 'Expected output');
    await api('case', {slug: draft.slug, args, expected, name: draft.name});
    if (state.problem.slug === draft.slug) {
      const fresh = await api('problem?' + new URLSearchParams(identity()));
      if (state.problem.slug === draft.slug) {
        state.problem = fresh.problem;
        state.internalCaseCount = fresh.internal_case_count;
        state.results = null;
        renderProblem();
      }
    }
    if (draft === caseDraft) caseDialog.close();
  } catch (err) {
    if (draft === caseDraft) caseDialog.querySelector('.error').textContent = err.message;
  } finally {
    draft.saving = false;
    if (draft === caseDraft) caseControls(false);
  }
};
const shortcutModifier = /Mac|iPad|iPhone/.test(navigator.platform) ? 'Cmd' : 'Ctrl';
const composerCode = createComposerCode($('question'));
const voiceInput = createVoiceInput({ input: $('question'), button: $('voice-input'), status: $('voice-status'),
  key: tutorKey, insert: composerCode.insert, limit: questionLimit });
document.querySelector('.editor-mod').textContent = shortcutModifier;
function actionShortcut(e) {
  return (e.ctrlKey || e.metaKey) && !e.altKey && !e.shiftKey && !e.isComposing && e.keyCode !== 229;
}
$('run').title = 'Run all local tests (' + shortcutModifier + '+Enter in the solution)';
$('run-cases').title = "Run visible cases (" + shortcutModifier + "+' in the solution)";
$('evaluate').title = 'Evaluate these arguments (' + shortcutModifier + '+Enter)';
$('send-hint').textContent = 'Three backticks on a new line start a code block. Enter adds a code line or sends prose. Shift+Enter adds a line. ' + shortcutModifier + '+Enter sends from anywhere in the message.';
$('ask').title = $('send-hint').textContent;
$('scratch').onkeydown = (e) => {
  if (actionShortcut(e) && e.key === 'Enter') {
    e.preventDefault();
    if (!e.repeat) $('evaluate').click();
  }
};
$('code').addEventListener('keydown', e => {
  if (e.defaultPrevented || e.isComposing || e.keyCode === 229 || e.getModifierState('AltGraph')) return;
  let shortcut;
  if (e.code === 'KeyF' && e.altKey && !e.metaKey && (e.ctrlKey || e.shiftKey)) {
    shortcut = e.ctrlKey && e.shiftKey ? 'format-on-save' : 'format';
  } else if (actionShortcut(e)) {
    shortcut = { s: 'save', Enter: 'run', "'": 'run-cases' }[e.key];
  }
  if (shortcut) {
    e.preventDefault();
    if (!e.repeat) $(shortcut).click();
  }
}, true);
window.addEventListener('beforeunload', (e) => {
  if (dirty() || autosave.writing) {
    e.preventDefault();
    e.returnValue = '';
  }
});
for (const button of document.querySelectorAll('[data-close]'))
  button.onclick = () => button.closest('dialog').close();

const importError = $('importer').querySelector('.error');
let pastedFile = null;
function resetPaste() {
  pastedFile = null;
  $('paste-state').textContent = 'You can also paste a screenshot into this dialog.';
}
$('upload').addEventListener('change', resetPaste);
$('importer').addEventListener('paste', (event) => {
  const item = Array.from(event.clipboardData?.items || []).find(
    (item) => item.kind === 'file' && ['image/png', 'image/jpeg', 'image/webp'].includes(item.type)
  );
  const file = item?.getAsFile();
  if (!file) return;
  event.preventDefault();
  const suffix = file.type.split('/')[1];
  pastedFile = new File([file], 'clipboard.' + suffix, { type: file.type });
  $('upload').value = '';
  $('paste-state').textContent = 'Pasted screenshot ready. Select Read file to extract it.';
});
$('image-provider').onchange = () => {
  $('image-context').textContent =
    $('image-provider').value === 'codex'
      ? 'Reading a screenshot with Codex sends the image to ChatGPT.'
      : 'Local OCR reads the image on this computer.';
};
$('draft').value = prettify(template);
handle('import-open', () => showDialog('importer'));

async function imageData(file) {
  return new Promise((resolve, reject) => {
    const reader = new FileReader();
    reader.onerror = () => reject(Error('Could not read the selected image.'));
    reader.onload = () => resolve(String(reader.result).split(',', 2)[1]);
    reader.readAsDataURL(file);
  });
}
handle(
  'read-file',
  async () => {
    const file = pastedFile || $('upload').files[0];
    if (!file) throw Error('Choose a screenshot or JSON file.');
    if (file.size > 10 * 1024 * 1024) throw Error('Choose a file under 10 MiB.');
    importError.textContent = '';
    $('read-file').textContent = 'Reading…';
    $('create-problem').disabled = true;
    try {
      let draft;
      if (file.name.toLowerCase().endsWith('.json')) draft = JSON.parse(await file.text());
      else
        draft = (
          await api('image', {
            filename: file.name,
            data: await imageData(file),
            provider: $('image-provider').value,
          })
        ).draft;
      $('draft').value = prettify(draft);
      $('draft').focus();
    } finally {
      $('read-file').textContent = 'Read file';
      $('create-problem').disabled = false;
    }
  },
  importError
);
handle(
  'create-problem',
  async () => {
    const problem = parseField('draft', 'Problem');
    const response = await exclusive(async () => {
      if (dirty()) await save();
      return api('import', { problem });
    });
    if (!response) return;
    await library();
    await openProblem(response.problem.slug, state.language);
    $('importer').close();
    $('draft').value = prettify(template);
    $('upload').value = '';
    resetPaste();
  },
  importError
);

function tutorKey(exercise) {
  return JSON.stringify(exercise ? [exercise.slug, exercise.language] : [state.problem?.slug, state.language]);
}

function anchorPopover(id, triggerId, alignEnd = false) {
  const popup = $(id);
  const trigger = $(triggerId);
  const viewport = window.visualViewport;
  function position() {
    const edge = 8;
    const gap = 5;
    const anchor = trigger.getBoundingClientRect();
    const leftEdge = (viewport?.offsetLeft ?? 0) + edge;
    const topEdge = (viewport?.offsetTop ?? 0) + edge;
    const width = (viewport?.width ?? document.documentElement.clientWidth) - 2 * edge;
    const height = (viewport?.height ?? document.documentElement.clientHeight) - 2 * edge;
    popup.style.setProperty('--popover-max-width', width + 'px');
    const spaceAbove = Math.max(0, Math.min(height, anchor.top - topEdge - gap));
    const spaceBelow = Math.max(0, Math.min(height, topEdge + height - anchor.bottom - gap));
    const contentHeight = popup.scrollHeight + popup.offsetHeight - popup.clientHeight;
    const useAbove = spaceAbove >= contentHeight || spaceAbove >= spaceBelow;
    popup.style.setProperty('--popover-max-height', (useAbove ? spaceAbove : spaceBelow) + 'px');
    const bounds = popup.getBoundingClientRect();
    const left = alignEnd ? anchor.right - bounds.width : anchor.left;
    const top = useAbove ? anchor.top - gap - bounds.height : anchor.bottom + gap;
    const visibleLeft = Math.max(leftEdge, Math.min(left, leftEdge + width - bounds.width));
    const visibleTop = Math.max(topEdge, Math.min(top, topEdge + height - bounds.height));
    popup.style.setProperty('--popover-left', visibleLeft + 'px');
    popup.style.setProperty('--popover-top', visibleTop + 'px');
  }
  const resize = new ResizeObserver(position);
  popup.addEventListener('toggle', () => {
    if (popup.matches(':popover-open')) {
      position();
      resize.observe(trigger.closest('.panel'));
      resize.observe(popup);
      window.addEventListener('resize', position);
      viewport?.addEventListener('resize', position);
      viewport?.addEventListener('scroll', position);
      document.addEventListener('scroll', position, true);
    } else {
      resize.disconnect();
      window.removeEventListener('resize', position);
      viewport?.removeEventListener('resize', position);
      viewport?.removeEventListener('scroll', position);
      document.removeEventListener('scroll', position, true);
    }
  });
}
anchorPopover('tutor-options', 'tutor-settings-toggle', true);
anchorPopover('attach-options', 'attach-toggle');
anchorPopover('editor-options', 'editor-options-toggle', true);

const tutorPromptButtons = [$('hint-tool'), $('review-tool')];
for (const button of tutorPromptButtons) {
  button.addEventListener('click', () => {
    if (!state.problem) return;
    const question = $('question');
    const prompt = button.textContent.trim();
    const [firstLine] = question.value.split('\n', 1);
    const alreadyHasTool = tutorPromptButtons.some((item) => item.textContent.trim() === firstLine);
    if (alreadyHasTool) {
      question.setRangeText(prompt, 0, firstLine.length);
    } else {
      question.setRangeText(prompt + (question.value ? '\n\n' : ''), 0, 0);
    }
    question.dispatchEvent(new Event('input', {bubbles: true}));
    $('attach-options').hidePopover();
    question.focus();
    question.setSelectionRange(question.value.length, question.value.length);
  });
}

let conversation = null;
let pendingMessage = null;
let liveTurn = null;
$('question').addEventListener('input', () => {
  storage.set('chat-draft:' + tutorKey(), $('question').value);
  if ($('provider').value === 'codex') CodexPicker.prepare();
  else QodePicker.prepare();
  refreshControls();
});
$('question').addEventListener('focus', () => {
  if ($('provider').value === 'codex') CodexPicker.prepare();
  else QodePicker.prepare();
});

function providerLabel(turn) {
  const name = { codex: 'Codex', qode: 'Qode' }[turn.provider] || 'Tutor';
  const parts = [name, turn.model];
  if (turn.reasoning_effort) parts.push(CodexPicker.effortLabel(turn.reasoning_effort) + ' reasoning');
  if (turn.speed) parts.push(CodexPicker.speedLabel(turn.speed) + ' speed');
  return parts.filter(Boolean).join(' · ');
}

function executionDetails(observation) {
  const details = element('details', undefined, 'execution-details');
  const summary = element('summary');
  const result = observation.actual_excerpt ?? JSON.stringify(observation.actual);
  if (observation.status === 'executed' && result !== undefined) {
    const shortened = result.length > 48 || observation.truncated;
    summary.append('Saved code returned ', element('code', result.slice(0, 48) + (shortened ? '…' : '')));
  } else {
    summary.textContent = {
      error: 'Saved code run failed', 'not run': 'Saved code was not run', unverified: 'Run unverified',
    }[observation.status] || 'Saved code run';
  }
  const facts = element('dl');
  function field(name, value, code = false) {
    if (value === undefined) return;
    const description = element('dd');
    if (code) description.append(element('pre', value));
    else description.textContent = value;
    facts.append(element('dt', name), description);
  }
  field('Source', observation.source);
  field('Arguments', JSON.stringify(observation.args), true);
  field(observation.truncated ? 'Return value (excerpt)' : 'Return value', result, true);
  field('Error', observation.error, true);
  field('Reason', observation.reason);
  field('Earlier draft comparison', observation.historical_comparison);
  details.append(summary, facts);
  return details;
}

function showConversation() {
  const log = $('conversation');
  const previousTop = log.scrollTop;
  const nearBottom = log.scrollHeight - log.clientHeight - previousTop < 40;
  const messages = conversation?.messages ?? [];
  const key = tutorKey();
  const pending = pendingMessage?.slug === state.problem?.slug ? pendingMessage : null;
  const local = TutorConversations.outbox(key);
  const outgoing = pending && !local.some(item => item.token === pending.token) ? [...local, pending] : local;
  TutorReferences.refresh();
  $('conversation').replaceChildren();
  let previousSource;
  for (const [index, turn] of [...messages, ...outgoing].entries()) {
    const number = index < messages.length ? index + 1 : null;
    if (turn.import_source && turn.import_source !== previousSource) {
      $('conversation').append(element('p', 'Imported chat · ' + providerLabel(turn), 'muted'));
    }
    previousSource = turn.import_source;
    const section = element('section', undefined, 'turn');
    section.dataset.role = turn.role;
    const header = element('div', undefined, 'turn-header');
    const [authorName, ...settings] = providerLabel(turn).split(' · ');
    const author = element('strong', turn.role === 'user' ? 'You' : authorName);
    header.append(author);
    if (turn.language) {
      const option = [...$('language').options].find(item => item.value === turn.language);
      header.append(element('span', option?.textContent || turn.language, 'turn-model'));
    }
    if (turn.role !== 'user' && settings.length) header.append(element('span', settings.join(' · '), 'turn-model'));
    if (number) {
      const cite = element('button', '#' + number, 'cite-turn');
      cite.type = 'button';
      cite.title = cite.ariaLabel = 'Refer to message #' + number + ' in your question';
      cite.onclick = () => {
        const input = $('question');
        const start = input.selectionStart;
        const space = start && !/\s/.test(input.value[start - 1]) ? ' ' : '';
        input.setRangeText(space + 'message #' + number + ' ', start, input.selectionEnd, 'end');
        input.dispatchEvent(new Event('input'));
        input.focus();
      };
      header.append(cite);
    } else if (turn.token !== pending?.token) {
      header.append(element('span', 'Delivery unconfirmed', 'turn-model'));
    }
    section.append(header);
    if (turn.activity?.length) section.append(turnActivity(turn.activity));
    const body = element('div', undefined, 'chat-content');
    const content = turn.role === 'assistant' ? tutorReplyText(turn.content) : turn.content;
    body.append(markdown(content, true));
    if (turn.references?.length) body.append(TutorReferences.chips(turn.references));
    if (turn.execution_observation) body.append(executionDetails(turn.execution_observation));
    section.append(body);
    section.append(TutorActions.toolbar(turn, content, body, number, key, () => {
      appendTutorDraft(turn.draft ?? turn.content, turn.references);
      if (turn.token && turn.token !== pending?.token) {
        TutorConversations.removeOutgoing(key, turn.token);
        showConversation();
      }
    }));
    log.append(section);
  }
  if (pending && liveTurn) log.append(liveTurn.panel);
  log.scrollTop = nearBottom ? log.scrollHeight : previousTop;
}

function appendTutorDraft(text, references = []) {
  const field = $('question');
  const next = field.value && text ? field.value + '\n\n' + text : field.value + text;
  if ([...next].length > questionLimit) throw Error('Select a shorter excerpt to fit the 16,000-character draft.');
  if (references.length) TutorReferences.addMany(tutorKey(), references);
  field.value = next;
  field.dispatchEvent(new Event('input'));
  field.focus();
  field.setSelectionRange(next.length, next.length);
}

function restoreQuestion() {
  voiceInput.cancel();
  const key = tutorKey();
  const provider = $('provider').value;
  TutorConversations.restoreDraft(identity(), key, [
    provider, storage.get('model:' + provider, ''), provider === 'qode' ? $('skill').value.trim() : '',
  ]);
  composerCode.setDraft(storage.get('chat-draft:' + key, ''));
}

async function loadConversation(exercise = identity()) {
  const key = tutorKey(exercise);
  const snapshot = await TutorConversations.read(exercise);
  TutorConversations.reconcile(key, snapshot.messages);
  if (exercise.slug === state.problem?.slug && (!conversation || snapshot.revision > conversation.revision)) {
    conversation = snapshot;
    showConversation();
  }
  if (key === tutorKey() && !state.asking && snapshot.import_errors?.length) {
    $('ask-status').textContent = 'Some earlier messages could not be imported. Their originals are still in this browser.';
  }
  return snapshot;
}

function openConversation() {
  TutorActions.stopReading();
  conversation = null;
  restoreQuestion();
  $('ask-status').textContent = '';
  liveTurn?.syncProgress();
  showConversation();
  refreshConversation();
}

function refreshConversation() {
  const key = tutorKey();
  loadConversation().catch((error) => {
    if (key === tutorKey()) $('ask-status').textContent = error.message;
  });
}

window.addEventListener('focus', () => {
  if (state.problem && !state.asking && !state.busy) refreshConversation();
});

let clearTarget;
function clearScope() {
  if (clearTarget.current) return 'current';
  return $('clear-include').checked ? 'all' : 'others';
}
function describeClear() {
  const scope = clearScope();
  const target = {
    current: 'for ' + clearTarget.label,
    others: 'for every problem except ' + clearTarget.label,
    all: 'for every problem in this workspace',
  }[scope];
  $('clear-chat-description').textContent = 'Permanently delete saved tutor messages ' + target + '?';
  $('confirm-clear-chat').textContent = {current: 'Clear this chat', others: 'Clear other chats', all: 'Clear all chats'}[scope];
}
for (const id of ['clear-current', 'clear-previous']) {
  $(id).addEventListener('click', () => {
    if (!state.problem) return;
    clearTarget = { exercise: identity(), label: state.problem.title + ' (all languages)', current: id === 'clear-current' };
    $('clear-chat-title').textContent = clearTarget.current ? 'Clear this chat' : 'Clear previous chats';
    $('clear-include-label').hidden = clearTarget.current;
    $('clear-include').checked = false;
    describeClear();
    $('attach-options').hidePopover();
    showDialog('clear-chat-dialog');
  });
}
$('clear-include').addEventListener('change', describeClear);
handle('confirm-clear-chat', async () => {
  const { exercise } = clearTarget;
  const scope = clearScope();
  const snapshot = await api('conversation/clear', { ...exercise, scope });
  TutorConversations.forget(exercise, scope);
  storage.set('chat-cleared', { ...exercise, scope, id: crypto.randomUUID() });
  $('clear-chat-dialog').close();
  if (state.problem?.slug === exercise.slug) {
    if (!conversation || snapshot.revision >= conversation.revision) conversation = snapshot;
    showConversation();
    $('ask-status').textContent = {current: 'This chat was cleared.', others: 'Other chats cleared.', all: 'All chats cleared.'}[scope];
    $('question').focus();
  } else if (state.problem) refreshConversation();
}, $('clear-chat-dialog').querySelector('.error'));
window.addEventListener('storage', (event) => {
  if (event.key !== 'algo-study:chat-cleared' || !event.newValue) return;
  const clear = JSON.parse(event.newValue);
  TutorConversations.forget(clear, clear.scope);
  if (state.problem) refreshConversation();
});

function showProvider(switched = false) {
  const provider = $('provider').value;
  $('model-status').textContent = '';
  $('codex-settings').hidden = provider !== 'codex';
  $('qode-settings').hidden = provider !== 'qode';
  $('provider-context').textContent =
    provider === 'qode'
      ? 'Qode continues this conversation with your code, test results, and locally extracted screenshot text.'
      : 'Codex continues this conversation with your code, test results, and attached images.';
  if (provider === 'codex') {
    CodexPicker.render();
    CodexPicker.open();
    if (switched) CodexPicker.prepare(true);
  } else {
    QodePicker.refresh();
    if (switched) QodePicker.prepare(true);
  }
  storage.set('provider', provider);
}
$('provider').value = storage.get('provider', 'codex') === 'qode' ? 'qode' : 'codex';
$('skill').value = storage.get('skill', '');
$('provider').onchange = () => showProvider(true);
$('tutor-options').addEventListener('toggle', () => {
  if (!$('tutor-options').matches(':popover-open')) return;
  const codex = $('provider').value === 'codex';
  if (codex) CodexPicker.open();
  else QodePicker.refresh();
  $(codex ? 'codex-model' : 'model').focus({ preventScroll: true });
});
$('skill').onchange = () => {
  storage.set('skill', $('skill').value.trim());
};
handle('model-refresh', QodePicker.refresh, $('model-status'));
handle('model-load', QodePicker.loadSelected, $('model-status'));

$('ask-form').onsubmit = async (event) => {
  event.preventDefault();
  const draft = $('question').value;
  const references = TutorReferences.get(tutorKey());
  const question = composerCode.message(questionLimit).trim() || (references.length ? 'Help me understand the attached material.' : '');
  if ([...question].length > questionLimit) {
    $('ask-status').textContent = 'Shorten your question to 16,000 characters before sending.';
    return;
  }
  const loaded = conversation;
  const key = tutorKey();
  if (!question || state.asking || state.busy || TutorReferences.uploading(key)) return;
  voiceInput.cancel();
  const payload = {
    ...identity(),
    provider: $('provider').value,
    model: $('model').value.trim(),
    question,
    references,
    report: state.results,
    skill: $('provider').value === 'qode' ? $('skill').value.trim() : '',
  };
  $('ask-status').textContent = '';
  state.asking = key;
  const outgoing = { token: crypto.randomUUID(), draft, role: 'user', content: question,
    slug: payload.slug, language: payload.language, references };
  pendingMessage = outgoing;
  TutorConversations.putOutgoing(key, outgoing);
  composerCode.setDraft('');
  if (storage.get('chat-draft:' + key, draft) === draft) storage.set('chat-draft:' + key, '');
  TutorReferences.consume(key, references);
  liveTurn = liveReply(payload.slug, payload.provider === 'codex' ? 'Codex' : 'Qode');
  showConversation();
  $('conversation').scrollTop = $('conversation').scrollHeight;
  $('question').focus({ preventScroll: true });
  CodexPicker.render();
  for (const id of ['provider', 'model', 'skill', 'model-load', 'model-refresh'])
    $(id).disabled = true;
  refreshControls();
  try {
    // Snapshot/save this exercise before model discovery can yield to navigation.
    if (dirty() || autosave.writing) await exclusive(async () => { if (dirty()) await save(); });
    if (payload.provider === 'codex') Object.assign(payload, await CodexPicker.selection());
    else payload.model = await QodePicker.selection();
    const current = loaded || await TutorConversations.read({ slug: payload.slug, language: payload.language });
    if (key === tutorKey() && (!conversation || current.revision > conversation.revision)) {
      conversation = current;
      showConversation();
    }
    outgoing.request_id = TutorConversations.requestId(key, payload);
    TutorConversations.putOutgoing(key, outgoing);
    const snapshot = await streamReply({
      ...payload, revision: current.revision, request_id: outgoing.request_id,
    }, liveTurn.update);
    TutorConversations.complete(key);
    TutorConversations.removeOutgoing(key, outgoing.token);
    if (payload.slug === state.problem?.slug) {
      if (!conversation || snapshot.revision >= conversation.revision) conversation = snapshot;
      $('ask-status').textContent = '';
    }
  } catch (e) {
    if (outgoing.request_id && (e.status === 409 || !e.status)) {
      try {
        const snapshot = await loadConversation({ slug: payload.slug, language: payload.language });
        if (snapshot.messages.some(turn => turn.request_id === outgoing.request_id)) {
          if (key === tutorKey()) $('ask-status').textContent = '';
          return;
        }
      } catch { /* Keep the original error and offer the draft for recovery. */ }
    }
    const active = key === tutorKey();
    const nextDraft = storage.get('chat-draft:' + key, '');
    if (TutorConversations.outbox(key).some(item => item.token === outgoing.token) &&
        !nextDraft && !(active && $('question').value) && !TutorReferences.get(key).length) {
      storage.set('chat-draft:' + key, draft);
      if (active) composerCode.setDraft(draft);
      TutorReferences.replace(key, references);
      TutorConversations.removeOutgoing(key, outgoing.token);
    }
    if (active) $('ask-status').textContent = e.message;
  } finally {
    state.asking = false;
    pendingMessage = null;
    liveTurn?.finish();
    liveTurn = null;
    CodexPicker.render();
    for (const id of ['provider', 'model', 'skill', 'model-load', 'model-refresh'])
      $(id).disabled = false;
    refreshControls();
    showConversation();
  }
};
$('question').onkeydown = (e) => {
  if (e.isComposing || e.keyCode === 229 || e.defaultPrevented) return;
  if (e.altKey && e.key === '/' && !$('attach-toggle').disabled) {
    e.preventDefault();
    $('attach-toggle').click();
    return;
  }
  if (e.key === 'Enter' && !e.shiftKey && !e.altKey) {
    if (!e.ctrlKey && !e.metaKey && composerCode.atCaret()) return;
    e.preventDefault();
    if (!e.repeat && !$('ask').disabled) $('ask-form').requestSubmit();
  }
};

async function init() {
  showProvider();
  TutorReferences.refresh();
  refreshControls();
  await library();
  if (!state.problems.length) {
    $('title').textContent = 'Your problem library is empty';
    notice($('library-errors').textContent || 'Import a problem to start practicing.');
    return;
  }
  const selection = storage.get('selection', {});
  const slug = state.problems.some((p) => p.slug === selection.slug)
    ? selection.slug
    : state.problems[0].slug;
  await openProblem(slug, languages.includes(selection.language) ? selection.language : 'python');
}
init().catch((e) => {
  $('title').textContent = 'Could not open the workspace';
  notice(e.message);
});
