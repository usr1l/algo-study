'use strict';

const TutorReferences = (() => {
  const byId = (id) => document.getElementById(id);
  const editor = byId('code');
  const question = byId('question');
  const tutor = byId('tutor');
  const drafts = new Map();
  const uploads = new Map();
  const clipboardType = 'application/x-algo-study-selection';
  const formats = ['image/png', 'image/jpeg', 'image/webp'];
  let copied = null;

  function node(tag, content) {
    const el = document.createElement(tag);
    if (content !== undefined) el.textContent = content;
    return el;
  }

  function button(label, action, className) {
    const el = node('button', label);
    el.type = 'button';
    el.className = className;
    el.addEventListener('click', action);
    return el;
  }

  function get(key) {
    if (!drafts.has(key)) {
      const items = storage.get('reference-draft:' + key, []);
      drafts.set(key, Array.isArray(items) ? items : []);
    }
    return drafts.get(key).slice();
  }

  function set(key, values) {
    drafts.set(key, values);
    storage.set('reference-draft:' + key, values);
    if (key === tutorKey()) {
      refresh();
      refreshControls();
    }
  }

  function consume(key, submitted) {
    const saved = storage.get('reference-draft:' + key, submitted);
    if (JSON.stringify(saved) === JSON.stringify(submitted)) set(key, []);
    else {
      drafts.set(key, saved);
      if (key === tutorKey()) refresh();
    }
  }

  function add(key, ref) {
    addMany(key, [ref]);
  }

  function addMany(key, refs) {
    const items = get(key);
    for (const ref of refs) {
      const duplicate = items.some(item => ref.type === 'image'
        ? item.id === ref.id
        : item.file === ref.file && item.start === ref.start && item.end === ref.end && item.text === ref.text);
      if (!duplicate) items.push(ref);
    }
    if (items.length > 8) throw Error('Attach up to eight references per question.');
    const length = items.reduce((n, item) => n + (item.text?.length || 0), 0);
    if (length > 24000) throw Error('Select up to 24,000 characters of code per question.');
    set(key, items);
  }

  function selection(start = solutionEditor.selection.from, stop = solutionEditor.selection.to) {
    const file = byId('filepath').textContent;
    if (!file || start === stop) return null;
    const source = solutionEditor.value;
    const text = source.slice(start, stop);
    if (text.length > 16000) throw Error('Choose a selection up to 16,000 characters.');
    const first = source.slice(0, start).split('\n').length;
    // A selection ending at column one does not include the following line.
    const last = first + text.split('\n').length - 1 - Number(text.endsWith('\n'));
    return { type: 'code', file, start: first, end: last, text };
  }

  function abbreviation(ref) {
    if (ref.type === 'image') return ref.name;
    return ref.file.split('/').pop() + ':L' + ref.start + (ref.start === ref.end ? '' : '-L' + ref.end);
  }

  const dialog = node('dialog');
  dialog.id = 'reference-preview';
  dialog.setAttribute('aria-labelledby', 'reference-title');
  const head = node('div');
  head.className = 'dialog-head';
  const title = node('h2');
  title.id = 'reference-title';
  head.append(
    title,
    button('Close', () => dialog.close(), 'light-button')
  );
  const preview = node('div');
  preview.className = 'reference-preview-body';
  dialog.append(head, preview);
  document.body.append(dialog);

  function inspect(ref) {
    title.textContent =
      ref.type === 'image'
        ? ref.name
        : ref.file + ' · L' + ref.start + (ref.start === ref.end ? '' : '-L' + ref.end);
    if (ref.type === 'image') {
      const img = node('img');
      img.alt = ref.name;
      img.src = '/api/tutor-image?' + new URLSearchParams({ id: ref.id });
      img.onerror = () => preview.replaceChildren(node('p', 'Screenshot unavailable on disk.'));
      preview.replaceChildren(img);
    } else {
      preview.replaceChildren(node('pre', ref.text));
    }
    if (!dialog.open) dialog.showModal();
  }

  function chips(refs, onRemove) {
    const list = node('div');
    list.className = 'reference-chips';
    for (const [index, ref] of (refs || []).entries()) {
      if (!ref || !['code', 'image'].includes(ref.type)) continue;
      const group = node('span');
      group.className = 'reference-chip';
      const label = abbreviation(ref);
      const view = button(label, () => inspect(ref), 'reference-view');
      view.title = 'Preview ' + label;
      if (ref.type === 'image') {
        const thumbnail = node('img');
        thumbnail.className = 'reference-thumbnail';
        thumbnail.alt = '';
        thumbnail.loading = 'lazy';
        thumbnail.draggable = false;
        thumbnail.src = '/api/tutor-image?' + new URLSearchParams({ id: ref.id });
        view.replaceChildren(thumbnail, node('span', label));
        view.classList.add('image-reference');
      }
      group.append(view);
      if (onRemove) {
        const remove = button('×', () => onRemove(index), 'reference-remove');
        remove.setAttribute('aria-label', 'Remove ' + label);
        group.append(remove);
      }
      list.append(group);
    }
    return list;
  }

  function status(message) {
    byId('ask-status').textContent = message;
  }

  function attachSelection() {
    try {
      const ref = selection();
      if (!ref) throw Error('Select one or more lines in the solution editor first.');
      add(tutorKey(), ref);
      status('');
      question.focus();
    } catch (e) {
      status(e.message);
    }
  }

  const fileInput = byId('tutor-image-file');
  const linesButton = byId('attach-lines');
  const imageButton = byId('attach-tutor-image');
  const attachToggle = byId('attach-toggle');
  const attachOptions = byId('attach-options');
  const pending = byId('pending-references');
  linesButton.addEventListener('click', () => {
    attachOptions.hidePopover();
    attachSelection();
  });
  imageButton.addEventListener('click', () => {
    attachOptions.hidePopover();
    fileInput.click();
  });

  function refresh() {
    const key = tutorKey();
    const disabled = !state.problem;
    attachToggle.disabled = disabled;
    linesButton.disabled = disabled;
    imageButton.disabled = disabled;
    pending.replaceChildren(
      chips(get(key), (i) =>
        set(
          key,
          get(key).filter((_, j) => j !== i)
        )
      )
    );
    if (uploads.has(key)) {
      const progress = node('small', 'Adding files…');
      progress.setAttribute('role', 'status');
      pending.append(progress);
    }
    pending.hidden = !uploads.has(key) && !pending.querySelector('.reference-chip');
  }

  const textTypes = new Map(Object.entries({
    py: 'python', js: 'javascript', ts: 'typescript', java: 'java', json: 'json',
    txt: 'text', md: 'markdown', csv: 'csv', log: 'text', yaml: 'yaml', yml: 'yaml', sql: 'sql', sh: 'sh',
  }));

  async function addFile(file, key) {
    const genericType = !file.type || file.type === 'application/octet-stream';
    if (formats.includes(file.type) || (genericType && /\.(?:png|jpe?g|webp)$/i.test(file.name))) {
      if (get(key).length >= 8) throw Error('Attach up to eight references per question.');
      if (!file.size || file.size > 8 * 1024 * 1024) throw Error('Choose an image up to 8 MiB.');
      add(key, await api('tutor-image', {
        filename: file.name || 'screenshot', data: await imageData(file),
      }));
      return;
    }
    const language = textTypes.get(file.name.split('.').pop().toLowerCase()) || (file.type.startsWith('text/') ? 'text' : '');
    if (!language) throw Error('Choose PNG, JPEG, WebP, or a plain-text or source file.');
    if (file.size > 64000) throw Error('Paste a smaller excerpt. A question holds 16,000 characters.');
    const source = (await file.text()).replace(/\r\n?/g, '\n');
    if (source.includes('\0')) throw Error('Choose a plain-text file.');
    const fence = '~'.repeat(Math.max(3, ...Array.from(source.matchAll(/^ {0,3}(~+)/gm), m => m[1].length + 1)));
    const name = file.name.replace(/[\r\n]/g, ' ');
    const block = name + '\n' + fence + language + '\n' + source + (source.endsWith('\n') ? '' : '\n') + fence;
    // A problem switch during a file read must keep its text with its original draft.
    const active = key === tutorKey();
    const draft = active ? question.value : storage.get('chat-draft:' + key, '');
    const start = active ? question.selectionStart : draft.length;
    const end = active ? question.selectionEnd : start;
    const insertion = (start ? '\n\n' : '') + block + (end < draft.length ? '\n\n' : '\n');
    const next = draft.slice(0, start) + insertion + draft.slice(end);
    if ([...next].length > questionLimit) throw Error('Paste a smaller excerpt. A question holds 16,000 characters.');
    if (active) {
      question.setRangeText(insertion, start, end, 'end');
      question.dispatchEvent(new Event('input', { bubbles: true }));
    } else storage.set('chat-draft:' + key, next);
  }

  async function addFiles(files) {
    if (!files.length || !state.problem) return;
    const key = tutorKey();
    uploads.set(key, (uploads.get(key) || 0) + 1);
    refresh();
    refreshControls();
    const errors = [];
    try {
      for (const file of files) {
        try { await addFile(file, key); }
        catch (error) { errors.push(file.name + ': ' + error.message); }
      }
    } finally {
      const count = uploads.get(key) - 1;
      if (count) uploads.set(key, count);
      else uploads.delete(key);
      refresh();
      refreshControls();
      if (key === tutorKey()) status(errors.join(' '));
    }
  }

  fileInput.addEventListener('change', () => {
    const files = Array.from(fileInput.files);
    fileInput.value = '';
    question.focus();
    addFiles(files);
  });

  function transferFiles(data) {
    const files = Array.from(data?.files || []);
    if (files.length) return files;
    return Array.from(data?.items || []).filter(item => item.kind === 'file')
      .map(item => item.getAsFile()).filter(Boolean);
  }

  function hasDraggedFiles(data) {
    return Array.from(data.types).includes('Files') || Array.from(data.items || []).some(item => item.kind === 'file');
  }

  tutor.addEventListener('dragover', event => {
    const data = event.dataTransfer;
    if (!hasDraggedFiles(data)) {
      // Some browsers expose a dragged web image as a URL instead of image bytes.
      if (data.types.includes('text/uri-list') && data.types.includes('text/html')) event.preventDefault();
      return;
    }
    event.preventDefault();
    const ready = Boolean(state.problem);
    data.dropEffect = ready ? 'copy' : 'none';
    tutor.classList.toggle('file-over', Boolean(ready));
  });
  tutor.addEventListener('dragleave', event => {
    if (!tutor.contains(event.relatedTarget)) tutor.classList.remove('file-over');
  });
  tutor.addEventListener('drop', event => {
    tutor.classList.remove('file-over');
    const data = event.dataTransfer;
    const files = transferFiles(data);
    if (files.length || hasDraggedFiles(data)) {
      event.preventDefault();
      if (!state.problem) return;
      question.focus({ preventScroll: true });
      addFiles(files);
    } else if (data.types.includes('text/uri-list') && /<img[\s>]/i.test(data.getData('text/html'))) {
      event.preventDefault();
      if (!state.problem) return;
      status('Your browser supplied an image link. Choose Copy Image on the original, then paste it here.');
    }
  });

  editor.addEventListener('copy', (event) => {
    copied = null;
    let ref;
    try {
      ref = selection();
    } catch {
      return;
    }
    if (!ref || !event.clipboardData) return;
    copied = { key: tutorKey(), ref };
    event.clipboardData.setData('text/plain', ref.text);
    try {
      event.clipboardData.setData(clipboardType, JSON.stringify(copied));
    } catch {
      /* Plain-text fallback. */
    }
    event.preventDefault();
  }, true);

  tutor.addEventListener('paste', (event) => {
    if (!state.problem) return;
    const clipboard = event.clipboardData;
    const files = transferFiles(clipboard);
    if (files.length && (event.target === question || !event.target.matches('input, textarea'))) {
      event.preventDefault();
      question.focus({ preventScroll: true });
      addFiles(files);
      return;
    }
    if (event.target !== question || !clipboard) return;
    const plain = clipboard.getData('text/plain').replace(/\r\n/g, '\n');
    if (composerCode.paste(event, plain)) return;
    const key = tutorKey();
    let entry = copied;
    try {
      const custom = clipboard.getData(clipboardType);
      if (custom) {
        entry = JSON.parse(custom);
      } else if (!entry || entry.key !== key || entry.ref.text !== plain) {
        // IDE clipboard text carries no source location. Infer it only when the
        // text identifies a unique whole line or a unique multi-line selection.
        if (!plain.trim() || plain.length > 16000) return;
        const source = solutionEditor.value;
        const start = source.indexOf(plain);
        if (start < 0 || source.indexOf(plain, start + 1) !== -1) return;
        const end = start + plain.length;
        const lineStart = source.lastIndexOf('\n', start - 1) + 1;
        const nextLine = source.indexOf('\n', end);
        const lineEnd = nextLine < 0 ? source.length : nextLine;
        if (
          !plain.includes('\n') &&
          (plain.trim().length < 5 || source.slice(lineStart, lineEnd).trim() !== plain.trim())
        )
          return;
        entry = { key, ref: selection(start, end) };
      }
    } catch {
      return;
    }
    if (
      !entry ||
      entry.key !== key ||
      entry.ref?.type !== 'code' ||
      entry.ref.file !== byId('filepath').textContent ||
      entry.ref.text !== plain ||
      typeof plain !== 'string' ||
      !plain.length
    )
      return;
    event.preventDefault();
    try {
      add(key, entry.ref);
      status('');
    } catch (error) {
      status(error.message);
    }
  });

  return { get, replace: set, addMany, consume, chips, refresh, uploading: (key) => uploads.has(key) };
})();
