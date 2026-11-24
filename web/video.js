'use strict';

function createVideoPlayer(prefix, visible) {
  const part = name => document.getElementById(prefix + '-' + name);
  const player = part('player'), empty = part('empty'), status = part('status');
  const retry = part('retry'), source = part('source');
  let selected = null;
  let generation = 0;
  let lastSaved = 0;

  function savePosition() {
    if (selected && player.readyState >= 1 && player.currentTime > 0) {
      storage.set(selected.key, player.ended ? 0 : player.currentTime);
      lastSaved = Date.now();
    }
  }

  function load() {
    generation++;
    player.pause();
    if (player.hasAttribute('src')) {
      player.removeAttribute('src');
      player.load();
    }
    player.hidden = true;
    empty.hidden = true;
    if (!visible() || !selected) return;
    source.hidden = retry.hidden = !selected.url;
    if (!selected.url) {
      empty.hidden = false;
      status.textContent = 'This problem has no linked walkthrough.';
      return;
    }
    source.href = selected.url;
    source.textContent = selected.url.startsWith('https://www.youtube.com/') ? 'Watch on YouTube' : 'Open course lesson';
    player.hidden = false;
    const params = new URLSearchParams({ slug: selected.slug });
    if (selected.collection) params.set('collection', selected.collection);
    player.src = '/api/video?' + params;
  }

  player.addEventListener('loadedmetadata', () => {
    if (!selected) return;
    const time = storage.get(selected.key, 0);
    if (Number.isFinite(time) && time > 0 && time < player.duration - 2) player.currentTime = time;
  });
  player.addEventListener('timeupdate', () => {
    if (Date.now() - lastSaved > 5000) savePosition();
  });
  player.addEventListener('seeked', savePosition);
  player.addEventListener('ended', savePosition);
  window.addEventListener('pagehide', savePosition);

  player.addEventListener('error', async () => {
    if (!visible() || !selected?.url || !player.error || !player.hasAttribute('src')) return;
    const current = generation;
    let message = 'Playback failed. Retry or open the original video.';
    try {
      const response = await fetch(player.src, { method: 'HEAD' });
      if (response.status === 404) message = 'The local video is unavailable. Retry when the download finishes.';
    } catch { /* Keep the playback error when the server is unreachable. */ }
    if (generation !== current) return;
    player.hidden = true;
    empty.hidden = false;
    status.textContent = message;
  });
  retry.addEventListener('click', load);

  return {
    select(slug, title, url, collection) {
      if (selected?.slug === slug && selected.url === url && selected.collection === collection) {
        if (visible() && !player.hasAttribute('src')) load();
        return;
      }
      savePosition();
      selected = { slug, url, collection, key: 'video-time:' + (collection ? collection + '/' : '') + slug };
      part('caption').textContent = title;
      player.setAttribute('aria-label', title + ' walkthrough');
      load();
    },
    visibilityChanged() { savePosition(); load(); },
  };
}

const walkthroughPanel = document.getElementById('panel-video');
const walkthroughPlayer = createVideoPlayer('video', () => !walkthroughPanel.hidden);
walkthroughPanel.addEventListener('visibilitychange', walkthroughPlayer.visibilityChanged);
