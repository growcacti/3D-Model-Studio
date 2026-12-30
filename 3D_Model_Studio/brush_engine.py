"""Full-resolution brush replay in Blender, using orthographic viewport rays.
A stroke is one atomic edit. The UI displays a live, lightweight mesh preview during dragging.
"""
import math
from collections import defaultdict
import bpy,bmesh
from mathutils import Vector
from mathutils.bvhtree import BVHTree
from mathutils.kdtree import KDTree

V=Vector
ATTR='StudioBrushColor'

def clamp(x,a=0.,b=1.):return max(a,min(b,x))
def linear_color(h):
    h=h.lstrip('#')
    def f(v):return v/12.92 if v<=.04045 else ((v+.055)/1.055)**2.4
    return (*[f(int(h[i:i+2],16)/255) for i in (0,2,4)],1.)

def srgb(v):
    v=clamp(v);return round(255*(12.92*v if v<=.0031308 else 1.055*v**(1/2.4)-.055))
def shader(m):
    if m and m.use_nodes:return next((n for n in m.node_tree.nodes if n.type=='BSDF_PRINCIPLED'),None)
    return None
def color_link(m,mesh=None):
    p=shader(m)
    if p and p.inputs['Base Color'].is_linked:
        node=p.inputs['Base Color'].links[0].from_node
        if node.type=='VERTEX_COLOR':return node.layer_name or (mesh.color_attributes.active_color.name if mesh and mesh.color_attributes.active_color else '')
        if node.type=='ATTRIBUTE':return node.attribute_name
    return ''
def sample_color(mesh,material,loop_ids):
    """Optional approximate RGB for the viewport, from actual color corners."""
    name=color_link(material,mesh)
    if not name:return None
    attr=mesh.color_attributes.get(name)
    if not attr:return None
    vals=[]
    for i in loop_ids:
        idx=i if attr.domain=='CORNER' else mesh.loops[i].vertex_index
        vals.append(attr.data[idx].color)
    return [srgb(sum(c[i] for c in vals)/len(vals)) for i in range(3)] if vals else None

def make_unique(o):
    if o.data.users>1:o.data=o.data.copy()

def material_color(m):
    p=shader(m)
    return tuple(p.inputs['Base Color'].default_value) if p else tuple(m.diffuse_color) if m else (.42,.54,.58,1)

def vertex_paint_setup(o):
    """Keep solid material properties; replace base color with a color attribute.
    Reject complex linked base colors instead of discarding textures.
    """
    make_unique(o);m=o.data
    old=[s.material for s in o.material_slots]
    if not old:
        mat=bpy.data.materials.new('Brush base');mat.use_nodes=True;m.materials.append(mat);old=[mat]
    for mat in old:
        p=shader(mat)
        if mat and mat.use_nodes and not p:raise ValueError('Vertex paint needs a Principled or solid material. Use Face paint instead.')
        if p and p.inputs['Base Color'].is_linked and not (color_link(mat,m) and m.color_attributes.get(color_link(mat,m))):
            raise ValueError('This mesh uses a texture or procedural base color. Use Face paint to preserve unpainted textured faces.')
    # Read all old color data BEFORE replacing any material or existing color attribute.
    orig=m.color_attributes.get(ATTR)
    if orig and orig.domain!='CORNER':
        raise ValueError('Existing brush color attribute uses a different domain.')
    values=[None]*len(m.loops)
    for p in m.polygons:
        mat=old[min(p.material_index,len(old)-1)];source=m.color_attributes.get(color_link(mat,m));base=material_color(mat)
        for li in p.loop_indices:
            if source:
                idx=li if source.domain=='CORNER' else m.loops[li].vertex_index
                values[li]=tuple(source.data[idx].color)
            else:values[li]=base
    attr=orig or m.color_attributes.new(name=ATTR,type='FLOAT_COLOR',domain='CORNER')
    for i,c in enumerate(values):
        if c is not None:attr.data[i].color=c
    m.color_attributes.active_color=attr
    m.color_attributes.render_color_index=list(m.color_attributes).index(attr)
    # Independent material copies prevent affecting other meshes sharing materials.
    for i,mat in enumerate(old):
        if mat and color_link(mat,m)==ATTR:continue
        new=mat.copy() if mat else bpy.data.materials.new('Brush material')
        new.use_nodes=True
        p=shader(new)
        if not p:raise ValueError('Vertex paint needs a Principled material.')
        node=new.node_tree.nodes.new('ShaderNodeVertexColor');node.layer_name=ATTR
        for link in list(p.inputs['Base Color'].links):new.node_tree.links.remove(link)
        new.node_tree.links.new(node.outputs['Color'],p.inputs['Base Color'])
        p.inputs['Base Color'].default_value=(1,1,1,1)
        m.materials[i]=new
    return attr

class Surface:
    def __init__(self,o):
        self.o=o;self.m=o.data;self.mw=o.matrix_world.copy();self.inv=self.mw.inverted_safe()
        self.normal_m=self.inv.to_3x3().transposed()
        self.points=[self.mw@v.co for v in self.m.vertices]
        self.bvh=BVHTree.FromPolygons(self.points,[tuple(p.vertices) for p in self.m.polygons],all_triangles=False) if self.m.polygons else None
        self.kd=None;self.normals=None;self.neighbors=None;self.faces_by_vert=None;self.loops_by_vert=None;self.attr=None;self.paint_slot=None
        self.changed=False
    def prepare(self,mode,color):
        if self.kd is not None:return
        make_unique(self.o);self.m=self.o.data
        self.kd=KDTree(len(self.points))
        for i,p in enumerate(self.points):self.kd.insert(p,i)
        self.kd.balance()
        self.normals=[(self.normal_m@v.normal).normalized() for v in self.m.vertices]
        if mode=='Smooth':
            self.neighbors=[[] for _ in self.points]
            for e in self.m.edges:
                a,b=e.vertices;self.neighbors[a].append(b);self.neighbors[b].append(a)
        if mode=='Vertex paint':
            self.attr=vertex_paint_setup(self.o);self.m=self.o.data
            self.loops_by_vert=[[] for _ in self.points]
            for loop in self.m.loops:self.loops_by_vert[loop.vertex_index].append(loop.index)
        if mode=='Face paint':
            self.faces_by_vert=[[] for _ in self.points]
            for poly in self.m.polygons:
                for i in poly.vertices:self.faces_by_vert[i].append(poly.index)
            # Reuse an identical solid brush swatch instead of adding one every stroke.
            name='Studio surface '+color
            mat=bpy.data.materials.get(name)
            if mat is None:
                mat=bpy.data.materials.new(name);mat.use_nodes=True;mat.diffuse_color=linear_color(color)
                shader(mat).inputs['Base Color'].default_value=mat.diffuse_color
            if not self.m.materials:
                base=bpy.data.materials.new('Studio neutral base');base.use_nodes=True;base.diffuse_color=(.42,.54,.58,1);shader(base).inputs['Base Color'].default_value=base.diffuse_color
                self.m.materials.append(base)
            self.paint_slot=next((i for i,slot in enumerate(self.o.material_slots) if slot.material==mat),None)
            if self.paint_slot is None:
                self.paint_slot=len(self.m.materials);self.m.materials.append(mat)
    def weights(self,hit,normal,radius,front,back):
        candidates=self.kd.find_range(hit,radius);out={}
        for pt,i,d in candidates:
            if front:
                # Keep the brush local to the near surface; avoid the far side of thick shells.
                if (pt-hit).dot(back)<-radius*.46:continue
                if self.normals[i].dot(normal)<-.35:continue
            q=clamp(1-d/radius);out[i]=q*q*(3-2*q)
        return out

def camera(cfg):
    c=cfg['camera'];lo,hi=map(V,c['bounds']);center=(lo+hi)/2;span=max(max(hi-lo),1e-6)
    a=math.radians(c['azimuth']);e=math.radians(c['elevation']);rt=V((-math.sin(a),math.cos(a),0))
    up=V((-math.sin(e)*math.cos(a),-math.sin(e)*math.sin(a),math.cos(e)));back=V((math.cos(e)*math.cos(a),math.cos(e)*math.sin(a),math.sin(e)))
    w,h=c['width'],c['height'];scale=min(w,h)*.67/span*c['zoom'];cx=w/2+c['pan'][0];cy=h/2+c['pan'][1]
    def ray(pt):
        return center+rt*((pt[0]-cx)/scale)+up*((cy-pt[1])/scale)+back*span*4,-back
    return ray,rt,up,back,scale

def stroke(cfg):
    mode=cfg['brush'];strength=clamp(float(cfg['strength']));points=cfg['points']
    if not points or len(points)>250:raise ValueError('Invalid brush stroke.')
    if mode not in ('Inflate','Deflate','Smooth','Flatten','Grab','Vertex paint','Face paint'):raise ValueError('Unknown brush.')
    target=cfg.get('object')
    objects=[o for o in bpy.context.scene.objects if o.type=='MESH' and o.data.polygons and (not target or o.name==target)]
    if not objects:raise ValueError('No target mesh. Select an object or choose all meshes.')
    bpy.context.view_layer.update()
    surfaces=[Surface(o) for o in objects];ray,rt,up,back,scale=camera(cfg)
    radius=max(1e-7,float(cfg['radius'])/scale);front=bool(cfg.get('front',True));color=cfg.get('color','#ff9955');rgba=linear_color(color)
    # Stable ray targets from the initial mesh, so each dab follows the mouse
    # even if earlier dabs already displaced the vertices.
    def hit_at(pt):
        origin,d=ray(pt);best=None
        for s in surfaces:
            if not s.bvh:continue
            hit,normal,face,dist=s.bvh.ray_cast(origin,d)
            if hit is not None and (best is None or dist<best[0]):
                best=(dist,s,hit,normal,face)
        return best
    active=0;verts_changed=0;painted_faces=set()
    trail=[points[0]] if mode=='Grab' else points
    for pt in trail:
        result=hit_at(pt)
        if not result:continue
        _,s,hit,n,face=result;active+=1
        # For two-sided faces, orient the ray normal toward the viewer; vertex
        # normals retain the stored outward direction for inflate/deflate.
        surface_normal=n.copy()
        if n.dot(back)<0:n=-n
        s.prepare(mode,color);weights=s.weights(hit,surface_normal,radius,front,back)
        if mode=='Face paint':
            ids={face}
            for i,w in weights.items():
                if w>.02:ids.update(s.faces_by_vert[i])
            for pi in ids:
                p=s.m.polygons[pi];center=s.mw@p.center
                if pi!=face and front and (center-hit).dot(back)<-radius*.46:continue
                p.material_index=s.paint_slot;painted_faces.add((s.o.name,pi));s.changed=True
            continue
        if not weights:continue
        if mode=='Vertex paint':
            for i,w in weights.items():
                f=clamp(strength*w*.7)
                for li in s.loops_by_vert[i]:
                    old=s.attr.data[li].color
                    s.attr.data[li].color=tuple(old[j]*(1-f)+rgba[j]*f for j in range(4))
            s.changed=True;verts_changed+=len(weights);continue
        # Snapshot neighbors before applying each smoothing dab.
        current={i:s.mw@s.m.vertices[i].co for i in weights}
        for i,w in weights.items():
            pos=current[i];f=strength*w
            if mode in ('Inflate','Deflate'):
                normal=s.normals[i]
                # Thin/open surfaces can have either orientation.
                if normal.dot(n)<0:normal=-normal
                delta=normal*radius*f*.19*(1 if mode=='Inflate' else -1)
            elif mode=='Flatten':
                delta=-n*(pos-hit).dot(n)*f*.42
            elif mode=='Smooth':
                nei=s.neighbors[i]
                if not nei:continue
                mean=sum((current[j] if j in current else s.mw@s.m.vertices[j].co for j in nei),V())/len(nei)
                delta=(mean-pos)*f*.48
            else:
                dx=points[-1][0]-points[0][0];dy=points[-1][1]-points[0][1]
                delta=(rt*dx-up*dy)*(f/scale)
            s.m.vertices[i].co=s.inv@(pos+delta)
            s.changed=True;verts_changed+=1
    for s in surfaces:
        if s.changed:s.m.update()
    if not any(s.changed for s in surfaces):
        return False
    print('BRUSH_RESULT',mode,'hits',active,'vertex edits',verts_changed,'painted faces',len(painted_faces),flush=True)
    return True

def subdivide(o):
    if o.type!='MESH':raise ValueError('Select a mesh.')
    if len(o.data.polygons)>100000:raise ValueError('This mesh is already dense; subdivision would make editing slow.')
    if o.data.shape_keys:raise ValueError('Subdivision of shape-key meshes is not supported.')
    make_unique(o);bm=bmesh.new();bm.from_mesh(o.data)
    bmesh.ops.subdivide_edges(bm,edges=list(bm.edges),cuts=1,use_grid_fill=True)
    bm.to_mesh(o.data);bm.free();o.data.update()
