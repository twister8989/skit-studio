"""Time two Skit Photo builds and require identical PNGs. Run where the shot resolves its assets."""
import argparse
import json
import statistics
import subprocess
import time
from pathlib import Path


def compare(scene, shot, before, after, out, repeats):
    if repeats < 1:
        raise ValueError("specify one or more trials")
    out.mkdir(parents=True, exist_ok=False)
    result = {}
    # Every call starts in a new process with no warm accumulation or denoised image.
    for mode in ("draft", "preview", "cinema"):
        times = {"before": [], "after": []}
        reference = None
        for trial in range(repeats):
            order = [("before", before), ("after", after)]
            if trial % 2:
                order.reverse()
            for name, exe in order:
                dest = out / f"{mode}-{name}-{trial+1}.png"
                start = time.perf_counter()
                raw = subprocess.check_output([exe, scene, shot, dest, mode])
                times[name].append(time.perf_counter() - start)
                receipt = json.loads(raw)
                settings = {k: receipt[k] for k in ("quality", "width", "height", "depth", "samples", "paths")}
                if receipt["reusedPaths"] or receipt["quality"] != mode:
                    raise ValueError(f"unexpected render mode or reuse in {dest}")
                if reference is None:
                    reference = settings, dest.read_bytes()
                elif reference != (settings, dest.read_bytes()):
                    raise ValueError(f"settings, path count or PNG differ for {dest}")
        medians = {key: statistics.median(values) for key, values in times.items()}
        result[mode] = dict(settings=settings, seconds=times, median_seconds=medians,
                            speedup=medians["before"] / medians["after"])
        print(mode, json.dumps(result[mode]), flush=True)
    (out / "comparison.json").write_text(json.dumps(result, indent=2) + "\n")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("scene", type=Path)
    parser.add_argument("shot", type=Path)
    parser.add_argument("--before", type=Path, required=True)
    parser.add_argument("--after", type=Path, default=Path("./skit-photo"))
    parser.add_argument("--out", type=Path, required=True)
    parser.add_argument("--repeats", type=int, default=3)
    args = parser.parse_args()
    compare(args.scene, args.shot, args.before.resolve(), args.after.resolve(), args.out, args.repeats)
