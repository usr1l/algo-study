'use strict';

function createPassingSolutions() {
  const pane = document.getElementById('passing-history');
  const list = document.getElementById('passing-versions');
  const labels = {python: 'Python 3', javascript: 'JavaScript', typescript: 'TypeScript', java: 'Java'};
  const dateFormat = new Intl.DateTimeFormat(undefined, {dateStyle: 'medium', timeStyle: 'medium'});
  let slug, revision = 0;
  function path(id) {
    const query = new URLSearchParams({slug});
    if (id !== undefined) query.set('id', id);
    return 'passing-solutions?' + query;
  }
  function versionRow(version) {
    const row = document.createElement('details');
    const date = dateFormat.format(new Date(version.passed_at));
    row.append(element('summary', labels[version.language] + ' · ' + date + ' · ' + version.case_count + ' passed'));
    let loading = false;
    row.ontoggle = async () => {
      if (!row.open || loading || row.querySelector('pre')) return;
      loading = true;
      row.querySelector('.error')?.remove();
      try {
        const {code} = await api(path(version.id));
        if (!row.isConnected) return;
        const pre = element('pre'), snippet = element('code');
        snippet.append(highlightCode(code));
        pre.append(snippet);
        row.append(pre);
      } catch (error) {
        row.append(element('p', error.message, 'error'));
      } finally {
        loading = false;
      }
    };
    return row;
  }
  async function refresh() {
    const current = ++revision;
    if (!pane.open || !slug) return;
    list.textContent = 'Loading saved solutions…';
    try {
      const {versions} = await api(path());
      if (current !== revision) return;
      list.replaceChildren(...versions.map(versionRow));
      if (!versions.length) list.textContent = 'Your first full-suite pass will appear here.';
    } catch (error) {
      if (current === revision) list.textContent = error.message;
    }
  }
  pane.ontoggle = refresh;
  return {refresh, select(next) {
    if (slug === next) return;
    slug = next;
    list.replaceChildren();
    refresh();
  }};
}
