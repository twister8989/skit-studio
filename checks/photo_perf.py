"""Compare the three still presets on a saved shot. Run from the shot's assets directory."""
import argparse
import json
import statistics
import subprocess
import time
from pathlib import Path


def run(exe, scene, shot, folder):
    folder.mkdir(exist_ok=True, parents=True)
    settings = json.loads(shot.read_text())
    assert not settings.get("fullSize"), "use a shot without fullSize for the preset comparison"
    width, height = settings.get("width",640), settings.get("height",settings.get("width",640)*.625)
    factor = min(1,800/max(width,height))
    width,height = (max(64,int(n*factor+.5)) for n in (width,height))
    equal = folder/'control.json'
    equal.write_text(json.dumps(dict(settings,fullSize=True,width=width,height=height),separators=(',',':')))
    result = dict(modes=[], same_width=width, same_height=height)
    out = folder/'results.json'

    def record():
        out.write_text(json.dumps(result,indent=2)+'\n')

    def cold(mode, profile, path, repeats):
        durations = []
        for _ in range(repeats):
            start = time.perf_counter()
            r = subprocess.run([exe,scene,profile,path,mode.lower()],check=True, stdout=subprocess.PIPE)
            durations.append(time.perf_counter()-start)
            report = json.loads(r.stdout)
            assert report['quality']==mode.lower() and path.stat().st_size == report['bytes']
            assert report['reused']==0
        print(mode,profile.name,durations,flush=True)
        return report,durations

    # A new process per invocation. Include loading the scene, tracing, PNG and teardown.
    for name in ['Draft','Preview','Cinema']:
        receipt,values=cold(name,shot,folder/(name+'.png'),1 if name=='Cinema' else 3)
        info={k:receipt[k] for k in ['width','height','samples','depth','bytes','paths']}
        info['mean_paths']=info['paths']/(info['width']*info['height'])
        result['modes'].append(dict(info,name=name,seconds=statistics.median(values),trials=values))
        record()
    for m in result['modes']:
        name=m['name']
        # If the preset already used the control resolution, reuse the recorded timing.
        if (m['width'],m['height'])==(width,height):
            values=m['trials']
            (folder/('control-'+name+'.png')).write_bytes((folder/(name+'.png')).read_bytes())
        else:
            receipt,values=cold(name,equal,folder/('control-'+name+'.png'),1 if name=='Cinema' else 3)
            assert (receipt['width'],receipt['height'])==(width,height)
        m.update(same_seconds=statistics.median(values),same_trials=values)
        record()

    # Keep the raw Preview samples. The resulting Cinema PNG must match the independent one.
    start = time.perf_counter()
    with subprocess.Popen([exe,scene,equal,'--session'],stdin=subprocess.PIPE,stdout=subprocess.PIPE) as p:
        assert json.loads(p.stdout.readline())['ready']
        result['open_seconds']=time.perf_counter()-start
        sequence=[]
        for name in ['Draft']*3+['Preview','Cinema']:
            output=folder/('session-'+name+'.png')
            call=json.dumps(dict(quality=name.lower(),output=str(output)),separators=(',',':')).encode()+b'\n'
            start=time.perf_counter()
            p.stdin.write(call)
            p.stdin.flush()
            reply=p.stdout.readline()
            elapsed=time.perf_counter()-start
            receipt=json.loads(reply)
            assert receipt['reused']==(4 if name=='Cinema' else 0)
            assert output.read_bytes()==(folder/('control-'+name+'.png')).read_bytes()
            sequence.append(dict(seconds=elapsed,mode=name,reused=receipt['reused'],
                                 paths=receipt['paths'],reusedPaths=receipt['reusedPaths'],request_bytes=len(call),reply_bytes=len(reply)))
            print('session',sequence[-1],flush=True)
        p.stdin.close()
        assert p.wait()==0
    result['session']=sequence
    record()


if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('scene',type=Path)
    parser.add_argument('shot',type=Path)
    parser.add_argument('--exe',type=Path,default=Path('./skit-photo'))
    parser.add_argument('--out',type=Path,default=Path('comparison'))
    args=parser.parse_args()
    run(args.exe.resolve(),args.scene,args.shot,args.out)
