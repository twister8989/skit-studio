"""Saves parts and a motion to a scratch library, uses them in other scenes, and tries plans, next jobs and
the lock on a job's objects. Read what it prints: the lines marked BAD should be the misspelt \"Mugg\" and the
batch into somebody else's job, and no others."""
import os,subprocess,json,tempfile
H=os.path.dirname(os.path.dirname(os.path.abspath(__file__))); B=H+'/skit-mcp'; O=tempfile.mkdtemp(); L=O+'/lib'; os.makedirs(L)
class C:
    def __init__(s): s.p=subprocess.Popen([B,'--library',L],stdin=subprocess.PIPE,stdout=subprocess.PIPE,cwd=O); s.n=0
    def t(s,tool,**a):
        s.n+=1; s.p.stdin.write((json.dumps({"jsonrpc":"2.0","id":s.n,"method":"tools/call","params":{"name":tool,"arguments":a}})+'\n').encode()); s.p.stdin.flush()
        r=json.loads(s.p.stdout.readline())['result']; txt=' '.join(c.get('text','[picture]') for c in r['content']); print(('BAD ' if r.get('isError') else 'ok  ')+tool,a.get('action',''),'|',txt[:330].replace('\n',' / ')); return r
c=C()
c.t('library',action='find')
c.t('file',action='load',path=H+'/examples/robot-team-1.skit')
for o,n,k in [('Mug','Mug',{'tall':.1}),('Pencil','Pencil',{'long':.19}),('Lamp','Desk lamp',{'tall':.45}),('Book stack','Stack of books',{'tall':.16}),('Paper ball 1','Paper ball',{'long':.07})]:
    c.t('library',action='save',object=o,name=n,about=f'{n} from the robot film',tags=['desk','office'],by='Skit agents',**k)
c.t('library',action='save',kind='motion',object='Robot',name='Trip and fall',about='Trips forward onto the face',tags=['fall','trip'],by='Skit agents',from_time=2.7,to_time=4.4)
c.t('library',action='find',text='mugs'); c.t('library',action='show',part='mug'); c.t('library',action='find',text='spaceship')
d=C()
d.t('library',action='find')
r0=d.t('apply',commands=[{"op":"add","shape":"box","name":"Table","size":[1.2,.05,.7],"pos":[0,.7,0]},{"op":"add","part":"mug","on":"Table"},{"op":"add","part":"Pencil","on":"Table"},{"op":"add","part":"Stack of books","pos":[.4,0,-.1],"on":"Table","turn":[0,20,0]},{"op":"add","part":"Mug","name":"Second mug","on":"Table","scale":1.3}],look={"camera":{"from":[.9,1.35,1.3],"look_at":[0,.8,0],"fov":38},"width":760})
d.t('measure',what='problems'); d.t('history',action='undo'); d.t('scene',detail=0)
d.t('apply',commands=[{"op":"add","part":"Mugg"}])
d.t('file',action='load',path=H+'/examples/robot-team-2.skit')
r=d.t('apply',commands=[{"op":"perform","part":"Trip and fall","object":"Robot","time":0}],look={"camera":"left","focus":"Robot","times":[0,.3,.6,.9,1.2,1.6]})
import base64
for x in r0['content']:
    if x['type']=='image': open(O+'/table.png','wb').write(base64.b64decode(x['data']))
for x in r['content']:
    if x['type']=='image': open(O+'/fall.png','wb').write(base64.b64decode(x['data']))
# plan, next and the fence
e=C()
e.t('apply',who='Pat',commands=[{"op":"add","shape":"box","name":"Arm"}])
e.t('board',who='Pat',action='plan',jobs=[{"text":"Wave","about":"Arm","from_time":0,"to_time":2},{"text":"Bow","about":"Arm","from_time":2,"to_time":4},{"text":"Review","needs":[1,2]}])
e.t('board',who='Mo',action='next'); e.t('board',who='Dot',action='next')
k=lambda t:[{"op":"key","object":"Arm","time":t,"turn":[10,0,0]}]
e.t('scene',who='Mo',detail=0); e.t('apply',who='Dot',commands=k(1)); e.t('apply',who='Dot',commands=k(3)); e.t('apply',who='Mo',commands=k(1))
e.t('board',who='Mo',action='done',job=1,text='waves twice',next=True); e.t('board',who='Dot',action='done',job=2,next=True); e.t('board',who='Dot',action='done',job=3,next=True)
for q in (c,d,e): q.p.stdin.close(); print('exit',q.p.wait(timeout=8))
print(subprocess.run([B,'--check']+sorted(L+'/'+f for f in os.listdir(L)),capture_output=True,text=True).stdout)
print('pictures in',O)
