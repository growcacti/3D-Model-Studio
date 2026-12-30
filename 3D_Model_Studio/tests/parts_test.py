"""Regression: single connected doodle resize and safe thinning feedback."""
import pathlib, json, subprocess, tempfile, shutil, os, math
root=pathlib.Path(tempfile.mkdtemp());worker=pathlib.Path(__file__).resolve().parents[1]/'blender_worker.py'
blender=os.environ.get('BLENDER') or shutil.which('blender')
if not blender:raise SystemExit('Blender 4.x is required.')
scene=None
def run(op,fail=False,**kwargs):
    global scene
    q=root/str(len(list(root.iterdir())));q.mkdir()
    cfg=dict(op=op,**kwargs,input=str(scene),snapshot=str(q/'scene.blend'),preview=str(q/'preview.json'),error=str(q/'error.json'))
    p=q/'request.json';p.write_text(json.dumps(cfg))
    r=subprocess.run([blender,'-b','--factory-startup','--threads','4','--python-exit-code','1','--python',str(worker),'--',str(p)],capture_output=True,text=True)
    if fail:
        assert pathlib.Path(cfg['error']).is_file(),r.stdout+r.stderr
        assert not pathlib.Path(cfg['snapshot']).exists()
        assert 'Traceback' not in r.stdout+r.stderr
        return json.loads(pathlib.Path(cfg['error']).read_text())['message']
    assert r.returncode==0,r.stdout+r.stderr
    scene=pathlib.Path(cfg['snapshot'])
    d=json.loads(pathlib.Path(cfg['preview']).read_text())
    print(op,[(o['name'],o['connected_parts']) for o in d['objects']],flush=True)
    return d
run('new')
d=run('doodle',points=[[-1,-1],[1,-1],[1,1],[0,.2],[-1,1]],depth=.25,color='#7ac4af',location=[0,0,0])
o=d['objects'][0];assert o['connected_parts']==1
before=o['dimensions']
d=run('edit',edit='island_scale',object=o['name'],all=False,face=None,values=[.1,.1,.1])
after=d['objects'][0]['dimensions'];assert all(math.isclose(a,b*.1,abs_tol=.0001) for a,b in zip(after,before)),(before,after)
msg=run('edit',fail=True,edit='island_thin',object=o['name'],all=False,face=None,amount=15);assert 'only one connected part' in msg
# Two separate triangles belong to the same mesh object.
p=root/'two.obj';p.write_text('o Parts\nv 0 0 0\nv 1 0 0\nv 0 1 0\nv 3 0 0\nv 4 0 0\nv 3 1 0\nf 1 2 3\nf 4 5 6\n')
d=run('open',path=str(p));o=d['objects'][0];assert o['connected_parts']==2
d=run('edit',edit='island_scale',object=o['name'],all=False,face=None,values=[.5,.5,.5]);assert d['objects'][0]['connected_parts']==2
d=run('edit',edit='island_thin',object=o['name'],all=False,face=None,amount=50);assert d['objects'][0]['connected_parts']==1
print('PASS single-part resize, clean no-op error, and multi-part resizing/thinning',flush=True)
