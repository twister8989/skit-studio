"""Exercise Skit's native movie renderer with a temporary miniature shot."""
from pathlib import Path
import json
import subprocess
import sys
import tempfile

builder = Path(sys.argv[1] if len(sys.argv)>1 else 'skit-build').resolve()
photo = Path(sys.argv[2] if len(sys.argv)>2 else 'skit-photo').resolve()
with tempfile.TemporaryDirectory() as tmp:
    work = Path(tmp)
    commands = work/'take.jsonl'
    commands.write_text('''{"op":"scene","length":2,"ground":false}
{"op":"add","name":"Camera","shape":"camera","pos":[0,1.7,6],"look_at":[0,0.6,0],"fov":37}
{"op":"add","name":"Test","shape":"box","size":1,"color":"#fc592d","steps":[{"bevel":0.07}]}
{"op":"key","object":"Test","time":0,"pos":[-0.7,0.8,0],"turn.y":0}
{"op":"key","object":"Test","time":1,"pos":[0.1,1,0],"turn.y":141}
{"op":"key","object":"Test","time":2,"pos":[0.7,0.6,0],"turn.y":223}
{"op":"spline","object":"Test","channel":"pos"}
{"op":"add","shape":"box","name":"Tide","pos":[0,-0.4,0],"size":[80,0.8,80]}
{"op":"burst","emitter":"Test","plane":0,"from":0.1,"to":1.4,"count":24,"size":0.06}
''')
    scene=work/'take.skit'
    subprocess.run([builder,commands,scene],check=True,capture_output=True)
    shot=dict(camera='Camera',width=121,height=78,feature=True,samples=8,shutterSteps=4,
              exposure=[[0,1],[1,1.5]],irisRadius=0.02,focusTarget='Test',denoise=False,
              materials={'Test':{'patina':'enamel'}},waterObject='Tide',wakeTarget='Test',fps=24,time=.5)
    def argv(s):
        cfg=work/'look.json'
        cfg.write_text(json.dumps(s))
        return [photo,scene,cfg]
    def once(s,out):
        f=work/out
        r=subprocess.run(argv(s)+[f,'custom'],text=True,capture_output=True,check=True)
        assert json.loads(r.stdout)['paths']==s['width']*s['height']*s['samples']
        return f.read_bytes()
    expected=once(shot,'one.png')
    large=dict(shot,filmScale=2)
    r=json.loads(subprocess.check_output(argv(large)+[work/'large.png','custom'],text=True))
    assert [r['width'],r['height'],r['paths']]==[242,156,242*156*8]
    assert (work/'large.png').read_bytes()==once(dict(shot,width=242,height=156),'native.png')
    assert expected==once(dict(shot,refit=False),'rebuild.png')
    assert expected!=once(dict(shot,shutterAngle=0),'instant.png')
    with subprocess.Popen(argv(shot)+['--session'],text=True,stdin=subprocess.PIPE,stdout=subprocess.PIPE) as s:
        assert json.loads(s.stdout.readline())['ready']
        def job(path,**kwargs):
            s.stdin.write(json.dumps(dict(quality='custom',output=str(work/path),**kwargs))+'\n')
            s.stdin.flush()
            return json.loads(s.stdout.readline())
        assert 'error' in job('wrong.png',frames=[0,3])
        assert 'error' in job('wrong.png',time=3)
        assert 'error' in job('wrong-{frame}.png',frames=[47,51])
        assert 'error' in job('wrong-{frame}.png',frames=[1,3],camera='Camera')
        assert not list(work.glob('wrong*.png'))
        r=job('range-{frame}.png',frames=[11,14])
        assert r['frames']==[11,14] and r['paths']==3*121*78*8
        for i in (13,11,12):
            pick=job('pick.png',time=i/24)
            assert pick['reusedPaths']==(121*78*8 if i==13 else 0)
            assert (work/'pick.png').read_bytes()==(work/f'range-{i:04}.png').read_bytes()
        assert expected==(work/'range-0012.png').read_bytes()
        hit=job('darker.png',exposure=0.15)
        assert hit['reused']==8 and hit['reusedPaths']==hit['paths']==121*78*8
        assert once(dict(shot,exposure=0.15),'cold.png')==(work/'darker.png').read_bytes()
        assert expected!=(work/'darker.png').read_bytes()
        assert job('again.png')['reusedPaths']==121*78*8
        assert expected==(work/'again.png').read_bytes()
        s.stdin.close()
        assert s.wait()==0
print('Cinema frame ranges, single frames, shutter, seeking and recovery passed.')
