"""Private Blender subprocess engine for 3D Model Studio.
Invoked by model_studio.py; not intended to be launched by system Python.
"""
import bpy, bmesh, math, random, json, sys
from pathlib import Path
from mathutils import Vector, Matrix, Euler
from collections import defaultdict, deque
V=Vector
MAX_TRIANGLES=22000
sys.path.insert(0,str(Path(__file__).resolve().parent))
import brush_engine
import creative_engine as creative
from viewport_materials import MaterialExporter
import surface_paint_worker

def wipe():
    bpy.ops.wm.read_factory_settings(use_empty=True)

def deselect():
    bpy.ops.object.select_all(action='DESELECT')

def meshes():
    return [o for o in bpy.context.scene.objects if o.type=='MESH']

def select(o):
    deselect();o.select_set(True);bpy.context.view_layer.objects.active=o

def rgba_hex(h):
    h=h.strip().lstrip('#')
    if len(h)!=6: raise ValueError('Color must be #RRGGBB.')
    def s(c): return c/12.92 if c<=.04045 else ((c+.055)/1.055)**2.4
    return (*[s(int(h[i:i+2],16)/255) for i in (0,2,4)],1.)

def material(name,color):
    m=bpy.data.materials.new(name);m.use_nodes=True;m.diffuse_color=rgba_hex(color)
    m.node_tree.nodes.get('Principled BSDF').inputs['Base Color'].default_value=m.diffuse_color
    return m

def material_rgb(m):
    color=m.diffuse_color[:3] if m else (.42,.54,.58)
    if m and m.use_nodes:
        n=next((n for n in m.node_tree.nodes if n.type=='BSDF_PRINCIPLED'),None)
        if n:color=n.inputs['Base Color'].default_value[:3]
    def s(c):
        c=max(0,min(1,c));return int(255*(12.92*c if c<=.0031308 else 1.055*c**(1/2.4)-.055))
    return [s(c) for c in color]

def bounds(objects):
    corners=[o.matrix_world@V(c) for o in objects for c in o.bound_box]
    if not corners:return V((-1,-1,-1)),V((1,1,1))
    return V(tuple(min(v[i] for v in corners) for i in range(3))),V(tuple(max(v[i] for v in corners) for i in range(3)))

def connected_group_count(mesh):
    """Count full-resolution vertex-connected components, including loose vertices."""
    from array import array
    n=len(mesh.vertices)
    if n==0:return 0
    parent=list(range(n));size=[1]*n;remaining=n
    edges=array('i',[0])*(2*len(mesh.edges))
    if edges:mesh.edges.foreach_get('vertices',edges)
    def root(v):
        while parent[v]!=v:
            parent[v]=parent[parent[v]];v=parent[v]
        return v
    for i in range(0,len(edges),2):
        a,b=root(edges[i]),root(edges[i+1])
        if a!=b:
            if size[a]<size[b]:a,b=b,a
            parent[b]=a;size[a]+=size[b];remaining-=1
            if remaining==1:return 1
    return remaining

def preview(path,created=None):
    bpy.context.view_layer.update(); obs=meshes();lo,hi=bounds(obs)
    # Allocate a fair, bounded preview sample even for large meshes.
    for o in obs:o.data.calc_loop_triangles()
    total=sum(len(o.data.loop_triangles) for o in obs)
    weights=[math.sqrt(len(o.data.loop_triangles)) for o in obs]
    weight=sum(weights) or 1
    data={'objects':[],'bounds':[list(lo),list(hi)],'triangles':total,'preview_triangles':0}
    data['created_object']=created
    rng=random.Random(532);exporter=MaterialExporter()
    for i,o in enumerate(obs):
        m=o.data;tris=m.loop_triangles;n=len(tris)
        budget=min(n,max(1,int(MAX_TRIANGLES*weights[i]/weight))) if total>MAX_TRIANGLES else n
        # Reserve small objects in the proxy instead of letting one huge mesh fill it.
        ids=range(n) if budget>=n else sorted(rng.sample(range(n),budget))
        mw=o.matrix_world.copy();cache={};rows=[];vertex_ids=[];vertex_normals={};corner_colors=[];tri_uvs=[];tri_normals=[]
        normal_m=mw.inverted_safe().to_3x3().transposed()
        mats=[slot.material for slot in o.material_slots]
        material_info=[exporter.info(mat,m) for mat in (mats or [None])]
        vertex_paintable=all(not (mat and mat.use_nodes and not brush_engine.shader(mat)) and not (brush_engine.shader(mat) and brush_engine.shader(mat).inputs['Base Color'].is_linked and not m.color_attributes.get(brush_engine.color_link(mat,m))) for mat in mats)
        colors=[material_rgb(s.material) for s in o.material_slots] or [material_rgb(None)]
        for j in ids:
            tri=tris[j];poly=m.polygons[tri.polygon_index]
            coords=[]
            for vi in tri.vertices:
                if vi not in cache:
                    cache[vi]=[round(a,6) for a in mw@m.vertices[vi].co]
                    vertex_normals[str(vi)]=[round(a,5) for a in (normal_m@m.vertices[vi].normal).normalized()]
                coords.extend(cache[vi])
            row=[tri.polygon_index,min(poly.material_index,len(colors)-1),*coords]
            mat=o.material_slots[poly.material_index].material if poly.material_index<len(o.material_slots) else None
            painted=brush_engine.sample_color(m,mat,tri.loops)
            
            if painted is not None:row.extend(painted)
            rows.append(row);vertex_ids.append(list(tri.vertices))
            _,uv,mapping=material_info[row[1]]
            tri_uvs.append(exporter.tri_uv(uv,mapping,tri.loops))
            if poly.use_smooth:
                corners=getattr(m,'corner_normals',None)
                tri_normals.append([round(float(v),5) for li in tri.loops for v in (normal_m@(corners[li].vector if corners is not None else m.vertices[m.loops[li].vertex_index].normal)).normalized()])
            else:tri_normals.append(None)
            attr=m.color_attributes.get(brush_engine.color_link(mat,m))
            corner_colors.append([[round(v,6) for v in attr.data[li if attr.domain=='CORNER' else m.loops[li].vertex_index].color[:3]] for li in tri.loops] if attr else None)
        a,b=bounds([o]);data['preview_triangles']+=len(rows)
        data['objects'].append(dict(name=o.name,parent_name=o.parent.name if o.parent else None,vertices=len(m.vertices),connected_parts=connected_group_count(m),faces=len(m.polygons),dimensions=[round(x,5) for x in b-a],colors=colors,materials=[s.material.name if s.material else '(empty)' for s in o.material_slots],triangles=rows,vertex_ids=vertex_ids,vertex_normals=vertex_normals,corner_colors=corner_colors,vertex_paintable=vertex_paintable,material_info=[x[0] for x in material_info],tri_uvs=tri_uvs,tri_normals=tri_normals,is_sticker=bool(o.get('studio_wrapped_sticker') or (o.parent and o.name.startswith('Wrapped sticker')))))
    data['images']=exporter.images
    path.write_text(json.dumps(data,separators=(',',':')),encoding='utf8')

def do_import(path):
    path=str(Path(path).resolve());ext=Path(path).suffix.lower()
    if ext in {'.glb','.gltf'}:bpy.ops.import_scene.gltf(filepath=path)
    elif ext=='.obj':bpy.ops.wm.obj_import(filepath=path)
    elif ext=='.stl':bpy.ops.wm.stl_import(filepath=path)
    elif ext=='.ply':bpy.ops.wm.ply_import(filepath=path)
    else:raise ValueError('Unsupported import format: '+ext)
    bpy.ops.file.pack_all()
    bpy.context.view_layer.update()

def primitive(args):
    shape=args['shape'];size=float(args.get('size',1));location=tuple(args.get('location',[0,0,size/2]))
    if not math.isfinite(size) or size<=0:raise ValueError('Size must be positive.')
    if shape=='Cube':bpy.ops.mesh.primitive_cube_add(size=size,location=location)
    elif shape=='Sphere':bpy.ops.mesh.primitive_uv_sphere_add(segments=32,ring_count=16,radius=size/2,location=location)
    elif shape=='Cylinder':bpy.ops.mesh.primitive_cylinder_add(vertices=32,radius=size/2,depth=size,location=location)
    elif shape=='Cone':bpy.ops.mesh.primitive_cone_add(vertices=32,radius1=size/2,depth=size,location=location)
    elif shape=='Plane':bpy.ops.mesh.primitive_plane_add(size=size,location=location)
    elif shape=='Icosphere':bpy.ops.mesh.primitive_ico_sphere_add(subdivisions=3,radius=size/2,location=location)
    elif shape=='Disk':bpy.ops.mesh.primitive_circle_add(vertices=64,radius=size/2,fill_type='NGON',location=location)
    elif shape=='Torus':bpy.ops.mesh.primitive_torus_add(major_radius=size*.36,minor_radius=size*.14,location=location)
    else:raise ValueError('Unknown primitive.')
    o=bpy.context.object;o.name=shape
    if shape in ('Sphere','Icosphere','Torus'):
        for poly in o.data.polygons:poly.use_smooth=True
    elif shape in ('Cylinder','Cone'):
        for poly in o.data.polygons:poly.use_smooth=abs(poly.normal.z)<.95
    o.data.materials.append(material(shape+' color',args.get('color','#7eafad')))

def target(args):
    if args.get('all'):return meshes()
    name=args.get('object')
    o=bpy.data.objects.get(name or '')
    if not o or o.type!='MESH' or o.name not in bpy.context.scene.objects:raise ValueError('Select a mesh in the viewport or list.')
    return [o]

def component_indices(o,face):
    """Connected vertices/faces sharing vertex indices. UV seams may split a part."""
    m=o.data;face=int(face)
    if not 0<=face<len(m.polygons):raise ValueError('Click the connected part again.')
    # Edge adjacency via linked edges/vertices. A component means existing topology, not a semantic leaf search.
    bm=bmesh.new();bm.from_mesh(m);bm.verts.ensure_lookup_table();bm.faces.ensure_lookup_table();bm.verts.index_update();bm.faces.index_update()
    seed=bm.faces[face];todo=deque(seed.verts);found=set(seed.verts)
    while todo:
        v=todo.popleft()
        for edge in v.link_edges:
            t=edge.other_vert(v)
            if t not in found:found.add(t);todo.append(t)
    verts={v.index for v in found}
    faces={f.index for v in found for f in v.link_faces}
    bm.free();return verts,faces

def components(args,objects):
    if args.get('face') is None:return None
    if len(objects)!=1:raise ValueError('Connected part editing requires one selected mesh.')
    return component_indices(objects[0],args['face'])

def make_unique(o):
    if o.data.users>1:o.data=o.data.copy()

def change(args):
    op=args['edit'];obs=target(args)
    if not obs:raise ValueError('No meshes available.')
    comp=components(args,obs);axis=int(args.get('axis',2))
    if op=='duplicate':
        if comp:
            o=obs[0];make_unique(o);bm=bmesh.new();bm.from_mesh(o.data);bm.verts.ensure_lookup_table();bm.verts.index_update()
            verts={bm.verts[i] for i in comp[0]}
            geom=list(verts)+[edge for edge in bm.edges if all(v in verts for v in edge.verts)]+[f for f in bm.faces if all(v in verts for v in f.verts)]
            dup=bmesh.ops.duplicate(bm,geom=geom)['geom'];offset=o.matrix_world.inverted_safe().to_3x3()@V(args.get('offset',[.2,0,0]))
            for v in dup:
                if isinstance(v,bmesh.types.BMVert):v.co+=offset
            bm.to_mesh(o.data);bm.free();o.data.update();return
        for o in obs:
            new=o.copy();new.data=o.data.copy();bpy.context.collection.objects.link(new)
            new.matrix_world=Matrix.Translation(V(args.get('offset',[.2,0,0])))@o.matrix_world
        return
    if op=='delete':
        if not comp:
            for o in obs:bpy.data.objects.remove(o,do_unlink=True)
        else:
            o=obs[0];make_unique(o);bm=bmesh.new();bm.from_mesh(o.data);bm.verts.ensure_lookup_table()
            bmesh.ops.delete(bm,geom=[bm.verts[i] for i in comp[0]],context='VERTS');bm.to_mesh(o.data);bm.free();o.data.update()
            if not o.data.vertices:bpy.data.objects.remove(o,do_unlink=True)
        return
    if op=='color':
        m=material('Studio '+args['color'],args['color'])
        for o in obs:
            make_unique(o);slot=len(o.data.materials);o.data.materials.append(m)
            for poly in o.data.polygons:
                if not comp or poly.index in comp[1]:poly.material_index=slot
        return
    if op=='material_color':
        if len(obs)!=1:raise ValueError('Choose one mesh first.')
        o=obs[0];idx=int(args['slot'])
        if not 0<=idx<len(o.material_slots):raise ValueError('Select a material.')
        make_unique(o);m=material('Studio '+args['color'],args['color']);o.data.materials[idx]=m
        return
    if op in ('island_scale','island_thin'):
        if comp or len(obs)!=1:raise ValueError('Select one mesh in Object mode, e.g. the leaflets mesh.')
        o=obs[0];make_unique(o);bm=bmesh.new();bm.from_mesh(o.data);visited=set();groups=[]
        for seed in bm.verts:
            if seed in visited:continue
            todo=[seed];visited.add(seed);island=[]
            while todo:
                v=todo.pop();island.append(v)
                for edge in v.link_edges:
                    other=edge.other_vert(v)
                    if other not in visited:visited.add(other);todo.append(other)
            groups.append(island)
        if len(groups)<2:
            bm.free()
            if not groups:raise ValueError('The selected mesh has no vertices.')
            if op=='island_scale':
                # One island is the entire object. Use the normal whole-object
                # transform so its children, textures and pivot remain intact.
                return change(dict(args,edit='scale',face=None,pivot='Center'))
            raise ValueError('This mesh has only one connected part. There are no separate pieces to remove; no changes were made.')
        if op=='island_scale':
            factors=args['values'];mw=o.matrix_world.copy();inv=mw.inverted_safe()
            for group in groups:
                pts=[mw@v.co for v in group];center=sum(pts,V((0,0,0)))/len(pts)
                for v,p in zip(group,pts):v.co=inv@(center+V(tuple((p[i]-center[i])*factors[i] for i in range(3))))
        else:
            rng=random.Random(481);count=min(len(groups)-1,round(len(groups)*float(args['amount'])/100))
            chosen=rng.sample(groups,count);bmesh.ops.delete(bm,geom=[v for group in chosen for v in group],context='VERTS')
        bm.to_mesh(o.data);bm.free();o.data.update();return
    if comp:
        o=obs[0];pts=[o.matrix_world@o.data.vertices[i].co for i in comp[0]]
        lo=V(tuple(min(v[i] for v in pts) for i in range(3)));hi=V(tuple(max(v[i] for v in pts) for i in range(3)))
    else:lo,hi=bounds(obs)
    pivot=(lo+hi)/2
    if args.get('pivot')=='Base':pivot.z=lo.z
    if op in ('move','rotate','scale','ground','center'):
        if op=='move':transform=Matrix.Translation(V(args['values']))
        elif op=='rotate':transform=Matrix.Translation(pivot)@Euler(tuple(math.radians(v) for v in args['values']),'XYZ').to_matrix().to_4x4()@Matrix.Translation(-pivot)
        elif op=='scale':transform=Matrix.Translation(pivot)@Matrix.Diagonal((*args['values'],1))@Matrix.Translation(-pivot)
        elif op=='ground':transform=Matrix.Translation(V((0,0,-lo.z)))
        else:transform=Matrix.Translation(-pivot)
        if not comp:
            # update selected meshes in parent-first order so selected children do not move twice
            matrices={o.name:transform@o.matrix_world.copy() for o in obs}
            def depth(o):
                d=0
                while o.parent:d+=1;o=o.parent
                return d
            for o in sorted(obs,key=depth):o.matrix_world=matrices[o.name];bpy.context.view_layer.update()
        else:
            o=obs[0];make_unique(o);mw=o.matrix_world;inv=mw.inverted_safe()
            for i in comp[0]:o.data.vertices[i].co=inv@transform@mw@o.data.vertices[i].co
            o.data.update()
        return
    if op not in ('bend','twist','taper'):raise ValueError('Unknown edit.')
    amount=float(args['amount']);span=max(hi[axis]-lo[axis],1e-8);other=[i for i in range(3) if i!=axis];a,b=other
    for o in obs:
        make_unique(o);mw=o.matrix_world.copy();inv=mw.inverted_safe()
        for v in o.data.vertices:
            if comp and v.index not in comp[0]:continue
            pos=mw@v.co;t=(pos[axis]-lo[axis])/span
            if op=='taper':
                f=max(.03,1+(amount/100)*t)
                for i in other:pos[i]=pivot[i]+(pos[i]-pivot[i])*f
            elif op=='twist':
                ang=math.radians(amount)*t;x=pos[a]-pivot[a];y=pos[b]-pivot[b]
                pos[a]=pivot[a]+math.cos(ang)*x-math.sin(ang)*y;pos[b]=pivot[b]+math.sin(ang)*x+math.cos(ang)*y
            else:
                ang=math.radians(amount)*t
                if abs(amount)>1e-6:
                    r=span/math.radians(amount);x=pos[a]-pivot[a]
                    pos[a]=pivot[a]+r*(1-math.cos(ang))+x*math.cos(ang)
                    pos[axis]=lo[axis]+r*math.sin(ang)-x*math.sin(ang)
            v.co=inv@pos
        o.data.update()

def export(path):
    if not meshes():raise ValueError('Add a mesh before exporting.')
    path=str(Path(path).resolve());ext=Path(path).suffix.lower()
    if ext=='.glb':bpy.ops.export_scene.gltf(filepath=path,export_format='GLB')
    elif ext=='.gltf':bpy.ops.export_scene.gltf(filepath=path,export_format='GLTF_SEPARATE')
    elif ext=='.obj':bpy.ops.wm.obj_export(filepath=path,export_materials=True)
    elif ext=='.stl':bpy.ops.wm.stl_export(filepath=path)
    elif ext=='.ply':bpy.ops.wm.ply_export(filepath=path)
    elif ext=='.blend':bpy.ops.wm.save_as_mainfile(filepath=path,compress=True)
    else:raise ValueError('Unsupported export format.')

def render(args):
    obs=meshes()
    if not obs:raise ValueError('No objects to render.')
    scene=bpy.context.scene;bpy.context.view_layer.update();lo,hi=bounds(obs);center=(lo+hi)*.5
    for o in list(scene.objects):
        if o.type in ('CAMERA','LIGHT'):o.hide_render=True
    az=math.radians(float(args.get('azimuth',40)));el=math.radians(float(args.get('elevation',25)))
    back=V((math.cos(el)*math.cos(az),math.cos(el)*math.sin(az),math.sin(el)))
    right=V((-math.sin(az),math.cos(az),0));up=back.cross(right).normalized()
    pts=[o.matrix_world@V(c) for o in obs for c in o.bound_box]
    xs=[p.dot(right) for p in pts];ys=[p.dot(up) for p in pts]
    span=max(max(xs)-min(xs),max(ys)-min(ys),.01)
    # Center on projected bounding box; square transparent images have consistent framing.
    center+=right*((min(xs)+max(xs))/2-center.dot(right))+up*((min(ys)+max(ys))/2-center.dot(up))
    camera=bpy.data.objects.new('Studio render camera',bpy.data.cameras.new('Camera'));scene.collection.objects.link(camera)
    camera.location=center+back*max(1,span*3);camera.rotation_euler=Matrix((right,up,back)).transposed().to_euler();camera.data.type='ORTHO';camera.data.ortho_scale=span*1.12
    camera.data.clip_start=max(.00001,span*.00001);camera.data.clip_end=max(1000,span*10);scene.camera=camera
    sun=bpy.data.objects.new('Studio sunlight',bpy.data.lights.new('Sun','SUN'));scene.collection.objects.link(sun);sun.data.energy=2.3;sun.rotation_euler=(.4,-.6,-.55);sun.data.angle=.3
    scene.world=bpy.data.worlds.new('Studio world');scene.world.use_nodes=True
    scene.world.node_tree.nodes['Background'].inputs[0].default_value=(.6,.65,.74,1);scene.world.node_tree.nodes['Background'].inputs[1].default_value=.8
    scene.render.engine='CYCLES';scene.cycles.device='CPU';scene.cycles.samples=int(args.get('samples',12));scene.cycles.use_denoising=False
    size=int(args.get('size',768));scene.render.resolution_x=size;scene.render.resolution_y=size;scene.render.resolution_percentage=100
    scene.render.film_transparent=bool(args.get('transparent',True));scene.render.image_settings.file_format='PNG';scene.render.image_settings.color_mode='RGBA'
    scene.view_settings.view_transform='AgX';scene.render.filepath=str(Path(args['output']).resolve());bpy.ops.render.render(write_still=True)

def main():
    a=json.loads(Path(sys.argv[sys.argv.index('--')+1]).read_text(encoding='utf8'));op=a['op'];created=None
    if op in ('new','open','demo'):
        wipe()
        if op=='open':
            if Path(a['path']).suffix.lower()=='.blend':bpy.ops.wm.open_mainfile(filepath=str(Path(a['path']).resolve()))
            else:do_import(a['path'])
        if op=='demo':
            primitive({'shape':'Cube','size':1.4,'location':[-.8,0,.7],'color':'#6fa8a1'})
            primitive({'shape':'Sphere','size':1.2,'location':[.9,0,.6],'color':'#e3a46d'})
            primitive({'shape':'Cone','size':.7,'location':[-.8,0,1.75],'color':'#8eab6f'})
    else:
        bpy.ops.wm.open_mainfile(filepath=a['input'])
        if op=='merge':do_import(a['path'])
        elif op=='primitive':primitive(a);created=bpy.context.object.name
        elif op=='edit':change(a)
        elif op=='surface':creative.surface(a,target(a),material)
        elif op=='paint_prepare':surface_paint_worker.prepare(target(a)[0])
        elif op=='surface_paint':surface_paint_worker.commit(target(a)[0],a['layers'],material,material_rgb)
        elif op=='text':created=creative.text_mesh(a,material).name
        elif op=='sketch':created=creative.sketch(a,material).name
        elif op=='drag_object':
            obj=target(a)[0];transform=Matrix(a['matrix'])
            if a.get('moving'):
                obj.matrix_world=transform@obj.matrix_world
            else:
                # Bake screen-axis scaling in local coordinates to preserve shear
                # on rotated meshes. Apply the same transform to attached meshes.
                for o in [obj]+list(obj.children_recursive):
                    if o.type!='MESH':continue
                    make_unique(o);world=o.matrix_world.copy()
                    o.data.transform(world.inverted_safe()@transform@world,shape_keys=True)
                    o.data.update()
        elif op=='doodle':created=creative.outline(a,material).name
        elif op=='picture':created=creative.picture(a,material,target(a)[0] if a.get('wrap') else None).name
        elif op=='brush':
            try:changed=brush_engine.stroke(a)
            except ValueError as exc:
                Path(a['preview']).write_text(json.dumps({'brush_error':str(exc)}));return
            if not changed:
                Path(a['preview']).write_text(json.dumps({'brush_no_change':True}));return
        elif op=='subdivide':brush_engine.subdivide(target(a)[0])
        elif op=='export':export(a['output']);return
        elif op=='render':render(a);return
        elif op=='inspect':preview(Path(a['preview']));return
        else:raise ValueError('Unknown operation '+op)
    bpy.context.view_layer.update()
    bpy.context.preferences.filepaths.save_version=0
    bpy.ops.wm.save_as_mainfile(filepath=a['snapshot'],compress=True)
    preview(Path(a['preview']),created)

if __name__=='__main__':
    try:main()
    except ValueError as exc:
        # Expected rejected edits should report a short actionable explanation,
        # rather than make the desktop UI display an entire Blender traceback.
        try:
            cfg=json.loads(Path(sys.argv[sys.argv.index('--')+1]).read_text(encoding='utf8'))
            if cfg.get('error'):Path(cfg['error']).write_text(json.dumps({'message':str(exc)}),encoding='utf8')
            elif cfg.get('preview'):Path(cfg['preview']).write_text(json.dumps({'operation_error':str(exc)}),encoding='utf8')
        except (OSError,ValueError,KeyError,IndexError):pass
        print('Operation not applied: '+str(exc),file=sys.stderr)
        sys.exit(2)
