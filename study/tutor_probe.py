"""Ground explicit trace requests in the same single-input judge as the scratchpad."""
import ast
import json
import re

from . import judge, workspace


_REQUEST = re.compile(r"^(?:(?:can|could|would) you )?(?:please )?(?:trace|run|execute)\s+", re.I)
_SAVED_INPUT = re.compile(
    r"(?:(?:my|the|this)\s+)?(?:(?:current|saved|original|first|old|earlier|previous)\s+)?"
    r"(?:solution|code|draft|implementation|function)\s+(?:on|with)\s+", re.I)
_MANUAL = re.compile(
    r"\b(?:by hand|mentally|manually|dry[ -]run|no (?:tools?|execution|tests?|actual run)|"
    r"(?:tools?|execution) (?:are |is )?(?:unnecessary|forbidden)|"
    r"(?:without|avoid|skip|never|don['’]t|do not|must not|should not)\s+(?:actually\s+)?"
    r"(?:run(?:ning)?|execut(?:e|ing|ion)|test(?:ing)?|"
    r"(?:us(?:e|ing)|call(?:ing)?|invok(?:e|ing))\s+(?:any\s+|the\s+)?(?:tools?|judge|code)))\b", re.I)
_OLDER = re.compile(
    r"\b(?:original|first|old|earlier|previous|prior|historical|archived)\s+(?:solution|draft|code|"
    r"version|implementation|function)\b|\b(?:from|in) message\s+#?\d+\b", re.I)


def requested(question):
    return isinstance(question, str) and bool(_REQUEST.match(question.strip())) and not _MANUAL.search(question)


def _arguments(problem, question):
    if not requested(question):
        return None
    match = _REQUEST.match(question.strip())
    rest = question.strip()[match.end():].lstrip("`")
    names = [problem['entrypoint']]
    native_params = []
    interface = problem.get('python_interface')
    if interface and interface['adapter'] in ('call', 'mutate', 'character-grid', 'intervals'):
        method = ast.parse(interface['methods'][0] + '\n    pass').body[0]
        names.extend([method.name, interface['class'] + '.' + method.name,
                      interface['class'] + '().' + method.name])
        native_params = [arg.arg for arg in method.args.args[1:]]
    call = re.match('(?:' + '|'.join(re.escape(name) for name in names) + r')\s*\(', rest)
    prefix = call or _SAVED_INPUT.match(rest)
    if not prefix:
        return None
    rest = rest[prefix.end():].lstrip()
    args = []
    decoder = json.JSONDecoder()
    for index, parameter in enumerate(problem["parameters"]):
        if index:
            names = [parameter['name']]
            if index < len(native_params):
                names.append(native_params[index])
            separator = (r"\s*,\s*" if call else
                         r"(?:\s+with\s+|\s*,\s*)(?:" + '|'.join(re.escape(n) for n in names) + r")(?:\s*[=:]\s*|\s+)")
            match = re.match(separator, rest)
            if not match:
                return None
            rest = rest[match.end():]
        rest = rest.lstrip()
        try:
            value, end = decoder.raw_decode(rest)
        except (ValueError, RecursionError):
            return None
        args.append(value)
        rest = rest[end:]
    rest = rest.lstrip()
    if call:
        if not rest.startswith(")"):
            return None
        rest = rest[1:].lstrip()
    rest = rest.removeprefix("`").lstrip()
    if rest and not re.match(r"[.?!](?:\s|$)", rest):
        return None
    try:
        judge.validate_args(problem, args)
    except ValueError:
        return None
    return args


def _historical_scope(question, history, filename, code):
    """A matching excerpt alone cannot identify the rest of an earlier program."""
    numbers = {int(n) for n in re.findall(r"\bmessage\s+#?([1-9]\d{0,8})\b", question, re.I)}
    refs = [ref for n in numbers if n <= len(history) for ref in (history[n - 1].get("references") or [])
            if isinstance(ref, dict) and ref.get("type") == "code" and ref.get("file") == filename]
    if not refs:
        return "unverified"
    lines = code.splitlines(keepends=True)
    for ref in refs:
        start, end, snippet = ref.get("start"), ref.get("end"), ref.get("text")
        if (not isinstance(snippet, str) or not snippet or type(start) is not int or type(end) is not int
                or not 1 <= start <= end <= len(lines) or snippet not in "".join(lines[start - 1:end])):
            return "different"
    if any(ref["start"] == 1 and ref["text"].rstrip("\n") == code.rstrip("\n") for ref in refs):
        return "full source matches"
    return "cited excerpt matches; remaining historical source unverified"


def observe(root, problem, language, question, history, path, code):
    args = _arguments(problem, question)
    if args is None:
        return None
    observation = {"source": "saved solution at the time of this request", "revision": workspace.revision(code),
                   "args": args}
    if _OLDER.search(question):
        scope = _historical_scope(question, history, str(path.relative_to(root)), code)
        observation["historical_comparison"] = scope
        if scope in {"different", "unverified"}:
            return {**observation, "status": "not run", "reason": "Could not match the cited historical source."}
    if path.read_text(encoding="utf-8") == code:
        row = judge.run_probe(root, problem["slug"], language, args)
        if path.read_text(encoding="utf-8") == code:
            if "error" in row:
                return {**observation, "status": "error", "error": row["error"][:2_000]}
            actual = json.dumps(row["actual"], ensure_ascii=False)
            if len(actual) > 2_000:
                return {**observation, "status": "executed", "actual_excerpt": actual[:2_000], "truncated": True}
            return {**observation, "status": "executed", "actual": row["actual"]}
    return {**observation, "status": "unverified", "reason": "The saved solution changed during the request."}
