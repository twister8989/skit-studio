"""CPU exactness for the raw feature-light cache, including material edits."""
from pathlib import Path
from tempfile import TemporaryDirectory
import json
import subprocess
import sys

exe = Path(sys.argv[1] if len(sys.argv)>1 else 'skit-photo').resolve()
objects = [
    dict(id=1, kind='camera', name='Lens', pos=[0,1,6], fov=44),
    dict(id=2, kind='shape', shape='box', name='Body', pos=[-.65,1,0], color='#e0532d'),
    dict(id=3, kind='shape', shape='ball', name='Glass', pos=[.76,1,0], color='#96eeee'),
    dict(id=4, kind='shape', shape='box', name='Floor', pos=[0,-.1,0], size=[16,.2,16], metal=.8, rough=.15),
    dict(id=5, kind='lamp', name='Lamp', pos=[2,3,2], glow=2)]
doc=dict(skit=1,name='Cache regression',next=6,length=3,ground=False,objects=objects)
base=dict(feature=True,camera='Lens',width=113,height=68,samples=12,shutterSteps=3,
          time=.25,adaptive=True,irisRadius=.03,lensFilter=.8,denoise=False,
          materials={'Glass':dict(ior=1.51),'Body':dict(patina='enamel')})
pixels=base['width']*base['height']


def argv(settings, data):
    scene.write_text(json.dumps(data))
    shot.write_text(json.dumps(settings))
    return [exe,scene,shot]


def render(settings, data=doc, mode='custom', bad=False):
    p=subprocess.run([*argv(settings,data),picture,mode],capture_output=True,text=True)
    if bad:
        assert p.returncode,settings
        return
    assert p.returncode==0,p.stderr
    return json.loads(p.stdout),picture.read_bytes()


def check(settings,state,data=doc):
    ref,original=render(settings,data)
    receipt,actual=render(dict(settings,cacheDir=str(work),cacheSlots=1),data)
    assert receipt['lightingCache']==state,receipt
    assert original==actual and receipt['paths']==ref['paths'],receipt
    if state=='partial':
        assert 0<receipt['reusedPixels']<pixels and 0<receipt['reusedPaths']<ref['paths'],receipt
        assert receipt['reused']==0,receipt
    elif state=='disk':
        assert receipt['reusedPixels']==pixels and receipt['reusedPaths']==receipt['paths'],receipt
    else:
        assert receipt['reusedPixels']==receipt['reusedPaths']==0,receipt
    return actual


def batch(settings,data,jobs):
    with subprocess.Popen([*argv(settings,data),'--session'],stdin=subprocess.PIPE,
                          stdout=subprocess.PIPE,text=True) as proc:
        assert json.loads(proc.stdout.readline())['ready']
        result=[]
        for job in jobs:
            out=work/job.get('output','job.png')
            proc.stdin.write(json.dumps(dict(job,output=str(out)))+'\n')
            proc.stdin.flush()
            row=json.loads(proc.stdout.readline())
            assert 'error' not in row,row
            result.append((row,out.read_bytes() if out.is_file() else None))
        proc.stdin.close()
        assert proc.wait()==0
        return result


def edited(n,**fields):
    items=[dict(o) for o in objects]
    items[n].update(fields)
    return dict(doc,objects=items)


with TemporaryDirectory() as tmp:
    work=Path(tmp)
    scene,shot,picture=work/'set.skit',work/'shot.json',work/'still.png'
    first=check(base,'miss')
    assert check(base,'disk')==first
    # Regrading a saved negative can also skip CPU filtering. A different
    # contrast curve, cleanup or spatial filter must resolve the raw plate.
    for fields,expected in [(dict(exposure=.89,bloom=.46),True),
                            (dict(contrast=1.22),False),(dict(filter=0),False),
                            (dict(denoise=True,cleanup=.87),False)]:
        values={**base,**fields}
        record,actual=render(dict(values,cacheDir=str(work),cacheSlots=1))
        assert record['reusedFilter']==expected and record['reusedPixels']==pixels,record
        assert render(values)[1]==actual
    assert check(dict(base,bloom=.24,grain=.007,exposure=.64,contrast=.92,diffusion=.04),'disk')!=first
    edit=dict(base,materials={**base['materials'],'Body':dict(color='#53c4ca',rough=.38,emission=.2)})
    assert check(edit,'partial')!=first
    assert check(base,'partial')==first
    assert check(base,'partial',edited(1,color='#3366ff'))!=first
    assert check(base,'partial')==first
    path=work/'skit-light-0.bin'
    b=bytearray(path.read_bytes())
    b[len(b)//2]^=0x20
    path.write_bytes(b)
    assert check(base,'miss')==first
    path.write_bytes(b[:90])
    check(base,'miss')
    # A slot collision must never return pixels from a different exposure.
    for cfg in [dict(base,materials={'Glass':dict(ior=1.51,color='#ba65de')}),dict(base,skyEnergy=2),
                dict(base,camera=dict(**{'from':[2,2,6]},look_at=[0,1,0],fov=47)),
                dict(base,noise=.01),dict(base,waterObject='Floor'),dict(base,waterObject='Floor',time=.75)]:
        check(cfg,'miss')
    check(base,'miss')
    check(base,'miss',edited(4,glow=4))
    check(base,'miss',edited(1,pos=[-.4,1,.1]))
    assert len(list(work.glob('skit-light-*.bin')))==1
    assert render(dict(base,cacheDir=str(work/'absent')))[0]['lightingCache']=='write_failed'
    for option in [dict(cacheDir=''),dict(cacheSlots=0),dict(cacheSlots=33),dict(cacheDir=True),
                   dict(temporalReuse=1),dict(instances=1),dict(edgeBudget='false'),
                   dict(feature=False,temporalReuse=True)]:
        render({**base,**option},bad=True)

    temporal=dict(base,temporalReuse=True)
    times=[.25,.75,.75,.25]
    jobs=[dict(time=t,quality='custom') for t in times]
    for data,hits in [(doc,['miss','history','print','history']),
                      (edited(1,tracks={'glow':[[0,0,'linear'],[1,1,'linear']]}),['miss','partial','print','partial']),
                      (edited(1,tracks={'pos.x':[[0,-.65,'linear'],[1,-.35,'linear']]}),['miss','miss','print','miss']),
                      (edited(4,tracks={'glow':[[0,1,'linear'],[1,2,'linear']]}),['miss','miss','print','miss'])]:
        for (row,img),t,status in zip(batch(temporal,data,jobs),times,hits):
            assert row['lightingCache']==status,row
            assert img==render(dict(base,time=t),data)[1],row
    for field,expect in [
        (dict(spot=dict(power=[[0,3],[1,4]])), 'miss'),
        (dict(materials={'Body':dict(patina='enamel',amount=[[0,0],[1,1]])}), 'partial'),
        (dict(materials={'Body':dict(emission=1,emissionGain=[[0,0],[1,2]])}), 'partial'),
        (dict(contrast=[[0,.7],[1,1.2]]), 'history'),
        (dict(exposure=[[0,.6],[1,1.2]]), 'history')]:
        cfg={**temporal,**field}
        records=batch(cfg,doc,jobs[:2])
        assert records[1][0]['lightingCache']==expect,records[1][0]
        if expect=='history':
            assert records[1][0]['reusedFilter']==('exposure' in field)
        for t,(record,img) in zip(times,records):
            assert img==render(dict(cfg,temporalReuse=False,time=t))[1],record
    # Equal central poses do not imply equal camera motion while the shutter is open.
    moving=dict(objects[0],id=6,name='Travelling',
                tracks={'pos.x':[[0,-6,'linear'],[1,6,'linear']]})
    two=dict(doc,next=7,objects=objects+[moving])
    pan=dict(temporal,time=.5,shutterAngle=360,fps=6)
    pair=batch(pan,two,[dict(quality='custom',camera=name)
                        for name in ['Lens','Travelling','Lens']])
    assert pair[0][1]==pair[2][1]!=pair[1][1]
    assert all(row['reusedPaths']==0 for row,img in pair)
    assert pair[1][1]==render(dict(pan,camera='Travelling'),two)[1]
    auto=batch(temporal,doc,[dict(quality='auto'),dict(quality='auto',frames=[0,2],columns=2),
                            dict(quality='auto',frames=[0,2],output='range-{frame}.png')])
    assert [r['quality'] for r,_ in auto]==['preview','draft','cinema']
    assert auto[2][0]['reusedPaths']*2==auto[2][0]['paths']
    assert (work/'range-0001.png').read_bytes()==render(dict(base,time=1/24),mode='cinema')[1]
print('Feature reuse, invalidation, cache integrity and automatic quality passed')
