'use strict';

const QodePicker = (() => {
  const byId = id => document.getElementById(id);
  const field = byId('model');
  let loaded = [];
  let preference;
  let pending;
  let error = '';
  let checkedAt = 0;
  let editing = false;
  let loadingModel = false;
  let preparedKey, preparedUntil = 0;

  const selected = () => preference ??= storage.get('model:qode', '');
  const active = () => loaded.length === 1 ? loaded[0] : '';

  function prepare(switched = false) {
    if (byId('provider').value !== 'qode' || !state.problem || state.asking ||
        (!switched && !byId('question').value.trim())) return;
    const exercise = identity();
    const key = JSON.stringify([exercise.slug, selected(), conversation?.revision]);
    if (!switched && key === preparedKey && Date.now() < preparedUntil) return;
    preparedKey = key;
    preparedUntil = Date.now() + 45_000;
    api('qode-prepare', exercise).catch(() => { if (preparedKey === key) preparedUntil = Date.now() + 5_000; });
  }

  function render() {
    if (byId('provider').value !== 'qode') return;
    const current = active();
    if (!editing) field.value = selected() || current;
    field.placeholder = pending ? 'Detecting loaded model…' : 'Choose a model';
    const name = current || (loaded.length ? 'Multiple models' : 'Local model');
    byId('tutor-model-name').textContent = name;
    const toggle = byId('tutor-settings-toggle');
    toggle.title = current ? 'Qode model settings · Loaded: ' + current : 'Qode model settings';
    toggle.setAttribute('aria-label', toggle.title);
    const status = byId('model-status');
    if (loadingModel) return;
    if (error) status.textContent = error;
    else if (pending && !checkedAt) status.textContent = 'Checking Qode’s loaded model…';
    else if (current) status.textContent = field.value === current ? 'Currently loaded in Qode.' : 'Loaded: ' + current;
    else if (loaded.length) status.textContent = 'Multiple instances loaded: ' + loaded.join(', ');
    else status.textContent = 'No local model is loaded.';
  }

  function refresh() {
    if (pending) return pending;
    error = '';
    pending = api('models').then(inventory => {
      if (!Array.isArray(inventory.models) || !Array.isArray(inventory.loaded_models)) {
        throw Error('Qode returned an incomplete model inventory.');
      }
      loaded = inventory.loaded_models;
      byId('models').replaceChildren(...inventory.models.map(name => new Option(name, name)));
      checkedAt = Date.now();
    }).catch(cause => {
      loaded = [];
      checkedAt = 0;
      error = 'Could not detect the loaded model. ' + cause.message;
    }).finally(() => {
      pending = null;
      render();
    });
    render();
    return pending;
  }

  // Auto-detection never becomes a saved model choice. An explicit draft survives refreshes.
  field.addEventListener('input', () => {
    editing = true;
    preference = field.value.trim();
    storage.set('model:qode', preference);
    render();
  });
  field.addEventListener('blur', () => {
    editing = false;
    render();
  });
  field.addEventListener('change', () => prepare(true));

  async function loadSelected() {
    const model = field.value.trim();
    if (!model) throw Error('Choose a model to load.');
    loadingModel = true;
    byId('model-status').textContent = 'Loading ' + model + '…';
    try {
      await api('load-model', {model});
    } finally {
      if (pending) await pending;
      await refresh();
      loadingModel = false;
      render();
      prepare(true);
    }
  }

  async function selection() {
    if (selected()) return selected();
    // Send also verifies the selected weights on the server against the shared runtime.
    if (pending || !checkedAt || Date.now() - checkedAt >= 15_000) await refresh();
    return active();
  }

  window.addEventListener('focus', () => {
    if (byId('provider').value === 'qode' && !loadingModel && Date.now() - checkedAt > 15000) refresh();
  });
  return {refresh, loadSelected, selection, prepare};
})();
