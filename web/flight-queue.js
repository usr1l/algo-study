'use strict';

function createFlightQueue() {
  let ordered = [];
  let active = storage.get('practice-flight-queue', false) === true;
  let showing = false;
  let check;
  let changes = Promise.resolve();
  const pending = new Set();

  function setActive(value) {
    if (active === value) return;
    active = value;
    storage.set('practice-flight-queue', value);
  }

  function has(slug) {
    return ordered.some(problem => problem.slug === slug);
  }

  function load(slugs) {
    const catalog = new Map(state.problems.map(p => [p.slug, p]));
    ordered = slugs.map(slug => catalog.get(slug)).filter(Boolean);
    if (!ordered.length || (state.problem && !has(state.problem.slug))) setActive(false);
    check = null;
    $('flight-queue-view').textContent = 'Flight queue (' + ordered.length + ')';
  }

  function paintStar(button, slug, title, withText) {
    const starred = has(slug);
    button.textContent = withText ? (starred ? '★ Starred' : '☆ Star') : (starred ? '★' : '☆');
    const label = (starred ? 'Remove ' : 'Add ') + title + (starred ? ' from flight queue' : ' to flight queue');
    button.setAttribute('aria-label', label);
    button.title = label;
    button.setAttribute('aria-pressed', String(starred));
    button.disabled = pending.has(slug) || !slug || (withText && state.busy);
  }

  function refreshCurrentStar() {
    paintStar($('problem-star'), state.problem?.slug, state.problem?.title || 'problem', true);
  }

  function updateStar(slug, source) {
    if (!slug || pending.has(slug)) return;
    pending.add(slug);
    source.disabled = true;
    const starred = !has(slug);
    changes = changes.then(async () => {
      try {
        const data = await api('flight-queue', {slug, starred});
        load(data.flight_queue);
      } catch (error) {
        if ($('library').open) {
          $('library-errors').textContent = error.message;
          $('library-errors').hidden = false;
        } else notice(error.message);
      } finally {
        pending.delete(slug);
        refreshCurrentStar();
        if (showing && $('library').open) {
          const removingFocusedRow = source.isConnected && source !== $('problem-star');
          render();
          if (removingFocusedRow) ($('problem-list').querySelector('.flight-star') || $('all-problems-view')).focus();
        } else {
          const buttons = $('problem-list').querySelectorAll('button[data-queue-slug]');
          for (const button of buttons) {
            if (button.dataset.queueSlug === slug) paintStar(button, slug, button.dataset.title, false);
          }
        }
        refreshControls();
      }
    });
  }

  function starButton(problem) {
    const button = element('button', undefined, 'flight-star');
    button.type = 'button';
    button.dataset.queueSlug = problem.slug;
    button.dataset.title = problem.title;
    paintStar(button, problem.slug, problem.title, false);
    button.onclick = () => updateStar(problem.slug, button);
    return button;
  }

  function show(queue) {
    showing = queue;
    $('library-controls').hidden = queue;
    $('queue-controls').hidden = !queue;
    $('all-problems-view').setAttribute('aria-pressed', String(!queue));
    $('flight-queue-view').setAttribute('aria-pressed', String(queue));
    $('problem-list').setAttribute('aria-label', queue ? 'Flight queue problems' : 'Problems by topic');
    renderLibrary();
  }

  function render() {
    const list = $('problem-list');
    list.replaceChildren();
    $('practice-queue').textContent = active ? 'Leave queue' : 'Practice queue';
    $('practice-queue').disabled = !ordered.length || state.busy;
    $('check-queue').disabled = !ordered.length || Boolean(check?.running);
    $('queue-status').textContent = check?.status || '';
    for (const problem of ordered) {
      const row = libraryRow(problem, true);
      const result = check?.items?.get(problem.slug);
      if (result) {
        const details = element('div', undefined, 'queue-check-result');
        for (const [label, resource] of [['Tests', result.tests], ['Video', result.video]]) {
          const detail = element('span', label + ' · ' + resource.detail);
          detail.className = resource.ready ? 'ready' : 'missing';
          details.append(detail);
        }
        row.append(details);
      }
      list.append(row);
    }
    if (!ordered.length) list.append(element('p', 'Star a problem in All problems to add it to your flight queue.', 'muted'));
  }

  $('problem-star').onclick = event => updateStar(state.problem?.slug, event.currentTarget);
  $('all-problems-view').onclick = () => show(false);
  $('flight-queue-view').onclick = () => show(true);
  $('practice-queue').onclick = async () => {
    if (state.busy || !ordered.length) return;
    if (active || has(state.problem?.slug)) {
      setActive(!active);
    } else {
      try {
        await openProblem(ordered[0].slug, state.language, true);
      } catch (error) {
        $('queue-status').textContent = error.message;
        return;
      }
    }
    refreshControls();
    $('library').close();
  };
  $('check-queue').onclick = async () => {
    const request = {running: true, status: 'Checking local tests and videos…'};
    check = request;
    render();
    try {
      const data = await api('flight-check', {slugs: ordered.map(p => p.slug), language: state.language});
      request.items = new Map(data.items.map(item => [item.slug, item]));
      const ready = data.items.filter(item => item.ready).length;
      request.status = ready + ' of ' + data.items.length + ' ready for offline practice with video.';
    } catch (error) {
      request.status = error.message;
    } finally {
      request.running = false;
      if (check === request && showing) render();
    }
  };

  return {
    get active() { return active; }, get showing() { return showing; },
    pending: slug => pending.has(slug), settled: () => changes,
    navigation: () => active ? ordered : state.problems,
    has, load, setActive, refreshCurrentStar, starButton, show, render,
  };
}
