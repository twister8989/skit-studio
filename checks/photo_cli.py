"""Exercise one-shot, batch, session and MCP rendering on a small public Skit scene."""
import json
from pathlib import Path
import subprocess
import sys
import tempfile

EXE = Path(sys.argv[1] if len(sys.argv) > 1 else 'skit-photo').resolve()
ROOT = Path(__file__).resolve().parent.parent


def check(folder):
    scene=ROOT/'examples/robot-1.skit'
    shot=folder/'shot.json'
    shot.write_text(json.dumps(dict(width=128,height=80,samples=32,depth=5,denoise=False,
                                    materials={'Desk':{'kind':'wood','rough':.32}})))
    def run(*args):
        return subprocess.run([EXE,scene,*args],cwd=folder,stdout=subprocess.PIPE,check=True).stdout

    run(shot,'--pack','tiny.json')
    outputs=[json.loads(line) for line in run('tiny.json','--compare','a').splitlines()]
    assert [m['quality'] for m in outputs]==['draft','preview','cinema']
    assert [m['reused'] for m in outputs]==[0,0,4]
    trace=outputs[2]
    assert trace['reusedPaths']==128*80*4 and 128*80*16 <= trace['paths'] < 128*80*32
    assert json.loads(run(shot,'fresh.png','cinema'))['paths']==trace['paths']
    assert (folder/'fresh.png').read_bytes()==(folder/'a-cinema.png').read_bytes()
    assert json.loads(run(shot,'export.png'))['quality']=='cinema'
    adjusted = dict(exposure=.62,bloom=.12,grain=.007)
    (folder/'adjusted.json').write_text(json.dumps(dict(json.loads(shot.read_text()), **adjusted)))
    run('adjusted.json','adjusted.png','cinema')
    assert (folder/'adjusted.png').read_bytes() != (folder/'fresh.png').read_bytes()
    exact=folder/'exact.json'
    exact.write_text(json.dumps(dict(json.loads(shot.read_text()), adaptive=False)))
    assert json.loads(run(exact,'exact.png','cinema'))['paths']==128*80*32
    assert json.loads(run(shot,'custom.png','custom'))['paths']==128*80*32
    assert (folder/'custom.png').read_bytes()==(folder/'exact.png').read_bytes()

    for protocol in ['--session','--mcp']:
        with subprocess.Popen([EXE,scene,'tiny.json',protocol],cwd=folder,
                              stdin=subprocess.PIPE,stdout=subprocess.PIPE) as p:
            def send(data):
                p.stdin.write(json.dumps(data,separators=(',',':')).encode()+b'\n')
                p.stdin.flush()
            def call(method,**params):
                send(dict(jsonrpc='2.0',id=3,method=method,params=params))
                result=json.loads(p.stdout.readline())
                assert result['id']==3 and 'result' in result, result
                return result['result']
            def job(**params):
                if protocol=='--session':
                    send(params)
                    return json.loads(p.stdout.readline())
                response=call('tools/call',name='render',arguments=params)
                assert len(response['content'])==1
                text=response['content'][0]['text']
                return {'error':text} if response['isError'] else json.loads(text)

            if protocol=='--session':
                assert json.loads(p.stdout.readline())['ready']
            else:
                result=call('initialize',protocolVersion='2025-06-18',capabilities={})
                assert result['serverInfo']['name']=='skit-photo'
                send(dict(jsonrpc='2.0',method='notifications/initialized'))
                assert call('tools/list')['tools'][0]['name']=='render'
            assert 'error' in job(quality='typo',output='z.png')
            assert 'error' in job(quality='draft',output='scene.skit')
            assert 'error' in job(quality='preview',time=1,output='z.png')
            assert 'error' in job(quality='draft',camera='_no_camera_',output='z.png')
            assert not (folder/'z.png').exists()
            review=job(output='a.png')
            assert review['quality']=='preview' and review['reused']==0
            assert job(quality='preview',output='b.png')['reused']==4
            assert (folder/'a.png').read_bytes()==(folder/'b.png').read_bytes()
            assert job(quality='preview',camera='front',output='c.png')['reused']==0
            assert (folder/'a.png').read_bytes()!=(folder/'c.png').read_bytes()
            assert job(quality='draft',output='d.png')['reused']==0
            assert job(quality='cinema',camera='front',output='e.png')['reused']==4
            assert job(quality='cinema',output='f.png')['reused']==0
            assert (folder/'fresh.png').read_bytes()==(folder/'f.png').read_bytes()
            graded = job(quality='cinema',output='print.png',**adjusted)
            assert graded['reusedPaths'] == graded['paths'] == trace['paths']
            assert (folder/'print.png').read_bytes() == (folder/'adjusted.png').read_bytes()
            for bad in [dict(grain=-.1),dict(exposure="bad"),dict(bloom=True),dict(quality='draft',bloom=.1)]:
                assert 'error' in job(output='wrong.png',**bad)
            assert not (folder/'wrong.png').exists()
            # Reset to the original finish. A camera change below must clear the clean image.
            back=job(quality='cinema',output='again.png')
            assert back['reusedPaths']==trace['paths']
            assert (folder/'again.png').read_bytes()==(folder/'fresh.png').read_bytes()
            pair=['front','three_quarter']
            assert 'error' in job(cameras=pair,output='pair.png')
            assert 'error' in job(cameras=pair,camera='front',output='pair-{n}.png')
            assert 'error' in job(cameras=['front','_unknown_'],output='invalid-{n}.png')
            assert not (folder/'invalid-1.png').exists()
            result=job(cameras=pair,output='pair-{n}.png')
            assert result['quality']=='preview' and result['outputs']==['pair-1.png','pair-2.png']
            assert (folder/'pair-1.png').read_bytes()==(folder/'c.png').read_bytes()
            assert job(camera=pair[1],output='last.png')['reused']==4
            assert (folder/'pair-2.png').read_bytes()==(folder/'last.png').read_bytes()
            p.stdin.close()
            assert p.wait(timeout=8)==0


if __name__=='__main__':
    with tempfile.TemporaryDirectory(dir=ROOT/'.blood') as temporary:
        check(Path(temporary))
    print('Photo presets, compatibility, palette parity, refinement, sessions, camera changes and MCP passed.')
