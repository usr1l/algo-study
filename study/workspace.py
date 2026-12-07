"""Coordinate the files shared by the CLI, browser, and editor."""
import fcntl
import hashlib
import json
import os
import tempfile
from contextlib import contextmanager
from pathlib import Path

from . import judge, materials, python_interfaces


class EditConflict(ValueError):
    pass


def revision(code):
    return hashlib.sha256(code.encode()).hexdigest()


@contextmanager
def editing(root):
    """Serialize app reads and writes across browser requests and CLI processes."""
    directory = root / ".algo-study"
    directory.mkdir(exist_ok=True)
    with (directory / "workspace.lock").open("a+b") as lock:
        fcntl.flock(lock, fcntl.LOCK_EX)
        yield


def replace_text(path, text):
    with tempfile.NamedTemporaryFile("w", encoding="utf-8", newline="\n",
                                     dir=path.parent, delete=False) as stream:
        temporary = Path(stream.name)
        try:
            stream.write(text)
            stream.flush()
            os.fsync(stream.fileno())
        except BaseException:
            temporary.unlink(missing_ok=True)
            raise
    try:
        if path.exists():
            temporary.chmod(path.stat().st_mode & 0o777)
        temporary.replace(path)
    finally:
        temporary.unlink(missing_ok=True)


def open_solution(root, slug, language):
    problem = judge.get_problem(root, slug)
    if interface := problem.get('python_interface'):
        problem = {**problem, 'python_interface': {**interface, 'argument_names': python_interfaces.argument_names(interface)}}
    path = judge.solution_path(root, slug, language)
    code = path.read_text(encoding="utf-8")
    return {"problem": problem, "path": str(path.relative_to(root)),
            "code": code, "revision": revision(code), "references": materials.solutions(root, slug),
            "hints": materials.offline_hints(root, slug),
            "internal_case_count": len(judge.internal_cases(root, problem))}


def save_solution(root, slug, language, code, original):
    if not isinstance(code, str) or not isinstance(original, str):
        raise ValueError("Saving requires code and its original revision. Reopen the solution.")
    path = judge.solution_path(root, slug, language)
    current = path.read_text(encoding="utf-8")
    if revision(current) != original and current != code:
        raise EditConflict("The file changed on disk. Copy your edits, then reopen the solution.")
    if current != code:
        replace_text(path, code)
    return revision(code)


def add_case(root, slug, args, expected, name=None):
    with editing(root):
        problem = judge.get_problem(root, slug)
        case = {"args": args, "expected": expected}
        if name:
            if not isinstance(name, str) or len(name) > 160:
                raise ValueError("Use a case name of at most 160 characters.")
            case["name"] = name
        judge.validate_cases(problem, [case])
        for existing in problem["cases"]:
            if existing["args"] == args and existing["expected"] == expected:
                return existing
        problem["cases"].append(case)
        path = root / "problems" / slug / "problem.json"
        replace_text(path, json.dumps(problem, indent=2, ensure_ascii=False) + "\n")
        return case


def identify(root, target, language=None):
    """Accept either a slug or the solution file an IDE has open."""
    path = Path(target)
    if path.is_file():
        path = path.resolve()
        if path.parent.parent != root / "problems":
            raise ValueError("Choose a file inside this repo's problems/<slug> folder.")
        slug = path.parent.name
        files = {filename: lang for lang, filename in judge.FILES.items()}
        if path.name not in files and path.name != "problem.json":
            raise ValueError("Choose a starter file or problem.json.")
        inferred = files.get(path.name)
        if language and inferred and judge.canonical_language(language) != inferred:
            raise ValueError("The selected language differs from the file's language.")
        language = language or inferred
    else:
        slug = target
    judge.get_problem(root, slug)
    return slug, judge.canonical_language(language or "python")
