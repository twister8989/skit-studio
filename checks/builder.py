"""Black-box tests for the native JSONL client. Run from the repository root."""
from pathlib import Path
import json
import subprocess
import sys
import tempfile

root = Path(__file__).resolve().parents[1]
exe = Path(sys.argv[1] if len(sys.argv)>1 else 'skit-build').resolve()
with tempfile.TemporaryDirectory(dir=root/'.blood') as tmp:
    folder = Path(tmp)
    def run(*args,ok=True):
        r = subprocess.run([exe,*args], cwd=folder, capture_output=True)
        assert (r.returncode == 0) == ok, r.stderr[:250]
        return json.loads(r.stdout) if ok else r.stderr
    src = folder/'source.jsonl'
    src.write_text('{"op":"add","shape":"group","name":"Studio"}\n'
                   '[{"op":"add","part":"Mug","parent":"Studio","name":"Teal"}]\n'
                   '{"commands":[{"op":"edit","object":"Teal","pos":[0,1,0]}],"compact":true}\n')
    result = run(src,'scene.skit','--library',root/'library','--expand','out.jsonl')
    assert result['objects'] > 2 and result['batches'] == 3
    run('out.jsonl','round.skit')
    original = (folder/'scene.skit').read_bytes()
    assert original == (folder/'round.skit').read_bytes()
    info=run('--inspect','scene.skit')
    assert info['objects']==result['objects']
    assert info==run('--inspect','scene.skit','{}')
    batch=run('--inspect','scene.skit','[{"time":0},{"objects":["Teal"],"fields":["name","world"]}]')
    assert batch[0]==info and batch[1]['rows'][0][1:]==['Teal',[0,1,0]]
    assert run('--inspect','scene.skit','{"limit":1}')['next']==1
    for query in ('', '[]', 'null', '{"since":1}', '{"fields":["bad"]}', '[{},123]', json.dumps([{}]*17)):
        run('--inspect','scene.skit',query,ok=False)
    assert original == (folder/'scene.skit').read_bytes()
    assert b'line 2' in run(src,'scene.skit',ok=False)
    assert (folder/'scene.skit').read_bytes() == original
    assert b'separate' in run(src,'scene.skit','--expand',src,ok=False)
    assert b'separate' in run(src,'scene.skit','--expand','./source.jsonl',ok=False)
    for bad in ('', '[]', 'null', '{"commands":[{"op":"add"}],"dry_run":true}', '{'):
        src.write_text(bad)
        run(src,'scene.skit',ok=False)
        assert (folder/'scene.skit').read_bytes() == original
    src.write_text('{"op":"cabinet","name":"Base","doors":2}\n'
                   '{"op":"floor","name":"Deck","size":[3,4],"material":"walnut","seed":18}\n'
                   '{"op":"blocks","material":"oak","rows":[["Top",0,1,0,1.3,0.04,0.5,null,0.005]]}\n'
                   '{"op":"array","part":"Mug","name":"Cup","count":4,"pos":[0,0,0],"by":[0.2,0,0]}\n'
                   '{"op":"edit","object":"Base door 1","turn":[0,-70,0]}\n')
    result = run(src,'studio.skit','--library',root/'library','--expand','out.jsonl')
    assert result['objects'] > 60 and result['batches'] == 5
    run('out.jsonl','plain.skit')
    assert (folder/'studio.skit').read_bytes() == (folder/'plain.skit').read_bytes()
print('Native builder, shelf, expansion, replay and failed-input checks passed.')
