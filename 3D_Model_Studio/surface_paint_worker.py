"""Blender-side commit of transparent UV paint layers. All mesh geometry is retained."""
import bpy
import numpy as np
from pathlib import Path
from brush_engine import shader,srgb

def inspect(mat,mesh):
    """Return eligibility, reason, and direct base color image node, if any."""
    if mat and mat.use_nodes:
        p=shader(mat)
        if not p:return False,'This material has no Principled shader.',None
        base=p.inputs['Base Color']
        if base.is_linked:
            node=base.links[0].from_node
            if node.type!='TEX_IMAGE' or not node.image:
                return False,'This material has procedural or vertex-color links. Use the original Vertex/Face paint tools, or apply a solid/image material first.',None
            img=node.image
            if img.is_float or img.source not in ('FILE','GENERATED') or img.colorspace_settings.name not in ('sRGB','sRGB - Texture'):
                return False,'Surface paint requires a standard 8-bit sRGB image.',None
            w,h=img.size
            if not w or not h or w*h>16777216:return False,'Image is unavailable or larger than 16 megapixels.',None
            # Do not unintentionally alter an image that also drives other shader inputs.
            for link in node.outputs['Color'].links:
                if link.to_node!=p or link.to_socket!=base:
                    return False,'The base image also drives another shader input. Apply a separate color texture first.',None
            for link in node.outputs['Alpha'].links:
                if link.to_node!=p or link.to_socket!=p.inputs['Alpha']:
                    return False,'The image alpha also drives another shader input.',None
            pin=node.inputs.get('Vector')
            if pin and pin.is_linked:
                link=pin.links[0];src=link.from_node;outname=link.from_socket.name
                if src.type=='MAPPING':
                    if src.vector_type!='POINT' or abs(src.inputs['Rotation'].default_value[0])+abs(src.inputs['Rotation'].default_value[1])>1e-6:
                        return False,'This texture uses a nonstandard mapping transform.',None
                    inp=src.inputs['Vector'];link=inp.links[0] if inp.is_linked else None;src=link.from_node if link else None;outname=link.from_socket.name if link else ''
                if src is None or not (src.type=='UVMAP' or (src.type=='TEX_COORD' and outname=='UV')):
                    return False,'Surface painting needs image textures mapped using UV coordinates.',None
            if not mesh.uv_layers:return False,'Image has no UV map. Apply a UV-mapped texture first.',None
            return True,'',node
    if not mesh.uv_layers:return False,'This solid mesh needs a UV layout before painting.',None
    return True,'',None

def prepare(obj):
    if obj.data.uv_layers:return
    # Only generate UVs on meshes without existing UV coordinates and with
    # solid base materials, to avoid changing the appearance of imported maps.
    for slot in obj.material_slots:
        m=slot.material;p=shader(m)
        if m and m.use_nodes and (not p or p.inputs['Base Color'].is_linked):
            raise ValueError('Cannot automatically unwrap an existing linked material. Apply a solid material first.')
    if obj.data.users>1:obj.data=obj.data.copy()
    from creative_engine import uv_project
    uv_project(obj)

def pixels(image):
    w,h=map(int,image.size)
    buf=np.empty(len(image.pixels),np.float32);image.pixels.foreach_get(buf)
    return buf.reshape(h,w,4)

def commit(obj,layers,material,material_rgb):
    if not layers:raise ValueError('No painted pixels.')
    if obj.data.users>1:obj.data=obj.data.copy()
    if not obj.material_slots:obj.data.materials.append(material('Studio paint base','#%02x%02x%02x'%tuple(material_rgb(None))))
    for entry in layers:
        slot=int(entry['slot'])
        if not 0<=slot<len(obj.material_slots):raise ValueError('The painted material slot no longer exists.')
        old=obj.material_slots[slot].material
        ok,reason,old_node=inspect(old,obj.data)
        if not ok:raise ValueError(reason)
        m=old.copy() if old else material('Studio paint base','#%02x%02x%02x'%tuple(material_rgb(None)))
        if not m.use_nodes:
            color=m.diffuse_color[:];rough,metal=m.roughness,m.metallic;m.use_nodes=True;shader(m).inputs['Base Color'].default_value=color;shader(m).inputs['Roughness'].default_value=rough;shader(m).inputs['Metallic'].default_value=metal
        p=shader(m);base=p.inputs['Base Color']
        node=m.node_tree.nodes.get(old_node.name) if old_node else None
        overlay_img=bpy.data.images.load(str(Path(entry['path']).resolve()),check_existing=False)
        try:
            overlay=pixels(overlay_img);oh,ow=overlay.shape[:2]
            if node and node.image:
                original=node.image;sw,sh=map(int,original.size);src=pixels(original)
                factor=max(1.,max(ow,oh)/max(sw,sh));w,h=max(1,round(sw*factor)),max(1,round(sh*factor))
                if w==sw and h==sh:out=src.copy()
                else:
                    xx=np.minimum(sw-1,((np.arange(w)+.5)*sw/w).astype(int));yy=np.minimum(sh-1,((np.arange(h)+.5)*sh/h).astype(int))
                    out=src[yy[:,None],xx[None,:]].copy()
            else:
                w,h=ow,oh
                out=np.empty((h,w,4),np.float32)
                # Preview and exported 8-bit images use display-encoded RGB.
                out[:,:,:3]=np.array(material_rgb(old),np.float32)/255.;out[:,:,3]=1.
            # Preserve original resolution, transparency and detail outside the paint.
            # Sample the paint mask at the base image resolution in bounded row blocks.
            xs=np.minimum(ow-1,((np.arange(w)+.5)*ow/w).astype(np.int32))
            ys=np.minimum(oh-1,((np.arange(h)+.5)*oh/h).astype(np.int32))
            for start in range(0,h,128):
                end=min(h,start+128)
                patch=overlay[ys[start:end,None],xs[None,:]]
                a=patch[:,:,3:4]
                out[start:end,:,:3]=out[start:end,:,:3]*(1-a)+patch[:,:,:3]*a
            image=bpy.data.images.new('Studio Surface Paint',width=w,height=h,alpha=True,float_buffer=False)
            image.colorspace_settings.name='sRGB';image.pixels.foreach_set(np.ascontiguousarray(np.clip(out,0,1),np.float32).ravel())
            image.update();image.pack()
            if node is None:
                node=m.node_tree.nodes.new('ShaderNodeTexImage');node.extension='CLIP'
                uv=m.node_tree.nodes.new('ShaderNodeUVMap');uv.uv_map=obj.data.uv_layers.active.name
                m.node_tree.links.new(uv.outputs['UV'],node.inputs['Vector'])
                m.node_tree.links.new(node.outputs['Color'],base)
            node.image=image
            m.name='Studio Painted Surface'
            obj.material_slots[slot].material=m
        finally:
            bpy.data.images.remove(overlay_img)
