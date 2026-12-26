"""Pipeline a render and edit. Check image isolation over stdio and the live HTTP service.
    python3 checks/render_flow.py
    python3 checks/render_flow.py --before ./before --runs 5
"""
import argparse
import json
from http.client import HTTPConnection
from pathlib import Path
from socket import socket
from statistics import median
from subprocess import Popen, PIPE
from time import perf_counter

ROOT = Path(__file__).resolve().parents[1]
SHOT = dict(camera='Film camera', width=448, times=6)
LOAD = dict(action='load', path=str(ROOT / 'examples' / 'robot-team-2.skit'))
EDIT = dict(commands=[dict(op='edit', object='Desk top', color='red')], compact=True)


def request(key, tool, **args):
    return (json.dumps(dict(jsonrpc='2.0', id=key, method='tools/call',
                           params=dict(name=tool, arguments=args))) + '\n').encode()


def image(reply):
    return next(c['data'] for c in reply['result']['content'] if c['type'] == 'image')


def test(binary, runs, previous=False):
    with socket() as s:
        s.bind(('127.0.0.1', 0))
        port = s.getsockname()[1]

    def post(who, key, tool, **args):
        conn = HTTPConnection('127.0.0.1', port, timeout=30)
        conn.request('POST', '/mcp/' + who, request(key, tool, **args),
                                {'Content-Type': 'application/json'})
        return conn.getresponse()

    def send(*requests):
        p.stdin.write(b''.join(requests))
        p.stdin.flush()

    def receive(key=None, *, error=False):
        reply = json.loads(p.stdout.readline())
        assert key is None or reply['id'] == key, reply['id']
        assert bool(reply['result'].get('isError')) == error, str(reply)[:256]
        return reply

    def load():
        send(request('load', 'file', **LOAD))
        receive('load')

    with Popen([binary, '--live', str(port), ROOT / 'web'], cwd=ROOT, stdin=PIPE, stdout=PIPE) as p:
        try:
            load()
            # Two signed requests on one connection. Check identity by request id
            # even if the replies finish in a different order.
            views = [request(name, 'look', who=name, time=t, width=384, camera='Film camera')
                     for name, t in [('First', 1.5), ('Second', 3.7)]]
            pairs = []
            for i in range(runs + 1):
                start = perf_counter()
                send(*views)
                replies = [receive(), receive()]
                pairs.append(perf_counter() - start)
                pictures = {r['id']: image(r) for r in replies}
                if not i:
                    expected = pictures
                    assert pictures['First'] != pictures['Second']
                assert pictures == expected
            print(f'{binary}: two simultaneous views {1000 * median(pairs[1:]):.2f} ms', flush=True)
            send(request('before', 'look', **SHOT))
            original = image(receive('before'))
            assert len(original) > 262144  # requires multiple HTTP chunks
            delays, totals = [], []
            for _ in range(runs):
                load()
                start = perf_counter()
                send(request('view', 'look', **SHOT), request(42, 'apply', **EDIT))
                first = receive()
                if not previous:
                    assert first['id'] == 42, 'edit waited on render'
                if first['id'] == 42:
                    delays.append(perf_counter() - start)
                    view = receive('view')
                else:
                    view = first
                    receive(42)
                    delays.append(perf_counter() - start)
                totals.append(perf_counter() - start)
                assert image(view) == original, 'render reflected an edit made after the request'
            print(f'{binary}: edit response {1000 * median(delays):.2f} ms, both responses '
                  f'{1000 * median(totals):.2f} ms (median of {runs})', flush=True)
            if previous:
                return original, expected

            # The handle is acknowledged after the snapshot. An HTTP edit must be visible to
            # the second view, while the first view still matches the original scene.
            load()
            with post('Camera', 'one', 'look', **SHOT) as one:
                assert one.chunked, 'live render should return a streaming response'
                with post('Maker', 'two', 'apply', **EDIT, look=SHOT) as two:
                    after = json.load(two)
                    before = json.load(one)
            assert before['id'] == 'one' and after['id'] == 'two'
            assert image(before) == original and image(after) != original
            with post('Camera', 'news', 'scene', depth=0) as news:
                assert 'Maker' in json.load(news)['result']['content'][0]['text']
            with post('Camera', 'bad', 'look', focus='missing object') as bad:
                assert json.load(bad)['result']['isError']
            with post('Maker', 'failed', 'apply', commands=[dict(op='delete', object='missing object')], look=SHOT) as bad:
                assert json.load(bad)['result']['isError']
            print('HTTP snapshots, chunking, handoff and error replies verified')

            # A look queued by the same agent must not let an edit overwrite news
            # the agent hasn't received. A late reply must not rewind newer news.
            send(request('read', 'scene', who='Reader', depth=0))
            receive('read')
            blue = [dict(op='edit', object='Desk top', color='blue')]
            send(request('blue', 'apply', who='Maker', commands=blue))
            receive('blue')
            send(request('slow', 'look', who='Reader', **SHOT),
                 request('stale', 'apply', who='Reader', **EDIT))
            refused = receive('stale', error=True)
            assert 'Maker changed' in refused['result']['content'][0]['text']
            assert 'Maker' in receive('slow')['result']['content'][0]['text']

            # Queued apply + look also carries news. A newer, synchronous scene
            # read can acknowledge more than the still-pending image did.
            send(request('red', 'apply', who='Maker', **EDIT))
            receive('red')
            add = [dict(op='add', shape='box', name='Test prop')]
            send(request('prop', 'apply', who='Reader', commands=add, look=SHOT),
                 request('stale2', 'apply', who='Reader', commands=blue),
                 request('blue2', 'apply', who='Maker', commands=blue),
                 request('newer', 'scene', who='Reader', depth=0))
            assert 'Maker changed' in receive('stale2', error=True)['result']['content'][0]['text']
            receive('blue2')
            assert 'Maker' in receive('newer')['result']['content'][0]['text']
            assert 'Maker' in receive('prop')['result']['content'][0]['text']
            send(request('latest', 'scene', who='Reader', depth=0))
            assert 'Since you last looked' not in receive('latest')['result']['content'][0]['text']

            # A fully delivered HTTP response advances the cursor exactly once.
            with post('Camera', 'delivered', 'look', width=96) as delivered:
                assert 'Maker' in json.load(delivered)['result']['content'][0]['text']
            with post('Camera', 'again', 'scene', depth=0) as again:
                assert 'Since you last looked' not in json.load(again)['result']['content'][0]['text']
            send(request('delivered', 'look', width=96))
            assert 'Maker' in receive('delivered')['result']['content'][0]['text']
            send(request('again', 'scene', depth=0))
            assert 'Since you last looked' not in receive('again')['result']['content'][0]['text']
            print('Pipelined stale edits blocked and render receipts verified')
            # Pending stdio replies must survive end of input.
            send(request('last', 'look', width=96))
            p.stdin.close()
            receive('last')
            return original, expected
        finally:
            p.stdin.close()
            assert p.wait(timeout=20) == 0


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('binary', nargs='?', type=Path, default=ROOT / 'skit-mcp')
    parser.add_argument('--before', type=Path)
    parser.add_argument('--runs', type=int, default=3)
    args = parser.parse_args()
    if args.runs < 1:
        parser.error('--runs must be positive')
    old = test(args.before.resolve(), args.runs, previous=True) if args.before else None
    current = test(args.binary.resolve(), args.runs)
    assert not old or old == current, 'output changed vs earlier renderer'
