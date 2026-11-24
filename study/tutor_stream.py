"""Project public CLI events into live reply text and compact tool activity."""
import asyncio
from contextlib import asynccontextmanager
import json
import os
from pathlib import Path
import signal
import tempfile


@asynccontextmanager
async def process(command, cwd):
    with tempfile.TemporaryFile() as errors:
        child = await asyncio.create_subprocess_exec(
            *command, cwd=cwd, stdin=asyncio.subprocess.PIPE, stdout=asyncio.subprocess.PIPE,
            stderr=errors, start_new_session=True, limit=8 * 1024 * 1024,
        )
        try:
            yield child
        finally:
            child.stdin.close()
            if child.returncode is None:
                try:
                    await asyncio.wait_for(child.wait(), 0.6)
                except asyncio.TimeoutError:
                    # Qode forwards TERM to the separate process group it owns.
                    try:
                        os.killpg(child.pid, signal.SIGTERM)
                        await asyncio.wait_for(child.wait(), 3)
                    except ProcessLookupError:
                        pass
                    except asyncio.TimeoutError:
                        try:
                            os.killpg(child.pid, signal.SIGKILL)
                        except ProcessLookupError:
                            pass
                        await child.wait()
        if child.returncode and child.returncode > 0:
            errors.seek(max(0, errors.seek(0, 2) - 1600))
            raise RuntimeError(errors.read().decode(errors='replace').strip() or f'{command[0]} exited {child.returncode}.')


def run(coroutine):
    try:
        return asyncio.run(asyncio.wait_for(coroutine, 900))
    except asyncio.TimeoutError as error:
        raise RuntimeError('The tutor timed out after 15 minutes.') from error


class Rpc:
    def __init__(self, child):
        self.child = child
        self.seq = 0

    async def send(self, packet):
        self.child.stdin.write((json.dumps(packet) + '\n').encode())
        await self.child.stdin.drain()

    async def read(self):
        line = await self.child.stdout.readline()
        if not line:
            raise RuntimeError('Codex closed before completing the request.')
        data = json.loads(line)
        if 'method' in data and 'id' in data:
            await self.send({'id': data['id'], 'error': {'code': -32601, 'message': 'Unsupported client request.'}})
        return data

    async def request(self, method, params, notify=None):
        self.seq += 1
        await self.send({'id': self.seq, 'method': method, 'params': params})
        while True:
            packet = await self.read()
            if not packet.get('method') and packet.get('id') == self.seq:
                if 'error' in packet:
                    raise RuntimeError(f"Codex {method}: {packet['error'].get('message', 'request failed')}")
                return packet['result']
            if notify and 'method' in packet:
                notify(packet)

    async def initialize(self):
        await self.request('initialize', {'clientInfo': {'name': 'algo_study', 'title': 'LeetCode Practice', 'version': '1'},
                                          'capabilities': {'experimentalApi': True}})
        await self.send({'method': 'initialized'})


class MissingThread(RuntimeError):
    """The native rollout was removed before the next model turn started."""


@asynccontextmanager
async def codex_client(working, search):
    command = ['codex', '-c', 'model_provider="openai"', '-c', 'sandbox_workspace_write.writable_roots=[]',
               '-c', 'web_search="' + ('live' if search else 'disabled') + '"', 'app-server', '--listen', 'stdio://']
    async with process(command, working) as child:
        rpc = Rpc(child)
        await rpc.initialize()
        yield rpc


async def open_codex_thread(rpc, working, sandbox, model, *, thread_id=None, persistent=False):
    params = {'cwd': str(working), 'modelProvider': 'openai', 'approvalPolicy': 'never', 'sandbox': sandbox}
    if model:
        params['model'] = model
    if not thread_id:
        return (await rpc.request('thread/start', {**params, 'ephemeral': not persistent}))['thread']['id']
    try:
        reply = await rpc.request('thread/resume', {**params, 'threadId': thread_id, 'excludeTurns': True})
    except RuntimeError as error:
        text = str(error).lower()
        if any(s in text for s in ('thread not found', 'no rollout found', 'no thread found', 'unknown thread',
                                   'session not found')):
            raise MissingThread(str(error)) from error
        raise
    if reply['thread']['id'] != thread_id:
        raise RuntimeError('Codex resumed a different thread than the one saved for this problem.')
    return thread_id


@asynccontextmanager
async def codex_thread(working, sandbox, model, search):
    async with codex_client(working, search) as rpc:
        yield rpc, await open_codex_thread(rpc, working, sandbox, model)


def _final_text(items):
    replies = [item for item in items if item.get('type') == 'agentMessage' and item.get('text')]
    text = '\n\n'.join(item['text'] for item in replies if item.get('phase') in ('partial_answer', 'final_answer'))
    return (text or next((item['text'] for item in reversed(replies) if item.get('phase') != 'commentary'), '')).strip()


async def recover_pending(rpc, thread, pending, current):
    """Reconcile the one unacknowledged native turn with the app's committed transcript."""
    page = await rpc.request('thread/turns/list', {
        'threadId': thread, 'sortDirection': 'desc', 'limit': 1, 'itemsView': 'full'})
    for turn in page['data']:
        if not any(item.get('type') == 'userMessage' and item.get('clientId') == pending for item in turn['items']):
            return None
        if turn['status'] == 'inProgress':
            raise RuntimeError('The previous Codex request is still running. Retry when it finishes.')
        if pending == current and turn['status'] == 'completed':
            answer = _final_text(turn['items'])
            if answer:
                return answer
        # Only discard our own uncommitted attempt, identified by its client message ID.
        await rpc.request('thread/revert', {'threadId': thread, 'beforeTurnId': turn['id']})
    return None


async def codex_turn(rpc, thread, prompt, images, effort, speed, emit, *, request_id=None):
    inputs = [{'type': 'text', 'text': prompt}]
    inputs.extend({'type': 'localImage', 'path': str(Path(path).resolve())} for path in images)
    turn = {'threadId': thread, 'input': inputs}
    if request_id:
        turn['clientUserMessageId'] = request_id
    if effort:
        turn['effort'] = effort
    if speed:
        turn['serviceTier'] = 'default' if speed == 'standard' else speed
    replies = {}
    complete = None

    def notify(packet):
        nonlocal complete
        method, args = packet.get('method'), packet.get('params') or {}
        if args.get('threadId') != thread:
            return
        if method == 'turn/started':
            emit({'type': 'status', 'text': 'Waiting for Codex…'})
        elif method == 'turn/completed':
            complete = args['turn']
        elif method == 'item/agentMessage/delta':
            emit({'type': 'delta', 'id': args['itemId'], 'text': args['delta']})
        elif method in ('item/started', 'item/completed'):
            item = args['item']
            kind, key = item['type'], item['id']
            done = method == 'item/completed'
            if kind == 'reasoning' and not done:
                emit({'type': 'status', 'text': 'Codex is thinking…'})
                return
            if kind == 'agentMessage':
                phase, text = item.get('phase'), item.get('text', '')
                if done:
                    replies[key] = item
                emit({'type': 'message', 'id': key, 'phase': phase, 'text': text})
                return
            label = {'commandExecution': 'Command', 'webSearch': 'Web search', 'fileChange': 'File edit',
                     'mcpToolCall': 'Tool', 'dynamicToolCall': 'Tool', 'imageView': 'View image',
                     'contextCompaction': 'Compact context'}.get(kind)
            if label:
                detail = item.get('command') or item.get('query') or item.get('tool') or ''
                failed = item.get('status') in ('failed', 'declined') or item.get('success') is False
                emit({'type': 'activity', 'id': key, 'text': (label + (' · ' + detail if detail else ''))[:240],
                      'state': 'failed' if failed else 'done' if done else 'running'})

    await rpc.request('turn/start', turn, notify)
    while complete is None:
        notify(await rpc.read())
    if complete['status'] != 'completed':
        raise RuntimeError((complete.get('error') or {}).get('message') or 'Codex turn ' + complete['status'])
    answer = _final_text(replies.values())
    if not answer.strip():
        raise RuntimeError('Codex returned no final answer.')
    return answer.strip()


async def codex(working, prompt, images, sandbox, model, effort, speed, search, emit):
    async with codex_thread(working, sandbox, model, search) as (rpc, thread):
        return await codex_turn(rpc, thread, prompt, images, effort, speed, emit)


async def qode(command, root, emit):
    current = None
    answer = ''
    committed_id = None
    tools = {}
    async with process(command, root) as child:
        child.stdin.close()
        async for line in child.stdout:
            try:
                event = json.loads(line)
            except (UnicodeDecodeError, json.JSONDecodeError):
                continue
            if not isinstance(event, dict):
                continue
            kind, text = event.get('type'), event.get('text', '')
            if kind == 'qode_stream':
                attempt, phase = event.get('attempt'), event.get('phase')
                if not isinstance(attempt, str):
                    continue
                if phase == 'start':
                    if current:
                        emit({'type': 'remove', 'id': current})
                    current = attempt
                    emit({'type': 'message', 'id': current, 'text': ''})
                elif current == attempt and phase == 'delta':
                    emit({'type': 'delta', 'id': current, 'text': text})
                elif current == attempt and phase == 'end':
                    if event.get('committed'):
                        committed_id = current
                    else:
                        emit({'type': 'remove', 'id': current})
                    current = None
            elif kind == 'text' and text:
                emit({'type': 'message', 'id': current or committed_id or 'qode-text', 'text': text})
            elif kind == 'qode_progress' and event.get('label'):
                emit({'type': 'status', 'text': event['label'][:160]})
            elif kind in ('tool_call', 'tool_result'):
                key = event.get('callId') or 'qode-tool'
                if kind == 'tool_call':
                    tools[key] = str(event.get('tool') or 'Tool')[:160]
                emit({'type': 'activity', 'id': key, 'text': tools.get(key, 'Tool'),
                      'state': 'running' if kind == 'tool_call' else 'failed' if event.get('status') == 'error' else 'done'})
            elif kind == 'error':
                raise RuntimeError(event.get('message') or 'Qode reported an error.')
            elif kind == 'final':
                answer = text
        await child.wait()
    if not isinstance(answer, str) or not answer.strip():
        raise RuntimeError('Qode returned no final answer.')
    return answer.strip()
