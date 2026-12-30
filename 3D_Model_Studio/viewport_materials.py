"""Blender-side extraction for interactive material preview; no rendering calls."""
import base64, zlib
import numpy as np
from surface_paint_worker import inspect as inspect_paint

def uv_info(node,mesh):
    uv=mesh.uv_layers.active
    # GLTF often connects an explicit UV Map, optionally via a Mapping node.
    socket=node.inputs.get('Vector');mapping=None
    if socket and socket.is_linked:
        n=socket.links[0].from_node
        if n.type=='MAPPING':
            loc=n.inputs['Location'].default_value;rot=n.inputs['Rotation'].default_value;scale=n.inputs['Scale'].default_value
            mapping=[list(loc),list(rot),list(scale)]
            inp=n.inputs['Vector'];n=inp.links[0].from_node if inp.is_linked else None
        if n and n.type=='UVMAP' and n.uv_map:
            uv=mesh.uv_layers.get(n.uv_map) or uv
    return uv,mapping

class MaterialExporter:
    def __init__(self):
        self.images={};self.ids={};self.total_pixels=0
    def image(self,img):
        key=img.as_pointer()
        if key in self.ids:return self.ids[key]
        self.ids[key]=None
        try:
            w,h=map(int,img.size)
            if not w or not h or w*h>34_000_000:return None
            # Bound the proxy memory; full-resolution images stay in Blender.
            scale=min(1,1024/max(w,h));nw,nh=max(1,round(w*scale)),max(1,round(h*scale))
            if self.total_pixels+nw*nh>12_000_000:return None
            buf=np.empty(len(img.pixels),np.float32);img.pixels.foreach_get(buf)
            pix=buf.reshape((h,w,4))
            yy=np.minimum(h-1,((np.arange(nh)+.5)*h/nh).astype(int))
            xx=np.minimum(w-1,((np.arange(nw)+.5)*w/nw).astype(int))
            rgba=pix[yy[:,None],xx[None,:]]
            # Blender float images are scene-linear; byte textures are display encoded.
            if img.is_float and img.colorspace_settings.name not in ('Non-Color','Raw'):
                rgba=rgba.copy();v=np.clip(rgba[:,:,:3],0,1);rgba[:,:,:3]=np.where(v<=.0031308,12.92*v,1.055*v**(1/2.4)-.055)
            raw=np.ascontiguousarray(np.clip(rgba*255+.5,0,255).astype(np.uint8))
            ident=str(len(self.images));self.images[ident]={'width':nw,'height':nh,'rgba_zlib':base64.b64encode(zlib.compress(raw.tobytes(),3)).decode('ascii')}
            self.ids[key]=ident;self.total_pixels+=nw*nh;return ident
        except (ValueError, RuntimeError, MemoryError, AttributeError):return None
    def info(self,mat,mesh):
        d={'roughness':.5,'metallic':0.,'specular':.5,'alpha':1.,'use_image_alpha':False,'image':None,'extension':'REPEAT'}
        ok,reason,paint_node=inspect_paint(mat,mesh)
        d.update(paintable=ok,paint_reason=reason,paint_needs_uv=reason=='This solid mesh needs a UV layout before painting.')
        uv=mesh.uv_layers.active if ok and paint_node is None else None;mapping=None
        if mat is None:return d,uv,mapping
        p=next((n for n in mat.node_tree.nodes if n.type=='BSDF_PRINCIPLED'),None) if mat.use_nodes and mat.node_tree else None
        if not p:
            d['roughness']=float(mat.roughness);d['metallic']=float(mat.metallic);return d,uv,mapping
        for prop,name in [('roughness','Roughness'),('metallic','Metallic'),('specular','Specular IOR Level'),('alpha','Alpha')]:
            s=p.inputs.get(name)
            if s is not None:d[prop]=float(s.default_value)
        base=p.inputs['Base Color']
        if base.is_linked:
            node=base.links[0].from_node
            if node.type=='TEX_IMAGE' and node.image:
                uv,mapping=uv_info(node,mesh)
                if uv is not None:
                    d['image']=self.image(node.image);d['extension']=node.extension
                    if d['image'] is None:d['paintable']=False;d['paint_reason']='Image preview exceeds the viewport texture limit.'
                    alpha=p.inputs['Alpha']
                    d['use_image_alpha']=bool(alpha.is_linked and alpha.links[0].from_node==node)
                    if d['use_image_alpha']:d['alpha']=1.
        # Direct numeric roughness/metallicity are the Studio finishes.
        # Linked maps from imported or complex materials use their numeric defaults.
        return d,uv,mapping
    @staticmethod
    def tri_uv(uv,mapping,loops):
        if uv is None:return None
        coords=[tuple(uv.data[i].uv) for i in loops]
        if mapping:
            import math
            loc,rot,scale=mapping;cs,sn=math.cos(rot[2]),math.sin(rot[2])
            coords=[(u*scale[0]*cs-v*scale[1]*sn+loc[0],u*scale[0]*sn+v*scale[1]*cs+loc[1]) for u,v in coords]
        return [round(float(t),6) for p in coords for t in p]
