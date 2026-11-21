'use strict';

const $ = (id) => document.getElementById(id);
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
  asking: false,
  conversations: new Map(),
};
const languages = ['python', 'javascript', 'typescript', 'java'];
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
  if (!response.ok) throw Error(json.error || 'Request failed (' + response.status + ')');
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

function inline(parent, input) {
  const pattern = /(\x60([^\x60\n]+)\x60|\*\*([^*\n]+)\*\*|\[([^\]\n]+)\]\((https?:\/\/[^\s)]+)\))/g;
  let end = 0;
  for (const match of input.matchAll(pattern)) {
    parent.append(input.slice(end, match.index));
    if (match[2]) parent.append(element('code', match[2]));
    else if (match[3]) parent.append(element('strong', match[3]));
    else {
      const link = element('a', match[4]);
      link.href = match[5];
      link.target = '_blank';
      link.rel = 'noopener noreferrer';
      parent.append(link);
    }
    end = match.index + match[0].length;
  }
  parent.append(input.slice(end));
}

function markdown(content) {
  const fragment = document.createDocumentFragment();
  const lines = String(content).replace(/\r\n?/g, '\n').split('\n');
  let i = 0;
  while (i < lines.length) {
    const line = lines[i++];
    if (!line.trim()) continue;
    const fence = line.match(/^\s*(\x60{3,}|~{3,})([^\s]*)\s*$/);
    if (fence) {
      const pre = element('pre');
      const buffer = [];
      const close = new RegExp('^\\s*' + fence[1][0] + '{' + fence[1].length + ',}\\s*$');
      while (i < lines.length && !close.test(lines[i])) buffer.push(lines[i++]);
      if (i < lines.length) i++;
      if (fence[2]) pre.append(element('small', fence[2]));
      pre.append(element('code', buffer.join('\n')));
      fragment.append(pre);
      continue;
    }
    const heading = line.match(/^#{1,6}\s+(.+)/);
    if (heading) {
      const h = element('h3');
      inline(h, heading[1]);
      fragment.append(h);
      continue;
    }
    const list = line.match(/^\s*([-*]|\d+[.)])\s+(.*)/);
    if (list) {
      const numbered = /^\d/.test(list[1]);
      const pattern = numbered ? /^\s*\d+[.)]\s+(.+)/ : /^\s*[-*]\s+(.+)/;
      const ul = element(numbered ? 'ol' : 'ul');
      const li = element('li');
      inline(li, list[2]);
      ul.append(li);
      while (i < lines.length && pattern.test(lines[i])) {
        const item = element('li');
        inline(item, lines[i++].replace(pattern, '$1'));
        ul.append(item);
      }
      fragment.append(ul);
      continue;
    }
    const p = element('p');
    inline(p, line);
    while (
      i < lines.length &&
      lines[i].trim() &&
      !/^\s*(?:\x60{3}|~{3}|#{1,6}\s|[-*]\s|\d+[.)]\s)/.test(lines[i])
    ) {
      p.append(element('br'));
      inline(p, lines[i++]);
    }
    fragment.append(p);
  }
  return fragment;
}

const dirty = () => Boolean(state.problem) && $('code').value !== state.saved;
const identity = () => ({ slug: state.problem.slug, language: state.language });
const prettify = (value) => JSON.stringify(value, null, 2);
const currentCode = () => ({ ...identity(), revision: state.revision, code: $('code').value });

function refreshControls() {
  const disabled = !state.problem || state.busy;
  for (const id of ['run', 'reload', 'evaluate', 'add-open', 'tutor-open']) $(id).disabled = disabled;
  $('save').disabled = disabled || !dirty();
  const index = state.problems.findIndex((item) => item.slug === state.problem?.slug);
  $('prev-problem').disabled = disabled || index <= 0;
  $('next-problem').disabled = disabled || index < 0 || index + 1 >= state.problems.length;
  $('problem-position').textContent = index < 0 ? '' : index + 1 + ' / ' + state.problems.length;
  $('library-open').disabled = state.busy;
  $('import-open').disabled = state.busy;
  $('language').disabled = state.busy;
  $('code').disabled = disabled;
  $('save-state').textContent = state.problem ? (dirty() ? 'Unsaved edits' : 'Saved') : '';
  $('ask').disabled = Boolean(state.asking) || disabled || TutorReferences.uploading(tutorKey());
}

async function exclusive(operation) {
  if (state.busy) return;
  state.busy = true;
  notice();
  refreshControls();
  try {
    return await operation();
  } finally {
    state.busy = false;
    refreshControls();
  }
}

function paintCode() {
  const code = $('code').value;
  const lines = code.split('\n').length;
  $('lines').textContent = Array.from({ length: lines }, (_, i) => i + 1).join('\n') + '\n';
  const tokens =
    /(#.*|\/\/.*|\/\*[\s\S]*?\*\/)|("(?:\\.|[^"\\\n])*"|'(?:\\.|[^'\\\n])*'|\x60(?:\\.|[^\x60\\])*\x60)|\b(\d+(?:\.\d+)?)\b|\b(def|class|public|private|static|void|int|long|double|boolean|String|if|elif|else|for|while|return|from|import|in|and|or|not|None|True|False|raise|pass|function|export|const|let|var|new|throw|try|catch|except|break|continue|null|false|true|async|await|type|interface|number|string)\b|([A-Za-z_]\w*)(?=\s*\()/g;
  const fragment = document.createDocumentFragment();
  let end = 0;
  for (const m of code.matchAll(tokens)) {
    fragment.append(code.slice(end, m.index));
    const kind = ['note', 'str', 'num', 'key', 'fn'][m.slice(1).findIndex(Boolean)];
    fragment.append(element('span', m[0], 't-' + kind));
    end = m.index + m[0].length;
  }
  fragment.append(code.slice(end) + '\n');
  $('highlight').replaceChildren(fragment);
  syncScroll();
  cursor();
  refreshControls();
}

function syncScroll() {
  $('highlight').scrollTop = $('code').scrollTop;
  $('highlight').scrollLeft = $('code').scrollLeft;
  $('lines').scrollTop = $('code').scrollTop;
}

function cursor() {
  const before = $('code').value.slice(0, $('code').selectionStart);
  $('cursor').textContent =
    'Ln ' + before.split('\n').length + ', Col ' + (before.length - before.lastIndexOf('\n'));
}

function renderProblem() {
  const p = state.problem;
  const catalog = state.problems.find((item) => item.slug === p.slug);
  const title = catalog?.title || p.title;
  document.title = title + ' | Algo Study';
  $('title').textContent = title;
  $('difficulty').textContent = p.difficulty;
  $('difficulty').dataset.level = String(p.difficulty).toLowerCase();
  $('topic').textContent = catalog?.topic || p.tags.join(' · ');
  const source = $('problem-source');
  source.hidden = !catalog?.url;
  if (catalog?.url) source.href = catalog.url;
  else source.removeAttribute('href');
  $('statement').replaceChildren(markdown(p.statement));
  $('signature').textContent =
    p.entrypoint + '(' + p.parameters.map((v) => v.name + ': ' + v.type).join(', ') + ') → ' + p.returns;
  $('signature-block').hidden = false;
  $('examples').replaceChildren();
  for (const c of p.cases.slice(0, 2)) {
    const box = element('div', undefined, 'example');
    for (const [label, value] of [
      ['Input', c.args],
      ['Output', c.expected],
    ]) {
      const row = element('div');
      row.append(element('span', label), element('code', JSON.stringify(value)));
      box.append(row);
    }
    $('examples').append(box);
  }
  $('examples-block').hidden = !p.cases.length;
  renderResults();
}

function renderResults() {
  const rows = state.results?.results || [];
  const cases = state.problem.cases;
  $('test-summary').textContent = state.results
    ? rows.filter((r) => r.passed).length + ' of ' + cases.length + ' passed'
    : cases.length + ' test ' + (cases.length === 1 ? 'case' : 'cases');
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
    const pairs = [
      ['Arguments', c.args],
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

function confirmSwitch() {
  return !dirty() || window.confirm('Discard unsaved edits to this solution?');
}

async function openProblem(slug, language) {
  await exclusive(async () => {
    const data = await api('problem?' + new URLSearchParams({ slug, language }));
    state.problem = data.problem;
    state.language = language;
    state.revision = data.revision;
    state.saved = data.code;
    state.results = null;
    storage.set('selection', { slug, language });
    $('language').value = language;
    $('code').value = data.code;
    $('code').scrollTop = 0;
    $('filepath').textContent = data.path;
    $('scratch').value = JSON.stringify(data.problem.cases[0]?.args ?? []);
    $('scratch-history').replaceChildren();
    renderProblem();
    $('tutor-context').textContent =
      $('title').textContent + ' · ' + $('language').selectedOptions[0].textContent;
    showConversation();
    paintCode();
  });
}

async function library() {
  const data = await api('problems');
  state.problems = data.problems;
  const warnings = data.warnings || [];
  $('library-errors').textContent = warnings.join('\n');
  $('library-errors').hidden = !warnings.length;
}
function renderLibrary() {
  const filter = $('filter').value.trim().toLowerCase();
  const matches = state.problems.filter((p) =>
    [p.title, p.slug, p.difficulty, p.topic || '', ...p.tags].join(' ').toLowerCase().includes(filter)
  );
  $('problem-list').replaceChildren();
  let lastGroup;
  for (const p of matches) {
    const group = p.topic || 'My problems';
    if (group !== lastGroup) {
      $('problem-list').append(element('h3', group));
      lastGroup = group;
    }
    const b = element('button', p.title);
    b.append(element('small', p.difficulty));
    b.setAttribute('aria-current', String(p.slug === state.problem?.slug));
    b.onclick = async () => {
      if (!confirmSwitch()) return;
      try {
        await openProblem(p.slug, state.language);
        $('library').close();
      } catch (e) {
        $('library').close();
        notice(e.message);
      }
    };
    $('problem-list').append(b);
  }
  if (!matches.length) $('problem-list').append(element('p', 'No matching problems.'));
}
async function browse() {
  await library();
  $('filter').value = '';
  renderLibrary();
  showDialog('library');
  $('filter').focus();
}

function saved(response, payload) {
  state.saved = payload.code;
  state.revision = response.revision;
}
async function save() {
  const payload = currentCode();
  saved(await api('save', payload), payload);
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

function setTab(active) {
  for (const tab of ['tests', 'scratch']) {
    $(tab + '-tab').setAttribute('aria-selected', String(active === tab));
    $(tab + '-pane').hidden = active !== tab;
  }
}

handle('library-open', browse);
for (const [id, offset] of [
  ['prev-problem', -1],
  ['next-problem', 1],
]) {
  handle(id, async () => {
    const index = state.problems.findIndex((item) => item.slug === state.problem?.slug);
    const target = state.problems[index + offset];
    if (target && confirmSwitch()) await openProblem(target.slug, state.language);
  });
}
$('filter').oninput = renderLibrary;
$('language').onchange = async () => {
  const lang = $('language').value;
  if (state.problem && confirmSwitch()) {
    try {
      await openProblem(state.problem.slug, lang);
    } catch (e) {
      notice(e.message);
    }
  }
  $('language').value = state.language;
};
handle('reload', async () => {
  if (confirmSwitch()) await openProblem(state.problem.slug, state.language);
});
handle('save', () => exclusive(save));
handle('run', () =>
  exclusive(async () => {
    setTab('tests');
    $('test-summary').textContent = 'Running tests…';
    const payload = currentCode();
    try {
      state.results = await api('run', payload);
      saved(state.results, payload);
    } finally {
      renderResults();
    }
  })
);
for (const tab of ['tests', 'scratch']) {
  $(tab + '-tab').onclick = () => setTab(tab);
  $(tab + '-tab').onkeydown = (e) => {
    if (['ArrowLeft', 'ArrowRight'].includes(e.key)) {
      const next = tab === 'tests' ? 'scratch' : 'tests';
      setTab(next);
      $(next + '-tab').focus();
      e.preventDefault();
    }
  };
}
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
        state.problem.entrypoint + '(' + args.map((a) => JSON.stringify(a)).join(', ') + ')'
      )
    );
    entry.append(element('pre', result.error || prettify(result.actual), result.error ? 'fail' : ''));
    if (result.output) entry.append(element('small', 'Program output'), element('pre', result.output));
    $('scratch-history').prepend(entry);
  })
);
handle('add-open', () => {
  $('case-args').value = JSON.stringify(state.problem.cases[0]?.args ?? []);
  $('expected').value = '';
  showDialog('case-dialog');
});
$('case-form').onsubmit = async (e) => {
  e.preventDefault();
  const button = e.submitter || $('case-form').querySelector('button');
  button.disabled = true;
  try {
    const args = parseField('case-args', 'Arguments', true),
      expected = parseField('expected', 'Expected output');
    await api('case', { slug: state.problem.slug, args, expected });
    const fresh = await api('problem?' + new URLSearchParams(identity()));
    state.problem = fresh.problem;
    state.results = null;
    renderProblem();
    $('case-dialog').close();
  } catch (err) {
    $('case-dialog').querySelector('.error').textContent = err.message;
  } finally {
    button.disabled = false;
  }
};
$('code').oninput = () => {
  if (state.results) {
    state.results = null;
    renderResults();
  }
  paintCode();
};
$('code').onscroll = syncScroll;
$('code').onkeyup = cursor;
$('code').onclick = cursor;
$('code').onselect = cursor;
$('code').onkeydown = (e) => {
  const area = $('code');
  if (e.key === 'Escape') {
    $('reload').focus();
    return;
  }
  if ((e.ctrlKey || e.metaKey) && ['s', 'Enter'].includes(e.key)) {
    e.preventDefault();
    $(e.key === 's' ? 'save' : 'run').click();
    return;
  }
  if (e.key === 'Tab' && !e.shiftKey) {
    e.preventDefault();
    area.setRangeText('    ', area.selectionStart, area.selectionEnd, 'end');
    area.dispatchEvent(new Event('input'));
  }
};
window.addEventListener('beforeunload', (e) => {
  if (dirty()) {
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
    if (!confirmSwitch()) return;
    const response = await api('import', { problem });
    await library();
    await openProblem(response.problem.slug, state.language);
    $('importer').close();
    $('draft').value = prettify(template);
    $('upload').value = '';
    resetPaste();
  },
  importError
);

function tutorKey() {
  return JSON.stringify([
    state.problem?.slug,
    state.language,
    $('provider').value,
    $('model').value.trim(),
    $('provider').value === 'qode' ? $('skill').value.trim() : '',
  ]);
}
function thread(key) {
  if (!state.conversations.has(key)) state.conversations.set(key, storage.get('chat:' + key, []));
  return state.conversations.get(key);
}
let displayedTutorKey;
$('question').addEventListener('input', () =>
  storage.set('chat-draft:' + tutorKey(), $('question').value)
);
function showConversation() {
  const key = tutorKey();
  if (displayedTutorKey !== key) {
    $('question').value = storage.get('chat-draft:' + key, '');
    $('ask-status').textContent = state.asking === key ? 'Working…' : '';
    displayedTutorKey = key;
  }
  TutorReferences.refresh();
  $('conversation').replaceChildren();
  for (const turn of thread(key)) {
    const section = element('section', undefined, 'turn');
    section.append(element('strong', turn.role === 'user' ? 'You' : 'Tutor'));
    const body = element('div', undefined, 'chat-content');
    body.append(markdown(turn.content));
    if (turn.references?.length) body.append(TutorReferences.chips(turn.references));
    section.append(body);
    $('conversation').append(section);
  }
  if (!$('conversation').childElementCount)
    $('conversation').append(
      element('p', 'Ask about the problem, your code, or a failing case.', 'muted')
    );
  $('conversation').scrollTop = $('conversation').scrollHeight;
}
function showProvider() {
  const provider = $('provider').value;
  $('qode-settings').hidden = provider !== 'qode';
  $('provider-context').textContent =
    provider === 'qode'
      ? 'Qode receives your code, test results, recent messages, and locally extracted screenshot text.'
      : 'ChatGPT receives your code, test results, recent messages, and attached images.';
  $('model').value = storage.get('model:' + provider, '');
  $('model').placeholder = provider === 'qode' ? 'Currently loaded' : 'Codex default';
  if (provider === 'qode') $('model').setAttribute('list', 'models');
  else $('model').removeAttribute('list');
  storage.set('provider', provider);
  showConversation();
}
$('provider').value = storage.get('provider', 'codex') === 'qode' ? 'qode' : 'codex';
$('skill').value = storage.get('skill', '');
$('provider').onchange = showProvider;
$('model').onchange = () => {
  storage.set('model:' + $('provider').value, $('model').value.trim());
  showConversation();
};
$('skill').onchange = () => {
  storage.set('skill', $('skill').value.trim());
  showConversation();
};
handle('tutor-open', () => {
  $('tutor').scrollIntoView({ block: 'nearest' });
  $('question').focus();
});
handle(
  'model-refresh',
  async () => {
    $('ask-status').textContent = 'Listing local models…';
    const { models } = await api('models');
    $('models').replaceChildren(
      ...models.map((name) => {
        const option = element('option');
        option.value = name;
        return option;
      })
    );
    $('ask-status').textContent = models.length
      ? models.length + ' model choices available.'
      : 'No models listed.';
    $('model').focus();
  },
  $('ask-status')
);
handle(
  'model-load',
  async () => {
    const model = $('model').value.trim();
    if (!model) throw Error('Choose a model to load.');
    $('ask-status').textContent = 'Loading ' + model + '…';
    const { message } = await api('load-model', { model });
    $('ask-status').textContent = message || 'Loaded ' + model + '.';
  },
  $('ask-status')
);

$('ask-form').onsubmit = async (event) => {
  event.preventDefault();
  const question = $('question').value.trim();
  const key = tutorKey();
  if (!question || state.asking || state.busy || TutorReferences.uploading(key)) return;
  const history = thread(key);
  const payload = {
    ...identity(),
    provider: $('provider').value,
    model: $('model').value.trim(),
    question,
    history: history.slice(-12),
    references: TutorReferences.get(key),
    report: state.results,
    skill: $('provider').value === 'qode' ? $('skill').value.trim() : '',
  };
  state.asking = key;
  for (const id of ['provider', 'model', 'skill', 'question', 'model-load', 'model-refresh'])
    $(id).disabled = true;
  refreshControls();
  $('ask-status').textContent = 'Working…';
  try {
    if (dirty()) await exclusive(save);
    history.push({ role: 'user', content: question, references: payload.references });
    showConversation();
    const { answer } = await api('ask', payload);
    history.push({ role: 'assistant', content: answer });
    storage.set('chat:' + key, history.slice(-60));
    TutorReferences.clear(key);
    storage.set('chat-draft:' + key, '');
    if (key === tutorKey()) {
      $('ask-status').textContent = '';
      $('question').value = '';
    }
  } catch (e) {
    if (history.at(-1)?.role === 'user') history.pop();
    if (key === tutorKey()) $('ask-status').textContent = e.message;
  } finally {
    state.asking = false;
    for (const id of ['provider', 'model', 'skill', 'question', 'model-load', 'model-refresh'])
      $(id).disabled = false;
    refreshControls();
    showConversation();
    if (key === tutorKey() && $('tutor').contains(document.activeElement)) $('question').focus();
  }
};
$('question').onkeydown = (e) => {
  if ((e.metaKey || e.ctrlKey) && e.key === 'Enter') {
    e.preventDefault();
    $('ask-form').requestSubmit();
  }
};

async function init() {
  showProvider();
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
