"""A disk hit must freeze assets exactly as a cold session would."""
import argparse
import json
from pathlib import Path
import subprocess
import tempfile


parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument("photo", nargs="?", type=Path, default=Path("./skit-photo"))
exe = parser.parse_args().photo.resolve()

with tempfile.TemporaryDirectory() as root:
    work = Path(root)
    doc, cfg = work / "mini.skit", work / "shot.json"
    hdri, out = work / "sky.hdr", work / "render.png"
    doc.write_text(json.dumps(dict(
        skit=1, name="Box", next=3, length=2, ground=False, objects=[
            dict(id=1, name="Object", kind="shape", shape="box", size=[1, 1, 1]),
            dict(id=2, name="Lens", kind="camera", pos=[0, 0, 3], fov=50,
                 tracks={"pos.x": [[0, 0, "linear"], [2, 1, "linear"]]}),
        ])))
    settings = dict(feature=True, denoise=False, samples=2, width=100, height=80,
                    camera="Lens", hdri=str(hdri))

    def sky(rgb):
        # Two flat RGBE pixels are enough to distinguish the two skies.
        hdri.write_bytes(b"#?RADIANCE\nFORMAT=32-bit_rle_rgbe\n\n-Y 1 +X 2\n"
                         + bytes((*rgb, 128)) * 2)

    def render(t, cache=None):
        shot = dict(settings, time=t)
        if cache:
            shot["cacheDir"] = root
        cfg.write_text(json.dumps(shot))
        receipt = json.loads(subprocess.check_output([exe, doc, cfg, out, "custom"]))
        if cache:
            assert receipt["lightingCache"] == cache, receipt
        return out.read_bytes()

    red, blue = (240, 20, 20), (20, 20, 240)
    sky(blue)
    reference_blue = render(1)
    sky(red)
    reference_red = render(1)
    assert reference_red != reference_blue
    first = render(0.1, "miss")
    with subprocess.Popen([exe, doc, cfg, "--session"], stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE, text=True) as proc:
        assert json.loads(proc.stdout.readline())["ready"]

        def seek(t, expected):
            request = dict(quality="custom", time=t, output=str(out))
            proc.stdin.write(json.dumps(request) + "\n")
            proc.stdin.flush()
            receipt = json.loads(proc.stdout.readline())
            assert receipt["lightingCache"] == expected, receipt
            return out.read_bytes()

        assert seek(0.1, "disk") == first
        # A full cache hit can skip building the ray-tracing scene. The next
        # frame must still use the HDR pixels hashed for this session.
        sky(blue)
        assert seek(1, "miss") == reference_red
        proc.stdin.close()
        assert proc.wait() == 0

    sky(red)
    assert render(1, "disk") == reference_red
    sky(blue)
    assert render(1, "miss") == reference_blue
    print("A warm session retained its HDRI and new processes detected changes.")
