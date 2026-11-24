'use strict';

const TutorConversations = (() => {
  const imported = new Set();
  const attempts = new Map();
  const outboxes = new Map();
  const outboxPrefix = 'algo-study:outbox:';

  // Keep the submitted text and attachments apart from the learner's next
  // draft until SQLite acknowledges this turn, including across a tab reload.
  function outbox(key) {
    if (!outboxes.has(key)) {
      let list = [];
      try { list = JSON.parse(sessionStorage.getItem(outboxPrefix + key)) || []; } catch { /* unavailable */ }
      outboxes.set(key, Array.isArray(list) ? list : []);
    }
    return outboxes.get(key);
  }
  function saveOutbox(key, list) {
    outboxes.set(key, list);
    try {
      if (list.length) sessionStorage.setItem(outboxPrefix + key, JSON.stringify(list));
      else sessionStorage.removeItem(outboxPrefix + key);
    } catch { /* In-memory recovery still works. */ }
  }
  function putOutgoing(key, turn) {
    saveOutbox(key, [...outbox(key).filter(item => item.token !== turn.token), turn]);
  }
  function removeOutgoing(key, token) {
    saveOutbox(key, outbox(key).filter(item => item.token !== token));
  }
  function reconcile(key, messages) {
    const list = outbox(key);
    if (!list.length) return;
    const committed = new Set(messages.map(item => item.request_id).filter(Boolean));
    const remaining = list.filter(turn => !committed.has(turn.request_id));
    if (list.length !== remaining.length) {
      saveOutbox(key, remaining);
      if (committed.has(pendingAttempt(key)?.id)) complete(key);
    }
  }

  function legacySources(slug, language) {
    const sources = new Set();
    try {
      for (const name of Object.keys(localStorage)) {
        const match = /^algo-study:(?:chat|chat-draft|reference-draft):(.+)$/.exec(name);
        if (!match) continue;
        let parts;
        try {
          parts = JSON.parse(match[1]);
        } catch {
          continue;
        }
        if (Array.isArray(parts) && parts.length === 5 && parts[0] === slug &&
            (!language || parts[1] === language) && ['codex', 'qode'].includes(parts[2])) sources.add(match[1]);
      }
    } catch {
      // Browser storage may be disabled. The workspace transcript still works.
    }
    return [...sources].sort();
  }

  async function read(exercise) {
    const imports = [];
    for (const source of legacySources(exercise.slug)) {
      const key = 'algo-study:chat:' + source;
      if (imported.has(key)) continue;
      const messages = storage.get('chat:' + source, []);
      if (Array.isArray(messages) && messages.length) imports.push({ key, messages });
    }
    if (!imports.length) return api('conversation?' + new URLSearchParams(exercise));
    // No old message had a timestamp. Import whole source conversations in a
    // stable order, keeping their authorship and each source's internal order.
    const snapshot = await api('conversation/import', { ...exercise, imports });
    const failed = new Set((snapshot.import_errors || []).map((item) => item.key));
    for (const source of imports) {
      if (!failed.has(source.key)) imported.add(source.key);
      if (snapshot.legacy_cleared || snapshot.cleared_sources?.includes(source.key)) {
        try { localStorage.removeItem(source.key); } catch { /* The server blocks future imports. */ }
      }
    }
    return snapshot;
  }

  function restoreDraft(exercise, sharedKey, settings) {
    if (storage.get('chat-draft:' + sharedKey, null) !== null || TutorReferences.get(sharedKey).length) return;
    const sources = legacySources(exercise.slug, exercise.language);
    const preferred = JSON.stringify([exercise.slug, exercise.language, ...settings]);
    const used = storage.get('imported-drafts:' + sharedKey, []);
    for (const source of [preferred, ...sources.filter((key) => key !== preferred)]) {
      if (used.includes(source)) continue;
      const text = storage.get('chat-draft:' + source, '');
      const references = storage.get('reference-draft:' + source, []);
      if (!text && !references.length) continue;
      storage.set('chat-draft:' + sharedKey, text);
      TutorReferences.replace(sharedKey, references);
      storage.set('imported-drafts:' + sharedKey, [...used, source]);
      break;
    }
  }

  // A lost HTTP response can follow a successful provider turn. Reuse its ID
  // when this tab retries the same question, including after a page reload.
  function pendingAttempt(key) {
    let pending = attempts.get(key);
    try {
      pending ??= JSON.parse(sessionStorage.getItem('algo-study:pending:' + key));
    } catch { /* In-memory retries still work. */ }
    return pending;
  }

  function requestId(key, payload) {
    const fields = [payload.question, payload.provider, payload.model, payload.skill, payload.references];
    if (payload.reasoning_effort || payload.speed) fields.push(payload.reasoning_effort, payload.speed);
    const signature = JSON.stringify(fields);
    let pending = pendingAttempt(key);
    if (pending?.signature !== signature) pending = { signature, id: crypto.randomUUID() };
    attempts.set(key, pending);
    try {
      sessionStorage.setItem('algo-study:pending:' + key, JSON.stringify(pending));
    } catch { /* The storage quota does not prevent sending. */ }
    return pending.id;
  }

  function complete(key) {
    attempts.delete(key);
    try {
      sessionStorage.removeItem('algo-study:pending:' + key);
    } catch { /* Storage may be unavailable. */ }
  }

  function forget(exercise, scope) {
    function affected(key) {
      let parts;
      try { parts = JSON.parse(key); } catch { return false; }
      if (!Array.isArray(parts) || parts.length < 2) return false;
      const current = parts[0] === exercise.slug;
      return scope === 'all' || (scope === 'current' ? current : !current);
    }
    const historyPrefix = 'algo-study:chat:';
    const pendingPrefix = 'algo-study:pending:';
    for (const key of attempts.keys()) if (affected(key)) complete(key);
    for (const key of outboxes.keys()) if (affected(key)) saveOutbox(key, []);
    try {
      for (const key of Object.keys(localStorage)) {
        if (key.startsWith(historyPrefix) && affected(key.slice(historyPrefix.length))) {
          localStorage.removeItem(key);
          imported.delete(key);
        }
      }
      for (const key of Object.keys(sessionStorage)) {
        if (key.startsWith(pendingPrefix) && affected(key.slice(pendingPrefix.length))) sessionStorage.removeItem(key);
        if (key.startsWith(outboxPrefix) && affected(key.slice(outboxPrefix.length))) sessionStorage.removeItem(key);
      }
    } catch { /* The server also blocks old browser imports after a clear. */ }
  }

  return { read, restoreDraft, requestId, complete, forget, outbox, putOutgoing, removeOutgoing, reconcile };
})();
