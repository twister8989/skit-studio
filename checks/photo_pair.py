"""Compare two fresh Photo MCP renders, concurrent jobs and one camera batch."""
import argparse
from concurrent.futures import ThreadPoolExecutor
import json
from pathlib import Path
import statistics
import subprocess
import time


def measure(exe, scene, shot, folder, cameras, quality, repeats):
    folder.mkdir(parents=True, exist_ok=False)
    paths = [folder / f"view-{i}.png" for i in (1, 2)]
    jobs = [dict(camera=camera, output=str(path)) for path, camera in zip(paths, cameras)]
    pair = dict(cameras=cameras, output=str(folder / "view-{n}.png"))
    if quality != "preview":
        for args in jobs + [pair]:
            args["quality"] = quality

    def wire(**message):
        return json.dumps(dict(jsonrpc="2.0", **message), separators=(",", ":")).encode() + b"\n"

    init = wire(id=1, method="initialize",
                params=dict(protocolVersion="2025-06-18", capabilities={},
                            clientInfo=dict(name="pair-check", version="1")))
    init += wire(method="notifications/initialized")

    def render(args):
        request = wire(id=2, method="tools/call", params=dict(name="render", arguments=args))
        p = subprocess.run([exe, scene, shot, "--mcp"], input=init+request, stdout=subprocess.PIPE, check=True)
        handshake, reply = p.stdout.splitlines(keepends=True)
        assert json.loads(handshake)["result"]["serverInfo"]["name"] == "skit-photo"
        result = json.loads(reply)["result"]
        assert not result.get("isError"), result
        receipt = json.loads(result["content"][0]["text"])
        assert receipt["quality"] == quality
        if "cameras" in args:
            assert receipt["outputs"] == list(map(str, paths))
        return request, reply

    methods = ["sequential", "concurrent", "batch"]
    results = {method: dict(seconds=[], tool_bytes=[]) for method in methods}
    reference = None
    for i in range(repeats):
        for method in methods[i % 3:] + methods[:i % 3]:
            # An empty output directory per trial guards against stale files.
            if reference is not None:
                for path in paths:
                    path.unlink()
            start = time.perf_counter()
            if method == "batch":
                messages = [render(pair)]
            elif method == "concurrent":
                with ThreadPoolExecutor(2) as pool:
                    messages = list(pool.map(render, jobs))
            else:
                messages = list(map(render, jobs))
            elapsed = time.perf_counter() - start
            pixels = [path.read_bytes() for path in paths]
            if reference is None:
                reference = pixels
            assert pixels == reference, f"Differing PNGs in {method}"
            record = results[method]
            record["seconds"].append(elapsed)
            record["tool_bytes"].append(sum(len(q) + len(r) for q, r in messages))
            print(method, elapsed, record["tool_bytes"][-1], flush=True)

    for record in results.values():
        record["median_seconds"] = statistics.median(record["seconds"])
    (folder/"results.json").write_text(json.dumps(results, indent=2)+"\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scene", type=Path)
    parser.add_argument("shot", type=Path)
    parser.add_argument("cameras", nargs=2)
    parser.add_argument("--exe", type=Path, default=Path("./skit-photo"))
    parser.add_argument("--out", type=Path, default=Path("pair"), help="New directory for measured files")
    parser.add_argument("--quality", choices=("draft", "preview", "cinema"), default="preview")
    parser.add_argument("--repeats", type=int, default=3)
    args = parser.parse_args()
    if args.repeats < 1:
        parser.error("use a positive repeat count")
    measure(args.exe.resolve(), args.scene, args.shot, args.out, args.cameras, args.quality, args.repeats)
