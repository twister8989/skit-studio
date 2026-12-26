"""Run python3 checks/sheets.py ./skit-photo with Pillow installed."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile

from PIL import Image

photo = Path(sys.argv[1] if len(sys.argv) > 1 else 'skit-photo').resolve()
scene = dict(skit=1, length=2, ground=False, objects=[
    dict(id=1, name='Lens', kind='camera', pos=[0, 0, 4]),
    dict(id=2, name='Box', kind='shape', shape='box', color='#ef5028',
         tracks={'pos.x': [[0, -1, 'linear'], [1, 1, 'linear']]}),
])


def session(work, width, height, jobs):
    shot = dict(feature=True, camera='Lens', width=width, height=height, fps=24,
                samples=2, shutterSteps=1, adaptive=False, denoise=False)
    (work/'test.skit').write_text(json.dumps(scene))
    (work/'shot.json').write_text(json.dumps(shot))
    run = subprocess.run([photo, 'test.skit', 'shot.json', '--session'], cwd=work,
                         input=''.join(json.dumps(j)+'\n' for j in jobs), text=True,
                         stdout=subprocess.PIPE, timeout=60, check=True)
    ready, *answers = map(json.loads, run.stdout.splitlines())
    assert ready['ready'] and len(answers) == len(jobs), run.stdout
    return answers


with tempfile.TemporaryDirectory() as tmp:
    work = Path(tmp)
    for quality, start, stop, stride in [('custom', 0, 12, 3), ('draft', 1, 14, 5)]:
        indices = range(start, stop, stride)
        batch = dict(quality=quality, frames=[start, stop], stride=stride)
        name = f'{quality}.png'
        jobs = [dict(batch, output=quality+'-{frame}.png'), dict(batch, output=name, columns=2)]
        if quality == 'draft':
            jobs[1]['edge'] = 800
        jobs += [dict(quality=quality, time=i/24, output=f'pick-{i}.png') for i in indices]
        before = set(work.glob('*.png'))
        answers = session(work, 128, 80, jobs)
        assert all('error' not in r for r in answers), answers
        paths = 0 if quality == 'draft' else len(indices)*128*80*2
        assert all(r['paths'] == paths for r in answers[:2]), answers
        expected = {work/f'{quality}-{i:04}.png' for i in indices} | {work/name}
        expected.update(work/f'pick-{i}.png' for i in indices)
        assert set(work.glob('*.png')) == before | expected
        with Image.open(work/name) as sheet:
            assert sheet.size == (256, 160)
            pixels = set()
            for slot, i in enumerate(indices):
                x, y = slot % 2 * 128, slot // 2 * 80
                tile = sheet.crop((x, y, x+128, y+80)).tobytes()
                with Image.open(work/f'{quality}-{i:04}.png') as frame, Image.open(work/f'pick-{i}.png') as pick:
                    assert tile == frame.tobytes() == pick.tobytes(), (quality, i)
                pixels.add(tile)
            assert len(pixels) == len(indices)
            if len(indices) == 3:
                assert not any(sheet.crop((128, 80, 256, 160)).convert('RGB').tobytes())

    base = dict(quality='draft', frames=[0, 1], columns=1, output='bad.png')
    bad = [dict(base, **{key: value}) for key, values in [
        ('stride', [0, -1, 1.5, None]), ('columns', [0, 9, 1.5, None]),
        ('edge', [63, 801, 64.5, None]), ('frames', [[], [1], [-1, 2], [0, 0], [0, 37], [0, 50]])
    ] for value in values]
    bad += [dict(output='bad.png', **{key: n}) for key, n in [('stride', 2), ('columns', 2), ('edge', 128)]]
    bad += [dict(frames=[0, 2], output='bad-{frame}.png', edge=128),
            dict(frames=[0, 2], columns=2), dict(base, time=0)]
    good = [dict(base, output='cap.png'), dict(base, output='limit.png', columns=8, frames=[0, 36], edge=64),
            dict(quality='draft', output='recovered.png', time=0)]
    before = set(work.glob('*.png'))
    answers = session(work, 256, 512, bad+good)
    for request, answer in zip(bad, answers):
        assert answer.get('error'), (request, answer)
    assert all('error' not in a for a in answers[len(bad):]), answers
    assert set(work.glob('*.png')) - before == {work/j['output'] for j in good}
    for job, size in zip(good, [(192, 384), (256, 320), (256, 512)]):
        with Image.open(work/job['output']) as im:
            assert im.size == size, (job, im.size)
print('Sheet pixels, stride, cap, blank cells, limits and session recovery passed.')
