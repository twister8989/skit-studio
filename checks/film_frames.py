"""Time Second Wind's 720p render pipeline without writing files or encoding video.
    python3 checks/film_frames.py ../before ./skit-mcp --frames 16
    python3 checks/film_frames.py ./skit-mcp --frames 240 --reference-dir ../frames
"""
import argparse
import base64
import hashlib
import json
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from subprocess import PIPE, Popen
from time import perf_counter

from render_flow import image, request

FILM = Path(__file__).resolve().parents[1] / 'examples' / 'second-wind.skit'


def render(binary, frames):
    pending = set()
    hashes = {}
    with Popen([binary.resolve()], stdin=PIPE, stdout=PIPE) as p:
        def send(i, tool, **args):
            p.stdin.write(request(i, tool, **args))
            p.stdin.flush()
            pending.add(i)

        def receive():
            reply = json.loads(p.stdout.readline())
            if 'error' in reply or reply['result'].get('isError'):
                raise RuntimeError(str(reply)[:300])
            i = reply['id']
            pending.remove(i)  # replies may arrive out of order
            if i != -1:
                png = base64.b64decode(image(reply), validate=True)
                if not png.startswith(b'\x89PNG\r\n\x1a\n'):
                    raise ValueError(f'Invalid PNG at frame {i}')
                hashes[i] = hashlib.sha256(png).digest()

        try:
            send(-1, 'file', action='load', path=str(FILM))
            receive()
            for i in frames:
                send(i, 'look', camera='Lens', time=i / 24, width=1280, height=720)
                if len(pending) == 2:
                    receive()
            while pending:
                receive()
            p.stdin.close()
            if p.wait(timeout=10):
                raise RuntimeError(f'{binary} exited with status {p.returncode}')
        finally:
            if p.poll() is None:
                p.kill()
    return hashes


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('binary', type=Path, nargs='+')
    parser.add_argument('--frames', type=int, default=16, help='Sample 1–240 frames across the film')
    parser.add_argument('--reference-dir', type=Path, help='Original PNG frames named 0000.png to 0239.png')
    args = parser.parse_args()
    if not 1 <= args.frames <= 240:
        parser.error('--frames must be between 1 and 240')
    frames = [round(i * 239 / max(1, args.frames - 1)) for i in range(args.frames)]
    expected = None
    if args.reference_dir:
        expected = {i: hashlib.sha256((args.reference_dir / f'{i:04}.png').read_bytes()).digest()
                    for i in frames}
    for binary in args.binary:
        start = perf_counter()
        with ThreadPoolExecutor(2) as pool:
            jobs = [pool.submit(render, binary, frames[i::2]) for i in range(2)]
            actual = {i: digest for job in jobs for i, digest in job.result().items()}
        elapsed = perf_counter() - start
        print(f'{binary}  {len(actual)} frames  {elapsed:.3f} s  {len(actual) / elapsed:.2f} fps', flush=True)
        if expected is None:
            expected = actual
        else:
            mismatches = [i for i in frames if expected[i] != actual[i]]
            if mismatches:
                raise AssertionError(f'PNG mismatch at frames {mismatches}')
            print(f'All {len(frames)} PNGs match the reference.', flush=True)
