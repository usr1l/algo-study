"""Invoke one learner function. stdout and stderr are available for debug prints."""
import importlib.util
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "vendor" / "sortedcontainers-2.4.0-py2.py3-none-any.whl"))
from study.runners.python_prelude import names
from study.runners.nodes import ListNode, TreeNode, from_fixture, to_fixture

source, entrypoint, result, returns, compare, *parameters = sys.argv[1:]
sys.path.insert(0, str(Path(source).parent))
spec = importlib.util.spec_from_file_location("learner_solution", source)
module = importlib.util.module_from_spec(spec)
module.__dict__.update(names())
module.ListNode = ListNode
module.TreeNode = TreeNode
sys.modules[spec.name] = module
spec.loader.exec_module(module)
args = [from_fixture(value, kind) for value, kind in zip(json.load(sys.stdin), parameters)]
# Retain original containers even if the function mutates its input.
originals = [args[0], *args[0]] if compare == "deep-copy" else []
answer = getattr(module, entrypoint)(*args)
if compare == "deep-copy":
    if not isinstance(answer, list) or not all(isinstance(row, list) for row in answer):
        raise TypeError("Return an adjacency list containing lists.")
    identities = {id(item) for item in originals}
    for item in (answer, *answer):
        if id(item) in identities:
            raise ValueError("Return a new adjacency list with a separate copy of every row.")
        identities.add(id(item))
answer = to_fixture(answer, returns)
with open(result, "w", encoding="utf-8") as stream:
    json.dump(answer, stream, ensure_ascii=True, allow_nan=False)
