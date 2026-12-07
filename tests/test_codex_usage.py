import asyncio
from contextlib import asynccontextmanager
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch
from urllib.error import HTTPError
from urllib.request import urlopen

from study import codex_usage
from study.server import StudyServer


class CodexUsageTests(unittest.TestCase):
    def test_usage_through_http_only_reads_account_limits_and_refreshes(self):
        calls = []
        account = {"type": "chatgpt", "email": "private@example.com"}
        snapshot = {"rateLimits": {"primary": {"usedPercent": 25, "windowDurationMins": 300,
                                               "resetsAt": 2000000000}, "secondary": None}}

        class Rpc:
            async def request(self, method, params):
                calls.append((method, params))
                if method == "account/read":
                    return {"account": account}
                if method == "account/rateLimits/read":
                    return snapshot
                raise AssertionError(method)

        @asynccontextmanager
        async def client(root, search):
            self.assertFalse(search)
            yield Rpc()

        with tempfile.TemporaryDirectory() as directory, patch.object(codex_usage.tutor_stream, "codex_client", client):
            with StudyServer(Path(directory), 0) as server:
                serving = threading.Thread(target=server.serve_forever)
                serving.start()
                try:
                    def request():
                        with urlopen(f"http://127.0.0.1:{server.server_port}/api/codex-usage", timeout=5) as response:
                            return json.load(response)

                    first = request()
                    self.assertEqual(first["rateLimits"], snapshot["rateLimits"])
                    self.assertIn("checked_at", first)
                    self.assertNotIn("private@example.com", json.dumps(first))
                    snapshot["rateLimits"]["primary"]["usedPercent"] = 100
                    self.assertEqual(request()["rateLimits"]["primary"]["usedPercent"], 100)
                    self.assertEqual([m for m, _ in calls], ["account/read", "account/rateLimits/read"] * 2)
                    for login, message in [(None, "codex login"), ({"type": "apiKey"}, "ChatGPT login")]:
                        account = login
                        with self.assertRaises(HTTPError) as error:
                            request()
                        self.assertEqual(error.exception.code, 502)
                        self.assertIn(message, json.load(error.exception)["error"])
                finally:
                    server.shutdown()
                    serving.join()

    def test_failures_offer_recovery(self):
        for error, message in [(FileNotFoundError(), "Install codex"),
                               (asyncio.TimeoutError(), "timed out"),
                               (ValueError(), "Check your Codex CLI"),
                               (RuntimeError("Codex account/rateLimits/read: offline"), "offline")]:
            with self.subTest(error=error), patch.object(codex_usage, "_read", side_effect=error):
                with self.assertRaisesRegex(RuntimeError, message):
                    codex_usage.read(Path.cwd())
