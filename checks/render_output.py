"""Run python3 checks/render_output.py [path/to/skit-mcp] after a native build."""
import base64
import json
from pathlib import Path
import struct
import subprocess
import sys
import tempfile


def check(server, folder):
    with subprocess.Popen([server], cwd=folder, stdin=subprocess.PIPE, stdout=subprocess.PIPE) as p:
        def call(name, **args):
            request = dict(jsonrpc="2.0", id=1, method="tools/call", params=dict(name=name, arguments=args))
            p.stdin.write(json.dumps(request).encode() + b"\n")
            p.stdin.flush()
            return json.loads(p.stdout.readline())["result"]

        def text(answer):
            assert len(answer["content"]) == 1 and answer["content"][0]["type"] == "text"
            return answer["content"][0]["text"]

        def compare(filename, **args):
            inline = call("look", **args)
            expected = base64.b64decode(next(c["data"] for c in inline["content"] if c["type"] == "image"))
            saved = call("look", output=filename, **args)
            assert not saved.get("isError")
            file = folder / filename
            assert file.read_bytes() == expected
            w, h = struct.unpack(">II", expected[16:24])
            assert f"{w}x{h}" in text(saved) and str(file) in text(saved)
            return text(saved)

        added = call("apply", commands=[dict(op="add", name="One", shape="box")],
                     compact=True, look=dict(width=100, height=80, output="one.png"))
        assert not added.get("isError") and "100x80" in text(added)
        assert text(added).index("Saved ") > 0 and (folder / "one.png").is_file()
        compare("one.png", width=140, height=90, draft=True)
        note = compare("times.png", width=96, height=72, times=[0, 1, 2], columns=2)
        assert "3 frames" in note
        for path in ["one.skit", "invalid\x00.png", None, "", 101, "missing/no.png"]:
            bad = call("look", output=path, width=64)
            assert bad.get("isError") and text(bad)
        assert not (folder / "one.skit").exists()
        bad_view = call("look", camera="Nonexistent", output="never.png")
        assert bad_view.get("isError") and not (folder / "never.png").exists()
        kept = call("apply", commands=[dict(op="add", name="Two", shape="ball")],
                    compact=True, look=dict(width=80, output="missing/no.png"))
        assert not kept.get("isError") and "look didn't work" in text(kept)
        assert "Two" in text(call("scene"))
        p.stdin.close()
        assert p.wait(timeout=10) == 0


if __name__ == "__main__":
    server = Path(sys.argv[1]).resolve() if len(sys.argv)>1 else Path(__file__).resolve().parents[1] / "skit-mcp"
    with tempfile.TemporaryDirectory() as temp:
        check(server, Path(temp).resolve())
    print("look and apply.look PNG receipts, inline parity, contact sheets and failures passed")
