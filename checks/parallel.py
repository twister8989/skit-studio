"""Check HTTP job hand-offs and replay, then time 40 concurrent edits.
    python3 checks/parallel.py
    python3 checks/parallel.py ./before --bench-only
"""
import argparse
import json
import socket
import subprocess
import time
from concurrent.futures import ThreadPoolExecutor
from contextlib import closing, contextmanager
from http.client import HTTPConnection
from pathlib import Path
from select import select
from tempfile import TemporaryDirectory
from threading import Barrier, Lock

ROOT = Path(__file__).resolve().parents[1]


@contextmanager
def server(binary, folder):
    with socket.socket() as sock:
        sock.bind(('127.0.0.1', 0))
        port = sock.getsockname()[1]

    # Scene fixtures and snapshots belong to the process owner. The agents
    # still edit concurrently over HTTP, including in checks/live_delta.py.
    pipe = Lock()

    def call(who, tool='board', **args):
        local = tool == 'file' and args.get('action') in ('load', 'save')
        if local:
            args['who'] = who
        body = json.dumps(dict(jsonrpc='2.0', id=1, method='tools/call',
                               params=dict(name=tool, arguments=args)))
        if local:
            with pipe:
                p.stdin.write((body + '\n').encode())
                p.stdin.flush()
                if not select([p.stdout], [], [], 15)[0]:
                    raise TimeoutError(f"No stdio reply to file {args['action']}")
                reply = json.loads(p.stdout.readline())
        else:
            with closing(HTTPConnection('127.0.0.1', port, timeout=15)) as conn:
                conn.request('POST', '/mcp/' + who, body, {'Content-Type': 'application/json'})
                reply = json.load(conn.getresponse())
        assert 'error' not in reply, reply
        result = reply['result']
        text = result['content'][0]['text']
        assert not result.get('isError'), (who, tool, text)
        return text

    cmd = [binary, '--live', str(port), ROOT / 'web']
    with subprocess.Popen(cmd, cwd=folder, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as p:
        try:
            deadline = time.monotonic() + 8
            while True:
                try:
                    call('Lead', action='read')
                    break
                except ConnectionRefusedError:
                    if p.poll() is not None or time.monotonic() >= deadline:
                        raise
                    time.sleep(.02)
            call.url = f"http://127.0.0.1:{port}"
            yield call
        finally:
            p.stdin.close()
            try:
                status = p.wait(timeout=5)
            except subprocess.TimeoutExpired:
                p.kill()
                raise
            assert status == 0, status


def handoff(binary, folder):
    with server(binary, folder) as call, ThreadPoolExecutor(1) as pool:
        call('Lead', 'apply', commands=[
            dict(op='add', shape='group', name='Arm'),
            dict(op='add', shape='box', name='Hand', parent='Arm'),
            dict(op='add', shape='lamp', name='Lamp')])
        call('Lead', action='plan', jobs=[
            dict(text='Raise arm', about='Arm'),
            dict(text='Wave hand', about='Hand'),
            dict(text='Move lamp', about='Lamp'),
            {'text': 'Dim lamp', 'about': 'Lamp', 'needs': [3], 'for': 'Ben'}])
        first = call('Ana', action='next', seconds=1)
        second = call('Ben', action='next', seconds=1)
        assert 'Your job is #1:' in first, first
        assert 'Your job is #3:' in second, second  # #2 overlaps its parent, even without "needs".

        pending = pool.submit(call, 'Cy', action='next', seconds=8)
        deadline = time.monotonic() + 4
        while 'Cy: waiting' not in call('Lead', action='read'):
            assert not pending.done(), pending.result()
            assert time.monotonic() < deadline, 'Cy never began waiting'
            time.sleep(.02)
        call('Ben', 'apply', commands=[dict(op='move', object='Lamp', by=[0, 2, 0])])
        more = call('Ben', action='done', job=3, next=True, text='Lamp overhead')
        assert 'Your job is #4:' in more and 'Lamp overhead' in more, more
        call('Ben', 'apply', commands=[dict(op='edit', object='Lamp', glow=.5)])
        call('Ben', action='done', job=4)
        call('Ana', 'apply', commands=[dict(op='move', object='Arm', by=[0, 1, 0])])
        assert not pending.done(), pending.result()
        call('Ana', action='done', job=1)
        hand = pending.result(timeout=4)
        assert 'Your job is #2:' in hand, hand
        call('Cy', 'apply', commands=[{'op': 'key', 'object': 'Hand', 'time': 1, 'turn.z': 30}])
        call('Cy', action='done', job=2)
        board = call('Lead', action='read', all=True)
        assert board.count('done by ') == 4, board
        call('Lead', 'file', action='save', path='team.skit')
        original = (folder / 'team.skit').read_bytes()
        objects = {o['name']: o for o in json.loads(original)['objects']}
        assert objects['Lamp']['pos'] == [0, 2, 0] and objects['Lamp']['glow'] == .5
        assert objects['Arm']['pos'] == [0, 1, 0]
        assert objects['Hand']['tracks']['turn.z'][0][:2] == [1, 30]
        log = call('Lead', 'history', action='log', steps=1000)
        commands = [json.loads(line) for line in log.splitlines() if line.startswith('{')]
    with server(binary, folder) as replay:
        replay('Lead', 'apply', commands=commands)
        replay('Lead', 'file', action='save', path='replay.skit')
        assert (folder / 'replay.skit').read_bytes() == original, 'Replay changed the scene'
    print(f'4 jobs completed, {len(commands)} commands replayed byte-for-byte')


def benchmark(binary, folder, review=None):
    targets = ['Desk top', 'Eye L', 'Eye R', 'Mouth']
    start = Barrier(len(targets), timeout=10)

    def edit(name):
        start.wait()
        for i in range(1, 11):
            call(name.replace(' ', ''), 'apply', commands=[
                {'op': 'key', 'object': name, 'time': i, 'turn.z': 2 * i}])

    with server(binary, folder) as call, ThreadPoolExecutor(len(targets)) as pool:
        call('Lead', 'file', action='load', path=str(ROOT / 'examples' / 'robot-team-2.skit'))
        # Lead is the observer. A fresh server at revision 1 is at 2 after loading.
        if review:
            call('Lead', 'scene', depth=0)
        begin = time.perf_counter()
        list(pool.map(edit, targets))
        elapsed = time.perf_counter() - begin
        if review:
            changes = call('Lead', 'scene', since=2)
            assert all(name in changes for name in targets), changes[:200]
            assert 'Since you last looked' in changes
            review.write_text(changes)
        call('Lead', 'file', action='save', path='bench.skit')
        objects = {o['name']: o for o in json.loads((folder / 'bench.skit').read_bytes())['objects']}
        for name in targets:
            keys = objects[name]['tracks']['turn.z']
            assert [k[:2] for k in keys] == [[i, 2 * i] for i in range(1, 11)], (name, keys)
    print(f'{binary}: 4 agents × 10 edits in {elapsed:.3f}s ({40/elapsed:.1f} edits/s), all keys verified')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('binary', type=Path, nargs='?', default=ROOT / 'skit-mcp')
    parser.add_argument('--bench-only', action='store_true')
    parser.add_argument('--review', type=Path, help='Save the observer response after all 40 edits')
    args = parser.parse_args()
    with TemporaryDirectory() as tmp:
        if not args.bench_only:
            handoff(args.binary.resolve(), Path(tmp))
        benchmark(args.binary.resolve(), Path(tmp), args.review)
