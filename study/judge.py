"""Shared problem format and local function judge for trusted learner code."""
import json
import keyword
import math
import os
from pathlib import Path
import re
import selectors
import shutil
import signal
import struct
import subprocess
import sys
import tempfile
import time

from . import comparison, solution_history

FILES = {"python": "solution.py", "javascript": "solution.js",
         "typescript": "solution.ts", "java": "Solution.java"}
RUNNERS = Path(__file__).resolve().parent / "runners"
RESERVED = set(keyword.kwlist) | set("""
abstract arguments as assert async await boolean break byte case catch char class const
continue debugger default delete do double else enum eval export extends false final finally
float for function goto if implements import in instanceof int interface let long native new
null package private protected public return short static strictfp super switch synchronized
this throw throws transient true try typeof var void volatile while with yield _ record
""".split())
CASE_TIMEOUT = 5
COMPILE_TIMEOUT = 20
OUTPUT_LIMIT = 65536
RESULT_LIMIT = 4 * 1024 * 1024


def canonical_language(language):
    name = {"python3": "python", "py": "python", "js": "javascript", "ts": "typescript"}.get(language, language)
    if name not in FILES:
        raise ValueError(f"Unsupported language: {language}")
    return name


def _slug(value):
    if not isinstance(value, str) or not re.fullmatch(r"[a-z0-9]+(?:-[a-z0-9]+)*", value) or len(value) > 100:
        raise ValueError("slug must be lowercase letters or digits with optional hyphens")
    return value


def _identifier(value):
    if not isinstance(value, str) or not re.fullmatch(r"[A-Za-z_][A-Za-z0-9_]*", value) or value in RESERVED:
        raise ValueError(f"Invalid cross-language identifier: {value!r}")
    return value


def _type(value):
    if value in ("ListNode", "TreeNode"):
        return value
    if not isinstance(value, str) or not re.fullmatch(r"(int|long|double|boolean|string)(\[\]){0,8}", value):
        raise ValueError(f"Invalid type {value!r}. Use int, long, double, boolean, string, arrays of those types, ListNode or TreeNode.")
    return value


def _canonical_node(value, kind):
    if value is None:
        return []
    if kind == "TreeNode":
        end = len(value)
        while end and value[end - 1] is None:
            end -= 1
        return value[:end]
    return value


def _matches(value, type_name):
    if type_name in ("TreeNode", "ListNode"):
        if value is None:
            return True
        if not isinstance(value, list):
            return False
        if type_name == "ListNode":
            return all(_matches(item, "int") for item in value)
        slots = 1
        for item in _canonical_node(value, type_name):
            if slots == 0:
                return False
            slots -= 1
            if item is not None:
                if not _matches(item, "int"):
                    return False
                slots += 2
        return True
    if type_name.endswith("[]"):
        return isinstance(value, list) and all(_matches(item, type_name[:-2]) for item in value)
    if type_name == "int":
        return type(value) is int and -(2**31) <= value < 2**31
    if type_name == "long":
        return type(value) is int and abs(value) < 2**53
    if type_name == "double":
        try:
            return type(value) in (float, int) and math.isfinite(value)
        except OverflowError:
            return False
    if type_name == "boolean":
        return type(value) is bool
    return isinstance(value, str)


def validate_args(problem, args):
    if not isinstance(args, list) or len(args) != len(problem["parameters"]):
        raise ValueError("args must be a list with one item for each parameter")
    for param, value in zip(problem["parameters"], args):
        if not _matches(value, param["type"]):
            raise ValueError(f"{param['name']} must match {param['type']}")
    comparison.validate_input(problem.get("compare", "exact"), args)


def validate_cases(problem, cases):
    if not isinstance(cases, list) or not cases:
        raise ValueError("Supply at least one test case")
    for i, case in enumerate(cases, 1):
        try:
            if not isinstance(case, dict) or "expected" not in case:
                raise ValueError("Each case needs args and expected")
            if "name" in case and not isinstance(case["name"], str):
                raise ValueError("Case name must be text")
            validate_args(problem, case.get("args"))
            if not _matches(case["expected"], problem["returns"]):
                raise ValueError(f"expected must match {problem['returns']}")
        except ValueError as error:
            raise ValueError(f"Case {i}: {error}") from error


def validate_problem(spec):
    if not isinstance(spec, dict):
        raise ValueError("Problem must be a JSON object")
    problem = dict(spec)
    _slug(problem.get("slug"))
    for key in ("title", "statement"):
        if not isinstance(problem.get(key), str) or not problem[key].strip():
            raise ValueError(f"{key} must contain text")
    if len(problem["title"].splitlines()) != 1 or "\n" in problem["title"] or "\r" in problem["title"]:
        raise ValueError("title must be a single line")
    _identifier(problem.get("entrypoint"))
    _type(problem.get("returns"))
    params = problem.get("parameters")
    if not isinstance(params, list):
        raise ValueError("parameters must be a list")
    names = set()
    for param in params:
        if not isinstance(param, dict):
            raise ValueError("Each parameter needs a name and type")
        name = _identifier(param.get("name"))
        _type(param.get("type"))
        if name in names:
            raise ValueError(f"Duplicate parameter {name}")
        names.add(name)
    difficulty = problem.get("difficulty", "Easy")
    if not isinstance(difficulty, str) or difficulty.lower() not in {"easy", "medium", "hard"}:
        raise ValueError("difficulty must be Easy, Medium or Hard")
    problem["difficulty"] = difficulty.title()
    tags = problem.setdefault("tags", [])
    if not isinstance(tags, list) or not all(isinstance(item, str) for item in tags):
        raise ValueError("tags must be a list of strings")
    problem.setdefault("compare", "exact")
    comparison.validate_rule(problem)
    validate_cases(problem, problem.get("cases"))
    return problem


def get_problem(root, slug):
    path = Path(root) / "problems" / _slug(slug) / "problem.json"
    try:
        problem = validate_problem(json.loads(path.read_text(encoding="utf-8")))
    except FileNotFoundError as error:
        raise ValueError(f"Unknown problem: {slug}") from error
    except ValueError as error:
        raise ValueError(f"{path}: {error}") from error
    if problem["slug"] != slug:
        raise ValueError(f"{path}: slug must match its directory")
    return problem


def curriculum(root):
    manifest = Path(root) / "catalog/neetcode150.json"
    entries = json.loads(manifest.read_text(encoding="utf-8"))["problems"] if manifest.is_file() else []
    return {row["slug"]: row for row in entries}


def list_problems(root, on_error=None):
    result = []
    bundled = curriculum(root)
    order = {slug: index for index, slug in enumerate(bundled)}
    for file in sorted((Path(root) / "problems").glob("*/problem.json")):
        if file.parent.name.startswith("."):
            continue
        try:
            problem = get_problem(root, file.parent.name)
        except ValueError as error:
            if on_error is None:
                raise
            on_error(error)
            continue
        item = {key: problem[key] for key in ("slug", "title", "difficulty", "tags")}
        if entry := bundled.get(problem["slug"]):
            item.update({key: entry[key] for key in ("title", "difficulty", "topic", "url")})
        result.append(item)
    return sorted(result, key=lambda item: order.get(item["slug"], len(order)))


def _render_type(type_name, language):
    base = type_name.split("[", 1)[0]
    if language == "typescript":
        if type_name in ("TreeNode", "ListNode"):
            return type_name + " | null"
        return {"int": "number", "double": "number", "long": "number"}.get(base, base) + type_name[len(base):]
    return {"string": "String"}.get(base, base) + type_name[len(base):]


def _starter(problem, language):
    mark = "#" if language == "python" else "//"
    # A statement is imported prose, including possible Java Unicode escape sequences.
    lines = [f"{mark} Practice problem", f"{mark}", f"{mark} {problem['title']}", f"{mark}"]
    prose = problem["statement"] + "\n\nExample: " + json.dumps(problem["cases"][0], ensure_ascii=False)
    if language == "java":
        prose = prose.replace("\\u", "\\ u")
        lines[2] = lines[2].replace("\\u", "\\ u")
    lines.extend(f"{mark} {line}".rstrip() for line in prose.splitlines())
    params = problem["parameters"]
    names = ", ".join(p["name"] for p in params)
    entry = problem["entrypoint"]
    if language == "python":
        body = f'def {entry}({names}):\n    raise NotImplementedError("Write your solution here")'
        node_types = sorted({problem["returns"], *(p["type"] for p in params)} & {"ListNode", "TreeNode"})
        if node_types:
            imports = ", ".join(node_types)
            body = f"from study.runners.nodes import {imports}\n\n\n" + body
    elif language == "java":
        args = ", ".join(f"{_render_type(p['type'], language)} {p['name']}" for p in params)
        ret = _render_type(problem["returns"], language)
        body = (f"import java.util.*;\n\nclass Solution {{\n    public {ret} {entry}({args}) {{\n"
                '        throw new UnsupportedOperationException("Write your solution here");\n    }\n}')
    else:
        ret = ""
        if language == "typescript":
            names = ", ".join(f"{p['name']}: {_render_type(p['type'], language)}" for p in params)
            ret = ": " + _render_type(problem["returns"], language)
        body = f'export function {entry}({names}){ret} {{\n  throw new Error("Write your solution here");\n}}'
    return "\n".join(lines) + "\n\n" + body + "\n"


def create_problem(root, spec):
    problem = validate_problem(spec)
    directory = Path(root) / "problems"
    directory.mkdir(parents=True, exist_ok=True)
    target = directory / problem["slug"]
    if target.exists():
        raise ValueError(f"Problem already exists: {problem['slug']}")
    with tempfile.TemporaryDirectory(dir=directory, prefix=".create-") as staging:
        folder = Path(staging) / "problem"
        folder.mkdir()
        (folder / "problem.json").write_text(json.dumps(problem, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        for language, name in FILES.items():
            (folder / name).write_text(_starter(problem, language), encoding="utf-8")
        try:
            folder.rename(target)
        except OSError:
            if target.exists():
                raise ValueError(f"Problem already exists: {problem['slug']}") from None
            raise
    return problem


def solution_path(root, slug, language):
    language = canonical_language(language)
    problem = get_problem(root, slug)
    path = Path(root) / "problems" / slug / FILES[language]
    if not path.exists():
        # Publish a complete starter atomically when opening a hand-authored problem.
        with tempfile.NamedTemporaryFile(dir=path.parent, mode="w", encoding="utf-8") as tmp:
            tmp.write(_starter(problem, language))
            tmp.flush()
            try:
                os.link(tmp.name, path)
            except FileExistsError:
                pass
    return path


def _jdk(command):
    configured = os.environ.get("JAVA_HOME")
    if configured and (path := Path(configured) / "bin" / command).is_file():
        return str(path)
    installed = shutil.which(command)
    if installed:
        return installed
    local = Path.home() / ".local/share/algo-study/jdk-17/bin" / command
    if local.is_file():
        return str(local)
    raise RuntimeError("Java requires JDK 17+ (java and javac on PATH or JAVA_HOME)")


def _run_command(command, cwd, data, timeout):
    """Bound wall time and captured output, including output from spawned children."""
    deadline = time.monotonic() + timeout
    with tempfile.TemporaryFile() as stdin:
        stdin.write(data)
        stdin.seek(0)
        with subprocess.Popen(command, cwd=cwd, stdin=stdin, stdout=subprocess.PIPE,
                              stderr=subprocess.STDOUT, start_new_session=True) as proc:
            output = bytearray()
            try:
                with selectors.DefaultSelector() as selector:
                    selector.register(proc.stdout, selectors.EVENT_READ)
                    while True:
                        remaining = deadline - time.monotonic()
                        if remaining <= 0 or not selector.select(remaining):
                            raise RuntimeError(f"Timed out after {timeout} seconds")
                        chunk = os.read(proc.stdout.fileno(), 8192)
                        if not chunk:
                            break
                        output.extend(chunk)
                        if len(output) > OUTPUT_LIMIT:
                            raise RuntimeError(f"Program output exceeded {OUTPUT_LIMIT} bytes")
                try:
                    code = proc.wait(timeout=max(0, deadline - time.monotonic()))
                except subprocess.TimeoutExpired:
                    raise RuntimeError(f"Timed out after {timeout} seconds") from None
            finally:
                # Also retire descendant processes that detached from the output pipe.
                try:
                    os.killpg(proc.pid, signal.SIGKILL)
                except ProcessLookupError:
                    pass
    log = output.decode("utf-8", errors="replace").strip()
    if code:
        raise RuntimeError(log[-8000:] or f"Process exited with status {code}")
    return log


def _pack_java(type_name, value, data):
    if type_name in ("TreeNode", "ListNode"):
        items = _canonical_node(value, type_name)
        data.extend(struct.pack(">i", len(items)))
        for item in items:
            if type_name == "TreeNode":
                data.extend(struct.pack(">?", item is not None))
            if item is not None:
                data.extend(struct.pack(">i", item))
    elif type_name.endswith("[]"):
        data.extend(struct.pack(">i", len(value)))
        for item in value:
            _pack_java(type_name[:-2], item, data)
    elif type_name == "string":
        raw = value.encode("utf-8")
        data.extend(struct.pack(">i", len(raw)))
        data.extend(raw)
    else:
        fmt = {"int": ">i", "long": ">q", "double": ">d", "boolean": ">?"}
        data.extend(struct.pack(fmt[type_name], value))


def _prepare(source, language, problem, temp):
    entry = problem["entrypoint"]
    signature = [problem["returns"], problem["compare"], *(p["type"] for p in problem["parameters"])]
    if language == "java":
        compiled_source = temp / FILES["java"]
        imports = ("import java.util.*; import java.math.*; import java.io.*; import java.util.stream.*; "
                   "import java.util.function.*; import java.util.regex.*; import javafx.util.*; ")
        compiled_source.write_text(imports + source.read_text(encoding="utf-8"), encoding="utf-8")
        javafx = RUNNERS.parent / "vendor/javafx/javafx"
        _run_command([_jdk("javac"), "-encoding", "UTF-8", "-d", str(temp), str(compiled_source),
                      str(javafx / "util/Pair.java"), str(javafx / "beans/NamedArg.java"),
                      str(RUNNERS / "Nodes.java"), str(RUNNERS / "StudyRunner.java")], source.parent, b"", COMPILE_TIMEOUT)
        return [_jdk("java"), "-Xmx256m", "-cp", str(temp), "StudyRunner", entry, str(temp / "result"), *signature]
    if language == "python":
        return [sys.executable, "-B", str(RUNNERS / "python_runner.py"), str(source), entry, str(temp / "result"), *signature]
    node = shutil.which("node")
    if not node:
        raise RuntimeError("JavaScript and TypeScript require Node.js (tested on Node 22)")
    dependencies = RUNNERS.parents[1] / "node_modules"
    if not (dependencies / "@datastructures-js/priority-queue").is_dir():
        raise RuntimeError("Install the judge libraries: run npm ci in the LeetCode Practice repository.")
    if language == "typescript":
        compiler = dependencies / "typescript/bin/tsc"
        if not compiler.is_file():
            raise RuntimeError("Install the pinned TypeScript compiler: run npm ci in the LeetCode Practice repository")
        _run_command([node, str(compiler), "--strict", "--noEmitOnError", "--skipLibCheck",
                      "--target", "ES2022", "--module", "CommonJS", "--pretty", "false",
                      "--baseUrl", str(dependencies), "--typeRoots", str(dependencies / "@types"),
                      "--rootDir", str(source.parent), "--outDir", str(temp), str(RUNNERS / "nodes.d.ts"),
                      str(RUNNERS / "prelude.d.ts"), str(source)],
                     source.parent, b"", COMPILE_TIMEOUT)
        (temp / "node_modules").symlink_to(dependencies, target_is_directory=True)
        (temp / "package.json").write_text('{"type":"commonjs"}', encoding="utf-8")
        source = temp / source.with_suffix(".js").name
    return [node, str(RUNNERS / "node_runner.mjs"), str(source), entry, str(temp / "result"), *signature]


def _invoke(command, source, language, problem, temp, args):
    if language == "java":
        data = bytearray()
        for param, value in zip(problem["parameters"], args):
            _pack_java(param["type"], value, data)
    else:
        data = json.dumps(args, allow_nan=False).encode()
    result = temp / "result"
    result.unlink(missing_ok=True)
    start = time.monotonic()
    row = {}
    try:
        out = _run_command(command, source.parent, data, CASE_TIMEOUT)
        if out:
            row["output"] = out
        if not result.is_file():
            raise RuntimeError("Program exited without returning a result")
        if result.stat().st_size > RESULT_LIMIT:
            raise RuntimeError("Result exceeds 4 MiB")
        row["actual"] = json.loads(result.read_text(encoding="utf-8"))
        if not _matches(row["actual"], problem["returns"]):
            raise RuntimeError(f"Returned value does not match {problem['returns']}")
    except (OSError, RuntimeError, ValueError) as error:
        row["error"] = str(error)
    row["elapsed_ms"] = round((time.monotonic() - start) * 1000, 1)
    return row


def _execute(source, problem, language, inputs):
    with tempfile.TemporaryDirectory(prefix="algo-study-") as tmp:
        temp = Path(tmp)
        command = _prepare(source, language, problem, temp)
        return [_invoke(command, source, language, problem, temp, args) for args in inputs]


def run_probe(root, slug, language, args):
    problem = get_problem(root, slug)
    language = canonical_language(language)
    validate_args(problem, args)
    try:
        return _execute(solution_path(root, slug, language).resolve(), problem, language, [args])[0]
    except (OSError, RuntimeError) as error:
        return {"error": str(error)}


def case_bank(root, problem):
    path = Path(root) / "problems" / problem["slug"] / "checks.json"
    if not path.is_file():
        return []
    cases = json.loads(path.read_text(encoding="utf-8"))
    validate_cases(problem, cases)
    return cases


def internal_cases(root, problem):
    cases = case_bank(root, problem)
    # A saved generated fixture can be promoted to the visible suite.
    visible = {(json.dumps(case["args"]), json.dumps(case["expected"])) for case in problem["cases"]}
    return [case for case in cases if (json.dumps(case["args"]), json.dumps(case["expected"])) not in visible]


def run_problem(root, slug, language, cases=None):
    problem = get_problem(root, slug)
    language = canonical_language(language)
    full_suite = cases is None
    if full_suite:
        cases = [*problem["cases"], *internal_cases(root, problem)]
    else:
        validate_cases(problem, cases)
    try:
        source = solution_path(root, slug, language).resolve()
        inputs = [case["args"] for case in cases]
        if full_suite:
            # Editors can replace the working file between cases. Judge and archive the
            # same bytes. A sibling source keeps Python and Node relative imports working.
            code = source.read_bytes()
            with tempfile.NamedTemporaryFile(dir=source.parent, prefix=".algo-study-run-", suffix=source.suffix) as copy:
                copy.write(code)
                copy.flush()
                rows = _execute(Path(copy.name), problem, language, inputs)
        else:
            rows = _execute(source, problem, language, inputs)
    except (OSError, RuntimeError) as error:
        return {"passed": False, "results": [], "error": str(error)}
    for i, (case, row) in enumerate(zip(cases, rows), 1):
        actual, expected = row.get("actual"), case["expected"]
        if problem["returns"] in ("TreeNode", "ListNode"):
            expected = _canonical_node(expected, problem["returns"])
        passed = "error" not in row and comparison.matches(problem["compare"], actual, expected, case["args"])
        row.update(name=case.get("name", f"Case {i}"), args=case["args"], expected=expected, passed=passed)
    report = {"passed": all(row["passed"] for row in rows), "results": rows}
    if full_suite and report["passed"]:
        try:
            report["history_entry"] = solution_history.record(root, slug, language, code, len(rows))
        except (OSError, RuntimeError) as error:
            report["history_error"] = str(error)
    return report
