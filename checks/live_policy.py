"""Check the live studio's browser, HTTP agent and trusted stdio boundaries.

Run python3 checks/live_policy.py [path/to/skit-mcp] after a native build.
"""
import json
import socket
import subprocess
import sys
import time
from contextlib import closing
from http.client import HTTPConnection
from pathlib import Path
from select import select
from tempfile import TemporaryDirectory

ROOT = Path(__file__).resolve().parents[1]
HOST = '127.0.0.1'
MCP = '/mcp/Editor'
JSON = {'Content-Type': 'application/json'}


def tool(tool_name, **args):
    return json.dumps(dict(jsonrpc='2.0', id=1, method='tools/call',
                           params=dict(name=tool_name, arguments=args))).encode()


def check(process, port, folder):
    origin = f'http://{HOST}:{port}'
    foreign = 'https://example.invalid'

    def http(path, body=None, headers=None, status=200):
        with closing(HTTPConnection(HOST, port, timeout=10)) as conn:
            conn.request('GET' if body is None else 'POST', path, body, headers or {})
            response = conn.getresponse()
            data = response.read()
            assert response.status == status, (path, status, response.status, data[:160])
            return response.headers, data

    def state():
        return json.loads(http('/live/state')[1])

    def save(filename):
        process.stdin.write(tool('file', action='save', path=filename) + b'\n')
        process.stdin.flush()
        if not select([process.stdout], [], [], 10)[0]:
            raise TimeoutError('Missing stdio file save reply')
        reply = json.loads(process.stdout.readline())
        assert not reply['result'].get('isError'), reply
        return json.loads((folder / filename).read_bytes())['objects']

    deadline = time.monotonic() + 8
    while True:
        try:
            headers, page = http('/')
            break
        except ConnectionRefusedError:
            if process.poll() is not None or time.monotonic() >= deadline:
                raise
            time.sleep(.02)
    assert b'studio.js' in page
    assert 'no-store' in headers['Cache-Control'].lower()
    assert headers['X-Content-Type-Options'].lower() == 'nosniff'
    assert headers['X-Frame-Options'].upper() == 'DENY'

    # A valid, different document makes the denied load observable.
    empty = save('empty.skit')
    assert empty == []
    edit = json.dumps([dict(op='add', shape='box', name='Block')]).encode()
    browser = {'Origin': origin, 'X-Skit': '1'}
    other_port = 8001 if port == 8000 else 8000
    http('/', headers={'Host': f'{HOST}:{other_port}'}, status=403)
    http('/live/run/0', edit, {**browser, 'Origin': foreign}, 403)
    http('/live/run/0', edit, {'Origin': origin}, 403)
    assert not state()['objects']
    http('/live/run/0', edit, browser)

    scene = tool('scene', summary=True)
    for value in (origin, foreign):
        http(MCP, scene, {**JSON, 'Origin': value}, 403)
    for media in ('text/plain', 'application/jsonp'):
        http(MCP, scene, {'Content-Type': media}, 415)
    answer = json.loads(http(MCP, scene, {'Content-Type': 'application/json; charset=utf-8'})[1])['result']
    assert not answer.get('isError'), answer
    assert json.loads(answer['content'][0]['text'])['objects'] == 1

    # Direct HTTP requests must never fall back to the trusted stdio pipe.
    baseline = state()
    assert [o['name'] for o in baseline['objects']] == ['Block']
    files = set(folder.rglob('*'))
    denied = [
        ('file', dict(action='save', path='blocked.skit')),
        ('file', dict(action='load', path='empty.skit')),
        ('file', dict(action='export', path='blocked.glb')),
        ('library', dict(action='save', object='Block', name='Test block',
                         about='A small block', tags=['test'], by='Editor')),
        ('look', dict(width=96, height=64, output='view.png')),
        ('apply', dict(commands=[dict(op='add', shape='ball', name='Extra')],
                       look=dict(width=96, height=64, output='edit.png'))),
    ]
    for name, args in denied:
        result = json.loads(http(MCP, tool(name, **args), JSON)[1])['result']
        assert result.get('isError') is True, (name, args)
        assert 'stdio' in result['content'][0]['text'].lower(), (name, result)
        after = state()
        assert after['rev'] == baseline['rev'] and after['objects'] == baseline['objects'], name
        assert set(folder.rglob('*')) == files, name
    current = save('current.skit')
    assert [o['name'] for o in current] == ['Block']


def run(binary, folder):
    library = folder / 'library'
    library.mkdir()

    def command(port):
        return [binary, '--live', str(port), ROOT / 'web', '--library', library]

    for bad in ('0', '-1', '65536', 'invalid'):
        result = subprocess.run(command(bad), cwd=folder, stdin=subprocess.DEVNULL,
                                capture_output=True, timeout=5)
        assert result.returncode == 2, (bad, result.returncode, result.stderr[:160])
    with socket.socket() as sock:
        sock.bind((HOST, 0))
        port = sock.getsockname()[1]
    with subprocess.Popen(command(port), cwd=folder, stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE) as process:
        try:
            check(process, port, folder)
        finally:
            process.stdin.close()
            try:
                process.wait(timeout=5)
            except subprocess.TimeoutExpired:
                process.kill()
                raise
        assert process.returncode == 0, process.returncode


if __name__ == '__main__':
    executable = Path(sys.argv[1]).resolve() if len(sys.argv) > 1 else ROOT / 'skit-mcp'
    with TemporaryDirectory() as tmp:
        run(executable, Path(tmp).resolve())
    print('Live origin, host, headers, ports, shared edits and stdio-only file access passed.')
