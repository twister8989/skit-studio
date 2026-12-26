#!/usr/bin/env python3
"""Black-box test of agent-local branches through Skit's stdio MCP endpoint."""
import base64
import json
from pathlib import Path
import subprocess
import sys
import tempfile


class Client:
    def __init__(self, server):
        self.server = server
        self.count = 0

    def rpc(self, method, **params):
        self.count += 1
        q = dict(jsonrpc='2.0', id=self.count, method=method, params=params)
        self.server.stdin.write(json.dumps(q) + '\n')
        self.server.stdin.flush()
        r = json.loads(self.server.stdout.readline())
        assert r.get('id') == self.count and 'result' in r, r
        return r['result']

    def call(self, who, name, *, error=False, image=False, **args):
        r = self.rpc('tools/call', name=name, arguments=dict(who=who, **args))
        content = r['content']
        text = ''.join(row['text'] for row in content if row['type'] == 'text')
        assert bool(r.get('isError')) == error, (who, name, text)
        pics = [row for row in content if row['type'] == 'image']
        assert len(pics) == int(image), (who, name, text)
        if image:
            assert pics[0]['mimeType'] == 'image/png'
            data = base64.b64decode(pics[0]['data'], validate=True)
            assert data.startswith(b'\x89PNG\r\n\x1a\n')
        return text

    def history(self, who, action, branch='draft', **args):
        return self.call(who, 'history', action=action, branch=branch, **args)

    def state(self, who='Lead', **args):
        return json.loads(self.call(who, 'scene', fields=['name','parent','pos'], **args))


def check(client):
    tools = {t['name']:t['inputSchema']['properties'] for t in client.rpc('tools/list')['tools']}
    for tool in ['apply', 'history', 'scene', 'measure', 'look']:
        assert tools[tool]['branch']['type'] == 'string'
    assert set(['fork', 'stage', 'merge', 'discard', 'inspect']) <= set(tools['history']['action']['enum'])
    call, history = client.call, client.history
    empty = client.state()
    for who in ['A', 'B']:
        history(who, 'fork')
        call(who, 'apply', commands=[dict(op='add', name=who, shape='group')], compact=True, branch='draft')
        history(who, 'stage', commands=[dict(op='add', name=who+' panel', shape='box', parent=who)], compact=True)
        assert client.state(who, branch='draft')['rows'][1][1] == who + ' panel'
    assert client.state() == empty
    call('C', 'scene', branch='draft', error=True)
    history('C', 'merge', error=True)
    history('A', 'merge', compact=True)
    assert client.state('B', branch='draft')['rows'][0][1] == 'B'
    history('B', 'merge', compact=True)
    public = client.state()
    assert [row[:3] for row in public['rows']] == [[1,'A',0],[2,'A panel',1],[3,'B',0],[4,'B panel',3]]
    assert public['revision'] == empty['revision']+2
    history('A', 'fork')
    call('A', 'apply', branch='draft', compact=True, commands=[dict(op='edit', object='A', pos=[0,2,0])])
    call('A', 'look', branch='draft', camera='front', focus='A panel', image=True, width=96, height=64)
    call('A', 'look', branch='draft', output='draft.png', error=True)
    history('A', 'merge', dry_run=True, error=True)
    bad = dict(frames=2, fps=24, checks=[dict(kind='height', object='A', min=4)])
    history('A', 'merge', verify=bad, error=True, compact=True)
    assert client.state() == public
    history('A', 'inspect')
    history('A', 'stage', compact=True, commands=[dict(op='edit',object='A', pos=[0,5,0])])
    history('A', 'merge', verify=bad, compact=True)
    assert client.state()['rows'][0][3] == [0,5,0]
    call('A', 'history', action='undo')
    assert client.state()['rows'] == public['rows']
    history('A', 'fork')
    call('A', 'apply', branch='draft', compact=True, commands=[dict(op='delete', object='A')])
    call('B', 'apply', compact=True, commands=[dict(op='add', shape='box', name='New', parent='A')])
    before = client.state()
    call('A', 'scene', depth=0)
    history('A', 'merge', error=True)
    call('A', 'apply', again=True, error=True)
    assert client.state() == before
    history('A', 'discard')
    history('A', 'inspect', error=True)


def main():
    binary = Path(sys.argv[1] if len(sys.argv) > 1 else './skit-mcp').resolve()
    with tempfile.TemporaryDirectory() as cwd:
        with subprocess.Popen([binary], cwd=cwd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, text=True) as server:
            c = Client(server)
            check(c)
            assert not Path(cwd, 'draft.png').exists()
            server.stdin.close()
        assert server.returncode == 0
        print('Passed', c.count, 'branch MCP requests')


if __name__ == '__main__':
    main()
