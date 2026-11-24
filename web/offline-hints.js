'use strict';

const offlineHints = (() => {
  const panel = document.getElementById('offline-hints');
  const steps = document.getElementById('hint-steps');
  const reveal = document.getElementById('reveal-hint');
  const reset = document.getElementById('reset-hints');
  let selected;
  let hints = [];

  function showNext() {
    const index = steps.childElementCount;
    if (index >= hints.length) return;
    const item = document.createElement('li');
    const body = document.createElement(index === 2 ? 'pre' : 'span');
    body.textContent = hints[index];
    item.append(body);
    steps.append(item);
    reveal.textContent = index === 0 ? 'Reveal approach' : 'Reveal pseudocode';
    reveal.hidden = index === hints.length - 1;
    reset.hidden = !reveal.hidden;
    if (reveal.hidden && panel.open) reset.focus();
  }
  function startOver() {
    steps.replaceChildren();
    reveal.hidden = false;
    reset.hidden = true;
    showNext();
  }
  reveal.addEventListener('click', showNext);
  reset.addEventListener('click', () => {
    startOver();
    reveal.focus();
  });
  return {
    select(slug, nextHints) {
      if (slug === selected) return;
      selected = slug;
      hints = nextHints || [];
      panel.open = false;
      panel.hidden = !hints.length;
      startOver();
    },
  };
})();
