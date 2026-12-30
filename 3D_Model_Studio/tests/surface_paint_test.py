"""End-to-end UV surface paint test, including live viewport, Blender and GLB."""
import sys,pathlib,tempfile,subprocess,json,shutil,os,struct,time
import numpy as np
from PIL import Image,ImageDraw
project=pathlib.Path(__file__).resolve().parents[1];sys.path.insert(0,str(project))
from material_viewport import MaterialViewport
from surface_paint import SurfacePaintStroke,ART_BRUSHES,PaintNeedsUV
blender=os.environ.get('BLENDER') or shutil.which('blender')
if not blender:raise SystemExit('Blender 4.x required.')
root=pathlib.Path(tempfile.mkdtemp());scene=None
def job(op,**kw):
    global scene
    folder=root/(str(len(list(root.iterdir())))+'_'+op);folder.mkdir()
    cfg=dict(op=op,**kw);cfg['input']=str(scene);cfg['snapshot']=str(folder/'scene.blend');cfg['preview']=str(folder/'preview.json')
    p=folder/'request.json';p.write_text(json.dumps(cfg))
    r=subprocess.run([blender,'-b','--factory-startup','--threads','4','--python-exit-code','1','--python',str(project/'blender_worker.py'),'--',str(p)],capture_output=True,text=True)
    if r.returncode:raise RuntimeError(r.stdout+r.stderr)
    if op=='export':return
    scene=pathlib.Path(cfg['snapshot']);data=json.loads(pathlib.Path(cfg['preview']).read_text())
    print(op,len(data['objects']),len(data['images']),flush=True);return data
def cam(d):return dict(width=640,height=480,azimuth=-90,elevation=0,zoom=1,pan=[0,0],bounds=d['bounds'])
def draw(d,r,angle=-90):return r.render(d,640,480,angle,0,1,grid=False,lighting='Texture only')[0]
job('new');d=job('primitive',shape='Sphere',size=2,color='#c0b7a1',location=[0,0,1])
r=MaterialViewport()
original=draw(d,r);assert d['objects'][0]['material_info'][0]['paintable']
for i,(style,y) in enumerate(zip(ART_BRUSHES,[145,181,215,250,285,320])):
    stroke=SurfacePaintStroke(d,r,cam(d),(270,y),'#1f6bdd',style,25,.8,'Sphere')
    assert stroke.dab((270,y)),style
    for x in (290,310,330,350,370):stroke.stroke_to((x,y))
    assert stroke.dirty
    live=draw(stroke.data,r)
    assert np.any(np.asarray(live)!=np.asarray(original)),style
    if style=='Crayon':
        layers=stroke.save_layers(root/'paint1')
        assert layers
        d=job('surface_paint',object='Sphere',layers=layers)
        committed=draw(d,r)
        # Reopened scene must preserve the painted texture and orientation.
        a=np.asarray(live,dtype=float);b=np.asarray(committed,dtype=float);diff=np.abs(a-b).mean()
        print('crayon live vs committed MAE',diff,flush=True)
        assert np.abs(b-np.asarray(original,dtype=float)).mean()>1
        assert diff<5, diff
        original=committed
    if style=='Oil Paint':
        layers=stroke.save_layers(root/'paint2');d=job('surface_paint',object='Sphere',layers=layers)
        committed=draw(d,r)
        diff=np.abs(np.asarray(live,dtype=float)-np.asarray(committed,dtype=float)).mean()
        print('oil on existing texture live vs committed MAE',diff,flush=True)
        assert diff<5
        original=committed
    live.save(root/(style.replace(' ','_')+'.png'))
out=root/'paint.glb';job('export',output=str(out))
with out.open('rb') as f:
 magic,version,length=struct.unpack('<4sII',f.read(12));n,tt=struct.unpack('<I4s',f.read(8));gltf=json.loads(f.read(n))
assert gltf.get('images') and gltf['images'][0].get('bufferView') is not None
d2=job('open',path=str(out));im=draw(d2,MaterialViewport());im.save(root/'reopened.png')
assert np.abs(np.asarray(im,dtype=float)-np.asarray(original,dtype=float)).mean()<6
turned=draw(d2,MaterialViewport(),-35);turned.save(root/'rotated.png')
print('PASS',root,flush=True)
# Import a solid model without UVs, prepare UVs safely and repaint.
obj=root/'no_uv.obj';obj.write_text('o Quad\nv -1 -1 0\nv 1 -1 0\nv 1 1 0\nv -1 1 0\nf 1 2 3 4\n')
d=job('open',path=str(obj));name=d['objects'][0]['name'];assert d['objects'][0]['material_info'][0]['paint_needs_uv']
try:SurfacePaintStroke(d,MaterialViewport(),cam(d),(320,240),'#e43932','Paintbrush',30,.9,name)
except PaintNeedsUV:pass
else:raise AssertionError('Expected UV preparation')
d=job('paint_prepare',object=name);assert d['objects'][0]['material_info'][0]['paintable']
r=MaterialViewport();s=SurfacePaintStroke(d,r,cam(d),(300,240),'#e43932','Paintbrush',30,.9,name);assert s.dab((300,240));s.stroke_to((345,240))
d=job('surface_paint',object=name,layers=s.save_layers(root/'unwrap_paint'));assert d['images']
# Existing image greater than proxy resolution retains full original dimensions.
high=root/'high_res.png';im=Image.new('RGB',(2048,1024),'#9a7d5c');dr=ImageDraw.Draw(im)
for i in range(0,2048,32):dr.line((i,0,i,1023),fill='#75604a',width=3)
im.save(high)
d=job('surface',object=name,all=False,finish='Glossy',image=str(high));r=MaterialViewport()
before=draw(d,r);s=SurfacePaintStroke(d,r,cam(d),(280,220),'#109f69','Oil Paint',30,.85,name);assert s.dab((280,220));s.stroke_to((350,220))
live=draw(s.data,r);d=job('surface_paint',object=name,layers=s.save_layers(root/'high_paint'));after=draw(d,r)
assert np.count_nonzero(np.max(np.abs(np.asarray(after,dtype=float)-np.asarray(before,dtype=float)),axis=2)>15)>1000
assert np.abs(np.asarray(after,dtype=float)-np.asarray(live,dtype=float)).mean()<8
ma=d['objects'][0]['material_info'][-1];assert abs(ma['roughness']-.19)<.001
# Check actual packed image dimensions in exported GLB (not the 1024px proxy).
out=root/'high_res_paint.glb';job('export',output=str(out))
with out.open('rb') as f:
 magic,version,length=struct.unpack('<4sII',f.read(12));n,tt=struct.unpack('<I4s',f.read(8));g=json.loads(f.read(n))
 n,tt=struct.unpack('<I4s',f.read(8));binary=f.read(n)
from io import BytesIO
sizes=[]
for img in g.get('images',[]):
 view=g['bufferViews'][img['bufferView']];start=view.get('byteOffset',0);sizes.append(Image.open(BytesIO(binary[start:start+view['byteLength']])).size)
assert (2048,1024) in sizes,sizes
print('PASS missing UV preparation, existing gloss/texture and full 2048x1024 texture export',flush=True)
