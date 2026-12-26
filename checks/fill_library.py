"""Fills library/ from the example scenes, at life size. Run it again after changing the list."""
import os,sys,json,subprocess
H=os.path.dirname(os.path.dirname(os.path.abspath(__file__))); L=H+'/library'
p=subprocess.Popen([H+'/skit-mcp','--library',L],stdin=subprocess.PIPE,stdout=subprocess.PIPE,cwd=H); n=0; bad=0
def t(tool,**a):
    global n,bad
    n+=1; p.stdin.write((json.dumps({"jsonrpc":"2.0","id":n,"method":"tools/call","params":{"name":tool,"arguments":a}})+'\n').encode()); p.stdin.flush()
    r=json.loads(p.stdout.readline())['result']; s=r['content'][0].get('text','')
    if r.get('isError'): bad+=1; print('FAILED',a.get('name',a.get('path','')),s)
    return r
T,S=lambda v:{'tall':v},lambda v:{'long':v}
M={'robot-team-1':[('Mug','Mug',T(.1),'Grey coffee mug with a cream band and a spoon','cup coffee tea drink kitchen'),('Pencil','Pencil',S(.19),'Sharpened yellow pencil with a rubber end','pen writing school desk'),('Lamp','Desk lamp',T(.45),'Bendy desk lamp with brass joints. Add a lamp for its light','light office furniture'),('Book stack','Stack of books',T(.16),'Four old books in a loose pile','book read library school'),('Upright books','Row of books',T(.25),'Books standing side by side','book shelf library read'),('Notebook','Notebook',S(.21),'Closed dark red notebook','book diary journal school'),('Eraser','Eraser',S(.06),'White eraser in a blue sleeve','rubber school desk'),('Pen pot','Pen pot',T(.17),'Dark pot with pens and a ruler','pencil cup holder desk'),('Paper ball 1','Paper ball',S(.07),'Crumpled sheet of paper','rubbish trash crumple waste'),('Sharpener','Pencil sharpener',S(.028),'Small metal sharpener','school desk'),('Tape roll','Roll of tape',S(.09),'Roll of brown tape','sticky office'),('Binder clip','Binder clip',S(.04),'Black binder clip','office paper'),('Fountain pen','Fountain pen',S(.14),'Black fountain pen','write ink office'),('Highlighter','Highlighter',S(.13),'Green highlighter with a cap','marker pen office'),('Push pin 1','Push pin',S(.025),'Push pin','tack drawing pin office'),('Rubber band','Rubber band',S(.07),'Loose rubber band','elastic office'),('Window','City window',T(1.4),'Window with a view of a city at night','house room skyline wall'),('Cork board','Cork board',S(.9),'Cork board with pinned notes','notice wall office'),('Robot','Wind-up robot teal',T(.25),'Tin robot with a key on its back, jointed for animation','character toy hero tin')],
 'robot-team-2':[('Books','Books with alarm clock',T(.34),'Pile of books with a twin-bell alarm clock on top','clock time bedroom read'),('Pencil pot','Pencil pot',T(.24),'Blue pot full of pencils and a ruler','pen cup holder desk'),('Coins','Coins',S(.12),'A small stack of coins and a few loose ones','money gold treasure'),('Paper clip 1','Paper clip',S(.035),'Bent wire paper clip','office metal'),('Robot','Wind-up robot red',T(.25),'Red tin robot with teal boots, jointed for animation','character toy hero tin')],
 'robot-1':[('Scissors','Scissors',S(.17),'Pair of scissors','cut craft office')],
 'robot-2':[('Duck','Rubber duck',T(.08),'Yellow bath duck','toy bird bath animal'),('Stapler','Stapler',S(.13),'Desk stapler','office paper'),('DieA','Die',T(.016),'Six-sided die','dice game board luck')],
 'models':[('Gear','Gear',S(.12),'Toothed gear wheel','cog machine metal'),('Chair','Chair',T(.9),'Plain chair','seat furniture house'),('Leaf','Leaf',S(.12),'Single leaf','plant nature tree'),('Stairs','Stairs',T(1.0),'Short flight of steps','house building step')]}
W=[('robot-team-1','Robot','Trip and fall',2.7,4.4,'Catches a toe, windmills and lands face down','fall stumble trip crash'),('robot-team-1','Robot','Get up from the floor',4.8,7.3,'Pushes up from lying face down, gets a foot under and stands','stand rise recover'),('robot-team-2','Robot','March and wave',.95,2.85,'Stiff clockwork march, waving to the audience','walk hello greet')]
BY='Made by AI agents in Skit'
for f,l in M.items():
    t('file',action='load',path=f'examples/{f}.skit')
    for o,name,k,about,tags in l: t('library',action='save',object=o,name=name,about=about,tags=tags.split(),by=BY,**k)
for f,o,name,a,b,about,tags in W:
    t('file',action='load',path=f'examples/{f}.skit'); t('library',action='save',kind='motion',object=o,name=name,from_time=a,to_time=b,about=about,tags=tags.split(),by=BY)
print(t('library',action='find')['content'][0]['text'])
if len(sys.argv)>1:   # a picture of everything, for checking by eye
    import base64
    from PIL import Image
    import io
    ims=[]
    for l in M.values():
        for x in l:
            r=t('library',action='show',part=x[1],width=240)
            ims+=[Image.open(io.BytesIO(base64.b64decode(c['data']))) for c in r['content'] if c['type']=='image']
    s=Image.new('RGB',(8*244,((len(ims)+7)//8)*184))
    for i,m in enumerate(ims): s.paste(m,((i%8)*244,(i//8)*184))
    s.save(sys.argv[1])
p.stdin.close(); p.wait(); r=subprocess.run([H+'/skit-mcp','--check']+[L+'/'+f for f in sorted(os.listdir(L)) if f.endswith('.skit')],capture_output=True,text=True).stdout
print(r.count('ok  '),'pass the check',[x for x in r.split('\n') if x.startswith('FIX')],'failures',bad)
