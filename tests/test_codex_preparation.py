from contextlib import asynccontextmanager
from pathlib import Path
import tempfile
import threading
from types import SimpleNamespace
import unittest
from unittest.mock import AsyncMock, patch

from study import tutor, tutor_stream
from study.codex_preparation import CodexPreparation


class CodexPreparationTests(unittest.TestCase):
    def test_empty_session_reads_latest_exercise_only_on_matching_send(self):
        started, closed = threading.Event(), threading.Event()
        starts, turns, directories = [], [], []

        @asynccontextmanager
        async def session(directory, search):
            directories.append(directory)
            starts.append((search, list(directory.iterdir())))
            started.set()
            try:
                yield SimpleNamespace(child=SimpleNamespace(returncode=None))
            finally:
                closed.set()

        async def turn(rpc, thread, prompt, images, effort, speed, emit):
            turns.append((thread, prompt, effort, speed))
            scratch = directories[0] / 'problems' / 'two-sum' / 'solution.py'
            self.assertEqual(scratch.read_text(), 'saved during composition')
            emit({'type': 'delta', 'id': '1', 'text': 'answer'})
            return 'answer'

        pool = CodexPreparation()
        with tempfile.TemporaryDirectory() as tmp, patch.object(tutor_stream, 'codex_client', session), \
                patch.object(tutor_stream, 'open_codex_thread', new=AsyncMock(return_value='thread')) as opened, \
                patch.object(tutor_stream, 'codex_turn', turn):
            root = Path(tmp)
            (root / 'practice').write_text('runner')
            (root / 'study').mkdir()
            exercise = root / 'problems' / 'two-sum'
            exercise.mkdir(parents=True)
            (exercise / 'solution.py').write_text('old')
            self.assertTrue(pool.offer('sol'))
            self.assertTrue(started.wait(2))
            self.assertTrue(pool.offer('sol'))
            self.assertIsNone(pool.use('astra', None))
            self.assertEqual(turns, [])
            opened.assert_not_awaited()
            (exercise / 'solution.py').write_text('saved during composition')
            events = []
            answer = tutor.codex_reply(root, 'question', model='sol', reasoning_effort='xhigh', speed='standard',
                                       exercise='two-sum', emit=events.append, preparation=pool)
            self.assertEqual(answer, 'answer')
            self.assertEqual(starts, [(True, [])])
            opened.assert_awaited_once()
            self.assertEqual(turns, [('thread', 'question', 'xhigh', 'standard')])
            self.assertEqual(events[0]['text'], answer)
            self.assertIsNone(pool.use('sol', None))
            self.assertTrue(closed.is_set())
            self.assertFalse(directories[0].exists())

    def test_abandoned_session_expires_and_dispatched_errors_are_not_replayed(self):
        closed = threading.Event()

        @asynccontextmanager
        async def session(*args):
            try:
                yield SimpleNamespace(child=SimpleNamespace(returncode=None))
            finally:
                closed.set()

        with patch.object(tutor_stream, 'codex_client', session):
            idle = CodexPreparation(ttl=.1)
            idle.offer('sol')
            self.assertTrue(closed.wait(2))
            self.assertIsNone(idle.use('sol', None))
            pool = CodexPreparation()
            pool.offer('sol')
            self.assertTrue(pool.offer('astra'))
            self.assertIsNone(pool.use('sol', None))

            async def fail_turn(*_args):
                raise RuntimeError('turn failed')

            with self.assertRaisesRegex(RuntimeError, 'turn failed'):
                pool.use('astra', fail_turn)
            self.assertIsNone(pool.use('astra', fail_turn))

    def test_startup_failure_allows_the_ordinary_send_path(self):
        with patch.object(tutor_stream, 'codex_client', side_effect=RuntimeError('startup failed')):
            pool = CodexPreparation()
            pool.offer('sol')
            self.assertIsNone(pool.use('sol', lambda *_: self.fail('No turn should start')))
