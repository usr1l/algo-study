import json
import os
from pathlib import Path
import shutil
import tempfile
import threading
import unittest
from urllib.error import HTTPError
from urllib.request import Request, urlopen
from unittest.mock import patch

from study import codex_models
from study.server import StudyServer


class CodexPickerTests(unittest.TestCase):
    def test_catalog_and_selected_settings_through_http(self):
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name)
        project = Path(__file__).resolve().parents[1]
        shutil.copy2(project / "practice", root / "practice")
        shutil.copytree(project / "problems/two-sum", root / "problems/two-sum")

        codex = root / "codex"
        codex.write_text("""#!/usr/bin/env python3
import json, pathlib, sys, uuid
args = sys.argv[1:]
if "app-server" in args:
    root = pathlib.Path(__file__).parent
    for line in sys.stdin:
        req = json.loads(line)
        method = req["method"]
        if "id" not in req: continue
        result = {}
        if method == "account/read":
            result = {"requiresOpenaiAuth": True, "account": {"type": "chatgpt"}}
        if method == "model/list":
            assert req["params"]["modelProvider"] == "openai"
            second = req["params"]["cursor"] is not None
            if not second:
                with (root / "catalog-runs").open("a") as stream: stream.write("run\\n")
            model = "astra" if second else "sol"
            tiers = [{"id":"priority","name":"Fast"}]
            if not second: tiers.append({"id":"ultrafast","name":"Ultrafast"})
            result = {"data":[{"id":model, "model":model, "displayName":model.title(),
                               "isDefault":not second, "supportedReasoningEfforts":[{"reasoningEffort":"high"}],
                               "defaultReasoningEffort":"high", "serviceTiers":tiers}],
                      "nextCursor":None if second else "second"}
        if method == "config/read":
            result = {"config":{"model":"astra","model_reasoning_effort":"unsupported","service_tier":"default"}}
        if method == "thread/start":
            assert req["params"]["ephemeral"] is False
            thread_id = str(uuid.uuid4())
            (root / "native-thread").write_text(thread_id)
            result = {"thread":{"id":thread_id}}
            selected_model = req["params"]["model"]
        if method == "thread/resume":
            thread_id = req["params"]["threadId"]
            assert thread_id == (root / "native-thread").read_text()
            result = {"thread":{"id":thread_id}}
            selected_model = req["params"]["model"]
        if method == "turn/start":
            assert req["params"]["threadId"] == thread_id
            modes = {k:req["params"].get(k) for k in ("effort", "serviceTier")}
            answer = json.dumps({**modes, "model":selected_model, "id":thread_id})
            result = {"turn":{"id":"test-turn"}}
        print(json.dumps({"id":req["id"],"result":result}),flush=True)
        if method == "turn/start":
            item = {"type":"agentMessage", "id":"reply", "phase":"final_answer", "text":answer}
            print(json.dumps({"method":"item/completed","params":{"threadId":thread_id,"item":item}}),flush=True)
            print(json.dumps({"method":"turn/completed","params":{"threadId":thread_id,"turn":{"status":"completed"}}}),flush=True)
else:
    assert "exec" in args
    sys.stdin.read()
    pathlib.Path(args[args.index("-o")+1]).write_text(json.dumps(args))
""")
        codex.chmod(0o700)
        env = patch.dict(os.environ, {"PATH": str(root) + os.pathsep + os.environ["PATH"]})
        env.start()
        self.addCleanup(env.stop)
        server = StudyServer(root, 0)
        self.addCleanup(server.server_close)
        serving = threading.Thread(target=server.serve_forever, daemon=True)
        serving.start()
        self.addCleanup(serving.join)
        self.addCleanup(server.shutdown)

        def api(path, data=None):
            body = json.dumps(data).encode() if data is not None else None
            request = Request(f"http://127.0.0.1:{server.server_port}/api/{path}", data=body,
                              headers={"Content-Type": "application/json"})
            with urlopen(request, timeout=5) as response:
                return json.load(response)

        catalog = api("codex-models")
        self.assertEqual(catalog["default_model"], "astra")
        self.assertEqual(catalog["models"][1]["speeds"], ["standard", "priority"])
        self.assertEqual(catalog["models"][1]["default_effort"], "high")
        self.assertEqual(catalog["models"][0]["speed_labels"]["ultrafast"], "Ultrafast")
        turn = {"provider": "codex", "slug": "two-sum", "language": "python", "model": "sol",
                "question": "Why?", "reasoning_effort": "high", "speed": "ultrafast",
                "request_id": "one", "revision": 0}
        first = api("ask", turn)
        native = json.loads(first["answer"])
        self.assertEqual((native["model"], native["effort"], native["serviceTier"]), ("sol", "high", "ultrafast"))
        self.assertEqual(first["messages"][-1]["speed"], "ultrafast")
        self.assertEqual(first["messages"][-1]["reasoning_effort"], "high")
        with self.assertRaises(HTTPError) as retry:
            api("ask", {**turn, "speed": "priority"})
        self.assertEqual(retry.exception.code, 409)
        next_turn = {**turn, "revision": 2, "request_id": "two", "model": "astra"}
        for bad in ({"speed": "ultrafast"}, {"model": "unknown-model"}, {"reasoning_effort": "ultra"},
                    {"provider": "qode"}):
            with self.subTest(bad=bad), self.assertRaises(HTTPError) as err:
                api("ask", {**next_turn, **bad})
            self.assertEqual(err.exception.code, 400)
        resumed = json.loads(api("ask", {**next_turn, "speed": "standard"})["answer"])
        self.assertEqual((resumed["id"], resumed["model"], resumed["serviceTier"]), (native["id"], "astra", "default"))
        self.assertEqual((root / "catalog-runs").read_text(), "run\n")

    def test_speed_controls_respect_model_config_and_managed_restrictions(self):
        rows = [{"model": "m", "displayName": "Example", "serviceTiers": [
            {"id": "priority", "name": "Fast"}, {"id": "ultrafast", "name": "Ultrafast"}]}]
        config = {"features": {"fast_mode": False}, "service_tier": "fast"}
        policy = {"supportsIndependentSpeedModes": True}
        model = codex_models._normalize(rows, config, policy)["models"][0]
        self.assertEqual(model["speeds"], ["standard", "ultrafast"])
        self.assertEqual(model["default_speed"], "standard")
        policy["requirements"] = {"featureRequirements": {"ultrafast_mode": False}}
        self.assertEqual(codex_models._normalize(rows, config, policy)["models"][0]["speeds"], ["standard"])
