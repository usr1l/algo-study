"""Personal completion and flight queue shared by browser sessions."""
import json

from . import judge, workspace


def completed(root):
    path = root / ".algo-study/completed.json"
    try:
        return set(json.loads(path.read_text(encoding="utf-8")))
    except FileNotFoundError:
        return set()


def update(root, slugs, value):
    if not isinstance(value, bool):
        raise ValueError("Completion must be true or false.")
    slugs = {judge.get_problem(root, slug)["slug"] for slug in slugs}
    with workspace.editing(root):
        before = completed(root)
        after = before | slugs if value else before - slugs
        if after != before:
            workspace.replace_text(root / ".algo-study/completed.json", json.dumps(sorted(after), indent=2) + "\n")


def flight_queue(root):
    try:
        return json.loads((root / ".algo-study/flight-queue.json").read_text(encoding="utf-8"))
    except FileNotFoundError:
        return []


def star(root, slug, starred):
    if not isinstance(starred, bool) or not isinstance(slug, str):
        raise ValueError("Choose a problem and a true or false star value.")
    with workspace.editing(root):
        queue = flight_queue(root)
        if starred:
            judge.get_problem(root, slug)
        if (slug in queue) != starred:
            if starred:
                queue.append(slug)
            else:
                queue.remove(slug)
            workspace.replace_text(root / ".algo-study/flight-queue.json", json.dumps(queue, indent=2) + "\n")
        return queue
