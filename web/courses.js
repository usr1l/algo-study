'use strict';

(() => {
  const dialog = $('design-library');
  const mode = $('design-view');
  const tabs = Array.from(dialog.querySelectorAll('[role="tab"]'));
  const player = createVideoPlayer('design', () => dialog.open);
  const dsa = 'data-structures-and-algorithms';
  const design = 'system-design';
  let active, catalogs, pending, selected;

  function tabFromHash() {
    if (location.hash === '#system-design') return design;
    if (location.hash === '#other-courses') return storage.get('course-tab', dsa) === design ? design : dsa;
    return tabs.find(tab => location.hash === '#other-courses/' + tab.dataset.course)?.dataset.course;
  }

  function selectionKey() {
    return active === design ? 'design-selection' : 'dsa-selection';
  }

  function render() {
    const list = $('design-lessons');
    list.replaceChildren();
    const catalog = catalogs[active];
    const outlines = active === design && mode.value === 'courses';
    for (const section of catalog.sections) {
      if (outlines && section.url === catalog.playlist) continue;
      const lessons = section.lessons.filter(lesson => outlines || lesson.video_id);
      if (!lessons.length) continue;
      list.append(element('h3', section.title));
      for (const lesson of lessons) {
        if (outlines) {
          const link = element('a', lesson.title);
          link.href = lesson.url;
          link.target = '_blank';
          link.rel = 'noopener noreferrer';
          list.append(link);
        } else {
          const button = element('button', lesson.title);
          button.type = 'button';
          button.dataset.slug = lesson.slug;
          button.setAttribute('aria-current', String(lesson.slug === selected.slug));
          button.addEventListener('click', () => choose(lesson));
          list.append(button);
        }
      }
    }
  }

  function choose(lesson) {
    selected = lesson;
    storage.set(selectionKey(), lesson.slug);
    player.select(lesson.slug, lesson.title, lesson.video_url || lesson.url, active);
    const link = $('design-original');
    link.href = lesson.url;
    link.hidden = false;
    for (const button of $('design-lessons').querySelectorAll('button')) {
      button.setAttribute('aria-current', String(button.dataset.slug === lesson.slug));
    }
  }

  function showLessons() {
    if (!dialog.open || !catalogs) return;
    const lessons = catalogs[active].sections.flatMap(section => section.lessons).filter(lesson => lesson.video_id);
    choose(lessons.find(lesson => lesson.slug === storage.get(selectionKey(), '')) || lessons[0]);
    render();
  }

  function activate(collection) {
    active = collection;
    storage.set('course-tab', active);
    for (const tab of tabs) {
      const current = tab.dataset.course === active;
      tab.setAttribute('aria-selected', String(current));
      tab.tabIndex = current ? 0 : -1;
      if (current) $('course-panel').setAttribute('aria-labelledby', tab.id);
    }
    mode.hidden = active !== design;
    showLessons();
  }

  async function open() {
    const collection = tabFromHash();
    if (!collection) {
      if (dialog.open) dialog.close();
      return;
    }
    if (!dialog.open) {
      $('video-player').pause();
      dialog.showModal();
    }
    activate(collection);
    if (catalogs || pending) return;
    $('design-error').hidden = true;
    try {
      pending = api('courses');
      catalogs = await pending;
      showLessons();
    } catch (error) {
      $('design-error').hidden = false;
      $('design-error').textContent = error.message;
    } finally {
      pending = null;
    }
  }

  for (const [index, tab] of tabs.entries()) {
    tab.onclick = () => {
      history.replaceState(null, '', '#other-courses/' + tab.dataset.course);
      open();
    };
    tab.onkeydown = event => {
      let next;
      if (event.key === 'Home') next = tabs[0];
      else if (event.key === 'End') next = tabs[tabs.length - 1];
      else if (event.key === 'ArrowRight') next = tabs[(index + 1) % tabs.length];
      else if (event.key === 'ArrowLeft') next = tabs[(index + tabs.length - 1) % tabs.length];
      else return;
      event.preventDefault();
      next.focus();
      next.click();
    };
  }
  mode.addEventListener('change', () => { if (catalogs) render(); });
  dialog.addEventListener('close', () => {
    player.visibilityChanged();
    if (tabFromHash()) history.replaceState(null, '', location.pathname + location.search);
  });
  window.addEventListener('hashchange', open);
  open();
})();
