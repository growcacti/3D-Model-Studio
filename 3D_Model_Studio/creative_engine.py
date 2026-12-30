"""Geometry and material operations executed inside Blender, never system Python."""
import math
import bpy, bmesh
from mathutils import Vector as V
from mathutils.bvhtree import BVHTree

FINISHES={'Matte':(.85,0), 'Glossy':(.19,0), 'Polished metal':(.16,1), 'Dull metal':(.65,1), 'Satin':(.42,0)}

def finish(mat,name):
    from brush_engine import shader
    p=shader(mat)
    if not p: raise ValueError('This material has no Principled shader.')
    rough,metal=FINISHES[name]
    for key,val in [('Roughness',rough),('Metallic',metal)]:
        socket=p.inputs[key]
        for link in list(socket.links):mat.node_tree.links.remove(link)
        socket.default_value=val

def image_material(path,material,name,alpha=False):
    m=material(name,'#ffffff')
    p=m.node_tree.nodes.get('Principled BSDF')
    node=m.node_tree.nodes.new('ShaderNodeTexImage')
    node.image=bpy.data.images.load(path,check_existing=False);node.image.pack()
    node.extension='REPEAT' if not alpha else 'CLIP'
    m.node_tree.links.new(node.outputs['Color'],p.inputs['Base Color'])
    if alpha:
        m.node_tree.links.new(node.outputs['Alpha'],p.inputs['Alpha'])
        if hasattr(m,'surface_render_method'):m.surface_render_method='DITHERED'
        elif hasattr(m,'blend_method'):m.blend_method='CLIP'
    return m

def uv_project(o):
    # Smart UV projection gives otherwise untextured meshes useful UV islands.
    bpy.ops.object.select_all(action='DESELECT');o.select_set(True);bpy.context.view_layer.objects.active=o
    bpy.ops.object.mode_set(mode='EDIT');bpy.ops.mesh.select_all(action='SELECT')
    try:bpy.ops.uv.smart_project(island_margin=.02)
    finally:bpy.ops.object.mode_set(mode='OBJECT')

def surface(a,objects,material):
    from brush_engine import shader
    for o in objects:
        if o.data.users>1:o.data=o.data.copy()
        if a.get('image'):
            if not o.data.uv_layers:uv_project(o)
            mat=image_material(a['image'],material,'Studio texture')
            finish(mat,a['finish'])
            slot=len(o.data.materials);o.data.materials.append(mat)
            for p in o.data.polygons:p.material_index=slot
        else:
            if not o.material_slots:o.data.materials.append(material('Studio finish','#7ac4af'))
            # Preserve original base color and image/vertex paint links, isolate other meshes.
            for i,s in enumerate(o.material_slots):
                m=s.material.copy() if s.material else material('Studio finish','#7ac4af')
                if not m.use_nodes:
                    base=m.diffuse_color[:];m.use_nodes=True
                    if shader(m):shader(m).inputs['Base Color'].default_value=base
                if not shader(m):raise ValueError('Cannot change a non-Principled material without replacing it.')
                finish(m,a['finish']);s.material=m

def text_mesh(a,material):
    curve=bpy.data.curves.new('Raised lettering','FONT')
    curve.body=a['text'];curve.size=float(a['size']);curve.extrude=float(a['depth'])/2
    curve.bevel_depth=float(a.get('bevel',0));curve.bevel_resolution=3
    if a.get('font'):curve.font=bpy.data.fonts.load(a['font'])
    o=bpy.data.objects.new('Text '+a['text'][:35],curve);bpy.context.collection.objects.link(o)
    o.location=a['location'];o.rotation_euler=(math.pi/2,0,0) if a.get('upright',True) else (0,0,0)
    bpy.ops.object.select_all(action='DESELECT');o.select_set(True);bpy.context.view_layer.objects.active=o
    bpy.ops.object.convert(target='MESH');o=bpy.context.object
    o.data.materials.append(material('Text color',a['color']))
    if not o.data.polygons:raise ValueError('No visible lettering.')
    uv_project(o)
    # Rest on ground
    bpy.context.view_layer.update();o.location.z-=min((o.matrix_world@v.co).z for v in o.data.vertices)
    return o

def outline(a,material):
    pts=[tuple(map(float,p)) for p in a['points']]
    if len(pts)<3 or len(pts)>600:raise ValueError('Draw a closed outline with 3–600 points.')
    def orient(a,b,c):return (b[0]-a[0])*(c[1]-a[1])-(b[1]-a[1])*(c[0]-a[0])
    n=len(pts)
    for i in range(n):
        for j in range(i+2,n):
            if i==0 and j==n-1:continue
            a1,b1=pts[i],pts[(i+1)%n];c,d=pts[j],pts[(j+1)%n]
            if orient(a1,b1,c)*orient(a1,b1,d)<0 and orient(c,d,a1)*orient(c,d,b1)<0:
                raise ValueError('Outline crosses itself. Draw one simple closed contour.')
    area=sum(pts[i][0]*pts[(i+1)%n][1]-pts[(i+1)%n][0]*pts[i][1] for i in range(n))
    if abs(area)<1e-8:raise ValueError('Outline has no area.')
    if area<0:pts.reverse()
    depth=float(a['depth']);vs=[(x,y,z) for z in (0,depth) for x,y in pts]
    faces=[tuple(reversed(range(n))),tuple(range(n,2*n))]
    faces.extend((i,(i+1)%n,(i+1)%n+n,i+n) for i in range(n))
    if a.get('flat'):vs=vs[:n];faces=[tuple(range(n))]
    m=bpy.data.meshes.new('Doodle mesh');m.from_pydata(vs,[],faces);m.update()
    bm=bmesh.new();bm.from_mesh(m);bmesh.ops.triangulate(bm,faces=list(bm.faces));bmesh.ops.recalc_face_normals(bm,faces=list(bm.faces));bm.to_mesh(m);bm.free()
    if a.get('soft') and not a.get('flat'):bevel_mesh(m,depth*.28)
    o=bpy.data.objects.new('2D Shape' if a.get('flat') else '3D Doodle',m);bpy.context.collection.objects.link(o);o.location=a['location'];m.materials.append(material('Doodle color',a['color']))
    uv_project(o);return o

def picture(a,material,target=None):
    mat=image_material(a['image'],material,'Sticker image' if target else 'Canvas artwork',True)
    aspect=mat.node_tree.nodes.get('Image Texture').image.size
    width=float(a['width']);height=width*aspect[1]/max(1,aspect[0])
    verts=[];uvs=[];faces=[]
    if target is None:
        # A small grid gives the lightweight CPU viewport useful image detail.
        n=48
        for j in range(n+1):
            for i in range(n+1):
                u,v=i/n,j/n
                verts.append(((u-.5)*width,0,v*height));uvs.append((u,v))
        for j in range(n):
            for i in range(n):
                k=j*(n+1)+i;faces.append((k,k+1,k+n+2,k+n+1))
    else:
        cam=a['camera'];az,el=map(math.radians,(cam['azimuth'],cam['elevation']))
        back=V((math.cos(el)*math.cos(az),math.cos(el)*math.sin(az),math.sin(el)))
        right=V((-math.sin(az),math.cos(az),0));up=back.cross(right)
        lo,hi=map(V,cam['bounds']);center=(lo+hi)/2;span=max(max(hi-lo),.000001)
        w,h=cam['width'],cam['height'];scale=min(w,h)*.67/span*cam['zoom']
        x,y=a['point'];center+=right*((x-w/2-cam['pan'][0])/scale)+up*((h/2+cam['pan'][1]-y)/scale)
        world=[target.matrix_world@v.co for v in target.data.vertices]
        tree=BVHTree.FromPolygons(world,[tuple(p.vertices) for p in target.data.polygons])
        origin=center+back*span*4;hit,normal,_,_=tree.ray_cast(origin,-back)
        if hit is None:raise ValueError('Click directly on the selected mesh surface.')
        # Orthographic camera projection onto actual mesh, with a small offset.
        n=48;indices={};offset=max(span*.002,1e-6)
        for j in range(n+1):
            for i in range(n+1):
                u,v=i/n,j/n
                p,normal,_,_=tree.ray_cast(origin+right*((u-.5)*width)+up*((v-.5)*height),-back)
                if p is None:continue
                # Offset along camera ray: avoids mismatched normals on imported meshes.
                indices[i,j]=len(verts);verts.append(tuple(p+back*offset));uvs.append((u,v))
        for j in range(n):
            for i in range(n):
                for tri in (((i,j),(i+1,j),(i+1,j+1)),((i,j),(i+1,j+1),(i,j+1))):
                    if not all(k in indices for k in tri):continue
                    ids=tuple(indices[k] for k in tri)
                    if max((V(verts[ids[k]])-V(verts[ids[(k+1)%3]])).length for k in range(3))>max(width,height)*.16:continue
                    faces.append(ids)
        if not faces:raise ValueError('Sticker could not fit. Try a smaller width or another viewing angle.')
    m=bpy.data.meshes.new('Image surface');m.from_pydata(verts,[],faces);m.update()
    layer=m.uv_layers.new(name='Sticker UV')
    for l in m.loops:layer.data[l.index].uv=uvs[l.vertex_index]
    o=bpy.data.objects.new('Wrapped sticker' if target else '2D Artwork',m);bpy.context.collection.objects.link(o);m.materials.append(mat)
    if target:
        bpy.context.view_layer.update();mw=o.matrix_world.copy();o.parent=target;o['studio_wrapped_sticker']=True;o.matrix_parent_inverse=target.matrix_world.inverted_safe();o.matrix_world=mw
    else:o.location=a['location']
    return o

def texture_preview(mat,mesh,loops,cache):
    """Sample image at triangle UV centroid for a quick preview, not full rendering."""
    if not mat or not mat.use_nodes or not mesh.uv_layers.active:return None
    p=next((n for n in mat.node_tree.nodes if n.type=='BSDF_PRINCIPLED'),None)
    if not p or not p.inputs['Base Color'].is_linked:return None
    node=p.inputs['Base Color'].links[0].from_node
    if node.type!='TEX_IMAGE' or not node.image:return None
    img=node.image;key=img.as_pointer()
    if key not in cache:
        from array import array
        w,h=img.size
        if w*h>16000000 or not w or not h:cache[key]=None
        else:
            pixels=array('f',[0])*len(img.pixels);img.pixels.foreach_get(pixels);cache[key]=(w,h,pixels)
    src=cache[key]
    if not src:return None
    w,h,pixels=src
    uv=mesh.uv_layers.active.data
    u,v=[sum(uv[i].uv[k] for i in loops)/len(loops) for k in (0,1)]
    x=min(w-1,int((max(0,min(1,u)) if node.extension=='CLIP' else u%1)*w));y=min(h-1,int((max(0,min(1,v)) if node.extension=='CLIP' else v%1)*h))
    idx=(y*w+x)*4
    # Blender image pixels for byte images are in display encoding.
    rgb=[round(max(0,min(1,pixels[idx+i]))*255) for i in range(3)]
    if p.inputs['Alpha'].is_linked and pixels[idx+3]<.25:return []
    return rgb

def sketch(a,material):
    """Build a flat ribbon or round tube, or a closed filled/extruded profile."""
    if not a['tube']:return outline(a,material)
    pts=[V((x,y,0)) for x,y in a['points']]
    pts=[v for i,v in enumerate(pts) if i==0 or (v-pts[i-1]).length>1e-7]
    if len(pts)<2:raise ValueError('Draw a longer path for the tube.')
    radius=a['diameter']/2
    if radius<=0:raise ValueError('Choose a positive tube diameter.')
    flat=a['flat'];sides=2 if flat else 20
    verts=[];faces=[]
    for i,p in enumerate(pts):
        tangent=(pts[min(i+1,len(pts)-1)]-pts[max(0,i-1)]).normalized()
        if tangent.length<1e-6:raise ValueError('Avoid doubling straight back along the tube.')
        side=V((-tangent.y,tangent.x,0))
        for j in range(sides):
            theta=j*math.tau/sides
            verts.append(tuple(p+radius*(side*math.cos(theta)+V((0,0,math.sin(theta))))))
        if i:
            for j in range(1 if flat else sides):
                k=(i-1)*sides+j;nextj=(i-1)*sides+(j+1)%sides
                faces.append((k,nextj,nextj+sides,k+sides))
    if not flat:
        faces.extend([tuple(reversed(range(sides))),tuple(range(len(verts)-sides,len(verts)))])
    m=bpy.data.meshes.new('Path');m.from_pydata(verts,[],faces);m.update()
    o=bpy.data.objects.new('Ribbon' if flat else 'Tube',m);bpy.context.collection.objects.link(o)
    o.location=a['location']
    if not flat:
        o.location.z+=radius
        for poly in m.polygons:poly.use_smooth=len(poly.vertices)==4
        if a['soft']:bevel_mesh(m,radius*.24,1.16)
    m.materials.append(material('Path color',a['color']));uv_project(o);return o

def bevel_mesh(m,amount,angle=.42):
    bm=bmesh.new();bm.from_mesh(m);bm.normal_update()
    edges=[e for e in bm.edges if e.is_manifold and e.calc_face_angle(0)>angle]
    if edges:
        res=bmesh.ops.bevel(bm,geom=edges,offset=amount,segments=4,profile=.5,affect='EDGES',clamp_overlap=True)
        for face in res['faces']:face.smooth=True
    bm.normal_update();bm.to_mesh(m);bm.free();m.update()
