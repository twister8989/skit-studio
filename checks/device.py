"""Smoke test the native denoiser selector, CPU parity and driver failures."""
import argparse
import json
import os
from pathlib import Path
import subprocess
import tempfile

parser = argparse.ArgumentParser(description=__doc__)
parser.add_argument('photo', nargs='?', type=Path, default=Path('./skit-photo'))
parser.add_argument('--require', choices=['cuda','hip','sycl'], help='fail if this GPU did not filter the test image')
args=parser.parse_args()
exe=args.photo.resolve()
with tempfile.TemporaryDirectory() as directory:
    work = Path(directory)
    doc, cfg, out = work/'mini.skit', work/'shot.json', work/'shot.png'
    doc.write_text(json.dumps(dict(skit=1,name='Box',next=3,length=2,ground=False,objects=[
        dict(id=1,name='Object',kind='shape',shape='box',size=[1,1,1]),
        dict(id=2,name='Lens',kind='camera',pos=[0,0,3],fov=50)])))
    shot = dict(feature=True,denoise=True,samples=4,width=180,height=100,camera='Lens',time=.1)

    def devices(env=None):
        data=json.loads(subprocess.check_output([exe,'--devices'],env=env))
        assert data['renderer']=='cpu' and data['default']=='cpu'
        ids=data['oidn']
        assert len(ids)==len(set(ids)) and set(ids)<={'cpu','cuda','hip','sycl'}
        return ids

    def once(s,quality='custom',env=None):
        cfg.write_text(json.dumps(s))
        rec=json.loads(subprocess.check_output([exe,doc,cfg,out,quality],env=env))
        return rec,out.read_bytes()

    ids=devices()
    baseline,expected=once(shot)
    assert 'denoiseDevice' not in baseline
    ref,cpu=once(dict(shot,denoiseDevice='cpu'))
    assert cpu==expected and ref['denoiseDevice'] in ('cpu','guided')
    if 'cpu' in ids: assert ref['denoiseDevice']=='cpu'
    for device in ['auto','cuda','sycl','hip']:
        r,data=once(dict(shot,denoiseDevice=device))
        actual=r['denoiseDevice']
        if device!='auto' and device not in ids:
            assert actual==ref['denoiseDevice']
        if actual==ref['denoiseDevice']:
            assert data==expected
        else:
            assert actual in ids and actual in ('cuda','hip','sycl')
            assert device=='auto' or actual==device
        print(f'{device} -> {actual}')
        if device==args.require:
            assert actual==device, f'{device} required, got {actual}'
    for override,q in [({},'draft'),({'denoise':False},'custom'),({'cleanup':0},'custom')]:
        s={**shot,'denoiseDevice':'auto',**override}
        assert once(s,q)[0]['denoiseDevice']=='off'
    cfg.write_text(json.dumps(dict(shot,denoiseDevice='bad')))
    p=subprocess.run([exe,doc,cfg,out,'custom'],capture_output=True,text=True)
    assert p.returncode==1 and 'denoiseDevice' in p.stderr
    cfg.write_text(json.dumps(dict(shot,denoiseDevice='cpu')))
    jobs=[dict(quality='custom',output=str(work/'one.png')),
          dict(quality='custom',output=str(work/'range-{frame}.png'),frames=[1,3]),
          dict(quality='preview',output=str(work/'overview.png'),frames=[1,3],columns=2,edge=96)]
    lines=''.join(json.dumps(job)+'\n' for job in jobs)
    r=subprocess.run([exe,doc,cfg,'--session'],text=True,capture_output=True,input=lines,check=True)
    records=list(map(json.loads,r.stdout.splitlines()))
    assert records[0]['ready'] and len(records)==4
    assert all(row['denoiseDevice']==ref['denoiseDevice'] for row in records[1:]),records
    # Deliberately shadow the optional shared object for this test process.
    (work/'libOpenImageDenoise.so.2').write_text('incomplete library')
    env=dict(os.environ,LD_LIBRARY_PATH=str(work)+os.pathsep+os.environ.get('LD_LIBRARY_PATH',''))
    assert not devices(env)
    guided,im=once(dict(shot,denoiseDevice='auto'),env=env)
    assert guided['denoiseDevice']=='guided' and im.startswith(b'\x89PNG')
    assert once(dict(shot,denoiseDevice='hip'),env=env)[1]==im
    print('CPU parity, option validation, receipts and missing-runtime fallback passed.')
