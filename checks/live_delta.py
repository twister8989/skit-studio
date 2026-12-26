"""Measure actual live poll traffic and verify each update against a fresh state.
    python3 checks/live_delta.py
    python3 checks/live_delta.py --before ../before
    python3 checks/live_delta.py --browser    # also imports Playwright
"""
import argparse
import json
import os
from contextlib import closing
from http.client import HTTPConnection
from pathlib import Path
from statistics import median
from tempfile import TemporaryDirectory
from time import perf_counter
from urllib.request import urlopen

from parallel import ROOT, server


def read(call, base=None):
    url = call.url + '/live/state'
    if base:
        url += f'/{base["epoch"]}/{base["rev"]}'
    with urlopen(url, timeout=10) as response:
        return response.read()


def verify(call, base, full=False):
    update = json.loads(read(call, base))
    truth = json.loads(read(call))
    if full:
        assert update == truth
    else:
        assert update.pop('base') == base['rev'] and update['epoch'] == base['epoch']
        objects = {o['id']: o for o in base['objects']}
        for i in update.pop('gone'):
            objects.pop(i, None)
        for o in update['objects']:
            objects[o['id']] = o
        update['objects'] = [objects[i] for i in sorted(objects)]
        assert update == truth
    return truth


def benchmark(call, previous=False):
    call('Lead', 'file', action='load', path=str(ROOT / 'examples' / 'robot-team-2.skit'))
    base = json.loads(read(call))
    call('Lead', 'apply', commands=[{'op': 'key', 'object': 'Eye L', 'time': 3.7, 'turn.z': 20}])
    # Repeat the same update on a warm loopback connection. The previous page
    # checked the revision and downloaded the whole scene in a second request.
    path = '/live/state' if previous else f'/live/state/{base["epoch"]}/{base["rev"]}'
    times = []
    with closing(HTTPConnection(call.url.split('//')[1], timeout=10)) as conn:
        for i in range(40):
            start = perf_counter()
            if previous:
                conn.request('GET', '/live/rev')
                conn.getresponse().read()
            conn.request('GET', path)
            body = conn.getresponse().read()
            times.append(1000 * (perf_counter() - start))
    label = 'Original' if previous else 'Incremental'
    assert len(json.loads(body)['objects']) == (375 if previous else 1)
    with urlopen(call.url + '/engine.js', timeout=10) as response:
        engine = response.read()
    print(f'{label:<12} {len(body):7d} state bytes   {median(times[5:]):6.3f} ms   {len(engine)} engine bytes')
    if previous:
        return
    assert b'window.SKIT_WASM=' in engine and b'window.SKIT_START=' not in engine
    current = verify(call, base)
    assert read(call, current) == b''
    assert json.loads(read(call, dict(current, epoch=0))) == current
    assert json.loads(read(call, dict(current, rev=999999))) == current
    call('Lead', action='post', text='Ready')
    base = verify(call, current)
    call('Lead', 'apply', commands=[
        dict(op='add', shape='group', name='Parent'), dict(op='add', shape='box', name='Child', parent='Parent')])
    call('Lead', 'apply', commands=[dict(op='edit', object='Child', color='blue')])
    base = verify(call, base)
    call('Lead', 'apply', commands=[dict(op='delete', object='Parent')])
    base = verify(call, base)
    call('Lead', 'history', action='undo')
    base = verify(call, base, full=True)
    call('Lead', 'history', action='redo')
    base = verify(call, base, full=True)
    call('Lead', 'apply', compact=True,
         commands=[dict(op='add', shape='box', name=f'Tile {i}') for i in range(100)])
    verify(call, base, full=True)


def browser(call):
    from playwright.sync_api import sync_playwright
    with sync_playwright() as pw:
        chrome = pw.chromium.launch(executable_path=os.environ.get('CHROMIUM'),
                                    args=['--enable-unsafe-swiftshader', '--use-angle=swiftshader'])
        page = chrome.new_page()
        errors = []
        page.on('pageerror', lambda exc: errors.append(str(exc)))
        page.goto(call.url)
        page.wait_for_function('window.skit?.state?.epoch')
        page.evaluate('window.beforeEdit = skit.state.objects[0]')
        before_rev = page.evaluate('skit.Core.state().rev')
        call('Lead', 'apply', commands=[dict(op='add', shape='ball', name='Lamp bead', parent='Head')])
        page.wait_for_function('skit.state.objects.some(o => o.name === "Lamp bead")')
        assert page.evaluate('skit.state.objects[0] === beforeEdit')
        assert 'Scene reset' in page.evaluate('since => skit.Core.tool("scene", {since}).text', before_rev)
        call('Lead', 'apply', commands=[dict(op='move', object='Lamp bead', by=[1, 0, 0])])
        page.wait_for_function('skit.state.objects.find(o => o.name === "Lamp bead")?.pos?.[0] === 1')
        call('Lead', 'apply', commands=[dict(op='delete', object='Lamp bead')])
        page.wait_for_function('!skit.state.objects.some(o => o.name === "Lamp bead")')
        assert page.evaluate('skit.state.objects[0] === beforeEdit')
        assert page.evaluate('''async () => {
            const c = skit.Core, d = c.save();
            return c.mirror(await (await fetch("/live/state")).text()) && d === c.save();
        }''')
        # A full message window must still advance with every new post.
        for i in range(60):
            call('Lead', action='post', text=f'Board item {i}')
        page.wait_for_function('document.querySelector("#posts").lastChild?.textContent.endsWith("Board item 59")')
        call('Lead', action='post', text='Next item')
        page.wait_for_function('document.querySelector("#posts").lastChild?.textContent.endsWith("Next item")')
        assert page.locator('#posts > p').count() == 60
        # Opening a local file must never overwrite the live mirror, even temporarily.
        page.set_input_files('#file', dict(name='empty.skit', mimeType='application/json',
                                           buffer=b'{"skit":1,"objects":[]}'))
        assert 'scene is live' in page.locator('#toast').text_content()
        assert page.evaluate('skit.state.objects[0] === beforeEdit')
        assert not errors, errors
        chrome.close()
        print('Live page kept unchanged objects and matched a fresh WebAssembly scene.')


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--browser', action='store_true')
    parser.add_argument('--before', type=Path)
    args = parser.parse_args()
    if args.before:
        with TemporaryDirectory() as tmp, server(args.before.resolve(), Path(tmp)) as call:
            benchmark(call, previous=True)
    with TemporaryDirectory() as tmp, server(ROOT / 'skit-mcp', Path(tmp)) as call:
        benchmark(call)
        if args.browser:
            browser(call)
