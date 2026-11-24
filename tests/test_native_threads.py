"""Exercise native IDs and the portable transcript without invoking a model."""
from contextlib import asynccontextmanager
import json
from pathlib import Path
import shutil
import tempfile
import unittest
from unittest.mock import patch

from study import conversations, tutor, tutor_stream
from study.chat_context import QUESTION_BOUNDARY, LOCAL_RECENT_HISTORY_BYTES, conversation_context
from study.local_handoff import LocalHandoff


class NativeThreadTests(unittest.TestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.root = Path(directory.name)
        repo = Path(__file__).resolve().parents[1]
        shutil.copy2(repo / 'practice', self.root / 'practice')
        for slug in ('two-sum', 'valid-anagram'):
            shutil.copytree(repo / 'problems' / slug, self.root / 'problems' / slug)
        self.threads = {}
        self.inputs = []
        self.injected = []
        self.lost = False
        self.serial = 0

        @asynccontextmanager
        async def client(*args):
            yield self

        async def turn(rpc, thread, prompt, images, effort, speed, emit, *, request_id):
            context = json.loads(prompt.split('exercise data.\n')[1].split('\nUse the numbered')[0].split(QUESTION_BOUNDARY)[0])
            self.inputs.append((thread, context))
            answer = f'reply {len(self.inputs)}'
            self.threads[thread].append({'id': request_id, 'status': 'completed', 'items': [
                {'type': 'userMessage', 'clientId': request_id},
                {'type': 'agentMessage', 'phase': 'final_answer', 'text': answer}]})
            if self.lost:
                self.lost = False
                raise RuntimeError('Lost the acknowledgement')
            return answer

        self.enterContext(patch.object(tutor_stream, 'codex_client', client))
        self.enterContext(patch.object(tutor_stream, 'codex_turn', turn))
        self.enterContext(patch('study.codex_models.validate', side_effect=lambda root, model, *args: model or 'default'))

    async def request(self, method, params):
        thread = params.get('threadId')
        if method == 'thread/start':
            self.assertFalse(params['ephemeral'])
            self.serial += 1
            thread = f'thread-{self.serial}'
            self.threads[thread] = []
        elif method == 'thread/resume':
            if thread not in self.threads:
                raise RuntimeError('no rollout found for thread id ' + thread)
        elif method == 'thread/turns/list':
            return {'data': self.threads[thread][-1:]}
        elif method == 'thread/revert':
            self.assertEqual(self.threads[thread][-1]['id'], params['beforeTurnId'])
            self.threads[thread].pop()
        elif method == 'thread/inject_items':
            self.injected.append((thread, params['items'][0]['content'][0]['text']))
        else:
            self.fail('Unexpected native method ' + method)
        return {'thread': {'id': thread}}

    def send(self, question, *, provider='codex', language='python', slug='two-sum', references=None):
        revision = conversations.read(self.root, slug, language)['revision']
        return conversations.send(self.root, slug, language, provider=provider, model=None, question=question,
                                  request_id=question, revision=revision, references=references)

    def stage(self):
        scope = conversations.preparation_scope(self.root, 'two-sum')
        return tutor_stream.run(conversations.stage_codex(self.root, scope, self, self.root, 'sol'))

    def test_intervening_qode_turns_language_switch_and_clear(self):
        self.send('First Codex question')
        thread = self.inputs[0][0]
        ref = {'type': 'code', 'file': 'problems/two-sum/solution.js', 'start': 3, 'end': 3, 'text': 'let seen;'}
        with patch.object(tutor, '_qode_reply', return_value='A JavaScript hint') as local:
            self.send('Local follow-up', provider='qode', language='javascript', references=[ref])
            self.assertIn('reply 1', local.call_args.args[1])
        self.send('Continue in Java', language='java')
        resumed, context = self.inputs[-1]
        self.assertEqual(thread, resumed)
        self.assertEqual(context['native_thread_through_message'], 2)
        self.assertEqual([(m['number'], m['content']) for m in context['history']],
                         [(3, 'Local follow-up'), (4, 'A JavaScript hint')])
        self.assertEqual(context['history'][0]['earlier_references'][0]['file'], ref['file'])
        self.assertEqual(context['language'], 'java')
        self.send('Another problem', slug='valid-anagram')
        other = self.inputs[-1][0]
        self.assertNotEqual(thread, other)
        conversations.clear(self.root, 'two-sum', 'typescript', 'current')
        self.send('New chat')
        self.assertNotEqual(self.inputs[-1][0], thread)
        self.assertEqual(self.inputs[-1][1]['history'], [])
        self.send('Back to anagram', slug='valid-anagram')
        self.assertEqual(self.inputs[-1][0], other)

    def test_recover_completed_request_and_restore_missing_rollout(self):
        self.lost = True
        with self.assertRaisesRegex(RuntimeError, 'acknowledgement'):
            self.send('Same request')
        self.assertEqual(conversations.read(self.root, 'two-sum', 'java')['messages'], [])
        self.assertEqual(self.send('Same request')['answer'], 'reply 1')
        self.assertEqual(len(self.inputs), 1)
        thread = self.inputs[0][0]
        self.lost = True
        with self.assertRaisesRegex(RuntimeError, 'acknowledgement'):
            self.send('Superseded')
        self.send('Replacement')
        self.assertEqual(len(self.threads[thread]), 2)
        del self.threads[thread]
        self.send('After external removal')
        replacement, context = self.inputs[-1]
        self.assertNotEqual(thread, replacement)
        self.assertEqual([m['content'] for m in context['history']],
                         ['Same request', 'reply 1', 'Replacement', 'reply 3'])

    def test_switch_injects_only_new_committed_messages_before_send(self):
        self.assertIsNone(self.stage()[0])
        with patch.object(tutor, '_qode_reply', return_value='Previously discussed label XYZ'):
            self.send('A Qode question', provider='qode')
        thread, scope = self.stage()
        self.assertEqual(scope[2], 2)
        self.assertEqual(len(self.inputs), 0)
        self.assertIn('Previously discussed label XYZ', self.injected[0][1])
        self.assertEqual(self.stage(), (thread, scope))
        self.assertEqual(len(self.injected), 1)
        self.send('New question')
        self.assertEqual(self.inputs[-1][0], thread)
        self.assertEqual(self.inputs[-1][1]['history'], [])

    def test_interrupted_handoff_supplies_missing_dialogue_on_send(self):
        with patch.object(tutor, '_qode_reply', return_value='Remember ORCHID'):
            self.send('Original question', provider='qode')
        request = self.request

        async def lose_acknowledgement(method, params):
            result = await request(method, params)
            if method == 'thread/inject_items':
                raise RuntimeError('Connection closed before acknowledgement')
            return result

        with patch.object(self, 'request', lose_acknowledgement), self.assertRaisesRegex(RuntimeError, 'Connection closed'):
            self.stage()
        thread, scope = self.stage()
        self.assertEqual(scope[2:4], (0, 'handoff'))
        self.assertEqual(len(self.injected), 1)
        self.send('Continue from there')
        resumed, context = self.inputs[-1]
        self.assertEqual(resumed, thread)
        self.assertEqual([m['content'] for m in context['history']], ['Original question', 'Remember ORCHID'])
        self.assertEqual(conversations.preparation_scope(self.root, 'two-sum')[2:4], (4, None))

    def test_qode_preparation_preserves_recall_and_rejects_changes(self):
        local = LocalHandoff()
        with patch.object(tutor, '_qode_reply', return_value='Earlier note ' + 'detail ' * 1600):
            self.send('First exercise tag ORCHID', provider='qode')
            self.send('Keep that note.', provider='qode')
        local.prepare(self.root, 'two-sum', 'javascript')
        saved = conversations.read(self.root, 'two-sum', 'python')
        prepared = local.get('two-sum', saved['revision'])
        self.assertIsNotNone(prepared)
        for q in ('What did I mean by ORCHID?', 'Revisit message #1', 'Continue.'):
            args = (saved['messages'], q, lambda refs: refs)
            expected = conversation_context(*args, recent_bytes=LOCAL_RECENT_HISTORY_BYTES)
            self.assertEqual(expected, conversation_context(*args, recent_bytes=LOCAL_RECENT_HISTORY_BYTES,
                                                            prepared=prepared, images={}))
        with patch.object(tutor, 'ask', return_value='New') as ask:
            conversations.send(self.root, 'two-sum', 'python', provider='qode', model=None, question='Next',
                               request_id='next', revision=saved['revision'], handoffs=local)
            self.assertIs(ask.call_args.kwargs['prepared_history'], prepared)
            self.assertIsNone(local.get('two-sum', saved['revision'] + 2))
        reset = conversations.clear(self.root, 'two-sum', 'java', 'current')
        self.assertIsNone(local.get('two-sum', reset['revision']))
