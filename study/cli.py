import argparse
import json
import subprocess
import sys
from pathlib import Path

from . import importer, judge, materials, tutor, workspace


def arguments():
    parser = argparse.ArgumentParser(prog="practice", description="Local coding practice and tutoring")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("list", help="list problems in this checkout")
    for name, help_text in (
        ("open", "show the statement and solution path"),
        ("check", "judge the saved solution"),
        ("methods", "browse reference methods and the walkthrough"),
        ("hint", "read one offline hint for this problem"),
        ("repl", "call your saved function repeatedly with JSON arguments"),
        ("case", "append a permanent test case"),
        ("chat", "talk to a tutor about this solution"),
        ("ask", "ask the tutor one question"),
    ):
        p = commands.add_parser(name, help=help_text)
        p.add_argument("target", help="problem slug or path to an active solution file")
        p.add_argument("-l", "--language", help="python, python3, javascript, typescript, or java")
        if name == "open":
            p.add_argument("--code", action="store_true", help="open the solution and problem.json in VS Code")
        if name == "methods":
            p.add_argument("--method", type=int, help="show the explanation and Python reference for this method number")
        if name == "hint":
            p.add_argument("--level", type=int, choices=(1, 2, 3), default=1,
                           help="1 for a guiding question, 2 for the approach, 3 for pseudocode")
        if name == "check":
            p.add_argument("--json", action="store_true", help="print the machine-readable report")
        if name == "case":
            p.add_argument("--args", type=json.loads, required=True, help="JSON array of function arguments")
            p.add_argument("--expected", type=json.loads, required=True, help="expected JSON value")
        if name in ("ask", "chat"):
            p.add_argument("--provider", choices=["codex", "qode"], default="codex")
            p.add_argument("--model", help="provider model ID")
            p.add_argument("--skill", help="Qode skill name")
            p.add_argument("--reasoning-effort", help="Codex reasoning level supported by the selected model")
            p.add_argument("--speed", help="Codex speed, such as standard or fast")
        if name == "ask":
            p.add_argument("question")
    p = commands.add_parser("import", help="create a problem and starters from a reviewed JSON file")
    p.add_argument("file", type=Path)
    p = commands.add_parser("image", help="extract a draft JSON problem from a screenshot")
    p.add_argument("file", type=Path)
    p.add_argument("--provider", choices=["codex", "ocr"], default="codex")
    p.add_argument("--output", type=Path, help="write a new draft file (default: print)")
    p = commands.add_parser("web", help="start the localhost workbench")
    p.add_argument("--port", type=int, default=8787)
    commands.add_parser("models", help="list local models through Qode")
    p = commands.add_parser("load-model", help="explicitly load a model into the shared Qode runtime")
    p.add_argument("model")
    return parser


def print_results(report):
    if report.get("history_entry"):
        print("Saved to passing solutions.")
    elif report.get("history_error"):
        print("History could not be saved:", report["history_error"], file=sys.stderr)
    if report.get("error"):
        print(report["error"])
    for number, case in enumerate(report.get("results", []), 1):
        name = case.get("name") or f"Case {number}"
        print(f"{'PASS' if case['passed'] else 'FAIL'}  {name}")
        if case.get("output"):
            print(case["output"])
        if not case["passed"]:
            if case.get("error"):
                print(f"  {case['error']}")
            else:
                for key in ("expected", "actual"):
                    print(f"  {key}  {json.dumps(case.get(key), ensure_ascii=False)}")
    results = report.get("results", [])
    if results:
        print(f"{sum(case['passed'] for case in results)} of {len(results)} passed")


def repl(root, slug, language):
    problem = judge.get_problem(root, slug)
    print(f"{problem['entrypoint']}({', '.join(p['name'] for p in problem['parameters'])})")
    print("Enter a JSON array of arguments. :check runs the test suite. :quit exits.")
    while True:
        try:
            line = input("args> ").strip()
        except (EOFError, KeyboardInterrupt):
            print()
            return
        if line == ":quit":
            return
        if not line:
            continue
        try:
            if line == ":check":
                print_results(judge.run_problem(root, slug, language))
            else:
                result = judge.run_probe(root, slug, language, json.loads(line))
                print(result["error"] if result.get("error") else json.dumps(result["actual"], ensure_ascii=False))
        except (ValueError, OSError) as exc:
            print(str(exc), file=sys.stderr)


def main(root, argv=None):
    args = arguments().parse_args(argv)
    cmd = args.command
    try:
        if cmd == "web":
            from .server import serve
            serve(root, args.port)
        elif cmd == "list":
            for problem in judge.list_problems(root, on_error=lambda msg: print(msg, file=sys.stderr)):
                print(f"{problem['slug']:<25} {problem['difficulty']:<8} {problem['title']}")
        elif cmd == "models":
            print("\n".join(tutor.list_models(root)))
        elif cmd == "load-model":
            print(tutor.load_model(root, args.model))
        elif cmd == "import":
            with workspace.editing(root):
                problem = judge.create_problem(root, json.loads(args.file.read_text(encoding="utf-8")))
            print(f"Created problems/{problem['slug']}/")
        elif cmd == "image":
            spec = importer.draft_image(root, args.file, args.provider)
            draft = json.dumps(spec, ensure_ascii=False, indent=2)
            if args.output:
                with args.output.open("x", encoding="utf-8") as stream:
                    print(draft, file=stream)
                print(f"Review {args.output}, then use ./practice import to add it.")
            else:
                print(draft)
        else:
            slug, language = workspace.identify(root, args.target, args.language)
            if cmd == "methods":
                materials.print_methods(root, slug, args.method)
                return 0
            if cmd == "hint":
                hints = materials.offline_hints(root, slug)
                if not hints:
                    raise ValueError("This exercise has no offline hints.")
                print(hints[args.level - 1])
                return 0
            if cmd == "check":
                report = judge.run_problem(root, slug, language)
                if args.json:
                    print(json.dumps(report, ensure_ascii=False, indent=2))
                else:
                    print_results(report)
                return 0 if report["passed"] else 1
            if cmd == "open":
                info = workspace.open_solution(root, slug, language)
                print(f"{info['problem']['title']}\n\n{info['problem']['statement']}\n\n{info['path']}")
                if args.code:
                    subprocess.run(["code", "-r", str(root / info["path"]),
                                    str(root / "problems" / slug / "problem.json")], check=True)
            elif cmd == "repl":
                repl(root, slug, language)
            elif cmd == "case":
                workspace.add_case(root, slug, args.args, args.expected)
                print("Test case saved.")
            elif cmd == "chat":
                tutor.terminal_chat(root, slug, language, args.provider, args.model, args.skill,
                                    reasoning_effort=args.reasoning_effort, speed=args.speed)
            elif cmd == "ask":
                answer = tutor.ask_in_thread(root, slug, language, args.provider, args.model, args.question, args.skill,
                                             reasoning_effort=args.reasoning_effort, speed=args.speed)
                tutor.print_answer(answer)
    except (ValueError, KeyError, TypeError, RuntimeError, OSError, subprocess.SubprocessError) as exc:
        print(f"practice: {exc}", file=sys.stderr)
        return 2
    return 0
