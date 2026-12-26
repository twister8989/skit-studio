"""Small line-oriented MCP client for the local benchmarks."""
import json
import subprocess


class C:
    def __init__(self, cmd, cwd):
        self.p = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, cwd=cwd)
        self.n = 0

    def rpc(self, method, params=None):
        self.n += 1
        request = dict(jsonrpc='2.0', id=self.n, method=method, params=params or {})
        self.p.stdin.write((json.dumps(request) + '\n').encode())
        self.p.stdin.flush()
        return json.loads(self.p.stdout.readline())
