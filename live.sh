#!/bin/sh
# Open the local studio. Ctrl+C stops the native server.
#   ./live.sh [scene.skit]
#   PORT=7788 WHO=Mo checks/skit TOOL '{json}'
set -eu
export PATH="$HOME/.blood/bin:$PATH"
exec python3 -I - "$(dirname "$0")" "$@" <<'PY'
import http.client
import json
import os
from pathlib import Path
import re
import select
import shutil
import socket
import subprocess
import sys
import time

root = Path(sys.argv[1]).resolve()
args = sys.argv[2:]
if args == ['--help']:
    print('Usage: ./live.sh [scene.skit]')
    sys.exit()
if len(args) > 1:
    sys.exit('Usage: ./live.sh [scene.skit]')
scene = Path(args[0]) if args else None
if scene and (scene.suffix != '.skit' or not scene.is_file()):
    sys.exit('Expected a local .skit file')
port = os.getenv('PORT', '7788')
if not re.fullmatch(r'[0-9]{1,5}', port) or not 1 <= int(port) <= 65535:
    sys.exit('PORT must be an integer from 1 to 65535')
port = int(port)
host = '127.0.0.1'


def wait_for_server(server):
    deadline = time.monotonic() + 15
    while time.monotonic() < deadline and server.poll() is None:
        conn = http.client.HTTPConnection(host, port, timeout=1)
        try:
            conn.request('GET', '/live/state')
            response = conn.getresponse()
            if response.status != 200 or response.headers.get_content_type() != 'application/json':
                sys.exit('Unexpected service on the selected port')
            state = json.loads(response.read())
            if isinstance(state, dict) and 'epoch' in state and 'rev' in state and isinstance(state.get('objects'), list):
                return
            sys.exit('Expected a Skit scene')
        except (ConnectionRefusedError, TimeoutError):
            time.sleep(0.1)
        finally:
            conn.close()
    sys.exit('Skit did not start on the selected port')


def load_scene(server, path):
    # Only the launched process receives the path, via its own stdin.
    params = dict(name='file', arguments=dict(action='load', path=str(path.resolve(strict=True))))
    request = dict(jsonrpc='2.0', id=1, method='tools/call', params=params)
    server.stdin.write(json.dumps(request).encode() + b'\n')
    server.stdin.flush()
    if not select.select([server.stdout], [], [], 60)[0]:
        sys.exit('Timed out loading the scene')
    reply = json.loads(server.stdout.readline())
    if reply.get('id') != 1 or 'result' not in reply or reply['result'].get('isError'):
        sys.exit('Skit could not load the scene')


def run():
    if not (root / 'web' / 'engine.js').is_file():
        sys.exit('Run web/build.sh before starting the browser studio.')
    if not os.access(root / 'skit-mcp', os.X_OK):
        if not shutil.which('blood'):
            sys.exit('Install Blood as described in README.md.')
        subprocess.run(['blood', 'pkg', 'fetch'], cwd=root, check=True)
        subprocess.run(['blood', 'build', 'skit.main', '-o', 'skit-mcp'], cwd=root, check=True)
    # Refuse occupied ports before starting the child or opening a browser.
    with socket.socket() as check:
        check.bind((host, port))
    server = subprocess.Popen(['./skit-mcp', '--live', str(port), 'web'], cwd=root,
                              stdin=subprocess.PIPE, stdout=subprocess.PIPE)
    try:
        wait_for_server(server)
        if scene:
            load_scene(server, scene)
        url = f'http://{host}:{port}'
        print('Watching at', url, flush=True)
        opener = shutil.which('open' if sys.platform == 'darwin' else 'xdg-open')
        if opener:
            subprocess.Popen([opener, url], stdin=subprocess.DEVNULL)
        return server.wait()
    finally:
        server.stdin.close()
        server.stdout.close()
        try:
            server.wait(timeout=3)
        except subprocess.TimeoutExpired:
            server.kill()
            server.wait()


try:
    sys.exit(run())
except KeyboardInterrupt:
    sys.exit(130)
except (OSError, ValueError, TypeError, AttributeError, subprocess.CalledProcessError, http.client.HTTPException) as error:
    sys.exit(f'Skit startup failed ({error})')
PY
