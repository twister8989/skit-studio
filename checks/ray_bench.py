"""Measure fresh feature frames on CPU and a required Vulkan device."""
import argparse
import json
import math
from pathlib import Path
from statistics import median
import subprocess
from tempfile import TemporaryDirectory
from time import perf_counter

from PIL import Image, ImageChops, ImageStat

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('photo', type=Path)
parser.add_argument('scene', type=Path)
parser.add_argument('shot', type=Path)
parser.add_argument('--frame', type=int, default=0, help='first frame index')
parser.add_argument('--count', type=int, default=3, help='consecutive frames including first')
parser.add_argument('--runs', type=int, default=2, help='paired runs in alternating order')
parser.add_argument('--software', action='store_true', help='require a software Vulkan driver instead of a GPU')
args = parser.parse_args()
if args.frame < 0 or args.count < 2 or args.runs < 2:
    parser.error('choose a nonnegative starting frame and at least two frames and two paired runs')
backend = 'software' if args.software else 'vulkan'
exe = args.photo.resolve()
shot = json.loads(args.shot.read_text())
fps = float(shot.get('fps', 24))
if not 1 <= fps <= 1000 or not shot.get('feature') or shot.get('instances') or not shot.get('refit', True):
    parser.error('use a feature shot with fps 1–1000, refit enabled and instances off')
shot.pop('cacheDir', None)
shot.pop('cacheSlots', None)
shot.update(temporalReuse=False, denoiseDevice='cpu')
devices = json.loads(subprocess.check_output([exe, '--devices'])).get('rayDevices', [])
if backend not in devices:
    parser.error(f'{backend} ray traversal unavailable, detected {devices}')
frames = range(args.frame, args.frame + args.count)


def measure(folder, device):
    settings = folder / 'settings.json'
    settings.write_text(json.dumps(dict(shot, rayDevice=device)))
    requests = [json.dumps(dict(quality='custom', time=i/fps, output=str(folder / f'{device}-{i}.png')))
                for i in frames]
    rows = []
    start = perf_counter()
    with subprocess.Popen([exe, args.scene, settings, '--session'], text=True,
                          stdin=subprocess.PIPE, stdout=subprocess.PIPE) as process:
        if not json.loads(process.stdout.readline() or '{}').get('ready'):
            raise SystemExit(f'{device} renderer did not start')
        ready = perf_counter()
        for request in requests:
            process.stdin.write(request + '\n')
            process.stdin.flush()
            line = process.stdout.readline()
            end = perf_counter()
            if not rows:
                first = end
            row = json.loads(line or '{}')
            if row.get('rayDevice') != device or row.get('reusedPaths') != 0 or not row.get('paths'):
                raise SystemExit(f'expected a fresh {device} frame, got {row}')
            if device != 'cpu' and row.get('devicePrimary') != row['paths']:
                raise SystemExit(f'incomplete primary ray dispatch, got {row}')
            rows.append(row)
        process.stdin.close()
        if process.wait():
            raise SystemExit(f'{device} render process failed')
    return dict(startup=ready-start, first=first-ready, cold=first-start,
                following=(end-first)/(len(rows)-1), total=end-start,
                paths=sum(r['paths'] for r in rows),
                deviceRays=sum(r.get('deviceRays', 0) for r in rows))


times = {'cpu': [], backend: []}
absolute = squares = channels = peak = exact = 0
for run in range(args.runs):
    with TemporaryDirectory() as temp:
        work = Path(temp)
        for device in (['cpu', backend] if run % 2 == 0 else [backend, 'cpu']):
            times[device].append(measure(work, device))
        # Decoding and image comparisons stay outside the timing region.
        for i in frames:
            with Image.open(work / f'cpu-{i}.png') as a, Image.open(work / f'{backend}-{i}.png') as b:
                if a.size != b.size:
                    raise SystemExit(f'frame {i} dimensions differ')
                diff = ImageChops.difference(a.convert('RGB'), b.convert('RGB'))
                stats = ImageStat.Stat(diff)
                absolute += sum(stats.sum)
                squares += sum(stats.sum2)
                channels += sum(stats.count)
                peak = max(peak, *(hi for lo, hi in stats.extrema))
                exact += int(not diff.getbbox())
                size = a.size

summary = {d: {k: median(row[k] for row in rows) for k in rows[0]} for d, rows in times.items()}
speedup = {k: round(summary['cpu'][k]/summary[backend][k], 3) for k in ('cold', 'following', 'total')}
for row in summary.values():
    for key in row:
        row[key] = round(row[key], 6)
quality = dict(exactFrames=exact, compared=args.count*args.runs, peak=peak,
               rgbMAE=round(absolute/channels, 6), rgbRMSE=round(math.sqrt(squares/channels), 6),
               psnrDb=round(10*math.log10(255**2*channels/squares), 3) if squares else None)
print(json.dumps(dict(frames=[frames.start, frames.stop], fps=fps, size=size, runs=args.runs,
                      secondsAndCountsMedian=summary, speedup=speedup, quality=quality),
                 separators=(',', ':'), allow_nan=False))
