from pathlib import Path
import sys,os,tempfile,shutil,json,subprocess,math
project=Path(__file__).resolve().parents[1];sys.path.insert(0,str(project))
from sketch import SHAPES,resize,mapped,bbox,preset,rounded
from drag_tools import matrix,transform,basis
from material_viewport import MaterialViewport
blender=os.environ.get('BLENDER') or shutil.which('blender')
root=Path(tempfile.mkdtemp());cases=[]
for tool in SHAPES[2:]:
    tube=tool=='Tube'
    pts=[(0,0),(.4,.25),(.8,.2),(1,.6)] if tube else preset(tool)
    for soft in (False,True):
        for flat in (False,True):
            cases.append(dict(name=f'{tool} {soft} {flat}',tube=tube,soft=soft,flat=flat,points=rounded(pts,not tube) if soft else pts,depth=0 if flat else .2,diameter=.08,color='#80c4af',location=[0,0,0]))
def call(script,args):
    p=root/'request.json';p.write_text(json.dumps(args))
    subprocess.run([blender,'-b','--factory-startup','--threads','4','--python-exit-code','1','--python',str(project/script),'--',str(p)],check=True)
call('tests/sketch_blender.py',cases)
for key in [(0,0),(0,1),(0,2),(1,0),(1,2),(2,0),(2,1),(2,2),'move']:
    box=(50,50,150,150);params=resize(box,key,20,10)
    if key!='move':
        i,j=key;opposite=(150-50*i,150-50*j)
        assert mapped([opposite],params)[0]==opposite
    cam=(*basis(-90,0),50,[0,0,0],100,100)
    mat=matrix(cam,key,params)
    p=transform(mat,[1,0,1]);assert math.dist((100+50*p[0],100-50*p[2]),mapped([(150,50)],params)[0])<1e-6
scene=None
def job(op,**args):
    global scene
    folder=Path(tempfile.mkdtemp(dir=root));snap=folder/'s.blend';p=folder/'p.json'
    call('blender_worker.py',dict(input=str(scene),op=op,snapshot=str(snap),preview=str(p),**args))
    scene=snap;return json.loads(p.read_text())
job('new');d=job('sketch',**cases[2])
for key in [(2,1),'move',(0,2)]:
    mat=matrix(cam,key,resize(box,key,20,10));ob=d['objects'][0]
    before=ob['triangles'][0][2:5];d=job('drag_object',object=ob['name'],matrix=mat,moving=key=='move')
    assert math.dist(d['objects'][0]['triangles'][0][2:5],transform(mat,before))<.00002
    MaterialViewport().render(d,400,300,40,25,1)
print('PASS all drag controls, Blender preview and commit')
