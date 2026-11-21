'use strict';

const TutorReferences = (() => {
  const byId = (id) => document.getElementById(id);
  const editor = byId('code');
  const question = byId('question');
  const host = byId('tutor-references');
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
    if (key === tutorKey()) refresh();
  }

  function add(key, ref) {
    const items = get(key);
    if (items.length >= 8) throw Error('Attach up to eight references per question.');
    const duplicate = items.some((item) =>
      ref.type === 'image'
        ? item.id === ref.id
        : item.file === ref.file &&
          item.start === ref.start &&
          item.end === ref.end &&
          item.text === ref.text
    );
    if (duplicate) return;
    const length = items.reduce((n, item) => n + (item.text?.length || 0), ref.text?.length || 0);
    if (length > 24000) throw Error('Select up to 24,000 characters of code per question.');
    set(key, [...items, ref]);
  }

  function selection(start = editor.selectionStart, stop = editor.selectionEnd) {
    const file = byId('filepath').textContent;
    if (!file || start === stop) return null;
    const text = editor.value.slice(start, stop);
    if (text.length > 16000) throw Error('Choose a selection up to 16,000 characters.');
    const first = editor.value.slice(0, start).split('\n').length;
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
      group.append(view);
      if (onRemove) {
        const remove = button('×', () => onRemove(index), 'reference-remove');
        remove.setAttribute('aria-label', 'Remove ' + label);
        remove.disabled = state.asking;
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

  const fileInput = node('input');
  fileInput.type = 'file';
  fileInput.id = 'tutor-image-file';
  fileInput.accept = formats.join(',');
  fileInput.hidden = true;
  const actions = node('div');
  actions.className = 'reference-actions';
  const linesButton = button('Attach lines', attachSelection, 'light-button');
  linesButton.id = 'attach-lines';
  linesButton.title = 'Attach selected code, or copy it and paste it into your question';
  const imageButton = button('Attach image', () => fileInput.click(), 'light-button');
  imageButton.id = 'attach-tutor-image';
  imageButton.title = 'Choose an image or paste a screenshot into your question';
  actions.append(linesButton, imageButton, fileInput);
  const pending = node('div');
  pending.id = 'pending-references';
  host.append(actions, pending);

  function refresh() {
    const key = tutorKey();
    const disabled = !state.problem || state.asking;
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
    if (uploads.has(key)) pending.append(node('small', 'Attaching screenshot…'));
  }

  async function upload(file) {
    const key = tutorKey();
    try {
      if (!state.problem || state.asking) return;
      if (!formats.includes(file.type)) throw Error('Choose a PNG, JPEG, or WebP screenshot.');
      if (!file.size || file.size > 8 * 1024 * 1024) throw Error('Choose a screenshot up to 8 MiB.');
      uploads.set(key, (uploads.get(key) || 0) + 1);
      try {
        refresh();
        refreshControls();
        const ref = await api('tutor-image', {
          filename: file.name || 'screenshot',
          data: await imageData(file),
        });
        add(key, ref);
        if (key === tutorKey()) status('');
      } finally {
        const count = uploads.get(key) - 1;
        if (count) uploads.set(key, count);
        else uploads.delete(key);
        refresh();
        refreshControls();
      }
    } catch (error) {
      if (key === tutorKey()) status(error.message);
    }
  }

  fileInput.addEventListener('change', () => {
    const file = fileInput.files[0];
    fileInput.value = '';
    if (file) upload(file);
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
  });

  byId('tutor').addEventListener('paste', (event) => {
    if (!state.problem || state.asking) return;
    const clipboard = event.clipboardData;
    const file = Array.from(clipboard?.items || [])
      .find((item) => item.kind === 'file' && formats.includes(item.type))
      ?.getAsFile();
    if (file && (event.target === question || !event.target.matches('input, textarea'))) {
      event.preventDefault();
      upload(file);
      return;
    }
    if (event.target !== question || !clipboard) return;
    const plain = clipboard.getData('text/plain').replace(/\r\n/g, '\n');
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
        const source = editor.value;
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

  return { get, clear: (key) => set(key, []), chips, refresh, uploading: (key) => uploads.has(key) };
})();
