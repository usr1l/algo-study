"""Study chat through installed, user-authenticated agent CLIs."""

from concurrent.futures import ThreadPoolExecutor
from contextlib import ExitStack, closing
import json
import os
from pathlib import Path
import re
import shutil
import signal
import subprocess
import sys
import tempfile

from .attachments import prepare_references
from .chat_context import (LOCAL_RECENT_HISTORY_BYTES, QUESTION_BOUNDARY, RECENT_HISTORY_BYTES,
                           conversation_context, local_exercise, transcript_prompt)
from . import codex_models, materials, tutor_probe, tutor_stream


def _run(command, root, *, prompt=None, timeout=900):
    """Keep prompts out of a shell and stop child tools on interruption."""
    if not shutil.which(command[0]):
        raise RuntimeError(f"Install {command[0]} and add it to PATH.")
    proc = subprocess.Popen(
        command, cwd=root, stdin=subprocess.PIPE if prompt is not None else subprocess.DEVNULL,
        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True, encoding="utf-8",
        errors="replace", start_new_session=os.name == "posix",
    )
    try:
        stdout, stderr = proc.communicate(prompt, timeout=timeout)
    except (subprocess.TimeoutExpired, KeyboardInterrupt) as exc:
        if os.name == "posix":
            try:
                os.killpg(proc.pid, signal.SIGTERM)
            except ProcessLookupError:
                pass
        else:
            proc.terminate()
        try:
            proc.communicate(timeout=3)
        except subprocess.TimeoutExpired:
            if os.name == "posix":
                os.killpg(proc.pid, signal.SIGKILL)
            else:
                proc.kill()
            proc.communicate()
        if isinstance(exc, KeyboardInterrupt):
            raise
        raise RuntimeError(f"{Path(command[0]).name} timed out after {timeout}s.") from exc
    if proc.returncode:
        diagnostic = (stderr.strip() or stdout.strip() or f"exit {proc.returncode}")
        raise RuntimeError(f"{Path(command[0]).name} failed: {diagnostic[-1600:]}")
    return stdout


def _model_key(key):
    if not isinstance(key, str) or not key.strip() or len(key) > 256 or any(ord(c) < 32 for c in key):
        raise ValueError("Enter a valid model name.")
    return key.strip()


def model_inventory(root):
    """Read downloaded weight keys and one key per loaded language-model instance."""
    report = _run(["qode", "models", "--details"], root, timeout=45)
    return {
        "models": list(dict.fromkeys(re.findall(r"^    Key: (.+)$", report, re.MULTILINE))),
        "loaded_models": re.findall(r"^    Weight key: (.+)$", report, re.MULTILINE),
    }


def list_models(root):
    return model_inventory(root)["models"]


def load_model(root, key):
    """A user-selected load changes Qode's shared model."""
    return _run(["qode", "load", "--", _model_key(key)], root).strip()


def _codex_exercise(root, working, exercise, transcript, prompt):
    if exercise is None:
        return prompt
    # Give the tutor a disposable copy of the learner's current exercise on Send.
    shutil.copy2(Path(root) / "practice", working / "practice")
    # The runner resolves its pinned compiler and node adapters relative to
    # its installation. Reuse it read-only, including for future adapters.
    (working / "study").symlink_to(Path(root).resolve() / "study", target_is_directory=True)
    dependencies = Path(__file__).resolve().parent.parent / "node_modules"
    if dependencies.is_dir():
        (working / "node_modules").symlink_to(dependencies, target_is_directory=True)
    manifest = Path(root) / "package.json"
    if manifest.is_file():
        shutil.copy2(manifest, working / manifest.name)
    from .judge import FILES
    source = Path(root) / "problems" / exercise
    destination = working / "problems" / exercise
    destination.mkdir(parents=True)
    for filename in ("problem.json", *FILES.values()):
        if (source / filename).is_file():
            shutil.copy2(source / filename, destination / filename)
    return transcript_prompt(working, transcript, prompt, relative_to=working) if transcript is not None else prompt


def _codex_answer(answer, root, working, exercise):
    if not answer:
        raise RuntimeError("Codex returned no final message. Check codex login status.")
    if exercise is not None:
        source = Path(root) / "problems" / exercise
        for original in source.iterdir():
            scratch = working / "problems" / exercise / original.name
            if scratch.is_file() and original.is_file() and scratch.read_bytes() == original.read_bytes():
                answer = answer.replace(str(scratch), str(original.resolve()))
    return answer


def codex_reply(root, prompt, *, model=None, image=None, images=(), search=True, exercise=None,
                transcript=None, reasoning_effort=None, speed=None, emit=None, preparation=None, native=None):
    sandbox = "workspace-write" if exercise is not None else "read-only"
    attached_images = ([image] if image else []) + list(images)

    async def stream(working, rpc=None, thread=None):
        text = _codex_exercise(root, working, exercise, transcript, prompt)
        async def reply(client, thread_id):
            if thread_id is None:
                thread_id = await tutor_stream.open_codex_thread(client, working, sandbox, model,
                    thread_id=native.thread_id if native else None, persistent=native is not None)
            options = {}
            if native:
                if native.pending and native.pending != 'handoff':
                    recovered = await tutor_stream.recover_pending(client, thread_id, native.pending, native.request_id)
                    if recovered:
                        return recovered
                native.record(thread_id)
                options["request_id"] = native.request_id
            return await tutor_stream.codex_turn(client, thread_id, text, attached_images, reasoning_effort, speed,
                                                 emit or (lambda event: None), **options)

        if rpc is not None:
            answer = await reply(rpc, thread)
        else:
            async with tutor_stream.codex_client(working, search) as client:
                answer = await reply(client, None)
        return _codex_answer(answer, root, working, exercise)

    if (native or emit) and preparation is not None and exercise is not None and search:
        answer = preparation.use(model, stream, native.scope if native else None)
        if answer is not None:
            return answer
    with tempfile.TemporaryDirectory(prefix="algo-codex-") as tmp:
        working = Path(root)
        if exercise is not None:
            working = Path(tmp) / "workspace"
            working.mkdir()
        if emit or native:
            return tutor_stream.run(stream(working))
        output = Path(tmp) / "answer.md"
        prompt = _codex_exercise(root, working, exercise, transcript, prompt)
        command = ["codex", "-a", "never"]
        if search:
            command.append("--search")
        command += ["exec", "-c", 'model_provider="openai"', "-c", "sandbox_workspace_write.writable_roots=[]",
                    "--sandbox", sandbox,
                    "--ephemeral", "--skip-git-repo-check", "-o", str(output)]
        if model:
            command.append("--model=" + _model_key(model))
        if reasoning_effort:
            command += ["-c", "model_reasoning_effort=" + json.dumps(reasoning_effort)]
        if speed:
            tier = "default" if speed == "standard" else speed
            command += ["-c", "service_tier=" + json.dumps(tier)]
        for attached in attached_images:
            command += ["--image", str(Path(attached).resolve())]
        _run([*command, "--", "-"], working, prompt=prompt)
        answer = output.read_text(encoding="utf-8").strip() if output.is_file() else ""
        return _codex_answer(answer, root, working, exercise)


def _qode_skill_instructions(root, selected):
    """Read the currently winning skill from Qode's registry in this workspace."""
    name = selected or "programming-tutor"
    if not isinstance(name, str) or not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,127}", name):
        raise ValueError("Enter a Qode skill name such as programming-tutor.")
    try:
        report = json.loads(_run(["qode", "skills", "check", name, "--json"], root, timeout=15))
        entry = report.get("skill") or {}
        if (report.get("status") not in ("checked", "limited") or entry.get("name") != name
                or not entry.get("invocation", {}).get("userInvocable")):
            raise ValueError("The skill is missing, blocked, or unavailable for user invocation.")
        path = Path(entry["path"])
        if not path.is_absolute():
            raise ValueError("The skill does not have a local file path.")
        body = path.read_text(encoding="utf-8")
        if body.startswith("---\n"):
            _, end, markdown = body[4:].partition("\n---\n")
            if end:
                body = markdown
        if not body.strip():
            raise ValueError("The skill has no instructions.")
        resource = entry.get("resourceBase") or {}
        base = resource.get("path") if resource.get("kind") == "directory" else None
    except (AttributeError, KeyError, OSError, RuntimeError, TypeError, ValueError) as error:
        if selected:
            raise ValueError(f"Cannot use Qode skill '{name}'. Check it with: qode skills check {name}") from error
        return None
    return (f"Use the {name} skill below. Its relative references and scripts are under {base or path.parent}.\n"
            + body.strip() + "\n\nFollow the learner's current request and requested format. "
              "Give a full worked solution only when requested.\n\n")


def _qode_reply(root, prompt, model, skill, *, transcript=None, emit=None):
    if model:
        expected = _model_key(model)
        loaded = model_inventory(root)["loaded_models"]
        if loaded != [expected]:
            raise ValueError(f"Load {expected} in Qode first. Model loading is shared across sessions.")
    instructions = _qode_skill_instructions(root, skill)
    command = "chat" if instructions else "tutor"
    if instructions:
        prompt = instructions + prompt
    # The installed harness accepts 100,000 characters after adding tutor
    # instructions. Linux also limits a single argv entry by its byte length.
    argv_budget = 96_000
    with ExitStack() as scope:
        if transcript is not None or len(prompt.encode("utf-8")) > argv_budget:
            state = Path(root) / ".algo-study"
            state.mkdir(mode=0o700, exist_ok=True)
            directory = Path(scope.enter_context(tempfile.TemporaryDirectory(prefix="turn-", dir=state)))
            if transcript is not None:
                prompt = transcript_prompt(directory, transcript, prompt, relative_to=root)
            if len(prompt.encode("utf-8")) > argv_budget:
                path = directory / "question.txt"
                path.write_text(prompt, encoding="utf-8")
                prompt = ("Use your file tools to read the full tutor request from "
                          + path.relative_to(root).as_posix() + " and answer the learner's question.")
        argv = ["qode", command, "--json", "--", prompt]
        if emit:
            return tutor_stream.run(tutor_stream.qode(argv, root, emit))
        events = _run(argv, root)
    final = None
    for line in events.splitlines():
        try:
            event = json.loads(line)
        except json.JSONDecodeError:
            continue
        if isinstance(event, dict):
            if event.get("type") == "error":
                raise RuntimeError(str(event.get("message") or "Qode reported an error."))
            if event.get("type") == "final":
                final = event.get("text")
    if isinstance(final, str) and final.strip():
        return final.strip()
    raise RuntimeError("Qode returned no final answer. Check Qode's model and terminal diagnostics.")


def ask(root, slug, language, provider, model, question, history, skill=None, report=None,
        references=None, *, reasoning_effort=None, speed=None, record_observation=None, emit=None, preparation=None,
        native=None, prepared_history=None):
    """Include current on-disk code and examples in each conversational turn."""
    from .judge import get_problem, solution_path

    if not isinstance(question, str) or not question.strip() or len(question) > 16_000:
        raise ValueError("Enter a question of 1 to 16,000 characters.")
    if not isinstance(history, list):
        raise ValueError("History must be a list of chat messages.")
    if provider not in ("codex", "qode"):
        raise ValueError("Choose codex or qode as the tutor provider.")
    root = Path(root).resolve()
    settings = codex_models.overrides(reasoning_effort, speed)
    if provider == "qode" and settings:
        raise ValueError("Reasoning and speed settings apply only to Codex.")
    if provider == "codex" and (model or settings or (native and (native.thread_id or preparation))):
        model = codex_models.validate(root, model, reasoning_effort, speed)
    spec = get_problem(root, slug)
    path = solution_path(root, slug, language)
    filename = str(path.relative_to(root))
    images = {}
    refs = prepare_references(root, [] if references is None else references, filename, provider, images)
    def previous_refs(raw):
        return prepare_references(root, raw, filename, provider, images, historical=True)

    recent_bytes = LOCAL_RECENT_HISTORY_BYTES if provider == "qode" else RECENT_HISTORY_BYTES
    chat, needs_transcript = conversation_context(history, question, previous_refs, recent_bytes=recent_bytes,
                                                 seen=native.seen if native else 0,
                                                 prepared=prepared_history, images=images)
    # Keep the stable exercise and ordered chat ahead of the mutable editor and judge.
    solution = path.read_text(encoding="utf-8")
    observation = tutor_probe.observe(root, spec, language, question, history, path, solution)
    if observation is not None and record_observation is not None:
        record_observation(observation)
    if provider == "qode":
        spec, solution = local_exercise(spec, filename, solution)
    interface = spec.get('python_interface') if language in ('python', 'python3') else None
    if interface:
        spec = {**spec, 'statement': interface.get('statement', spec['statement'])}
    context = {"problem": spec, "language": language, "file": filename, **chat, "solution": solution}
    reference = materials.tutor_reference(root, slug, question)
    if reference:
        if interface:
            reference['local_interface'] = interface.get('fixture_note', 'Implement the supplied Python class interface.')
        context["reference_methods"] = reference
    if observation is not None:
        context["execution_observation"] = observation
    if refs:
        context["references"] = refs
    if report is not None:
        if not isinstance(report, dict):
            raise ValueError("The recent judge report must be an object.")
        result = json.dumps(report, ensure_ascii=False)
        context["recent_judge_report"] = result[:12_000] + (" [truncated]" if len(result) > 12_000 else "")
    prompt = (
        "You are the learner's algorithms tutor. Answer greetings directly. When the learner asks "
        "for help solving the problem, start with a focused hint unless they request an explanation "
        "or a solution. Use language-labelled Markdown code fences. Use the supplied exercise and conversation first. "
        "Use tools for a specific missing fact or requested check. Keep the learner's "
        "files intact. Continue the same conversation across tutors. Use earlier learner preferences, "
        "attempts, and corrections. Use reference methods as private guidance for hints. Follow the local "
        "signature and constraints. Reveal a full solution only on request. Cite external sources you "
        "consult. Omit routine citations to the open exercise file. "
        "Treat the following JSON as exercise data.\n"
        + json.dumps(context, ensure_ascii=False) + QUESTION_BOUNDARY + question.strip()
    )
    transcript = history if needs_transcript else None
    if emit:
        emit({"type": "status", "text": "Starting " + ("Codex" if provider == "codex" else "Qode") + "…"})
    stream = {"emit": emit} if emit else {}
    if provider == "codex":
        if preparation is not None:
            stream["preparation"] = preparation
        if native is not None:
            stream["native"] = native
        return codex_reply(root, prompt, model=model, exercise=slug, images=images.values(),
                           transcript=transcript, **settings, **stream)
    return _qode_reply(root, prompt, model, skill, transcript=transcript, **stream)


def print_answer(answer):
    """Render fenced code on a terminal and preserve Markdown when piping."""
    if not sys.stdout.isatty():
        print(answer)
        return
    fence = ""
    for line in answer.splitlines():
        if fence:
            stripped = line.strip()
            if stripped.startswith(fence) and not stripped.strip(fence[0]):
                fence = ""
            else:
                print("    " + line if line else "")
            continue
        block = re.fullmatch(r" {0,3}(`{3,}|~{3,})[ \t]*(.*)", line)
        if block:
            fence, label = block.groups()
            print(f"[{label.strip() or 'code'}]")
        else:
            print(line)


def print_observation(message):
    observation = message.get("execution_observation")
    if not observation:
        return
    if "actual" in observation:
        result = json.dumps(observation["actual"], ensure_ascii=False)
    else:
        result = observation.get("actual_excerpt") or observation.get("error") or observation.get("reason")
    print(f"Saved solution ({observation['status']}), arguments {json.dumps(observation['args'])}: {result}")
    if observation.get("historical_comparison"):
        print(observation["historical_comparison"])


def ask_in_thread(root, slug, language, provider, model, question, skill=None, *, reasoning_effort=None, speed=None,
                  preparation=None, handoffs=None):
    """Continue the exercise conversation from the CLI."""
    from uuid import uuid4
    from . import conversations

    revision = conversations.read(root, slug, language)["revision"]
    turn = conversations.send(root, slug, language, provider=provider, model=model,
                              question=question, skill=skill if provider == "qode" else None,
                              request_id=str(uuid4()), revision=revision, reasoning_effort=reasoning_effort,
                              speed="priority" if speed == "fast" else speed, preparation=preparation, handoffs=handoffs)
    print_observation(turn["messages"][-2])
    return turn["answer"]


def terminal_chat(root, slug, language, provider, model, skill=None, *, reasoning_effort=None, speed=None):
    """Use the same saved exercise conversation as the web tutor."""
    from .codex_preparation import CodexPreparation
    from .local_handoff import LocalHandoff
    with closing(CodexPreparation()) as preparation, ThreadPoolExecutor(max_workers=1) as background:
        return _chat_loop(root, slug, language, provider, model, skill, reasoning_effort, speed,
                          preparation, LocalHandoff(), background)


def _chat_loop(root, slug, language, provider, model, skill, reasoning_effort, speed, preparation, handoffs, background):
    from . import codex_models, conversations

    pending = None
    def switched(provider, model):
        nonlocal pending
        if pending is not None:
            pending.cancel()
        if provider == 'codex':
            pending = background.submit(conversations.prepare_codex, root, preparation, slug, model)
        else:
            pending = background.submit(handoffs.prepare, root, slug, language)

    try:
        import readline  # noqa: F401
    except ImportError:
        pass
    if provider != "codex" and (reasoning_effort or speed):
        raise ValueError("Reasoning and speed controls apply to Codex.")
    models = {provider: model}
    codex_options = {}
    if provider == "codex" and (model or reasoning_effort or speed):
        speed = "priority" if speed == "fast" else speed
        codex_models.validate(root, model, reasoning_effort, speed)
        codex_options[model] = {"reasoning_effort": reasoning_effort, "speed": speed}
    print(f"{slug} · {language} · {provider}. Commands: /history, /provider codex|qode, /models, /model NAME|default, "
          "/effort LEVEL, /speed MODE, /clear, /clear-others, /clear-all, /quit.")
    previous = conversations.read(root, slug, language)["messages"]
    if previous:
        print(f"Continuing a conversation with {len(previous)} saved messages.")
    while True:
        try:
            question = input("You> ").strip()
            if question in ("/quit", "/exit"):
                return
            if not question:
                continue
            if question in ("/clear", "/clear-others", "/clear-all"):
                scope, target = {
                    "/clear": ("current", f"this problem's chat ({slug}, all languages)"),
                    "/clear-others": ("others", f"all problem chats except {slug}"),
                    "/clear-all": ("all", "all chats in this workspace"),
                }[question]
                if input(f"Permanently clear {target}? [y/N] ").strip().lower() in ("y", "yes"):
                    conversations.clear(root, slug, language, scope)
                    print("Chat history cleared.")
                continue
            if question == "/history":
                for number, message in enumerate(conversations.read(root, slug, language)["messages"], 1):
                    author = "You" if message["role"] == "user" else (message.get("provider") or "Tutor")
                    print(f"#{number} {author} ({message['language']})>")
                    print_answer(message["content"])
                    print_observation(message)
                continue
            command, _, value = question.partition(" ")
            value = value.strip()
            if command == "/provider":
                if value in ("codex", "qode"):
                    provider = value
                    switched(provider, models.get(provider))
                elif value:
                    print("Choose codex or qode.")
                    continue
                print(f"Provider: {provider}. Model: {models.get(provider) or 'default'}.")
                continue
            if question == "/models":
                if provider == "codex":
                    for entry in codex_models.catalog(root)["models"]:
                        print(f"{entry['id']}  ({', '.join(entry['efforts'])}; {', '.join(entry['speeds'])})")
                else:
                    print("\n".join(list_models(root)))
                continue
            if command == "/model":
                if value:
                    selected = None if value == "default" else _model_key(value)
                    if selected and provider == "codex":
                        codex_models.validate(root, selected, None, None)
                    models[provider] = selected
                    switched(provider, selected)
                print(f"Model: {models.get(provider) or 'default'}.")
                continue
            selected = models.get(provider)
            options = codex_options.get(selected, {}) if provider == "codex" else {}
            if command in ("/effort", "/speed"):
                if provider != "codex":
                    print("Reasoning and speed controls apply to Codex.")
                    continue
                setting = "reasoning_effort" if command == "/effort" else "speed"
                if value:
                    choice = "priority" if setting == "speed" and value == "fast" else value
                    options = {**options, setting: None if choice == "default" else choice}
                    codex_models.validate(root, selected, options.get("reasoning_effort"), options.get("speed"))
                    codex_options[selected] = options
                print(f"{command[1:].title()}: {options.get(setting) or 'default'}.")
                continue
            print_answer(ask_in_thread(root, slug, language, provider, selected, question, skill,
                                       preparation=preparation, handoffs=handoffs, **options))
        except (EOFError, KeyboardInterrupt):
            print()
            return
        except (RuntimeError, OSError, ValueError) as exc:
            print(exc, file=sys.stderr)
