"""Invoke one learner function. stdout and stderr are available for debug prints."""
import importlib.util
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "vendor" / "sortedcontainers-2.4.0-py2.py3-none-any.whl"))
from study.runners.python_prelude import names
from study.runners.nodes import Interval, ListNode, TreeNode, from_fixture, snapshot_list, to_fixture, validate_list
from study.runners.python_adapters import invoke, node_type

source, entrypoint, interface_json, result, returns, compare, *parameters = sys.argv[1:]
interface = json.loads(interface_json)
sys.path.insert(0, str(Path(source).parent))
spec = importlib.util.spec_from_file_location("learner_solution", source)
module = importlib.util.module_from_spec(spec)
module.__dict__.update(names())
module.ListNode = ListNode
module.TreeNode = TreeNode
module.Interval = Interval
if interface:
    module.Node = node_type(interface)
sys.modules[spec.name] = module
spec.loader.exec_module(module)
args = [from_fixture(value, kind) for value, kind in zip(json.load(sys.stdin), parameters)]
# Retain original containers even if the function mutates its input.
originals = [args[0], *args[0]] if compare == "deep-copy" else []
linked = snapshot_list(args[0]) if compare in ('reorder-list', 'reverse-k-group', 'merge-linked') else None
if compare == 'merge-linked':
    linked += snapshot_list(args[1])
legacy = callable(getattr(module, entrypoint, None))
if legacy:
    answer = getattr(module, entrypoint)(*args)
elif interface:
    answer = invoke(module, interface, args)
else:
    answer = getattr(module.Solution(), entrypoint)(*args)
if linked is not None:
    validate_list(answer, linked, compare, args[1] if compare == 'reverse-k-group' else 0)
if compare == "deep-copy" and (legacy or not interface or interface['adapter'] != 'graph'):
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
