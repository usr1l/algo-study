"""Discover the signed-in Codex account's picker options without starting a turn."""

import asyncio
import os
from pathlib import Path
import threading
import time

from . import tutor_stream


_lock = threading.Lock()
_cache = None


async def _discover(root):
    command = ["codex", "-c", 'model_provider="openai"', "app-server", "--listen", "stdio://"]
    async with tutor_stream.process(command, root) as process:
        rpc = tutor_stream.Rpc(process)
        await rpc.initialize()
        account = await rpc.request("account/read", {"refreshToken": False})
        if account.get("requiresOpenaiAuth") and not account.get("account"):
            raise RuntimeError("Sign in with codex login to see available models.")
        models = []
        cursor = None
        seen = set()
        while True:
            page = await rpc.request("model/list", {"modelProvider": "openai", "limit": 100,
                                                "includeHidden": False, "cursor": cursor})
            models.extend(page["data"])
            cursor = page.get("nextCursor")
            if not cursor:
                break
            if cursor in seen:
                raise RuntimeError("Codex returned a repeated model catalog page.")
            seen.add(cursor)
        config = await rpc.request("config/read", {"cwd": str(root), "includeLayers": False})
        policy = await rpc.request("configRequirements/read", {})
        return _normalize(models, config["config"], policy)


def _tier(value):
    return {"fast": "priority", "default": "standard"}.get(value, value)


def _normalize(rows, config, policy):
    models = []
    default_model = None
    requirements = policy.get("requirements") or {}
    flags = {**(config.get("features") or {}), **(requirements.get("featureRequirements") or {})}
    fast = flags.get("fast_mode", True)
    ultrafast = flags.get("ultrafast_mode", True) if policy.get("supportsIndependentSpeedModes") else fast
    defaults = (requirements.get("models") or {}).get("newThread") or {}
    for row in rows:
        if row.get("hidden"):
            continue
        model = row["model"]
        efforts = [item["reasoningEffort"] for item in row.get("supportedReasoningEfforts", [])]
        labels = {"standard": "Standard"}
        for tier in row.get("serviceTiers", []):
            labels[_tier(tier["id"])] = tier["name"]
        # Earlier protocol versions list fast modes as names instead of tier objects.
        if "serviceTiers" not in row:
            for tier in row.get("additionalSpeedTiers", []):
                labels.setdefault(_tier(tier), tier.capitalize())
        if not fast:
            labels.pop("priority", None)
        if not ultrafast:
            labels.pop("ultrafast", None)
        effort = config.get("model_reasoning_effort") or defaults.get("modelReasoningEffort")
        speed = _tier(config.get("service_tier") or defaults.get("serviceTier"))
        if speed not in labels:
            speed = _tier(row.get("defaultServiceTier"))
        models.append({
            "id": model, "label": row["displayName"], "efforts": efforts,
            "default_effort": effort if effort in efforts else row.get("defaultReasoningEffort"),
            "speeds": list(labels), "speed_labels": labels,
            "default_speed": speed if speed in labels else "standard",
        })
        if row.get("isDefault"):
            default_model = model
    if not models:
        raise RuntimeError("Codex returned no available OpenAI models. Check codex login status.")
    requested = config.get("model") or defaults.get("model")
    if any(model["id"] == requested for model in models):
        default_model = requested
    return {"models": models, "default_model": default_model or models[0]["id"]}


def catalog(root):
    global _cache
    root = Path(root).resolve()
    key = (root, os.environ.get("CODEX_HOME"))
    with _lock:
        if _cache is not None and _cache[0] == key and time.monotonic() < _cache[1]:
            return _cache[2]
        try:
            result = asyncio.run(asyncio.wait_for(_discover(root), 15))
        except FileNotFoundError as exc:
            raise RuntimeError("Install codex and add it to PATH.") from exc
        except asyncio.TimeoutError as exc:
            raise RuntimeError("Codex model discovery timed out. Try opening the model picker again.") from exc
        except (ValueError, KeyError, BrokenPipeError, ConnectionResetError) as exc:
            raise RuntimeError("Could not read the Codex model catalog. Check your Codex CLI and login.") from exc
        _cache = key, time.monotonic() + 90, result
        return result


def overrides(reasoning_effort, speed):
    provided = {}
    for name, value in (("reasoning_effort", reasoning_effort), ("speed", speed)):
        if value is not None and value != "":
            if not isinstance(value, str):
                raise ValueError(f"Invalid Codex {name} selection.")
            provided[name] = value
    return provided


def validate(root, model, effort, speed):
    options = catalog(root)
    model = model or options["default_model"]
    choice = next((item for item in options["models"] if item["id"] == model), None)
    if choice is None:
        raise ValueError("Choose a model from the signed-in Codex catalog.")
    if effort and effort not in choice["efforts"]:
        raise ValueError(f"{model} does not offer the selected reasoning effort.")
    if speed and speed not in choice["speeds"]:
        raise ValueError(f"{model} does not offer the selected speed.")
    return model
