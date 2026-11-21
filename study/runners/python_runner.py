"""Invoke one learner function. stdout and stderr are available for debug prints."""
import importlib.util
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[2]))
from study.runners.nodes import ListNode, TreeNode, from_fixture, to_fixture

source, entrypoint, result, returns, *parameters = sys.argv[1:]
sys.path.insert(0, str(Path(source).parent))
spec = importlib.util.spec_from_file_location("learner_solution", source)
module = importlib.util.module_from_spec(spec)
module.ListNode = ListNode
module.TreeNode = TreeNode
sys.modules[spec.name] = module
spec.loader.exec_module(module)
args = [from_fixture(value, kind) for value, kind in zip(json.load(sys.stdin), parameters)]
answer = to_fixture(getattr(module, entrypoint)(*args), returns)
with open(result, "w", encoding="utf-8") as stream:
    json.dump(answer, stream, ensure_ascii=True, allow_nan=False)
