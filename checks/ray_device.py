"""Check feature ray traversal, exact CPU fallback and isolation of cached images."""
import argparse
from io import BytesIO
from itertools import count
import json
import os
import shlex
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory

from PIL import Image, ImageChops, ImageStat

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('photo', nargs='?', type=Path, default=Path('./skit-photo'))
parser.add_argument('--require', choices=['software', 'vulkan'],
                    help='fail unless this Vulkan backend traces the new primary samples')
args = parser.parse_args()
exe = args.photo.resolve()
# Each fixed-budget slice crosses a 65536-ray batch boundary with an odd tail.
base = dict(feature=True, camera='Lens', width=173, height=101, samples=8, shutterSteps=2,
            time=.2, adaptive=False, denoise=False, irisRadius=.018, focusTarget='Panel',
            materials={'Glass': dict(ior=1.52), 'Panel': dict(patina='enamel')})
objects = [
    dict(id=1, kind='camera', name='Lens', pos=[0, .9, 5], fov=40,
         tracks={'pos.y': [[0, .84, 'linear'], [1, 1.24, 'linear']]}),
    dict(id=2, kind='shape', shape='box', name='Panel', pos=[-.7, .77, 0],
         turn=[-12, 23, 0], color='#cf5129',
         tracks={'pos.x': [[0, -1.3, 'linear'], [1, -.41, 'linear']]}),
    dict(id=3, kind='shape', shape='ball', name='Glass', pos=[.88, .78, 0], color='#87e7ed'),
    dict(id=4, kind='shape', shape='box', name='Floor', pos=[0, -.1, 0],
         size=[12, .2, 12], rough=.18, metal=.72),
    dict(id=5, kind='lamp', name='Bulb', pos=[1, 3, 1], glow=2),
]


def catalog(env=None):
    info = json.loads(subprocess.check_output([exe, '--devices'], env=env, timeout=30))
    devices = info.get('rayDevices', ['cpu'])
    assert 'cpu' in devices and len(devices) == len(set(devices)), info
    assert set(devices) <= {'cpu', 'software', 'vulkan'}, info
    return devices


def render(settings, mode='custom', env=None, invalid=False):
    shot.write_text(json.dumps(settings))
    output = work / f'{next(serial)}.png'
    result = subprocess.run([exe, scene, shot, output, mode], env=env, timeout=90,
                            capture_output=True, text=True)
    if invalid:
        assert result.returncode == 1 and 'rayDevice' in result.stderr, result
        assert not output.exists()
        return
    assert result.returncode == 0, result.stderr
    return json.loads(result.stdout), output.read_bytes()


def trace(row, expected):
    assert row['rayDevice'] == expected, row
    rays = row.get('deviceRays', 0)
    fresh = row['paths'] - row.get('reusedPaths', 0)
    if expected in ('software', 'vulkan') and fresh:
        assert row['devicePrimary'] == fresh, row
        assert row['deviceShadows'] >= 0 and rays >= fresh + row['deviceShadows'], row
        assert 'rayFallback' not in row, row
    else:
        assert rays == 0, row


def compare(actual, reference, device):
    if device == 'cpu':
        assert actual == reference, 'CPU fallback changed PNG bytes'
        return
    with Image.open(BytesIO(actual)) as a, Image.open(BytesIO(reference)) as b:
        assert a.size == b.size
        stats = ImageStat.Stat(ImageChops.difference(a.convert('RGB'), b.convert('RGB')))
        # Accommodate last-bit differences at silhouettes and shared edges.
        assert max(stats.mean) < .2 and max(stats.rms) < 2, (stats.mean, stats.rms)


def session(device):
    times = [.2, .85, 1.25, 1.45, .2, .2]
    shot.write_text(json.dumps(dict(base, rayDevice=device, temporalReuse=True)))
    jobs = [dict(time=t, quality='custom', output=str(work / f'job{i}.png'))
            for i, t in enumerate(times)]
    jobs.extend([dict(quality='custom', frames=[30, 32], output=str(work / 'take-{frame}.png')),
                 dict(quality='preview', frames=[30, 32], output=str(work / 'sheet.png'),
                      columns=2, edge=97)])
    rows = subprocess.check_output([exe, scene, shot, '--session'], text=True, timeout=120,
                                   input=''.join(json.dumps(j) + '\n' for j in jobs))
    ready, *frames = map(json.loads, rows.splitlines())
    assert ready['ready'] and len(frames) == len(jobs), rows
    images = [Path(j['output']).read_bytes() for j in jobs[:len(times)]]
    for row in frames[-2:]:
        trace(row, device)
        assert row['paths'] == 2 * row['reusedPaths'], row
    if device != 'cpu':
        # The set stays still through the contact sheet. Only the film changes.
        assert frames[-2]['deviceUploads'] == 1 and frames[-1]['deviceUploads'] == 0
    assert (work / 'take-0030.png').read_bytes() == (work / 'take-0031.png').read_bytes() == images[2]
    assert images[0] != images[1] != images[2] and images[2] == images[3]
    assert images[0] == images[-2] == images[-1]
    for row, state in zip(frames, ['miss', 'miss', 'miss', 'history', 'miss', 'print']):
        assert row['lightingCache'] == state, row
        trace(row, device)
    return images


def cache_test(device, loaded, reference):
    # Same request, same slot, different runtime availability. Cached GPU
    # results cannot supply CPU frames or vice versa, even after a restart.
    settings = dict(base, rayDevice=device, cacheDir=str(work), cacheSlots=1)
    for env, backend, state in [(missing, 'cpu', 'miss'), (None, device, 'miss'),
                                (None, device, 'disk'), (missing, 'cpu', 'miss')]:
        row, image = render(settings, env=env)
        assert row['lightingCache'] == state, row
        trace(row, backend)
        assert image == (reference if backend == 'cpu' else loaded)
        if state == 'disk':
            edit = dict(settings, materials={**base['materials'], 'Panel': dict(color='#3f90ff')})
            changed, partial = render(edit)
            trace(changed, device)
            assert changed['lightingCache'] == 'partial', changed
            assert 0 < changed['reusedPaths'] < changed['paths'], changed
            assert loaded != partial == render(dict(base, rayDevice=device, materials=edit['materials']))[1]


def fault_test(reference):
    # No Vulkan SDK, loader or driver is needed to exercise failure recovery.
    path = work / 'fault'
    path.mkdir()
    source = Path(__file__).resolve().with_name('ray_fault.c')
    subprocess.run([*shlex.split(os.environ.get('CC', 'cc')), '-shared', '-fPIC',
                    '-std=c11', source, '-o', path / 'libskit_vk.so'], check=True)
    fault = dict(os.environ, LD_LIBRARY_PATH=str(path) + os.pathsep + os.getenv('LD_LIBRARY_PATH', ''))
    for request, reason in [('vulkan', 'geometry'), ('software', 'dispatch')]:
        cfg = dict(base, rayDevice=request, cacheDir=str(path), cacheSlots=1)
        row, pixels = render(cfg, env=fault)
        trace(row, 'cpu')
        assert row['rayFallback'] == reason and row['lightingCache'] == 'miss', row
        assert pixels == reference
        # The failed frame must be discarded before saving any filtered RGB.
        row, pixels = render(cfg, env=missing)
        trace(row, 'cpu')
        assert row['lightingCache'] == 'disk' and pixels == reference, row


with TemporaryDirectory() as tmp:
    work = Path(tmp)
    serial = count()
    scene, shot = work / 'scene.skit', work / 'shot.json'
    scene.write_text(json.dumps(dict(skit=1, name='Traversal', next=6, ground=False,
                                     length=2, objects=objects)))
    (work / 'libskit_vk.so').write_text('incomplete optional runtime')
    missing = dict(os.environ, LD_LIBRARY_PATH=str(work) + os.pathsep + os.getenv('LD_LIBRARY_PATH', ''))
    assert catalog(missing) == ['cpu']
    devices = catalog()
    assert not args.require or args.require in devices, (args.require, devices)
    default, original = render(base)
    assert 'rayDevice' not in default and 'deviceRays' not in default
    assert default['paths'] == base['width'] * base['height'] * base['samples']
    for value in [None, 1, False, '', 'unsupported']:
        render(dict(base, rayDevice=value), invalid=True)
    fault_test(original)
    cpu = session('cpu')
    assert original == cpu[0]
    for request in ['cpu', 'auto', 'vulkan', 'software']:
        settings = dict(base, rayDevice=request)
        row, image = render(settings, env=missing)
        trace(row, 'cpu')
        assert image == original
        if request != 'cpu':
            assert row['rayFallback'] == 'unavailable', row
        row, image = render(settings)
        target = 'vulkan' if request == 'auto' else request
        backend = target if target in devices else 'cpu'
        trace(row, backend)
        compare(image, original, backend)
        print(f'{request} -> {backend}, {row.get("deviceRays", 0)} device rays')
        if backend == 'cpu' or request == 'auto':
            continue
        # Glass casts colored shadows on the CPU. An opaque scene can batch sun rays too.
        assert row['deviceShadows'] == 0 and row['deviceRays'] > row['devicePrimary']
        opaque = dict(base, materials={})
        lit, pixels = render(dict(opaque, rayDevice=backend))
        trace(lit, backend)
        assert lit['deviceShadows'] > 0
        compare(pixels, render(opaque)[1], backend)
        for a, b in zip(session(backend), cpu):
            compare(a, b, backend)
        # Simulate a system with the shared object but no working Vulkan ICD.
        bad_icd = str(work / 'absent-driver.json')
        no_driver = dict(os.environ, VK_DRIVER_FILES=bad_icd, VK_ICD_FILENAMES=bad_icd)
        assert catalog(no_driver) == ['cpu']
        fallback, retraced = render(settings, env=no_driver)
        trace(fallback, 'cpu')
        assert retraced == original
        cache_test(backend, image, original)
        for quality, extra in [('preview', {}), ('cinema', {}), ('custom', dict(
                adaptive=True, edgeBudget=True, samples=16, shutterSteps=4))]:
            q = dict(base, width=97, height=71, **extra)
            row, image = render(dict(q, rayDevice=backend), quality)
            trace(row, backend)
            compare(image, render(q, quality)[1], backend)
        for quality, extra in [('draft', {}), ('preview', dict(feature=False)),
                               ('custom', dict(instances=True)), ('custom', dict(refit=False))]:
            q = dict(base, **extra)
            row, image = render(dict(q, rayDevice=backend), quality)
            trace(row, 'off' if quality == 'draft' else 'cpu')
            assert image == render(q, quality)[1]
            if quality != 'draft':
                assert row['rayFallback'] == 'configuration', row
print('Ray device checks passed')
