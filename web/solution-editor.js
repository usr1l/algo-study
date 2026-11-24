'use strict';

function createSolutionEditor(parent, onEdit, onCursor, exitEditor) {
  const cm = StudyEditorKit;
  const editing = new cm.Compartment();
  const modes = {
    python: cm.python(),
    javascript: cm.javascript(),
    typescript: cm.javascript({ typescript: true }),
    java: cm.java(),
  };
  // The Java mode supplies a parser and indentation, but no keyword completions.
  const javaKeywords = new Set((
    'abstract assert boolean break byte case catch char class const continue default do double else enum ' +
    'extends false final finally float for if implements import instanceof int interface long native new ' +
    'null package private protected public record return short static super switch synchronized this ' +
    'throw throws transient true try var void volatile while'
  ).split(' '));
  const keywordOptions = [...javaKeywords].map(label => ({ label, type: 'keyword' }));
  const javaCompletions = cm.ifNotIn(['StringLiteral', 'CharacterLiteral', 'TextBlock', 'LineComment', 'BlockComment'], context => {
    const words = cm.completeAnyWord(context);
    return words && { ...words, options: [...keywordOptions, ...words.options.filter(word => !javaKeywords.has(word.label))] };
  });

  function acceptTab(view) {
    if (cm.completionStatus(view.state) !== 'active') return false;
    if (!cm.selectedCompletion(view.state)) view.dispatch({ effects: cm.setSelectedCompletion(0) });
    return cm.acceptCompletion(view);
  }

  function keepManualIndent(view) {
    const { state } = view;
    const { head, empty } = state.selection.main;
    const line = state.doc.lineAt(head);
    if (state.readOnly || !empty || head !== line.to || !/^\s/.test(line.text)) return false;
    const actual = cm.countColumn(line.text.match(/^\s*/)[0], state.tabSize);
    const expected = cm.getIndentation(state, line.from);
    const next = cm.getIndentation(new cm.IndentContext(state, { simulateBreak: head }), head);
    // Honor hand-indented fragments. Let the grammar handle block openers,
    // balanced delimiters and dedents for normally indented statements.
    return expected != null && next != null && actual > expected && next < actual &&
      cm.insertNewlineKeepIndent(view);
  }

  function lock(locked) {
    return [
      cm.EditorState.readOnly.of(locked),
      cm.EditorView.editable.of(!locked),
      cm.EditorView.contentAttributes.of({ 'aria-readonly': String(locked), tabindex: '0' }),
    ];
  }

  function makeState(doc, language, locked) {
    const mode = modes[language];
    const indent = ['javascript', 'typescript'].includes(language) ? 2 : 4;
    return cm.EditorState.create({ doc, extensions: [
      mode, cm.indentUnit.of(' '.repeat(indent)), cm.EditorState.tabSize.of(indent),
      cm.EditorView.cspNonce.of(document.getElementById('editor-kit').nonce),
      cm.EditorView.darkTheme.of(true),
      cm.EditorView.contentAttributes.of({
        'aria-label': 'Solution code', spellcheck: 'false', autocapitalize: 'off', autocorrect: 'off',
      }),
      editing.of(lock(locked)), cm.lineNumbers(), cm.syntaxHighlighting(cm.classHighlighter),
      cm.bracketMatching(), cm.closeBrackets(), cm.indentOnInput(), cm.history(),
      language === 'java' ? mode.language.data.of({ autocomplete: javaCompletions }) : [],
      cm.autocompletion({ selectOnOpen: false, interactionDelay: 0 }),
      cm.tooltips({ parent: document.body }),
      cm.keymap.of([
        ...cm.closeBracketsKeymap, ...cm.historyKeymap,
        { key: 'Tab', run: acceptTab }, cm.indentWithTab,
        { key: 'Enter', run: keepManualIndent }, ...cm.defaultKeymap,
        { key: 'Escape', run: () => { exitEditor(); return true; } },
      ]),
      cm.EditorView.updateListener.of(update => {
        if (update.docChanged) onEdit();
        if (update.docChanged || update.selectionSet) reportCursor(update.state);
      }),
    ] });
  }

  function reportCursor(state) {
    const pos = state.selection.main.head;
    const line = state.doc.lineAt(pos);
    onCursor(line.number, pos - line.from + 1);
  }

  const view = new cm.EditorView({ parent, state: makeState('', 'python', true) });
  return {
    get value() { return view.state.doc.toString(); },
    get selection() { return view.state.selection.main; },
    focus() { view.focus(); },
    open(code, language) {
      // Undo history and generated closing brackets belong to this document.
      view.setState(makeState(code, language, view.state.readOnly));
      view.scrollDOM.scrollTop = view.scrollDOM.scrollLeft = 0;
      reportCursor(view.state);
    },
    setReadOnly(locked) {
      if (view.state.readOnly !== locked) view.dispatch({ effects: editing.reconfigure(lock(locked)) });
    },
    applyFormat(formatted) {
      const original = view.state.doc.toString();
      if (original === formatted) return false;
      // Small edits preserve selection and scroll through reformatting. Undo
      // reverts the whole format without also undoing the learner's last edit.
      const changes = cm.diff(original, formatted, { timeout: 80 }).map(change => ({
        from: change.fromA, to: change.toA, insert: formatted.slice(change.fromB, change.toB),
      }));
      view.dispatch({ changes, annotations: [cm.Transaction.userEvent.of('input.format'), cm.isolateHistory.of('full')] });
      return true;
    },
  };
}

function createSolutionAutosave() {
  const delay = 3000;
  let timer, pending, failure;
  let lastEdit = 0;
  let automatic = false;

  function schedule() {
    clearTimeout(timer);
    if (pending || state.busy || failure || !dirty()) return;
    timer = setTimeout(write, Math.max(0, lastEdit + delay - performance.now()));
  }

  function write() {
    if (pending || state.busy || failure || !dirty()) return;
    pending = save(false, true).catch(error => notice(error.message)).finally(() => {
      pending = null;
      // Typing and undo stay available during a write. Compare the current buffer to its acknowledgement.
      schedule();
      refreshControls();
    });
    refreshControls();
  }

  function clearFailure() {
    if (failure && $('notice').textContent === failure.message) notice();
    failure = null;
  }

  document.addEventListener('visibilitychange', () => {
    if (document.hidden) { lastEdit = 0; write(); }
  });
  window.addEventListener('online', () => {
    if (failure && failure.status !== 409) { clearFailure(); schedule(); }
  });
  return {
    schedule,
    edited() {
      lastEdit = performance.now();
      if (failure?.status !== 409) clearFailure();
      schedule();
    },
    pause() { clearTimeout(timer); return pending; },
    accepted(wasAutomatic = false) {
      clearFailure();
      automatic = wasAutomatic;
    },
    failed(error) { failure = error; },
    get writing() { return Boolean(pending); },
    get lastWasAutomatic() { return automatic; },
    status() {
      if (pending) return 'Saving…';
      if (failure) return 'Autosave paused';
      if (dirty()) return 'Unsaved edits';
      return automatic ? 'Autosaved' : 'Saved';
    },
  };
}
