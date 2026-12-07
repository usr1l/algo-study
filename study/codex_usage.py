"""Read the signed-in Codex account's quota without creating a thread or turn."""

import asyncio
import time

from . import tutor_stream


async def _read(root):
    async with tutor_stream.codex_client(root, search=False) as rpc:
        account = (await rpc.request("account/read", {"refreshToken": False})).get("account")
        if not account:
            raise RuntimeError("Sign in with codex login to check usage.")
        if account.get("type") == "apiKey":
            raise RuntimeError("Codex usage limits require a ChatGPT login. API-key usage is billed separately.")
        result = await rpc.request("account/rateLimits/read", {})
        if not isinstance(result, dict) or not any(key in result for key in ("rateLimits", "rateLimitsByLimitId")):
            raise RuntimeError("Codex returned no usage information. Update the Codex CLI and try again.")
        return {**result, "checked_at": time.time()}


def read(root):
    try:
        return asyncio.run(asyncio.wait_for(_read(root), 15))
    except FileNotFoundError as exc:
        raise RuntimeError("Install codex and add it to PATH.") from exc
    except asyncio.TimeoutError as exc:
        raise RuntimeError("Checking Codex usage timed out. Try again.") from exc
    except (ValueError, KeyError, BrokenPipeError, ConnectionResetError) as exc:
        raise RuntimeError("Could not read Codex usage. Check your Codex CLI and login.") from exc
