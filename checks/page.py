"""Test offline editing, downloads and opt-in browser storage with Playwright.

Run CHROMIUM=/path/to/chromium python3 checks/page.py or use Playwright's Chromium.
"""
import os
import re
from pathlib import Path
from tempfile import TemporaryDirectory

from playwright.sync_api import sync_playwright

WEB = Path(__file__).resolve().parents[1] / 'web'
PAGE = 'https://studio.test/'
READY = "window.skit?.state && !document.getElementById('app').inert"


def scene(page):
    return page.evaluate('skit.Core.save()')


def reload_studio(page):
    page.reload()
    page.wait_for_function(READY)


def edit(page):
    page.click('#new')
    page.evaluate('skit.fit(0)')
    initial = page.evaluate('skit.state.count')
    page.click('[aria-label="Add box"]')
    page.click('#setkey')
    page.evaluate('skit.go(2)')

    # Project the X handle instead of relying on fixed screen coordinates.
    x, y = page.evaluate("""() => {
        camera();
        const g = handles(), r = document.getElementById('gl').getBoundingClientRect();
        const point = toScreen(V.add(g.at, V.mul(g.ax[0], g.size * .8)));
        return [point[0] + r.left, point[1] + r.top];
    }""")
    page.mouse.move(x, y)
    page.mouse.down()
    page.mouse.move(x + 100, y + 20, steps=5)
    page.mouse.up()
    assert page.evaluate("""() => {
        const id = skit.state.objects[0].id;
        return skit.Core.pose(id, 2).at[0] > skit.Core.pose(id, 0).at[0];
    }"""), 'Dragging the handle did not animate the box'
    page.click('#play')
    page.wait_for_function('playing && t > 2')
    page.click('#play')

    saved = scene(page)
    steps = page.evaluate('skit.state.count') - initial
    for _ in range(steps):
        page.click('#undo')
    assert page.evaluate('skit.state.objects.length') == 0
    for _ in range(steps):
        page.click('#redo')
    assert scene(page) == saved, 'Redo changed the animation'
    return saved


def check(context):
    network, errors, downloads = [], [], []

    # Serve only the shipped assets in memory. No web server or external
    # connection is required, even on browsers that disable file:// pages.
    assets = {PAGE + name: (WEB / name).read_bytes()
              for name in ('index.html', 'engine.js', 'studio.js')}

    def offline(route):
        url = route.request.url
        if url in assets and route.request.method == 'GET':
            kind = 'text/html' if url.endswith('.html') else 'text/javascript'
            route.fulfill(body=assets[url], content_type=kind + '; charset=utf-8')
            return
        network.append(route.request.resource_type)
        route.abort()

    context.route(re.compile(r'^https?://'), offline)

    def open_studio():
        page = context.new_page()
        page.on('websocket', lambda _: network.append('websocket'))
        page.on('pageerror', lambda _: errors.append('page error'))
        page.on('download', lambda download: downloads.append(download))
        page.goto(PAGE + 'index.html')
        page.wait_for_function(READY)
        assert page.evaluate('!navigator.onLine')
        return page

    page = open_studio()
    toggle = page.locator('#autosave')
    assert toggle.is_visible() and not toggle.is_checked()
    starter = scene(page)
    assert page.evaluate('skit.state.objects.length > 0 && localStorage.length === 0')
    animation = edit(page)
    assert not downloads and page.evaluate('localStorage.length === 0')

    # Explicit Save must work without opting into a browser copy.
    with page.expect_download() as event:
        page.click('#save')
    download = event.value
    assert download.suggested_filename.endswith('.skit')
    data = download.path().read_bytes()
    assert data == animation.encode(), 'Downloaded scene differs from the edit'
    assert page.evaluate('localStorage.length === 0')
    reload_studio(page)
    assert not toggle.is_checked() and scene(page) == starter

    # An older release's automatically stored scene is not an opt-in.
    page.evaluate("data => localStorage.setItem('skit-scene', data)", animation)
    reload_studio(page)
    assert not toggle.is_checked() and scene(page) == starter
    page.evaluate("localStorage.removeItem('skit-scene')")
    page.set_input_files('#file', dict(name='animation.skit', mimeType='application/json',
                                      buffer=data))
    page.wait_for_function('skit.state.objects.length === 1')
    assert scene(page) == animation and page.evaluate('localStorage.length === 0')

    toggle.check()
    assert page.evaluate("localStorage.getItem('skit-autosave-v1') === skit.Core.save()")
    page.click('[aria-label="Add ball"]')
    saved = scene(page)
    assert saved != animation
    reload_studio(page)
    assert toggle.is_checked() and scene(page) == saved

    # Turning storage off must also stop an older tab from recreating the copy.
    other = open_studio()
    assert other.is_checked('#autosave') and scene(other) == saved
    toggle.uncheck()
    other.wait_for_function("!document.getElementById('autosave').checked")
    other.click('[aria-label="Add box"]')
    assert scene(other) != saved and other.evaluate('localStorage.length === 0')
    other.close()
    assert scene(page) == saved, 'Turning autosave off lost the in-memory edit'
    reload_studio(page)
    assert not toggle.is_checked() and scene(page) == starter
    assert page.evaluate('localStorage.length === 0') and len(downloads) == 1
    assert not network, f'Unexpected network activity ({len(network)} requests)'
    assert not errors, f'Browser raised {len(errors)} page errors'


if __name__ == '__main__':
    with TemporaryDirectory() as downloads, sync_playwright() as pw:
        browser = pw.chromium.launch(
            executable_path=os.environ.get('CHROMIUM'), downloads_path=downloads,
            args=['--use-gl=angle', '--use-angle=swiftshader',
                  '--enable-unsafe-swiftshader', '--ignore-gpu-blocklist'])
        context = browser.new_context(viewport={'width': 1280, 'height': 780},
                                      offline=True, service_workers='block')
        try:
            check(context)
        finally:
            context.close()
            browser.close()
    print('Offline edit, playback, undo/redo, download, reload and autosave checks passed.')
