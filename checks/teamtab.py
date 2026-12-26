"""Exercise the Team tab against the same live server as the HTTP agents."""
import os
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory

from playwright.sync_api import sync_playwright

from parallel import ROOT, server


def team_tab(call):
    # The server helper loads the fixture over stdio. All board traffic is HTTP.
    call('Rae', 'file', action='load', path=str(ROOT / 'examples' / 'robot-team-1.skit'))
    call('Rae', 'apply', commands=[
        dict(op='beat', name='toe catches', time=2.9),
        dict(op='beat', name='face lands', time=3.75),
        dict(op='beat', name='stands', time=7.2)])
    call('Rae', action='job', text='Model the robot from the stand-ins', **{'for': 'Mo'})
    call('Rae', action='job', text='Props that jump when he lands')
    call('Rae', action='job', text='Glare at the pencil', needs=[1], **{'for': 'Ari'})
    call('Mo', action='take', job=1)
    call('Mo', action='done', job=1, text='lids close at 145 degrees')
    call('Dot', action='take', job=2)
    question = 'The pencil rolls back 13 cm after he trips. Can the eraser stop it?'
    call('Ari', action='post', to='Dot', text=question)

    message = 'Make the mug red please'
    with sync_playwright() as pw:
        browser = pw.chromium.launch(
            executable_path=os.environ.get('CHROMIUM'),
            args=['--use-gl=angle', '--use-angle=swiftshader',
                  '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'])
        page = browser.new_page(viewport={'width': 1200, 'height': 820})
        errors = []
        page.on('pageerror', lambda exc: errors.append(str(exc)))
        page.goto(call.url)
        page.click('[data-k=team]')
        page.locator('#posts p').filter(has_text=question).wait_for()
        assert page.locator('#jobs p').count() == 3
        with ThreadPoolExecutor(1) as pool:
            pending = pool.submit(call, 'Mo', action='wait', seconds=10)
            page.fill('#word', message)
            page.press('#word', 'Enter')
            page.locator('#posts .me').filter(has_text=message).wait_for()
            pending.result(timeout=12)
        if os.environ.get('OUT'):
            page.screenshot(path=Path(os.environ['OUT']) / 'teamtab.png')
        assert not errors, errors
        browser.close()
    assert message in call('Dot', action='read', all=True)
    print(call('Dot', 'scene', object='Pencil', detail=0)[:300])


if __name__ == '__main__':
    with TemporaryDirectory() as tmp, server(ROOT / 'skit-mcp', Path(tmp)) as client:
        team_tab(client)
