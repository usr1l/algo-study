"""Prepare the selected problem's Codex thread while the learner composes a question."""
import asyncio
from collections.abc import Callable
from concurrent.futures import Future
from contextlib import AsyncExitStack
from dataclasses import dataclass, field
from pathlib import Path
import tempfile
import threading
import time

from . import tutor_stream


@dataclass
class _Slot:
    model: str
    scope: tuple | None
    expires: float
    stage: Callable | None = None
    turn: Future = field(default_factory=Future)
    answer: Future = field(default_factory=Future)


class CodexPreparation:
    def __init__(self, ttl=45):
        self.ttl = ttl
        self.lock = threading.Lock()
        self.idle = None
        self.closed = False

    def offer(self, model, scope=None, stage=None):
        with self.lock:
            if self.closed:
                return False
            if self.idle is not None:
                if (self.idle.model, self.idle.scope) == (model, scope) and time.monotonic() < self.idle.expires:
                    return True
                # Prioritize the latest selection. An active turn has already left the idle slot.
                self.idle.turn.set_result(None)
            slot = self.idle = _Slot(model, scope, time.monotonic() + self.ttl, stage)
            threading.Thread(target=self._prepare, args=(slot,), daemon=True).start()
            return True

    def use(self, model, turn, scope=None):
        with self.lock:
            slot = self.idle
            if slot is None or (slot.model, slot.scope) != (model, scope) or time.monotonic() >= slot.expires:
                return None
            self.idle = None
            slot.turn.set_result(turn)
        return slot.answer.result()

    def close(self):
        with self.lock:
            self.closed = True
            if self.idle is not None:
                self.idle.turn.set_result(None)
                self.idle = None

    def _prepare(self, slot):
        submitted = False

        async def work(directory):
            nonlocal submitted
            async with AsyncExitStack() as stack:
                session = tutor_stream.codex_client(directory, True)
                rpc = await asyncio.wait_for(stack.enter_async_context(session), min(15, self.ttl))
                if slot.turn.done() and slot.turn.result() is None:
                    return None
                thread = None
                if slot.stage:
                    thread, scope = await asyncio.wait_for(slot.stage(slot.scope, rpc, directory, slot.model),
                                                            min(15, self.ttl))
                    with self.lock:
                        slot.scope = scope
                if slot.turn.done():
                    turn = slot.turn.result()
                else:
                    remaining = max(0, slot.expires - time.monotonic())
                    turn = await asyncio.wait_for(asyncio.shield(asyncio.wrap_future(slot.turn)), remaining)
                if turn is None or rpc.child.returncode is not None:
                    return None
                submitted = True
                return await asyncio.wait_for(turn(directory, rpc, thread), 900)

        try:
            with tempfile.TemporaryDirectory(prefix='algo-codex-') as tmp:
                directory = Path(tmp) / 'workspace'
                directory.mkdir()
                answer = asyncio.run(work(directory))
            slot.answer.set_result(answer)
        except Exception as error:
            # A failed preparation can fall back before a turn. Never replay a submitted turn.
            if submitted:
                slot.answer.set_exception(RuntimeError('The tutor timed out after 15 minutes.')
                                          if isinstance(error, asyncio.TimeoutError) else error)
            else:
                slot.answer.set_result(None)
        finally:
            with self.lock:
                if self.idle is slot:
                    self.idle = None
