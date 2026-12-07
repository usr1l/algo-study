'use strict';

(() => {
  const button = document.getElementById('codex-usage-check');
  const status = document.getElementById('codex-usage-status');
  const details = document.getElementById('codex-usage-details');
  const popup = document.getElementById('tutor-options');
  const provider = document.getElementById('provider');
  const percent = new Intl.NumberFormat(undefined, { maximumFractionDigits: 1 });
  const date = (seconds) => new Date(seconds * 1000).toLocaleString();
  let timer;
  let loading = false;
  let lastChecked = '';
  const active = () => popup.matches(':popover-open') && provider.value === 'codex' && !document.hidden;

  function paragraph(parent, text) {
    const p = document.createElement('p');
    p.textContent = text;
    parent.append(p);
    return p;
  }

  function windowLabel(window, fallback) {
    const mins = window.windowDurationMins;
    if (!(mins > 0)) return fallback;
    if (mins === 10080) return 'Weekly';
    if (mins % 1440 === 0) return `${mins / 1440}-day`;
    if (mins % 60 === 0) return `${mins / 60}-hour`;
    return `${mins}-minute`;
  }

  function render(result) {
    details.replaceChildren();
    const groups = Object.entries(result.rateLimitsByLimitId || {}).filter(([, value]) => value);
    if (!groups.length && result.rateLimits) groups.push(['codex', result.rateLimits]);
    for (const [id, bucket] of groups) {
      const section = document.createElement('section');
      paragraph(section, bucket.limitName || (id === 'codex' ? 'Codex' : id));
      let available = false;
      for (const [key, fallback] of [['primary', 'Primary limit'], ['secondary', 'Secondary limit']]) {
        const window = bucket[key];
        if (!window || !Number.isFinite(window.usedPercent)) continue;
        available = true;
        const left = Math.max(0, Math.min(100, 100 - window.usedPercent));
        const label = `${windowLabel(window, fallback)}: ${percent.format(left)}% left`;
        paragraph(section, label);
        const meter = document.createElement('meter');
        meter.min = 0;
        meter.max = 100;
        meter.value = left;
        meter.setAttribute('aria-label', label);
        section.append(meter);
        if (Number.isFinite(window.resetsAt)) paragraph(section, 'Resets ' + date(window.resetsAt));
      }
      const credits = bucket.credits;
      if (credits?.unlimited) {
        paragraph(section, 'Credits: unlimited');
      } else if (credits?.balance != null && credits.balance !== '') {
        paragraph(section, 'Credits remaining: ' + credits.balance);
      }
      if (!available) paragraph(section, 'Usage percentages are unavailable for this limit.');
      details.append(section);
    }
    if (!groups.length) paragraph(details, 'No usage limits are available for this account.');
  }

  async function refresh() {
    if (loading) return;
    loading = true;
    clearTimeout(timer);
    button.disabled = true;
    status.textContent = lastChecked ? 'Refreshing… Last checked ' + lastChecked : 'Checking Codex usage…';
    try {
      const result = await api('codex-usage');
      render(result);
      lastChecked = date(result.checked_at);
      status.textContent = 'Checked ' + lastChecked + '. Updates every 30 seconds while open.';
    } catch (error) {
      const message = error.message || 'Could not check Codex usage. Try again.';
      status.textContent = lastChecked ? message + ' Showing previous reading from ' + lastChecked + '.' : message;
    } finally {
      loading = false;
      button.disabled = false;
      button.textContent = 'Refresh usage';
      if (active()) timer = setTimeout(sync, 30_000);
    }
  }

  function sync() {
    clearTimeout(timer);
    if (active()) refresh();
  }

  button.addEventListener('click', refresh);
  popup.addEventListener('toggle', sync);
  provider.addEventListener('change', sync);
  document.addEventListener('visibilitychange', sync);
  window.addEventListener('focus', sync);
})();
