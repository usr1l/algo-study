'use strict';

function createVoiceInput({ input, button, status, key, insert, limit }) {
  const Recognition = window.SpeechRecognition || window.webkitSpeechRecognition;
  let session = null;
  let inserting = false;

  function paint() {
    const active = Boolean(session);
    button.setAttribute('aria-pressed', String(active));
    button.setAttribute('aria-label', active ? 'Stop voice input' : 'Start voice input');
    button.title = active ? 'Stop voice input' : 'Dictate with your browser speech service; audio may be processed online';
    button.querySelector('use').setAttribute('href', '/message-icons.svg#' + (active ? 'stop' : 'microphone'));
  }

  function cancel(message = 'Voice input stopped.') {
    if (!session) return;
    const old = session;
    session = null;
    button.disabled = false;
    try { old.recognition.abort(); }
    catch { /* The browser may already have ended recognition. */ }
    status.textContent = message;
    paint();
  }

  button.addEventListener('click', () => {
    if (session) {
      try {
        session.recognition.stop();
        button.disabled = true;
        status.textContent = 'Finishing voice input…';
      } catch { cancel(); }
      return;
    }
    let current;
    try {
      const recognition = new Recognition();
      current = { recognition, key: key(), draft: input.value, added: false, next: 0 };
      session = current;
      recognition.lang = navigator.language || document.documentElement.lang || 'en-US';
      recognition.continuous = true;
      recognition.interimResults = true;
      recognition.onstart = () => {
        if (session === current) status.textContent = 'Listening… Your browser may process audio online.';
      };
      recognition.onresult = event => {
        if (session !== current) return;
        if (key() !== current.key || input.value !== current.draft) return cancel();
        let interim = '';
        for (let i = current.next; i < event.results.length; i++) {
          const result = event.results[i];
          const text = result[0].transcript.trim();
          if (!result.isFinal) { interim += text + ' '; continue; }
          current.next = i + 1;
          if (!text) continue;
          const before = input.value.slice(0, input.selectionStart);
          const after = input.value.slice(input.selectionEnd);
          const addition = (before && !/\s$/.test(before) ? ' ' : '') + text +
            (after && !/^\s/.test(after) ? ' ' : '');
          if ([...before + addition + after].length > limit) {
            return cancel('Voice input stopped: the draft would exceed 16,000 characters.');
          }
          inserting = true;
          try { insert(addition); }
          finally { inserting = false; }
          current.draft = input.value;
          current.added = true;
        }
        status.textContent = interim.trim() ? 'Listening: ' + interim.trim() : 'Listening…';
      };
      recognition.onerror = event => {
        if (session !== current) return;
        const messages = {
          'not-allowed': 'Microphone access denied. Allow it in your browser site settings and try again.',
          'service-not-allowed': 'Your browser has disabled speech recognition.',
          'audio-capture': 'No microphone is available. Connect one and try again.',
          'network': 'The browser speech service could not connect. Check your connection and try again.',
          'no-speech': 'No speech detected. Try voice input again.',
          'language-not-supported': 'Your browser speech service does not support your browser language.',
        };
        cancel(messages[event.error] || 'Voice input failed. Try again.');
      };
      recognition.onend = () => {
        if (session !== current) return;
        session = null;
        button.disabled = false;
        status.textContent = current.added ? 'Dictation added. Review your draft before sending.' : 'No dictation added.';
        paint();
      };
      input.focus({ preventScroll: true });
      status.textContent = 'Starting voice input…';
      paint();
      recognition.start();
    } catch (error) {
      session = null;
      button.disabled = false;
      status.textContent = 'Could not start voice input. Check microphone permissions and try again.';
      paint();
    }
  });

  input.addEventListener('input', () => { if (!inserting) cancel('Voice input stopped while you edit.'); });
  document.addEventListener('visibilitychange', () => { if (document.hidden) cancel(); });
  window.addEventListener('pagehide', () => cancel());
  paint();
  if (!Recognition || !window.isSecureContext) {
    button.disabled = true;
    button.title = 'Voice input is unavailable in this browser. Use a browser with speech recognition on localhost or HTTPS.';
    button.setAttribute('aria-label', button.title);
  }
  return { cancel };
}
