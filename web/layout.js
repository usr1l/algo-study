/* Each leaf of the split tree holds a tab group. Panel DOM survives moves and switches. */
(() => {
  const workspace = document.querySelector('.workspace');
  const panels = new Map(
    [...workspace.querySelectorAll('[data-panel]')].map((panel) => [panel.dataset.panel, panel])
  );
  const label = (id) => panels.get(id).getAttribute('aria-label');
  const storageKey = 'algo-study:tab-layout-v2';
  const mobile = window.matchMedia('(max-width: 639px)');
  const compact = window.matchMedia('(max-width: 1120px)');
  const dialog = document.getElementById('dock-dialog');
  const sides = document.getElementById('dock-side');
  const targets = document.getElementById('dock-target');
  const labels = { tab: 'As a tab with', left: 'Left of', right: 'Right of', top: 'Above', bottom: 'Below' };
  const announce = message => { document.getElementById('layout-announcement').textContent = message; };
  const split = (axis, a, b, ratio = 0.5) => ({ axis, a, b, ratio });
  const group = (...tabs) => ({ tabs, active: tabs[0] });
  const isGroup = node => Array.isArray(node?.tabs);
  const defaults = () => ({
    ...split('x', group('problem', 'solutions', 'video'), split('x', split('y', group('solution'), group('tests', 'scratch'), 0.67), group('tutor'), 0.64), 0.29),
    tabletDefault: split('x', split('y', group('problem', 'solutions', 'video'), group('tests', 'scratch'), 0.52),
      split('y', group('solution'), group('tutor'), 0.55), 0.36),
  });
  // Older layouts stored each panel as a string. Keep the user's splits and divider sizes.
  function upgrade(node) {
    if (node === 'problem') return group('problem', 'solutions');
    if (node === 'tests') return group('tests', 'scratch');
    if (typeof node === 'string') return group(node);
    if (!node || isGroup(node)) return node;
    return { ...node, a: upgrade(node.a), b: upgrade(node.b),
      ...(node.tabletDefault && { tabletDefault: upgrade(node.tabletDefault) }) };
  }
  const video = panels.get('video');
  let layout = load();
  let displayed;
  let moving = null;

  function validLayout(tree) {
    const found = new Set();
    function valid(node) {
      if (isGroup(node)) {
        return node.tabs.includes(node.active) && node.tabs.every(id => {
          if (!panels.has(id) || found.has(id)) return false;
          found.add(id);
          return true;
        });
      }
      return (
        node &&
        ['x', 'y'].includes(node.axis) &&
        node.ratio > 0 &&
        node.ratio < 1 &&
        (node.tabletRatio === undefined || (node.tabletRatio > 0 && node.tabletRatio < 1)) &&
        (node.mobileRatio === undefined || (node.mobileRatio > 0 && node.mobileRatio < 1)) &&
        valid(node.a) &&
        valid(node.b)
      );
    }
    return valid(tree) && found.size === panels.size;
  }

  function load() {
    try {
      let saved = JSON.parse(localStorage.getItem(storageKey));
      if (!saved) {
        const legacy = 'algo-study:panel-layout-v1';
        const withVideo = localStorage.getItem(legacy + ':video-open') === 'true';
        saved = upgrade(JSON.parse(localStorage.getItem(legacy + (withVideo ? ':video' : ''))));
        if (saved && !withVideo) {
          const add = old => ({...old, tabs: [...old.tabs, 'video']});
          const tablet = saved.tabletDefault;
          saved = replaceGroup(saved, 'problem', add);
          if (tablet) saved.tabletDefault = replaceGroup(tablet, 'problem', add);
        }
      }
      if (validLayout(saved) && (!saved.tabletDefault || validLayout(saved.tabletDefault))) return saved;
    } catch { /* Private browsing or an obsolete layout. */ }
    return defaults();
  }
  function persist() {
    try { localStorage.setItem(storageKey, JSON.stringify(layout)); } catch { /* Keep session layout. */ }
  }

  function replaceGroup(node, target, change) {
    if (isGroup(node)) return node.tabs.includes(target) ? change(node) : node;
    const a = replaceGroup(node.a, target, change), b = replaceGroup(node.b, target, change);
    return a && b ? { ...node, a, b } : a || b;
  }

  function dock(id, target, side) {
    if (!target || id === target) return;
    const without = replaceGroup(displayed, id, old => {
      const tabs = old.tabs.filter(tab => tab !== id);
      return tabs.length ? { tabs, active: old.active === id ? tabs[0] : old.active } : null;
    });
    let pair;
    layout = replaceGroup(without, target, dest => {
      if (side === 'tab') return { tabs: [...dest.tabs, id], active: id };
      const across = side === 'left' || side === 'right';
      const before = side === 'top' || side === 'left';
      const moved = group(id);
      pair = split(across ? 'x' : 'y', before ? moved : dest, before ? dest : moved);
      if (across && mobile.matches) pair.mobileSideBySide = true;
      return pair;
    });
    // A horizontal split nested inside another column would stack on a small screen.
    if (pair?.axis === 'x' && compact.matches) {
      setAxes(layout);
      if (axes.get(pair) !== 'x') {
        const rest = replaceGroup(without, target, () => null);
        if (rest) {
          const bounds = rendered.get(target).shell.getBoundingClientRect();
          const below = bounds.top + bounds.height / 2 > workspace.getBoundingClientRect().top + workspace.clientHeight / 2;
          layout = below ? split('y', rest, pair) : split('y', pair, rest);
        }
      }
    }
    delete layout.tabletDefault;
    render();
    persist();
    rendered.get(id).buttons.get(id).focus({ preventScroll: true });
    announce(label(id) + ' moved ' + labels[side].toLowerCase() + ' ' + label(target) + '.');
  }

  const rendered = new Map();
  function activate(id) {
    const view = rendered.get(id);
    if (!view || view.node.active === id) return;
    view.node.active = id;
    showTab(view);
    persist();
  }

  function showTab(view) {
    const {node, shell, strip, grip, buttons} = view;
    const activePanel = panels.get(node.active);
    const videoWasVisible = !video.hidden;
    shell.dataset.activeTab = node.active;
    for (const id of node.tabs) {
      const selected = id === node.active, button = buttons.get(id);
      button.setAttribute('aria-selected', String(selected));
      button.tabIndex = selected ? 0 : -1;
      panels.get(id).hidden = !selected;
    }
    activePanel.querySelector('.section-bar').prepend(grip, strip);
    grip.setAttribute('aria-label', 'Move ' + label(node.active));
    if (node.tabs.includes('video') && videoWasVisible !== !video.hidden) video.dispatchEvent(new Event('visibilitychange'));
  }

  function drawGroup(node) {
    const shell = document.createElement('div');
    shell.className = 'dock-group';
    const strip = document.createElement('div');
    strip.className = 'dock-tabs';
    strip.setAttribute('role', 'tablist');
    strip.setAttribute('aria-label', 'Panel tabs');
    const buttons = new Map();
    const grip = document.createElement('button');
    grip.className = 'dock-grip';
    grip.type = 'button';
    grip.title = 'Move the selected tab';
    grip.setAttribute('aria-haspopup', 'dialog');
    grip.onclick = () => choose(node.active);
    enableDrag(grip, () => node.active);
    const view = {node, shell, strip, grip, buttons};
    for (const id of node.tabs) {
      const panel = panels.get(id);
      shell.append(panel);
      const button = document.createElement('button');
      button.type = 'button';
      button.id = id + '-tab';
      button.dataset.tab = id;
      button.textContent = label(id);
      button.setAttribute('role', 'tab');
      button.setAttribute('aria-controls', panel.id);
      button.title = 'Drag to the center to stack tabs, or to an edge to split';
      button.onclick = () => activate(id);
      button.oncontextmenu = e => { e.preventDefault(); choose(id); };
      button.onkeydown = e => {
        if (e.shiftKey && e.key === 'F10') { e.preventDefault(); choose(id); return; }
        const index = node.tabs.indexOf(id);
        const target = { ArrowLeft: (index + node.tabs.length - 1) % node.tabs.length,
          ArrowRight: (index + 1) % node.tabs.length, Home: 0, End: node.tabs.length - 1 }[e.key];
        if (target === undefined) return;
        e.preventDefault();
        activate(node.tabs[target]);
        buttons.get(node.tabs[target]).focus();
      };
      buttons.set(id, button);
      strip.append(button);
      enableDrag(button, () => id);
      rendered.set(id, view);
    }
    showTab(view);
    return shell;
  }

  const count = node => isGroup(node) ? 1 : count(node.a) + count(node.b);
  const axes = new Map();
  const updateSplits = new Set();

  function setAxes(node, hasColumns = false) {
    if (isGroup(node)) return;
    const horizontal = node.axis === 'x' && (!mobile.matches || node.mobileSideBySide === true)
      && !(compact.matches && hasColumns);
    axes.set(node, horizontal ? 'x' : 'y');
    setAxes(node.a, hasColumns || horizontal);
    setAxes(node.b, hasColumns || horizontal);
  }

  function minimum(node, axis) {
    if (isGroup(node)) return axis === 'x' ? 175 : 125;
    const a = minimum(node.a, axis),
      b = minimum(node.b, axis);
    return axes.get(node) === axis ? a + b + 10 : Math.max(a, b);
  }

  function draw(node) {
    if (isGroup(node)) return drawGroup(node);
    const branch = document.createElement('div');
    const first = draw(node.a),
      second = draw(node.b);
    const bar = document.createElement('div');
    bar.tabIndex = 0;
    bar.className = 'dock-divider';
    bar.setAttribute('role', 'separator');
    bar.title = 'Drag to resize or use the arrow keys';
    branch.append(first, bar, second);
    let axis, horizontal, ratioKey, ratio;

    function paint() {
      first.style.flexGrow = String(ratio);
      second.style.flexGrow = String(1 - ratio);
      bar.setAttribute('aria-valuenow', String(Math.round(ratio * 100)));
    }
    function update() {
      axis = axes.get(node);
      horizontal = axis === 'x';
      branch.className = 'dock-split dock-' + axis;
      bar.setAttribute('aria-label', horizontal ? 'Resize panel widths' : 'Resize panel heights');
      bar.setAttribute('aria-orientation', horizontal ? 'vertical' : 'horizontal');
      ratioKey = mobile.matches ? 'mobileRatio' : compact.matches ? 'tabletRatio' : 'ratio';
      ratio = node[ratioKey];
      if (ratio === undefined) {
        if (mobile.matches || axis !== node.axis) ratio = count(node.a) / count(node);
        else if (horizontal) ratio = Math.max(0.35, Math.min(0.65, node.ratio));
        else ratio = node.ratio;
      }
      paint();
    }
    updateSplits.add(update);
    function resize(value) {
      const size = horizontal
        ? branch.clientWidth - bar.offsetWidth
        : branch.clientHeight - bar.offsetHeight;
      if (size <= 0) return;
      const a = minimum(node.a, axis),
        b = minimum(node.b, axis);
      // Keep both sides reachable, including unusually narrow nested splits.
      const space = Math.min(1, (size * 0.85) / (a + b));
      ratio = Math.max((a * space) / size, Math.min(value, 1 - (b * space) / size));
      node[ratioKey] = ratio;
      paint();
    }
    bar.addEventListener('pointerdown', (e) => {
      if (e.button !== 0 || !e.isPrimary) return;
      e.preventDefault();
      bar.setPointerCapture(e.pointerId);
      bar.focus({ preventScroll: true });
      const rect = branch.getBoundingClientRect();
      const length = horizontal ? rect.width - bar.offsetWidth : rect.height - bar.offsetHeight;
      const start = horizontal ? e.clientX : e.clientY;
      const previous = ratio;
      const move = (event) =>
        resize(previous + ((horizontal ? event.clientX : event.clientY) - start) / length);
      bar.addEventListener('pointermove', move);
      bar.addEventListener(
        'lostpointercapture',
        () => {
          bar.removeEventListener('pointermove', move);
          persist();
        },
        { once: true }
      );
    });
    bar.addEventListener('keydown', (e) => {
      const keys = horizontal ? ['ArrowLeft', 'ArrowRight'] : ['ArrowUp', 'ArrowDown'];
      if (!keys.includes(e.key)) return;
      e.preventDefault();
      resize(ratio + (e.key === keys[0] ? -0.04 : 0.04));
      persist();
    });
    return branch;
  }

  function render() {
    const tree = compact.matches && !mobile.matches ? layout.tabletDefault ?? layout : layout;
    axes.clear();
    setAxes(tree);
    if (tree !== displayed) {
      const focus = workspace.contains(document.activeElement) && document.activeElement;
      const player = video.querySelector('video');
      const playing = !video.hidden && !player.paused;
      displayed = tree;
      updateSplits.clear();
      for (const view of new Set(rendered.values())) { view.strip.remove(); view.grip.remove(); }
      rendered.clear();
      workspace.replaceChildren(draw(tree));
      if (playing && !video.hidden) player.play().catch(() => {});
      if (focus && focus.isConnected) focus.focus({ preventScroll: true });
    }
    for (const update of updateSplits) update();
  }

  sides.replaceChildren(...Object.entries(labels).map(([key, text]) => new Option(text, key)));

  function choose(id) {
    moving = id;
    document.getElementById('dock-title').textContent = 'Move ' + label(id).toLowerCase();
    targets.replaceChildren(
      ...[...panels.keys()].filter((key) => key !== id).map((key) => new Option(label(key), key))
    );
    dialog.showModal();
    sides.focus();
  }

  document.getElementById('dock-form').addEventListener('submit', (e) => {
    e.preventDefault();
    dialog.close();
    dock(moving, targets.value, sides.value);
  });
  document.getElementById('reset-layout').addEventListener('click', () => {
    dialog.close();
    layout = defaults();
    render();
    persist();
    announce('Default panel layout restored.');
  });

  function enableDrag(handle, currentId) {
    handle.addEventListener('pointerdown', (e) => {
      if (e.button !== 0 || !e.isPrimary) return;
      if (handle.classList.contains('section-bar') && e.target.closest('button,select,label,input,a,[role="tablist"]')) return;
      const id = currentId();
      let dragging = false, target = null, targetId = null, side = null;
      const pointerSurface = handle;
      pointerSurface.setPointerCapture(e.pointerId);
      function move(event) {
        if (!dragging && Math.hypot(event.clientX - e.clientX, event.clientY - e.clientY) < 6) return;
        dragging = true;
        workspace.classList.add('docking');
        if (target) delete target.dataset.dockEdge;
        const hit = document.elementFromPoint(event.clientX, event.clientY);
        target = hit?.closest('.dock-group');
        if (!target) return;
        const tab = hit.closest('[data-tab]');
        targetId = tab?.dataset.tab || target.dataset.activeTab;
        const rect = target.getBoundingClientRect();
        const x = (event.clientX - rect.left) / rect.width, y = (event.clientY - rect.top) / rect.height;
        const edges = { top: y, bottom: 1 - y, left: x, right: 1 - x };
        side = Object.keys(edges).reduce((best, k) => edges[k] < edges[best] ? k : best);
        if (tab || edges[side] > 0.24) side = 'tab';
        if (targetId === id && side !== 'tab') targetId = rendered.get(id).node.tabs.find(other => other !== id);
        if (!targetId || targetId === id) { target = null; return; }
        target.dataset.dockEdge = side;
      }
      function end(event) {
        pointerSurface.removeEventListener('pointermove', move);
        pointerSurface.removeEventListener('pointerup', end);
        pointerSurface.removeEventListener('pointercancel', end);
        if (target) delete target.dataset.dockEdge;
        workspace.classList.remove('docking');
        if (dragging) {
          // A click follows a pointerup; only a deliberate tap opens the move menu.
          const suppress = (click) => {
            click.preventDefault();
            click.stopImmediatePropagation();
          };
          pointerSurface.addEventListener('click', suppress, { once: true, capture: true });
          setTimeout(() => pointerSurface.removeEventListener('click', suppress, true), 0);
          if (target && event.type === 'pointerup') dock(id, targetId, side);
        }
      }
      pointerSurface.addEventListener('pointermove', move);
      pointerSurface.addEventListener('pointerup', end);
      pointerSurface.addEventListener('pointercancel', end);
    });
  }

  const shortcuts = document.createElement('nav');
  shortcuts.className = 'panel-shortcuts';
  shortcuts.setAttribute('aria-label', 'Jump to panel');
  workspace.before(shortcuts);
  for (const [id, panel] of panels) {
    if (!panel.id) panel.id = 'panel-' + id;
    const link = document.createElement('a');
    link.href = '#' + panel.id;
    link.textContent = label(id);
    link.onclick = () => activate(id);
    shortcuts.append(link);
    panel.setAttribute('role', 'tabpanel');
    panel.setAttribute('aria-labelledby', id + '-tab');
    const header = panel.querySelector('.section-bar');
    header.querySelector('h2').classList.add('sr-only');
    enableDrag(header, () => id);
  }
  window.StudyLayout = {activate};
  mobile.addEventListener('change', render);
  compact.addEventListener('change', render);
  render();
})();
