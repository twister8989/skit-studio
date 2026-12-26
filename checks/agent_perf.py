"""Time end-to-end MCP calls. Run with an old and a new binary to compare on one machine.
    python3 checks/agent_perf.py ./skit-mcp
    python3 checks/agent_perf.py ./before ./skit-mcp --runs 5
"""
import argparse
import json
from pathlib import Path
from statistics import median
from time import perf_counter

from mcp import C

ROOT = Path(__file__).resolve().parents[1]
FILM = ROOT / 'examples' / 'robot-team-2.skit'


def bench(binary, runs, payloads):
    client = C([str(Path(binary).resolve()), '--library', str(ROOT / 'library')], cwd=ROOT)
    results = {}

    def call(tool, **args):
        reply = client.rpc('tools/call', {'name': tool, 'arguments': args})['result']
        if reply.get('isError'):
            raise RuntimeError(reply['content'])
        return reply['content'][0].get('text', '')

    def time_call(label, tool, reset=None, **args):
        times = []
        for _ in range(runs + 1):
            if reset:
                reset()
            start = perf_counter()
            text = call(tool, **args)
            times.append((perf_counter() - start) * 1000)
        results[label] = median(times[1:]), text
        payloads[label] = text
        print(f'{label:27} {results[label][0]:9.2f} ms   {len(text):7} chars', flush=True)

    try:
        print(binary, flush=True)
        client.rpc('initialize')
        tools = client.rpc('tools/list')['result']['tools']
        payloads['Tool definitions'] = json.dumps(tools, separators=(',', ':'), ensure_ascii=False)
        print('Tool definitions', len(payloads['Tool definitions']), 'chars')
        call('file', action='load', path=str(FILM))
        hips = dict(object='Hips', detail=2, time=3.7)
        time_call('Inspect Hips, full', 'scene', **hips)
        time_call('Inspect Hips, 0.2 s', 'scene', **hips, depth=0, from_time=3.6, to_time=3.8)
        # New sessions start at revision 1, the load makes 2, the key makes 3.
        call('apply', commands=[{'op': 'key', 'object': 'Head', 'time': 3.7, 'turn.z': 1}])
        time_call('Known Head, depth 0', 'scene', time=3.7, object='Head', depth=0)
        time_call('Refresh after one key', 'scene', time=3.7, since=2)
        time_call('Refresh when unchanged', 'scene', time=3.7, since=3)
        if 'since' in next(tool for tool in tools if tool['name'] == 'scene')['inputSchema']['properties']:
            one = call('scene', object='Head', depth=0, time=3.7).splitlines()[-1]
            assert one in payloads['Refresh after one key']
            assert 'No scene changes.' in payloads['Refresh when unchanged']
        time_call('One key, 375 objects', 'apply',
                  commands=[dict(op='key', object='Head', time=3.7, **{'turn.z': 1})],
                  reset=lambda: call('file', action='load', path=str(FILM)))
        call('file', action='load', path=str(FILM))
        time_call('Collisions, 11 frames', 'measure', what='problems', steps=10)
        time_call('Inside Robot, 11 frames', 'measure', what='problems', object='Robot', steps=10)
        time_call('Head vs desk, 61 frames', 'measure', what='between', object='Head',
                  other='Desk top', from_time=3.6, to_time=3.8, steps=60)
        time_call('Closest only, 201 frames', 'measure', what='between', object='Head',
                  other='Desk top', from_time=3.6, to_time=3.8, steps=200, compact=True)
        boxes = [dict(op='add', shape='box', name=f'Block {i}',
                      pos=[i % 40 * 2, 0.5, i // 40 * 2]) for i in range(1000)]
        time_call('Add 1000 boxes', 'apply', reset=lambda: call('file', action='new'), commands=boxes)
        time_call('One move, 1000 boxes', 'apply',
                  commands=[dict(op='move', object='Block 500', by=[0.001, 0, 0])])
        apply = next(tool for tool in tools if tool['name'] == 'apply')
        if 'compact' in apply['inputSchema']['properties']:
            time_call('Compact move, 1000 boxes', 'apply', compact=True,
                      commands=[dict(op='move', object='Block 500', by=[0.001, 0, 0])])
        return results
    finally:
        client.p.stdin.close()
        client.p.wait(timeout=10)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('binary', nargs='*', default=[ROOT / 'skit-mcp'])
    parser.add_argument('--runs', type=int, default=5)
    parser.add_argument('--payloads', type=Path, help='Save exact text for token counting as JSON')
    args = parser.parse_args()
    if args.runs < 1:
        parser.error('--runs must be positive')
    before = None
    payloads = {}
    for binary in args.binary:
        payloads[str(binary)] = {}
        current = bench(binary, args.runs, payloads[str(binary)])
        if before:
            for name, (ms, reply) in current.items():
                if name not in before:
                    continue
                old_ms, old_reply = before[name]
                note = ' (scoped output)' if name.startswith(('Inspect Hips, 0.2', 'Closest', 'Refresh')) else ''
                print(f'{name:27} {old_ms / ms:7.2f}x old/new time{note}')
                if name.startswith('Closest') and reply.split('Closest at ')[-1] != old_reply.split('Closest at ')[-1]:
                    raise AssertionError(f'Different minimum for {name}')
                if name.startswith(('Collisions', 'Inside', 'Head vs')) and reply != old_reply:
                    raise AssertionError(f'Different measurements for {name}')
        before = current
    if args.payloads:
        args.payloads.write_text(json.dumps(payloads))
