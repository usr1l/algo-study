'use strict';

async function streamReply(payload, update) {
  const response = await fetch('/api/ask', {
    method: 'POST', headers: { 'Content-Type': 'application/json', Accept: 'application/x-ndjson' },
    body: JSON.stringify(payload),
  });
  if (!response.ok) {
    const error = Error((await response.json()).error || 'Tutor request failed.');
    error.status = response.status;
    throw error;
  }
  const reader = response.body.pipeThrough(new TextDecoderStream()).getReader();
  let buffer = '';
  try {
    while (true) {
      const {value, done} = await reader.read();
      if (done) throw Error('The tutor connection closed early. Send again to recover the turn.');
      buffer += value;
      let end;
      while ((end = buffer.indexOf('\n')) >= 0) {
        const line = buffer.slice(0, end);
        buffer = buffer.slice(end + 1);
        if (!line.trim()) continue;
        const event = JSON.parse(line);
        if (event.type === 'done') return event.snapshot;
        if (event.type === 'error') {
          const error = Error(event.text);
          error.status = event.status;
          throw error;
        }
        update(event);
      }
    }
  } finally {
    reader.releaseLock();
  }
}

function activityLine(item) {
  const line = element('div', undefined, 'activity-line');
  line.dataset.state = item.state;
  const mark = element('span', item.state === 'done' ? '✓' : item.state === 'failed' ? '!' : '…');
  mark.setAttribute('aria-label', item.state);
  line.append(mark, element('span', item.text));
  return line;
}

function turnActivity(items) {
  const details = element('details', undefined, 'turn-activity');
  details.append(element('summary', items.length === 1 ? '1 activity update' : items.length + ' activity updates'));
  for (const item of items) {
    details.append(item.type === 'activity' ? activityLine(item) : element('p', tutorReplyText(item.text)));
  }
  return details;
}

function liveReply(slug, provider) {
  const panel = element('section', undefined, 'turn live-turn');
  panel.setAttribute('aria-label', provider + ' live reply');
  panel.setAttribute('aria-live', 'off');
  const header = element('div', undefined, 'live-header');
  const phaseLabel = element('span', undefined, 'live-phase');
  phaseLabel.setAttribute('role', 'status');
  const quietLabel = element('small', undefined, 'live-quiet');
  const elapsed = element('span', '0:00', 'live-elapsed');
  elapsed.setAttribute('role', 'timer');
  elapsed.setAttribute('aria-label', 'Elapsed time');
  header.append(element('strong', provider, 'live-author'), phaseLabel, quietLabel, elapsed);
  panel.append(header);
  const items = new Map();
  const changed = new Set();
  let timer;
  const started = performance.now();
  let lastUpdate = started;
  let phase = 'Preparing your message…';
  function syncProgress() {
    if (slug !== state.problem?.slug) return;
    const now = performance.now();
    const seconds = Math.floor((now - started) / 1000);
    const quiet = Math.floor((now - lastUpdate) / 1000);
    elapsed.textContent = Math.floor(seconds / 60) + ':' + String(seconds % 60).padStart(2, '0');
    quietLabel.textContent = quiet >= 20 ? 'Last update ' + quiet + 's ago' : '';
    if (phaseLabel.textContent !== phase) phaseLabel.textContent = phase;
  }
  syncProgress();
  const clock = setInterval(syncProgress, 1000);

  const phases = new Map([
      ['Waiting for ' + provider + '…', 'Waiting…'], ['Starting ' + provider + '…', 'Starting…'],
      [provider + ' is replying…', 'Replying…'], [provider + ' is working…', 'Working…'],
  ]);
  function status(text) {
    phase = phases.get(text) || text;
    if (phaseLabel.textContent !== phase) phaseLabel.textContent = phase;
    phaseLabel.title = phase;
  }
  function draw() {
    timer = undefined;
    const log = $('conversation');
    const follow = log.scrollHeight - log.scrollTop - log.clientHeight < 48;
    for (const id of changed) {
      const item = items.get(id);
      if (!item) continue;
      if (!item.node) {
        item.node = element('div', undefined, item.type === 'activity' ? 'live-activity' : 'live-text chat-content');
        panel.append(item.node);
      }
      if (item.type === 'activity') item.node.replaceChildren(activityLine(item));
      else item.node.replaceChildren(markdown(tutorReplyText(item.text, true), true));
    }
    changed.clear();
    if (follow && panel.isConnected) log.scrollTop = log.scrollHeight;
  }
  function update(event) {
    lastUpdate = performance.now();
    if (event.type === 'status') {
      status(event.text);
      return;
    }
    if (event.type === 'remove') {
      items.get(event.id)?.node?.remove();
      items.delete(event.id);
      return;
    }
    if (!['delta','message','activity'].includes(event.type)) return;
    if (event.type === 'delta') status(provider + ' is replying…');
    else if (event.type === 'activity') status(event.state === 'running' ? event.text : provider + ' is working…');
    const item = items.get(event.id) || {text: ''};
    const firstText = event.type !== 'activity' && !item.text.trim() && Boolean(event.text.trim());
    item.text = event.type === 'delta' ? item.text + event.text : event.text;
    item.type = event.type;
    item.state = event.state;
    items.set(event.id, item);
    changed.add(event.id);
    if (firstText) {
      clearTimeout(timer);
      draw();
    } else if (timer === undefined) timer = setTimeout(draw, 45);
  }
  return {
    panel, update, syncProgress,
    finish() {
      clearTimeout(timer);
      clearInterval(clock);
    },
  };
}
