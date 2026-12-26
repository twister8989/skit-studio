"""Check feature geometry reuse, seek determinism and the optional instance path."""
from io import BytesIO
from pathlib import Path
import json
import subprocess
import sys
import tempfile

from PIL import Image, ImageChops, ImageStat


photo = Path(sys.argv[1] if len(sys.argv) > 1 else 'skit-photo').resolve()
settings = dict(feature=True, width=160, height=96, camera='Lens', samples=4,
                shutterSteps=4, fps=24, denoise=False, adaptive=False)
# Revisit a moving frame from a different direction. Also exercise two
# camera-only exposures once the parent's position track has stopped.
times = [.3, .8, 1.3, 1.6, .3]


def session(work, moments, quality='custom', expected=None, binary=photo, parts=4, prototypes=2, **overrides):
    shot = work / 'shot.json'
    shot.write_text(json.dumps(dict(settings, **overrides)))
    jobs = [dict(quality=quality, time=t, output=str(work / f'{i}.png'))
            for i, t in enumerate(moments)]
    for job in jobs:
        if job['time'] is None:
            del job['time']
    result = subprocess.run(
        [binary, work / 'scene.skit', shot, '--session'],
        input=''.join(json.dumps(job) + '\n' for job in jobs),
        text=True, capture_output=True, check=True, timeout=60)
    ready, *frames = map(json.loads, result.stdout.splitlines())
    assert ready['ready'] and len(frames) == len(jobs), result.stdout
    for row in frames:
        assert 'error' not in row, row
        if expected:
            assert row['geometry'] == expected, row
            assert row['parts'] == parts, row
            assert row['prototypes'] == (prototypes if expected == 'instances' else 0), row
        else:
            assert 'geometry' not in row, row
    return [Path(job['output']).read_bytes() for job in jobs]


def delta(a, b):
    with Image.open(BytesIO(a)) as x, Image.open(BytesIO(b)) as y:
        change = ImageChops.difference(x.convert('RGB'), y.convert('RGB'))
        return max(ImageStat.Stat(change).mean)


with tempfile.TemporaryDirectory() as folder:
    work = Path(folder)
    (work / 'scene.skit').write_text("""{
      "skit":1,"name":"Rig","next":8,"length":2,"ground":false,"objects":[
        {"id":1,"name":"Lens","kind":"camera","pos":[0,0,5],
         "tracks":{"pos.y":[[1,0,"linear"],[2,0.4,"linear"]]}},
        {"id":2,"name":"Mount","kind":"group","scale":[1.1,0.8,1],
         "tracks":{"pos.y":[[0,-0.4,"linear"],[1,0.4,"linear"]]}},
        {"id":3,"name":"Port","kind":"shape","shape":"box","parent":2,
         "pos":[-1.2,0,0],"turn":[10,22,0],"color":"#ef6655"},
        {"id":4,"name":"Starboard","kind":"shape","shape":"box","parent":2,
         "pos":[1.2,0,0],"size":[0.6,0.8,1],"turn":[0,-22,0],"color":"#45aacd"},
        {"id":5,"name":"Center","kind":"shape","shape":"ball","color":"#a2cb46"},
        {"id":6,"name":"Plate","kind":"shape","shape":"box",
         "pos":[0,-1.25,0],"size":[10,0.25,10]},
        {"id":7,"name":"Unused","kind":"shape","shape":"ball","hidden":true}
      ]}""")
    cold = {t: session(work, [t])[0] for t in set(times)}
    warm = session(work, times)
    assert warm == [cold[t] for t in times]
    assert delta(warm[0], warm[1]) > 1 and delta(warm[2], warm[3]) > 1
    shared = session(work, times, expected='instances', instances=True)
    assert shared[0] == shared[-1]
    assert max(map(delta, warm, shared)) < 0.25
    assert session(work, times[:2], refit=False) == session(
        work, times[:2], expected='flat', instances=True, refit=False)
    assert session(work, [.3], 'draft') == session(work, [.3], 'draft', instances=True)

    assert session(work, [None], 'preview', feature=False) == session(
        work, [None], 'preview', instances=True, feature=False)

    # A deformable part must send the entire shot through the flat path.
    path = work / 'scene.skit'
    skin = json.loads(path.read_text())
    skin['objects'][4]['skin'] = [2]
    path.write_text(json.dumps(skin))
    flat = session(work, times)
    assert flat != warm and flat == session(work, times, expected='flat', instances=True)

print('ok feature geometry, seeks, instances, fallback and draft')

if sys.argv[2:3] == ['--bench']:
    # A geometry-heavy workload. CPU seconds include process startup, loading
    # and writing all five frames. Rotate process order each round.
    import resource
    import statistics

    def cpu():
        usage = resource.getrusage(resource.RUSAGE_CHILDREN)
        return usage.ru_utime + usage.ru_stime

    modes = dict(flat={}, instances=dict(instances=True, expected='instances'))
    if len(sys.argv) > 3:
        modes['baseline'] = dict(binary=Path(sys.argv[3]).resolve())
    runs = {key: [] for key in modes}
    with tempfile.TemporaryDirectory() as folder:
        work = Path(folder)
        objects = [
            dict(id=1, name='Lens', kind='camera', pos=[0, 0, 16],
                 tracks={'pos.x': [[1, 0, 'linear'], [2, 2, 'linear']]}),
            dict(id=2, name='Mount', kind='group',
                 tracks={'turn.y': [[0, -22, 'linear'], [1, 22, 'linear']]}),
        ]
        for i in range(240):
            objects.append(dict(id=i+3, name=f'Ball {i}', kind='shape', shape='ball',
                                parent=2, pos=[i%20-9.5, i//20-5.5, 0], size=[.85, .85, .85]))
        scene = dict(skit=1, name='Carousel', next=len(objects)+1, length=2, ground=False, objects=objects)
        (work / 'scene.skit').write_text(json.dumps(scene))
        order = list(modes)
        for _ in range(3):
            outputs = {}
            for key in order:
                before = cpu()
                outputs[key] = session(work, times, parts=240, prototypes=1, **modes[key])
                runs[key].append(round(cpu() - before, 4))
            order = order[1:] + order[:1]
            if 'baseline' in outputs:
                assert outputs['flat'] == outputs['baseline']
            assert max(map(delta, outputs['flat'], outputs['instances'])) < 0.25
    for key, values in runs.items():
        print(key, 'process CPU seconds', values, 'median', statistics.median(values))
