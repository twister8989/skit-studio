#!/usr/bin/env python3
"""Black-box parts checks. Run python3 checks/parts.py [skit-build] [skit-mcp]."""
import json
import subprocess
import sys
from pathlib import Path
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
RACK = dict(op='add', name='Rack', shape='group', pos=[2, 1, 0])
CUT = dict(op='parts', units='mm', parent='Rack', palette=[['#abc', .54, .25, .125], ['#871']], rows=[
    ['Deck', 'box', 0, 500, -125, 1500, 250, 750, 1, 31.25, [0, 15, 0]],
    ['Fin', 'cylinder', -500, 750, 250, 125, 375, 125, 0, 0, [90, 0, 15],
     dict(count=3, by=[500, 0, -125], start=3)],
    ['Badge', 'ball', 0, 1000, 0, 125, 125, 125, '#159', None, None],
    ['Shelf', 'box', 0, 250, 0, 1500, 125, 750, 'walnut'],
])
PLUGS = dict(op='parts', parent=1, rows=[
    ['Peg', 'ball', -.5, .25, .5, .125, .125, .125, None, None, None, dict(count=2, by=[1, 0, 0])],
    ['Stop', 'box', 0, .25, .5, .125, .125, .125],
])
EDIT = dict(op='edit', object='Peg 1', color='#456')
BATCH = [CUT, PLUGS, EDIT]
GATE = dict(frames=2, checks=[
    dict(kind='height', object='Fin 4', target=1.75, tolerance=.001),
    dict(kind='distance', object='Peg 0', other='Peg 1', target=1, tolerance=.001),
])
FAIL = dict(frames=2, checks=[dict(kind='height', object='Fin 4', min=2)])


def lines(path, items):
    path.write_text(''.join(json.dumps(item, separators=(',', ':')) + '\n' for item in items))


def invalid():
    row = ['Latch', 'box', 0, 1, 0, 1, 1, 1]
    yield dict(CUT, units='inch')
    yield dict(CUT, parent='Missing')
    yield dict(CUT, rows=[row, ['Lens', 'camera', 0, 0, 0, 1, 1, 1]])
    yield dict(CUT, palette=[['#abc', 1.5], ['#871']])
    yield dict(CUT, palette=[['#fff']] * 513)
    yield dict(CUT, rows=[row, row + [2]])  # Out-of-range palette slot on the last row.
    yield dict(CUT, rows=[row + [None, -1]])
    yield dict(CUT, rows=[row + [None, None, [0, 0]]])
    for repeat in [dict(count=0, by=[1, 0, 0]), dict(count=2, by=[1, 0]),
                   dict(count=512, by=[1, 0, 0])]:
        yield dict(CUT, rows=[row, row + [None, None, None, repeat]])


def builder(exe, cwd):
    def run(*args, bad=False):
        reply = subprocess.run([exe, *args], cwd=cwd, capture_output=True, timeout=30)
        assert (reply.returncode != 0) == bad, (args, reply.stderr[:300])
        if bad:
            assert reply.returncode > 0 and reply.stderr, reply.returncode
        else:
            return json.loads(reply.stdout)

    source, output, log = (cwd / name for name in ('batch.jsonl', 'scene.skit', 'plain.jsonl'))
    lines(source, [RACK, dict(commands=BATCH, compact=True)])
    receipt = run(source, output, '--expand', log)
    assert (receipt['objects'], receipt['batches'], receipt['changes']) == (10, 2, 11), receipt
    original = output.read_bytes()
    steps = log.read_bytes()
    ops = [c['op'] for line in steps.splitlines() for c in json.loads(line)['commands']]
    assert ops == ['add'] * 10 + ['edit'], ops
    run(log, 'replay.skit')
    assert (cwd / 'replay.skit').read_bytes() == original
    for bad in invalid():
        lines(source, [RACK, [PLUGS, bad]])
        run(source, output, '--expand', log, bad=True)
        assert output.read_bytes() == original and log.read_bytes() == steps

    # Test unit conversion and material defaults against independently written add commands.
    def part(name, shape, pos, size, **kw):
        return dict(op='add', parent='Rack', name=name, shape=shape, pos=pos, size=size, **kw)

    lines(source, [RACK,
        part('Deck', 'box', [0, .5, -.125], [1.5, .25, .75], color='#887711',
             steps=[dict(bevel=.03125)], turn=[0, 15, 0]),
        *[part('Fin ' + str(i + 3), 'cylinder', [-.5 + i * .5, .75, .25 - i * .125],
               [.125, .375, .125], color='#aabbcc', rough=.54, metal=.25, glow=.125,
               turn=[90, 0, 15]) for i in range(3)],
        part('Badge', 'ball', [0, 1, 0], [.125] * 3, color='#115599'),
        part('Shelf', 'box', [0, .25, 0], [1.5, .125, .75], material='walnut'),
        part('Peg 0', 'ball', [-.5, .25, .5], [.125] * 3),
        part('Peg 1', 'ball', [.5, .25, .5], [.125] * 3),
        part('Stop', 'box', [0, .25, .5], [.125] * 3), EDIT])
    run(source, 'explicit.skit')
    assert (cwd / 'explicit.skit').read_bytes() == original, 'parts differs from explicit adds'
    row = ['Tile', 'box', 0, 0, 0, 1, 1, 1, 511, None, None, dict(count=512, by=[1, 0, 0])]
    lines(source, [dict(op='parts', palette=[['#fff']] * 511 + [['#abc']], rows=[row])])
    assert run(source, 'limit.skit')['objects'] == 512
    last = json.loads((cwd / 'limit.skit').read_text())['objects'][-1]
    assert (last['name'], last['color'], last['pos']) == ('Tile 511', '#aabbcc', [511, 0, 0])
    return run, original


def pack(run, cwd):
    source, packed = cwd / 'source.jsonl', cwd / 'packet.jsonl'
    ribs = [dict(op='add', name=f'Rib {i}', shape='box', pos=[i / 8, .25, -.5], size=[.1, .2, .3],
                 color='#abc', rough=.51, metal=.125, glow=.25, steps=[dict(bevel=.01)],
                 turn=[0, 15, 0]) for i in range(3, 14)]
    lamp = dict(op='add', name='Key', shape='lamp', pos=[1, 2, 3], glow=.8)
    camera = dict(op='add', name='Lens', shape='camera', pos=[0, 1, 5], fov=32)
    lines(source, [lamp, ribs[:4], dict(commands=ribs[4:], compact=True), camera,
                   dict(op='edit', object='Rib 9', color='#fff')])
    raw = source.read_bytes()
    run(source, 'original.skit')
    run('--pack', source, packed)
    packet = packed.read_bytes()
    assert len(packet.splitlines()) == 1 and len(packet) < len(raw)
    body = json.loads(packet)
    assert body['compact'] is True
    rows = [row for c in body['commands'] if c['op'] == 'parts' for row in c['rows']]
    assert any(len(row) == 12 and row[-1]['count'] >= 3 for row in rows), rows
    run(packed, 'packed.skit')
    plain = (cwd / 'original.skit').read_bytes()
    assert (cwd / 'packed.skit').read_bytes() == plain
    run('--pack', source, './source.jsonl', bad=True)
    assert source.read_bytes() == raw
    for bad in [dict(commands=ribs, dry_run=True), dict(commands=ribs, verify=GATE), None, []]:
        lines(source, [lamp, bad])
        run('--pack', source, packed, bad=True)
        assert packed.read_bytes() == packet

    # A single run crossing the 512-object limit must split without renumbering.
    lines(source, [[dict(op='add', name=f'Rail {i}', shape='box', pos=[i / 8, 0, 0])
                    for i in range(514)]])
    run('--pack', source, 'long.jsonl')
    run('long.jsonl', 'long.skit')
    rails = json.loads((cwd / 'long.skit').read_text())['objects']
    assert [obj['name'] for obj in rails] == [f'Rail {i}' for i in range(514)]
    assert rails[-1]['pos'] == [513 / 8, 0, 0]
    return body, plain


def session(exe, cwd, expected, packed):
    with subprocess.Popen([exe], stdin=subprocess.PIPE, stdout=subprocess.PIPE, cwd=cwd, text=True) as p:
        count = 0

        def call(tool, bad=False, **args):
            nonlocal count
            count += 1
            params = dict(name=tool, arguments=dict(who='Builder', **args))
            msg = dict(jsonrpc='2.0', id=count, method='tools/call', params=params)
            p.stdin.write(json.dumps(msg) + '\n')
            p.stdin.flush()
            answer = json.loads(p.stdout.readline())
            assert answer['id'] == count and 'result' in answer, answer
            result = answer['result']
            text = result['content'][0]['text']
            assert bool(result.get('isError')) == bad, (tool, text)
            return text

        def save():
            call('file', action='save', path='actual.skit')
            return (cwd / 'actual.skit').read_bytes()

        def state(**kw):
            return json.loads(call('scene', fields=['name', 'parent', 'pos'], **kw))

        if packed:
            call('apply', **packed)
            assert save() == expected
        else:
            call('apply', commands=[RACK], compact=True)
            before, old = state(), save()
            call('apply', commands=BATCH, dry_run=True, verify=GATE, compact=True)
            assert state() == before and save() == old
            call('apply', commands=BATCH, verify=FAIL, compact=True, bad=True)
            assert state() == before and save() == old
            for malformed in invalid():
                call('apply', commands=[PLUGS, malformed], compact=True, bad=True)
                assert state() == before and save() == old
            call('history', action='fork', branch='mix')
            call('apply', branch='mix', commands=BATCH, compact=True)
            draft = state(branch='mix')
            assert len(draft['rows']) == 10 and state() == before
            call('history', action='merge', branch='mix', verify=FAIL, compact=True, bad=True)
            assert state(branch='mix') == draft and state() == before
            call('history', action='merge', branch='mix', verify=GATE, compact=True)
            assert state()['revision'] == before['revision'] + 1 and save() == expected
            call('history', action='undo')
            assert save() == old
            call('history', action='redo')
            assert save() == expected
            log = call('history', action='log', steps=100)
            commands = [json.loads(line) for line in log.splitlines() if line.startswith('{')]
            assert [c['op'] for c in commands] == ['add'] * 10 + ['edit']
            lines(cwd / 'history.jsonl', commands)
        p.stdin.close()
        assert p.wait(timeout=10) == 0
        return count


if __name__ == '__main__':
    build = Path(sys.argv[1] if len(sys.argv) > 1 else ROOT / 'skit-build').resolve()
    mcp = Path(sys.argv[2] if len(sys.argv) > 2 else ROOT / 'skit-mcp').resolve()
    with TemporaryDirectory() as folder:
        cwd = Path(folder)
        run, expected = builder(build, cwd)
        requests = session(mcp, cwd, expected, None)
        run('history.jsonl', 'history.skit')
        assert (cwd / 'history.skit').read_bytes() == expected
        envelope, reference = pack(run, cwd)
        requests += session(mcp, cwd, reference, envelope)
        print(f'Parts passed CLI replay, rollback, branches, verification and --pack ({requests} MCP requests).')
