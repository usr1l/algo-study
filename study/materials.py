"""Read per-exercise reference material without putting entire editorials in tutor prompts."""
import json
from pathlib import Path
import re

from . import judge


DIRECTORY = Path("catalog/neetcode-references")


def offline_hints(root, slug):
    path = Path(root) / "catalog/offline-hints.json"
    if not path.is_file():
        return []
    return json.loads(path.read_text(encoding="utf-8")).get(slug, [])


def read(root, slug):
    # Callers have already resolved the local exercise through the judge.
    path = Path(root) / DIRECTORY / (slug + ".json")
    if not path.is_file():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def solutions(root, slug):
    pack = read(root, slug)
    path = Path(root) / "catalog/solutions" / (slug + ".json")
    if pack and path.is_file():
        pack["selections"] = json.loads(path.read_text(encoding="utf-8"))
    return pack


def tutor_reference(root, slug, question):
    pack = read(root, slug)
    if not pack:
        return None
    methods = pack["methods"]
    suggested = methods[pack["suggested_method"] - 1]
    result = {
        "source": pack["source"],
        "methods": [method["name"] for method in methods],
        "suggested_method": suggested["name"],
        "lookup": f"./practice methods {slug} --method N (1-based). File: {DIRECTORY}/{slug}.json",
    }
    if pack.get("local_note"):
        result["local_interface"] = pack["local_note"]
    # Exact names or an explicit number take precedence over general comparison requests.
    text = question.casefold()
    selected = [m for m in methods if m["name"].casefold() in text]
    for number in re.findall(r"\b(?:method|approach)\s*#?\s*([1-4])\b", text):
        index = int(number) - 1
        if index < len(methods) and methods[index] not in selected:
            selected.append(methods[index])
    if not selected and re.search(r"\b(?:compare|approaches|methods|tradeoffs|trade-offs)\b", text):
        selected = methods
    result["guidance"] = [
        {"name": m["name"], "origin": m["origin"], "idea": m["idea"][:540],
         "complexity": m["complexity"].split("\n\n")[0][:330]}
        for m in (selected or [suggested])
    ]
    wants_code = re.search(r"\b(?:show|give|write|provide|print)\b[^.!?\n]{0,55}"
                           r"\b(?:code|implementation|full solution)\b", text)
    hints_only = re.search(r"\b(?:hint|hints|without|avoid|no|never|don't|don’t|do not)\b", text)
    if wants_code and not hints_only and len(selected) <= 1:
        method = selected[0] if selected else suggested
        if len(method["python"].encode("utf-8")) <= 4_000:
            result["python_reference"] = {"name": method["name"], "code": method["python"]}
    return result


def print_methods(root, slug, number):
    pack = read(root, slug)
    if not pack:
        raise ValueError("This exercise has no bundled reference methods.")
    interface = judge.get_problem(root, slug).get('python_interface')
    if number is None:
        for index, method in enumerate(pack["methods"], 1):
            label = ", suggested" if index == pack["suggested_method"] else ""
            print(f"{index}. {method['name']} ({method['origin']}{label})")
        print(pack["video"])
    else:
        if not 1 <= number <= len(pack["methods"]):
            raise ValueError("Choose a method number from the list.")
        method = pack["methods"][number - 1]
        print(f"{method['name']} ({method['origin']})")
        local_note = interface.get('fixture_note') if interface else pack.get('local_note')
        for note in (local_note, method.get("adaptation"), method["idea"], method["complexity"]):
            if note:
                print(note, end="\n\n")
        print("```python\n" + method["python"].rstrip() + "\n```")
    print(pack["source"])
