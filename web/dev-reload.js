// Only the development server loads this script.
(() => {
  const initial = document.currentScript.dataset;
  let css = initial.css;
  let waiting = false;

  function updateStyles(version) {
    return Promise.all(
      [...document.querySelectorAll('link[rel="stylesheet"]')].map((old) => {
        const url = new URL(old.href);
        url.searchParams.set('dev', version);
        const fresh = old.cloneNode();
        fresh.href = url.href;
        return new Promise((resolve, reject) => {
          fresh.onload = () => {
            old.remove();
            resolve();
          };
          fresh.onerror = () => {
            fresh.remove();
            reject(new Error('Stylesheet unavailable'));
          };
          old.after(fresh);
        });
      })
    );
  }

  function hasUnfinishedWork() {
    // Never save or overwrite learner files as a side effect of source edits.
    // A script containing a syntax error may never initialize the workbench.
    // Once fixed, a clean tab should still pick up the repaired version.
    if (typeof dirty !== 'function' || typeof TutorReferences === 'undefined') {
      return document.querySelector('dialog[open]') || Boolean(document.querySelector('#code .cm-content')?.textContent);
    }
    return (
      dirty() || autosave.writing ||
      state.busy ||
      state.asking ||
      document.querySelector('dialog[open]') ||
      $('question').value ||
      TutorReferences.uploading(tutorKey()) ||
      TutorReferences.get(tutorKey()).length ||
      $('draft').value !== prettify(template) ||
      pastedFile ||
      $('upload').files.length ||
      (state.problem && $('scratch').value !== JSON.stringify(state.problem.cases[0]?.args ?? []))
    );
  }

  async function check() {
    try {
      const response = await fetch('/api/dev-version', { cache: 'no-store' });
      if (!response.ok) return;
      const version = await response.json();
      if (version.css !== css) {
        await updateStyles(version.css);
        css = version.css;
      }
      if (version.page !== initial.page) {
        if (!hasUnfinishedWork()) {
          location.reload();
          return;
        }
        if (!waiting) {
          notice('Development update ready. Finish your current edit or reload when ready.');
          waiting = true;
        }
      }
    } catch {
      // Nodemon briefly closes the listener while restarting the Python server.
    } finally {
      setTimeout(check, document.hidden ? 2500 : 650);
    }
  }

  setTimeout(check, 650);
})();
