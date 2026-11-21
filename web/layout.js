/* Four panels share a binary split tree. A drop splits its target at the chosen edge. */
(() => {
  const workspace = document.querySelector('.workspace');
  const panels = new Map(
    [...workspace.querySelectorAll('[data-panel]')].map((panel) => [panel.dataset.panel, panel])
  );
  const label = (id) => panels.get(id).getAttribute('aria-label');
  const storageKey = 'algo-study:panel-layout-v1';
  const mobile = window.matchMedia('(max-width: 760px)');
  const dialog = document.getElementById('dock-dialog');
  const sides = document.getElementById('dock-side');
  const targets = document.getElementById('dock-target');
  const labels = { left: 'Left of', right: 'Right of', top: 'Above', bottom: 'Below' };
  const announce = (message) => {
    document.getElementById('layout-announcement').textContent = message;
  };
  const split = (axis, a, b, ratio = 0.5) => ({ axis, a, b, ratio });
  const defaults = () =>
    split('x', 'problem', split('x', split('y', 'solution', 'tests', 0.67), 'tutor', 0.64), 0.29);
  let layout = load();
  let moving = null;

  function load() {
    try {
      const saved = JSON.parse(localStorage.getItem(storageKey));
      const found = [];
      function valid(node) {
        if (typeof node === 'string') {
          if (!panels.has(node) || found.includes(node)) return false;
          found.push(node);
          return true;
        }
        return (
          node &&
          ['x', 'y'].includes(node.axis) &&
          node.ratio > 0 &&
          node.ratio < 1 &&
          (node.mobileRatio === undefined || (node.mobileRatio > 0 && node.mobileRatio < 1)) &&
          valid(node.a) &&
          valid(node.b)
        );
      }
      if (valid(saved) && found.length === panels.size) return saved;
    } catch {
      /* Private browsing and obsolete layouts use the default. */
    }
    return defaults();
  }

  function persist() {
    try {
      localStorage.setItem(storageKey, JSON.stringify(layout));
    } catch {
      /* Keep session layout. */
    }
  }

  function drop(node, panel) {
    if (typeof node === 'string') return node === panel ? null : node;
    const a = drop(node.a, panel),
      b = drop(node.b, panel);
    return a && b ? { ...node, a, b } : a || b;
  }

  function dock(panel, target, side) {
    if (!target || panel === target) return;
    const before = side === 'top' || side === 'left';
    const axis = side === 'top' || side === 'bottom' ? 'y' : 'x';
    function insert(node) {
      if (node === target) return split(axis, before ? panel : target, before ? target : panel);
      if (typeof node === 'string') return node;
      return { ...node, a: insert(node.a), b: insert(node.b) };
    }
    layout = insert(drop(layout, panel));
    render();
    persist();
    panels.get(panel).querySelector('.dock-grip').focus({ preventScroll: true });
    announce(label(panel) + ' moved ' + labels[side].toLowerCase() + ' ' + label(target) + '.');
  }

  const axisOf = (node) => (mobile.matches ? 'y' : node.axis);
  const count = (node) => (typeof node === 'string' ? 1 : count(node.a) + count(node.b));

  function minimum(node, axis) {
    if (typeof node === 'string') return axis === 'x' ? 175 : 125;
    const a = minimum(node.a, axis),
      b = minimum(node.b, axis);
    return axisOf(node) === axis ? a + b + 10 : Math.max(a, b);
  }

  function draw(node) {
    if (typeof node === 'string') return panels.get(node);
    const axis = axisOf(node),
      horizontal = axis === 'x';
    const branch = document.createElement('div');
    branch.className = 'dock-split dock-' + axis;
    const first = draw(node.a),
      second = draw(node.b);
    const bar = document.createElement('div');
    bar.tabIndex = 0;
    bar.className = 'dock-divider';
    bar.setAttribute('role', 'separator');
    bar.setAttribute('aria-label', horizontal ? 'Resize panel widths' : 'Resize panel heights');
    bar.setAttribute('aria-orientation', horizontal ? 'vertical' : 'horizontal');
    bar.title = 'Drag to resize or use the arrow keys';
    branch.append(first, bar, second);
    let ratio = mobile.matches ? node.mobileRatio ?? count(node.a) / count(node) : node.ratio;

    function paint() {
      first.style.flexGrow = String(ratio);
      second.style.flexGrow = String(1 - ratio);
      bar.setAttribute('aria-valuenow', String(Math.round(ratio * 100)));
    }
    paint();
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
      if (mobile.matches) node.mobileRatio = ratio;
      else node.ratio = ratio;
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
    // Retain the live panel elements, including editor text and chat attachments.
    workspace.replaceChildren(draw(layout));
  }

  function choose(id) {
    moving = id;
    document.getElementById('dock-title').textContent = 'Move ' + label(id).toLowerCase();
    targets.replaceChildren(
      ...[...panels.keys()].filter((key) => key !== id).map((key) => new Option(label(key), key))
    );
    sides.replaceChildren(
      ...Object.entries(labels)
        .filter(([key]) => !mobile.matches || key === 'top' || key === 'bottom')
        .map(([key, text]) => new Option(text, key))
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

  function enableDrag(handle, panel, id) {
    handle.addEventListener('pointerdown', (e) => {
      const control = e.target.closest('button, select, label, input, a');
      if (e.button !== 0 || !e.isPrimary || (control && !control.matches('.dock-grip'))) return;
      let dragging = false,
        target = null,
        side = null;
      const pointerSurface = e.target.closest('.dock-grip') || handle;
      pointerSurface.setPointerCapture(e.pointerId);
      function move(event) {
        if (!dragging && Math.hypot(event.clientX - e.clientX, event.clientY - e.clientY) < 6) return;
        dragging = true;
        workspace.classList.add('docking');
        if (target) delete target.dataset.dockEdge;
        target = document.elementFromPoint(event.clientX, event.clientY)?.closest('[data-panel]');
        if (!target || target === panel) {
          target = null;
          return;
        }
        const rect = target.getBoundingClientRect();
        const x = (event.clientX - rect.left) / rect.width,
          y = (event.clientY - rect.top) / rect.height;
        const edges = { top: y, bottom: 1 - y };
        if (!mobile.matches) Object.assign(edges, { left: x, right: 1 - x });
        side = Object.keys(edges).reduce((best, current) =>
          edges[current] < edges[best] ? current : best
        );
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
          if (target && event.type === 'pointerup') dock(id, target.dataset.panel, side);
        }
      }
      pointerSurface.addEventListener('pointermove', move);
      pointerSurface.addEventListener('pointerup', end);
      pointerSurface.addEventListener('pointercancel', end);
    });
  }

  for (const [id, panel] of panels) {
    const bar = panel.querySelector('.section-bar, .console-nav');
    const grip = document.createElement('button');
    grip.className = 'dock-grip';
    grip.type = 'button';
    grip.title = 'Drag to dock, or click to choose a position';
    grip.setAttribute('aria-label', 'Move ' + label(id).toLowerCase());
    grip.setAttribute('aria-haspopup', 'dialog');
    grip.addEventListener('click', () => choose(id));
    if (bar.classList.contains('console-nav')) {
      const head = document.createElement('div');
      head.className = 'section-bar tests-header';
      bar.before(head);
      head.append(grip, bar);
      enableDrag(head, panel, id);
    } else {
      bar.prepend(grip);
      enableDrag(bar, panel, id);
    }
  }
  mobile.addEventListener('change', render);
  render();
})();
