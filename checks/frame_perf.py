"""Check PNG identity and time native look calls on two running servers.
    python3 checks/frame_perf.py ../before ./skit-mcp --runs 5
"""
import argparse
import base64
from contextlib import contextmanager
from pathlib import Path
from statistics import median
from time import perf_counter

from mcp import C

ROOT = Path(__file__).resolve().parents[1]
CASES = [
    ('dino', 'one still', dict(time=1.25, width=256)),
    ('dino', '8 frames', dict(times=8, width=192)),
    ('dino', 'off-axis portrait', dict(
        width=127, height=263,
        camera={'from': [.27, .79, .34], 'look_at': [0, 1.24, .1], 'fov': 70})),
    ('models', '7 wire, odd rows', dict(times=7, columns=3, mode='wire', width=192)),
    ('robot-team-2', '4 camera', dict(camera='Film camera', times=4, width=192)),
    ('robot-team-2', '8 frames', dict(times=8, width=192)),
    ('robot-team-2', '8 draft', dict(times=8, width=192, draft=True)),
    ('robot-team-2', 'follow, trial, IDs', dict(
        times=['face lands', 3.6, 3.6, 4], width=160, focus='Head', follow=True,
        only=True, mode='ids', **{'try': [dict(op='move', object='Head', by=[0, .05, 0])]})),
    ('robot-team-2', 'trail, depth', dict(
        times=4, width=160, from_time=2.8, to_time=4.8, trail=['Head', 'Hips'], mode='depth')),
    ('second-wind', 'large still', dict(camera='Lens', time=.55, width=800, height=450)),
    ('second-wind', '2 frames', dict(camera='Lens', times=[1.35, 4.5], width=313, height=177)),
    ('second-wind', '12 draft', dict(
        camera='Lens', times=12, columns=4, width=192, height=108, draft=True)),
]


@contextmanager
def server(binary):
    client = C([str(binary.resolve()), '--library', str(ROOT / 'library')], cwd=ROOT)

    def call(tool, **args):
        r = client.rpc('tools/call', {'name': tool, 'arguments': args})['result']
        if r.get('isError'):
            raise RuntimeError(r['content'])
        if tool == 'look':
            return next(c['data'] for c in r['content'] if c['type'] == 'image')

    try:
        client.rpc('initialize')
        yield call
    finally:
        client.p.stdin.close()
        client.p.wait(timeout=10)


def benchmark(before, after, runs):
    scene = None
    for film, label, opts in CASES:
        if film != scene:
            for call in (before, after):
                call('file', action='load', path=str(ROOT / 'examples' / (film + '.skit')))
            scene = film
        expected = before('look', **opts)
        assert base64.b64decode(expected).startswith(b'\x89PNG\r\n\x1a\n')
        assert after('look', **opts) == expected, (film, label)
        times = {before: [], after: []}
        for i in range(runs):
            for call in ((after, before) if i % 2 else (before, after)):
                start = perf_counter()
                png = call('look', **opts)
                times[call].append((perf_counter() - start) * 1000)
                assert png == expected, (film, label, i)
        a, b = median(times[before]), median(times[after])
        print(f'{film:13} {label:20} {a:7.2f} ms -> {b:7.2f} ms  {a / b:5.2f}x  identical PNG', flush=True)


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('before', type=Path)
    parser.add_argument('after', type=Path, nargs='?', default=ROOT / 'skit-mcp')
    parser.add_argument('--runs', type=int, default=5)
    args = parser.parse_args()
    if args.runs < 1:
        parser.error('--runs must be positive')
    with server(args.before) as old, server(args.after) as new:
        benchmark(old, new, args.runs)
