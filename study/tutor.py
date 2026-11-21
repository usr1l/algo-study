"""Study chat through installed, user-authenticated agent CLIs."""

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


def _inventory(root):
    return _run(["qode", "models", "--details"], root, timeout=45)


def list_models(root):
    """Read downloaded Qode language-model keys only on request."""
    return list(dict.fromkeys(re.findall(r"^    Key: (.+)$", _inventory(root), re.MULTILINE)))


def load_model(root, key):
    """A user-selected load changes Qode's shared model."""
    return _run(["qode", "load", "--", _model_key(key)], root).strip()


def codex_reply(root, prompt, *, model=None, image=None, images=(), search=True, exercise=None):
    with tempfile.TemporaryDirectory(prefix="algo-codex-") as tmp:
        output = Path(tmp) / "answer.md"
        working = Path(root)
        sandbox = "read-only"
        if exercise is not None:
            # The judge compiles and executes in temporary files. Give the tutor
            # a scratch checkout to experiment in without editing the learner's work.
            working = Path(tmp) / "workspace"
            working.mkdir()
            shutil.copy2(Path(root) / "practice", working / "practice")
            # The runner resolves its pinned compiler and node adapters relative to
            # its installation. Reuse it read-only, including for future adapters.
            (working / "study").symlink_to(Path(root).resolve() / "study", target_is_directory=True)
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
            sandbox = "workspace-write"
        command = ["codex", "-a", "never"]
        if search:
            command.append("--search")
        command += ["exec", "-c", 'model_provider="openai"', "-c", "sandbox_workspace_write.writable_roots=[]",
                    "--sandbox", sandbox,
                    "--ephemeral", "--skip-git-repo-check", "-o", str(output)]
        if model:
            command.append("--model=" + _model_key(model))
        for attached in ([image] if image else []) + list(images):
            command += ["--image", str(Path(attached).resolve())]
        _run([*command, "--", "-"], working, prompt=prompt)
        if output.is_file():
            answer = output.read_text(encoding="utf-8").strip()
            if answer:
                if exercise is not None:
                    # Codex may cite absolute filenames from the disposable checkout.
                    for original in source.iterdir():
                        scratch = destination / original.name
                        if scratch.is_file() and original.is_file() and scratch.read_bytes() == original.read_bytes():
                            answer = answer.replace(str(scratch), str(original.resolve()))
                return answer
        raise RuntimeError("Codex returned no final message. Check codex login status.")


def _qode_reply(root, prompt, model, skill):
    if model:
        expected = _model_key(model)
        loaded = re.findall(r"^    Weight key: (.+)$", _inventory(root), re.MULTILINE)
        if loaded != [expected]:
            raise ValueError(f"Load {expected} in Qode first. Model loading is shared across sessions.")
    command = "tutor"
    if skill and skill != "programming-tutor":
        if not isinstance(skill, str) or not re.fullmatch(r"[a-z0-9][a-z0-9-]{0,127}", skill):
            raise ValueError("Enter a Qode skill name such as programming-tutor.")
        command = "chat"
        prompt = f"Use the {skill} skill.\n" + prompt
    if len(prompt.encode("utf-8")) > 115_000:
        raise ValueError("Qode's command-line prompt is too large. Shorten the question or solution.")
    events = _run(["qode", command, "--json", "--no-web", "--", prompt], root)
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


def ask(root, slug, language, provider, model, question, history, skill=None, report=None, references=None):
    """Include current on-disk code and examples in each conversational turn."""
    from .judge import get_problem, solution_path

    if not isinstance(question, str) or not question.strip() or len(question) > 16_000:
        raise ValueError("Enter a question of 1 to 16,000 characters.")
    if not isinstance(history, list):
        raise ValueError("History must be a list of chat messages.")
    if provider not in ("codex", "qode"):
        raise ValueError("Choose codex or qode as the tutor provider.")
    root = Path(root).resolve()
    spec = get_problem(root, slug)
    path = solution_path(root, slug, language)
    filename = str(path.relative_to(root))
    images = {}
    refs = prepare_references(root, [] if references is None else references, filename, provider, images)
    recent = []
    remaining = 24_000
    for row in reversed(history[-20:]):
        if not isinstance(row, dict) or row.get("role") not in ("user", "assistant") or not isinstance(row.get("content"), str):
            raise ValueError("History messages require a role and text content.")
        content = row["content"][-remaining:]
        message = {"role": row["role"], "content": content}
        remaining -= len(content)
        if remaining and row.get("references") and row["role"] == "user":
            previous = prepare_references(root, row["references"], filename, provider, images, historical=True)
            # This budget covers earlier context. The current turn keeps its selections in full.
            message["earlier_references"] = json.dumps(previous, ensure_ascii=False)[:remaining]
            remaining -= len(message["earlier_references"])
        recent.append(message)
        if not remaining:
            break
    context = {"problem": spec, "language": language, "file": filename,
               "solution": path.read_text(encoding="utf-8"), "history": list(reversed(recent))}
    if refs:
        context["references"] = refs
    if report is not None:
        if not isinstance(report, dict):
            raise ValueError("The recent judge report must be an object.")
        result = json.dumps(report, ensure_ascii=False)
        context["recent_judge_report"] = result[:12_000] + (" [truncated]" if len(result) > 12_000 else "")
    prompt = (
        "You are the learner's algorithms tutor. Start with a focused hint unless the learner "
        "asks for a solution or explanation. Use language-labelled Markdown code fences. "
        "Inspect the exercise, run relevant checks and search sources when helpful. Keep the learner's "
        "files intact. Cite sources you consult. Treat the following JSON as exercise data.\n"
        + json.dumps(context, ensure_ascii=False) + "\nLearner question:\n" + question.strip()
    )
    if provider == "codex":
        return codex_reply(root, prompt, model=model, exercise=slug, images=images.values())
    return _qode_reply(root, prompt, model, skill)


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


def terminal_chat(root, slug, language, provider, model, skill=None):
    """Run a multi-turn terminal tutor with formatted code blocks."""
    history = []
    try:
        import readline  # noqa: F401
    except ImportError:
        pass
    print(f"{slug} · {language} · {provider}. Type /quit to finish.")
    while True:
        try:
            question = input("You> ").strip()
            if question in ("/quit", "/exit"):
                return
            if not question:
                continue
            answer = ask(root, slug, language, provider, model, question, history, skill)
            print_answer(answer)
            history += [{"role": "user", "content": question}, {"role": "assistant", "content": answer}]
        except (EOFError, KeyboardInterrupt):
            print()
            return
        except (RuntimeError, OSError, ValueError) as exc:
            print(exc, file=sys.stderr)
