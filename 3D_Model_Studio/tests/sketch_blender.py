import sys,os,math,json,tempfile
from pathlib import Path
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
import blender_worker as bw,creative_engine as engine,bpy,bmesh
bw.wipe()
data=json.loads(Path(sys.argv[-1]).read_text())
for n,a in enumerate(data):
    obj=engine.sketch(a,bw.material)
    bm=bmesh.new();bm.from_mesh(obj.data)
    assert len(bm.faces)>0
    if not a['flat']:assert all(e.is_manifold for e in bm.edges),a['name']
    if not a['flat'] and a['soft'] and not a['tube']:assert len(bm.verts)>len(a['points'])*2,a['name']
    assert obj.data.uv_layers
    print('PASS',a['name'],len(bm.verts),flush=True)
    bm.free()
    if n<len(data)-1:bpy.data.objects.remove(obj,do_unlink=True)
