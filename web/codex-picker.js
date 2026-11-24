'use strict';

const CodexPicker = (() => {
  const byId = (id) => document.getElementById(id);
  const model = byId('codex-model');
  const effort = byId('codex-effort');
  const speed = byId('codex-speed');
  const retry = byId('codex-catalog-retry');
  let catalog;
  let selectedId;
  const modesByModel = new Map();
  let refreshAfter = 0;
  let loading;
  let error = '';
  let preparedKey, preparedUntil = 0;

  const preference = () => selectedId ??= storage.get('model:codex', '');
  const activeModel = () => catalog?.models.find((entry) => entry.id === (preference() || catalog.default_model));
  const titleCase = (value) => value.charAt(0).toUpperCase() + value.slice(1);
  const effortLabel = (value) => value === 'xhigh' ? 'Extra high' : titleCase(value);

  function speedLabel(value, entry) {
    return entry?.speed_labels?.[value] || (value === 'priority' ? 'Fast' : titleCase(value));
  }

  function updateMode(select, choices, preferred, fallback, label) {
    select.replaceChildren(...choices.map((value) => new Option(label(value), value)));
    if (!choices.length) select.add(new Option('Default', ''));
    const defaultValue = choices.includes(fallback) ? fallback : choices[0] || '';
    select.value = choices.includes(preferred) ? preferred : defaultValue;
    select.disabled = Boolean(loading || state.asking || choices.length < 2);
  }

  function render() {
    const entry = activeModel();
    const selected = preference();
    const choices = catalog?.models || [];
    const native = choices.find((item) => item.id === catalog.default_model);
    model.replaceChildren(new Option(native ? 'Default (' + native.label + ')' : 'Codex default', ''));
    for (const item of choices) model.add(new Option(item.label, item.id));
    if (selected && !entry) {
      const missing = new Option(selected, selected);
      missing.disabled = true;
      model.add(missing);
    }
    model.value = selected;
    model.disabled = Boolean(loading || state.asking || !choices.length);
    if (entry && !modesByModel.has(entry.id)) {
      modesByModel.set(entry.id, storage.get('codex-options:' + entry.id, {}));
    }
    const saved = modesByModel.get(entry?.id) || {};
    updateMode(effort, entry?.efforts || [], saved.reasoning_effort, entry?.default_effort, effortLabel);
    updateMode(speed, entry?.speeds || [], saved.speed, entry?.default_speed, (value) => speedLabel(value, entry));
    retry.hidden = !error;
    retry.disabled = Boolean(loading || state.asking);
    const missingSelection = selected && catalog && !entry;
    byId('codex-catalog-status').textContent = error || (loading ? 'Loading Codex models…' :
      missingSelection ? 'The saved model is unavailable. Choose another model.' : '');
    if (byId('provider').value === 'codex') {
      const toggle = byId('tutor-settings-toggle');
      byId('tutor-model-name').textContent = entry?.label || 'Model settings';
      toggle.title = entry ? [entry.label, effort.selectedOptions[0].text + ' reasoning',
        speed.selectedOptions[0].text + ' speed'].join(' · ') : 'Codex model settings';
      toggle.setAttribute('aria-label', 'Codex model settings. ' + toggle.title);
    }
  }

  async function load() {
    if (loading) return loading;
    if (catalog && Date.now() < refreshAfter) return;
    error = '';
    loading = api('codex-models').then((response) => {
      if (!response.models?.some((entry) => entry.id === response.default_model)) {
        throw Error('Codex returned no default model.');
      }
      catalog = response;
      refreshAfter = Date.now() + 5 * 60_000;
    }).catch((cause) => {
      catalog = null;
      error = cause.message || 'Could not load the Codex model list.';
      throw cause;
    }).finally(() => {
      loading = null;
      render();
      if (document.activeElement === byId('question')) prepare();
    });
    render();
    return loading;
  }

  function open(force = false) {
    if (error && !force) return;
    load().catch(() => { /* The settings popover shows the error and Retry control. */ });
  }

  async function selection() {
    preparedUntil = 0;
    try {
      await load();
    } catch {
      throw Error('Could not verify the Codex model. Open model settings and retry.');
    }
    const entry = activeModel();
    if (!entry) throw Error('Choose an available model in Codex model settings.');
    return { model: entry.id, reasoning_effort: effort.value, speed: speed.value };
  }

  function prepare(switched = false) {
    const question = byId('question');
    if (byId('provider').value !== 'codex' || state.asking || !state.problem || (!switched && !question.value.trim())) return;
    const id = activeModel()?.id;
    if (!id) {
      if (switched) load().then(() => { if (activeModel()) prepare(true); }).catch(() => {});
      return;
    }
    const slug = state.problem.slug;
    const key = JSON.stringify([slug, id, conversation?.revision]);
    if (!switched && preparedKey === key && Date.now() < preparedUntil) return;
    preparedKey = key;
    preparedUntil = Date.now() + 45_000;
    // Send owns the model turn. Preparation never receives the draft or its attachments.
    api('codex-prepare', {model: id, slug}).then(result => {
      if (!result.available && preparedKey === key) preparedUntil = Date.now() + 5_000;
    }).catch(() => { if (preparedKey === key) preparedUntil = Date.now() + 5_000; });
  }

  function saveModes() {
    const entry = activeModel();
    if (!entry) return;
    const modes = { reasoning_effort: effort.value, speed: speed.value };
    modesByModel.set(entry.id, modes);
    storage.set('codex-options:' + entry.id, modes);
    render();
  }
  model.addEventListener('change', () => {
    selectedId = model.value;
    storage.set('model:codex', selectedId);
    render();
    prepare(true);
  });
  effort.addEventListener('change', saveModes);
  speed.addEventListener('change', saveModes);
  retry.addEventListener('click', () => open(true));
  return { open, render, selection, prepare, effortLabel, speedLabel };
})();
