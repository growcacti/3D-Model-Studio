import sys, tempfile, subprocess, json, pathlib, os, struct, shutil
from PIL import Image,ImageDraw
project=pathlib.Path(__file__).resolve().parents[1]
os.chdir(project);sys.path.insert(0,str(project))
blender=os.environ.get('BLENDER') or shutil.which('blender')
if not blender:raise SystemExit('Blender 4.x is required (or set BLENDER to its executable).')
from creative_canvas import texture_preset
from material_viewport import MaterialViewport
root=pathlib.Path(tempfile.mkdtemp()); worker=pathlib.Path('blender_worker.py').resolve()
img=root/'pattern.png';texture_preset('Marble',img)
st=root/'sticker.png';im=Image.new('RGBA',(128,128));ImageDraw.Draw(im).ellipse((5,5,123,123),fill='#fa3b30');im.save(st)
scene=None
def job(op,**kw):
 global scene
 folder=root/(str(len(list(root.iterdir())))+'_'+op);folder.mkdir()
 cfg=dict(op=op,**kw);cfg['input']=str(scene);cfg['snapshot']=str(folder/'scene.blend');cfg['preview']=str(folder/'preview.json')
 p=folder/'request.json';p.write_text(json.dumps(cfg))
 r=subprocess.run([blender,'-b','--factory-startup','--threads','4','--python-exit-code','1','--python',str(worker),'--',str(p)],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,text=True)
 if r.returncode or (op!='export' and not pathlib.Path(cfg['preview']).exists()):raise RuntimeError(r.stdout)
 if op=='export':return
 scene=pathlib.Path(cfg['snapshot']);data=json.loads(pathlib.Path(cfg['preview']).read_text());print(op,len(data['objects']),data['triangles'],data['created_object'],flush=True);return data
d=job('new')
d=job('primitive',shape='Sphere',size=2,color='#8899aa',location=[0,0,1])
d=job('surface',object='Sphere',all=False,finish='Glossy',image=str(img))
assert d['images'] and d['objects'][0]['material_info'][-1]['image'] is not None
d=job('picture',wrap=True,object='Sphere',image=str(st),width=1.25,point=[400,300],camera=dict(width=800,height=600,azimuth=40,elevation=25,zoom=1,pan=[0,0],bounds=d['bounds']))
assert d['created_object']=='Wrapped sticker'
d=job('text',text='Test 3D',size=.8,depth=.2,bevel=.01,font='',color='#09aaaa',location=[2,0,0])
d=job('doodle',points=[[-1,-1],[1,-1],[1,1],[0,.2],[-1,1]],depth=.4,color='#c22122',location=[4,0,0])
d=job('picture',wrap=False,image=str(st),width=1,location=[6,0,0])
d=job('surface',object='Sphere',all=False,finish='Polished metal',image=None)
im,pick,lookup=MaterialViewport().render(d,800,600,40,25,1,background='#293541');im.save(root/'proxy.png')
out=root/'test.glb';job('export',output=str(out));assert out.stat().st_size>1000
with out.open('rb') as f:
 magic,version,length=struct.unpack('<4sII',f.read(12));n,t=struct.unpack('<I4s',f.read(8));gltf=json.loads(f.read(n))
assert magic==b'glTF' and version==2 and len(gltf['images'])>=2
assert any(m.get('alphaMode')=='BLEND' for m in gltf['materials'])
print('PASS',root,out.stat().st_size,flush=True)
