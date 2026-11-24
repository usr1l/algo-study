'use strict';

// The pinned browser distribution runs offline. Treat imported text and tutor replies alike.
const markdownParser = window.markdownit({ html: false, linkify: true, breaks: true });
markdownParser.disable('image');
markdownParser.validateLink = (url) => /^https?:\/\//i.test(url);
for (const type of ['th_open', 'td_open']) {
  markdownParser.renderer.rules[type] = (tokens, index, options, env, renderer) => {
    const token = tokens[index];
    const align = token.attrGet('style')?.match(/^text-align:(left|center|right)$/);
    if (align) token.attrs = [['data-align', align[1]]];
    return renderer.renderToken(tokens, index, options);
  };
}

function copyButton(label, text, description) {
  const control = document.createElement('button');
  control.type = 'button';
  control.className = 'copy-button';
  control.textContent = label;
  control.setAttribute('aria-label', description);
  control.title = description;
  let timer;
  control.onclick = async () => {
    try {
      await navigator.clipboard.writeText(text);
      control.textContent = 'Copied';
    } catch {
      control.textContent = 'Copy failed';
    }
    clearTimeout(timer);
    timer = setTimeout(() => { control.textContent = label; }, 1800);
  };
  return control;
}

// The tutor sometimes appends a Markdown link to its local copy of the open file.
function tutorReplyText(content, streaming = false) {
  if (!/\[exercise file\]\(/i.test(content)) return content;
  const lines = content.replace(/\r\n?/g, '\n').split('\n');
  const blocks = [];
  let changed = false;
  markdownParser.block.parse(lines.join('\n'), markdownParser, {}, blocks);
  const citation = /[ \t]*\[exercise file\]\(<?([^()<>\n]+?)>?\)[ \t]*$/i;
  const localFile = /^(?!(?:[a-z][a-z\d+.-]*:\/\/|\/\/))(?:[^\n]*[\\/])?(?:solution\.(?:py|ts|js|java)|problem\.json)(?::\d+(?::\d+)?|#L\d+(?:-L?\d+)?)?$/i;
  for (const block of blocks) {
    // Only a citation at the end of prose qualifies. Code blocks and inline-code
    // examples retain their delimiters and original contents.
    if (block.type !== 'inline' || !block.map) continue;
    const end = block.map[1] - 1;
    let line = lines[end];
    const match = citation.exec(line);
    if (match && localFile.test(match[1])) line = line.slice(0, match.index);
    else if (streaming && end === lines.length - 1) {
      line = line.replace(/[ \t]*\[exercise file\]\(<?(?:\/(?!\/)|[A-Z]:[\\/]|(?:\.{1,2}|problems)[\\/])[^()\n]*$/i, '');
    }
    if (line !== lines[end]) {
      changed = true;
      lines[end] = /^\s*(?:[-*+>]|\d+\.)?\s*$/.test(line) ? '' : line;
    }
  }
  return changed ? lines.join('\n') : content;
}

function chatCodeText(source, language) {
  if (['', 'python', 'py', 'python3', 'javascript', 'js', 'typescript', 'ts', 'java', 'json'].includes(language.toLowerCase())) {
    return highlightCode(source);
  }
  return document.createTextNode(source);
}

function markdown(content, chat = false) {
  const template = document.createElement('template');
  template.innerHTML = markdownParser.render(String(content));
  const fragment = template.content;
  for (const link of fragment.querySelectorAll('a')) {
    link.target = '_blank';
    link.rel = 'noopener noreferrer';
  }
  for (const table of fragment.querySelectorAll('table')) {
    const wrap = document.createElement('div');
    wrap.className = 'markdown-table';
    table.replaceWith(wrap);
    wrap.append(table);
  }
  if (chat) {
    for (const code of fragment.querySelectorAll('pre > code')) {
      const pre = code.parentElement;
      const source = code.textContent;
      const lang = code.className.replace(/^language-/, '');
      const block = element('div', undefined, 'chat-code');
      const head = element('div', undefined, 'code-toolbar');
      head.append(element('span', lang || 'Code'), copyButton('Copy', source, 'Copy code block'));
      pre.replaceWith(block);
      block.append(head, pre);
      code.replaceChildren(chatCodeText(source, lang));
    }
  }
  return fragment;
}
