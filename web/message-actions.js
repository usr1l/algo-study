'use strict';

const TutorActions = (() => {
  const ns = 'http://www.w3.org/2000/svg';
  const speech = window.speechSynthesis;
  let reading;
  // Browsers may populate the local voice list asynchronously on the first call.
  speech?.getVoices();

  function label(button, icon, description) {
    button.title = description;
    button.setAttribute('aria-label', description);
    button.querySelector('use').setAttribute('href', '/message-icons.svg#' + icon);
  }

  function button(icon, description, action) {
    const control = document.createElement('button');
    control.type = 'button';
    const svg = document.createElementNS(ns, 'svg');
    svg.setAttribute('aria-hidden', 'true');
    svg.append(document.createElementNS(ns, 'use'));
    control.append(svg);
    label(control, icon, description);
    control.onclick = async () => {
      try { await action(control); }
      catch (error) { $('ask-status').textContent = error.message; }
    };
    return control;
  }

  function paintSpeech(control) {
    const active = control.dataset.speech === reading?.key;
    label(control, active ? 'stop' : 'speaker', active ? 'Stop reading' : 'Read reply aloud');
    control.setAttribute('aria-pressed', String(active));
  }

  function speechEnded() {
    reading = null;
    document.querySelectorAll('[data-speech]').forEach(paintSpeech);
  }

  function stopReading() {
    if (!reading) return;
    speechEnded();
    speech.cancel();
  }

  function readReply(key, body) {
    const wasReading = reading?.key === key;
    stopReading();
    if (wasReading) return;
    const voices = speech.getVoices().filter(voice => voice.localService);
    const voice = voices.find(v => v.lang.startsWith(document.documentElement.lang)) || voices[0];
    if (!voice) throw Error('This browser has no local speech voice available.');
    const copy = body.cloneNode(true);
    copy.querySelectorAll('button, .code-toolbar, .reference-chips, details').forEach(node => node.remove());
    // Some installed voices truncate long utterances. Split on whitespace and
    // only schedule the next part if this reply is still the active one.
    const parts = copy.textContent.match(/\S[\s\S]{0,239}(?=\s|$)|\S[\s\S]{0,239}/g) || [];
    const session = { key };
    reading = session;
    document.querySelectorAll('[data-speech]').forEach(paintSpeech);
    function speakPart(index) {
      if (reading !== session) return;
      if (index === parts.length) return speechEnded();
      const utterance = new SpeechSynthesisUtterance(parts[index]);
      session.utterance = utterance;
      utterance.voice = voice;
      utterance.lang = voice.lang;
      utterance.onend = () => speakPart(index + 1);
      utterance.onerror = () => {
        if (reading !== session) return;
        speechEnded();
        $('ask-status').textContent = 'The browser could not read this reply aloud.';
      };
      speech.speak(utterance);
    }
    speakPart(0);
  }

  function toolbar(turn, content, body, number, threadKey, reuse) {
    const actions = document.createElement('div');
    actions.className = 'message-actions';
    actions.setAttribute('role', 'group');
    actions.setAttribute('aria-label', 'Message actions');
    const assistant = turn.role === 'assistant';
    const copyLabel = assistant ? 'Copy reply as Markdown' : 'Copy message';
    actions.append(button('copy', copyLabel, async control => {
      await navigator.clipboard.writeText(content);
      label(control, 'check', 'Copied');
      $('message-action-status').textContent = assistant ? 'Reply copied.' : 'Message copied.';
      setTimeout(() => label(control, 'copy', copyLabel), 1800);
    }));
    if (number) {
      const quote = button('quote', 'Quote message or selected text in a follow-up', () => {
        const selection = window.getSelection();
        const excerpt = selection && !selection.isCollapsed && body.contains(selection.anchorNode) &&
          body.contains(selection.focusNode) ? selection.toString() : content;
        const quoted = excerpt.split('\n').map(line => '> ' + line).join('\n');
        appendTutorDraft('Message #' + number + '\n' + quoted + '\n\n');
      });
      // Keep a mouse selection in the reply intact until the click is handled.
      quote.onmousedown = event => event.preventDefault();
      actions.append(quote);
    }
    if (!assistant) actions.append(button('edit', 'Add this question and its attachments to your draft', reuse));
    else if (speech && window.SpeechSynthesisUtterance) {
      const key = JSON.stringify([threadKey, number]);
      const listen = button('speaker', 'Read reply aloud', () => readReply(key, body));
      listen.dataset.speech = key;
      paintSpeech(listen);
      actions.append(listen);
    }
    return actions;
  }

  return { toolbar, stopReading };
})();
