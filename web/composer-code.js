'use strict';

function createComposerCode(input) {
  const field = input.parentElement;
  const ink = $('draft-highlight');
  const tools = $('draft-code-tools');
  const originalSpellcheck = input.spellcheck;
  let source, lines = [], blocks = [];

  function read() {
    if (source === input.value) return;
    source = input.value;
    blocks = [];
    if (/`{3}|~{3}/.test(source)) {
      lines = source.split('\n');
      const tokens = [];
      markdownParser.block.parse(source, markdownParser, {}, tokens);
      for (const token of tokens) {
        // Quoted replies and list excerpts retain their own Markdown containers.
        if (token.type !== 'fence' || token.level !== 0) continue;
        const [first, end] = token.map;
        const marker = token.markup;
        const closing = /^ {0,3}(`+|~+)[ \t]*$/.exec(lines[end - 1]);
        const closed = end > first + 1 && Boolean(closing?.[1].startsWith(marker));
        blocks.push({ first, last: closed ? end - 1 : lines.length - 1, closed, marker,
          language: token.info.trim().split(/\s+/, 1)[0] });
      }
    }
    ink.hidden = !blocks.length;
    field.classList.toggle('has-code', Boolean(blocks.length));
    const fragment = document.createDocumentFragment();
    function paint(from, to, className, language) {
      if (from >= to) return;
      const text = lines.slice(from, to).join('\n');
      const run = element('div', undefined, className);
      run.append(language === undefined ? text : chatCodeText(text, language));
      if (!text || text.endsWith('\n')) run.append(document.createElement('br'));
      fragment.append(run);
    }
    let next = 0;
    for (const block of blocks) {
      paint(next, block.first);
      paint(block.first, block.first + 1, 'draft-fence');
      paint(block.first + 1, block.closed ? block.last : block.last + 1, 'draft-code-body', block.language);
      if (block.closed) paint(block.last, block.last + 1, 'draft-fence');
      next = block.last + 1;
    }
    if (blocks.length) paint(next, lines.length);
    ink.replaceChildren(fragment);
    syncScroll();
  }

  function atCaret() {
    read();
    if (!blocks.length) return;
    const pos = input.selectionDirection === 'backward' ? input.selectionStart : input.selectionEnd;
    const line = source.slice(0, pos).split('\n').length - 1;
    return blocks.find(block => block.first <= line && line <= block.last);
  }

  function refresh() {
    const block = atCaret();
    tools.hidden = !block;
    field.classList.toggle('inside-code', Boolean(block));
    input.enterKeyHint = block ? 'enter' : 'send';
    input.spellcheck = block ? false : originalSpellcheck;
    if (block) $('draft-code-label').textContent = block.language ? 'Code block · ' + block.language : 'Code block';
  }

  function syncScroll() {
    ink.scrollTop = input.scrollTop;
    ink.scrollLeft = input.scrollLeft;
  }

  function insert(text, start = input.selectionStart, end = input.selectionEnd) {
    input.focus({ preventScroll: true });
    input.setSelectionRange(start, end);
    // Native insertion keeps Finish block, indentation and paste in the textarea's undo history.
    if (!document.execCommand?.('insertText', false, text)) {
      input.setRangeText(text, start, end, 'end');
      input.dispatchEvent(new Event('input', { bubbles: true }));
    }
  }

  function closer(block) {
    return (source.endsWith('\n') ? '' : '\n') + block.marker;
  }

  $('finish-code').onclick = () => {
    const block = atCaret();
    if (!block) return;
    const end = lines.slice(0, block.last + 1).join('\n').length;
    if (block.closed && source[end] === '\n') {
      input.focus();
      input.setSelectionRange(end + 1, end + 1);
    } else insert((block.closed ? '' : closer(block)) + '\n', end, end);
    refresh();
  };

  input.addEventListener('beforeinput', event => {
    if (!event.cancelable || event.isComposing || !['insertLineBreak', 'insertParagraph'].includes(event.inputType)) return;
    const block = atCaret();
    if (!block || input.selectionStart !== input.selectionEnd) return;
    const before = source.slice(0, input.selectionStart).split('\n');
    if (before.length - 1 === block.first || (block.closed && before.length - 1 === block.last)) return;
    const indent = before.at(-1).match(/^[ \t]+/)?.[0];
    if (indent) { event.preventDefault(); insert('\n' + indent); }
  });

  input.addEventListener('input', refresh);
  input.addEventListener('focus', refresh);
  input.addEventListener('selectionchange', refresh);
  input.addEventListener('scroll', syncScroll);
  return {
    atCaret,
    insert,
    setDraft(text) { input.value = text; refresh(); },
    message(limit) {
      read();
      const last = blocks.at(-1);
      if (!last || last.closed) return source;
      const fenced = source + closer(last);
      // Markdown also closes a fence at end of input. Keep every character of a full-length snippet.
      return [...fenced.trim()].length <= limit ? fenced : source;
    },
    paste(event, text) {
      const block = atCaret();
      if (!block) return false;
      // After typing just the opener, paste straight into its first code line.
      const end = lines.slice(0, block.first + 1).join('\n').length;
      if (text && !text.startsWith('\n') && input.selectionStart === end && input.selectionEnd === end) {
        event.preventDefault();
        insert('\n' + text);
      }
      return true;
    },
  };
}
