"""Interactive orthographic UV rasterizer for the Tk viewport.

NumPy performs pixel rasterization in bounded batches. This is not a Blender
render, and does not require OpenGL, a GPU, or a background render process.
"""
import base64, zlib, math
import numpy as np
from PIL import Image, ImageDraw

def normalized(v):
    return v / np.maximum(np.linalg.norm(v,axis=-1,keepdims=True),1e-8)

def camera(data,w,h,az,el,zoom,pan):
    lo,hi=np.asarray(data.get('bounds',[[-1]*3,[1]*3]),np.float32)
    center=(lo+hi)*.5;span=max(float(max(hi-lo)),1e-6);a,e=map(math.radians,(az,el))
    basis=np.array([[-math.sin(a),math.cos(a),0],[-math.sin(e)*math.cos(a),-math.sin(e)*math.sin(a),math.cos(e)],[math.cos(e)*math.cos(a),math.cos(e)*math.sin(a),math.sin(e)]],np.float32)
    scale=min(w,h)*.67/span*zoom
    def project(p):
        p=(np.asarray(p,dtype=np.float32)-center)@basis.T
        p[...,0]=p[...,0]*scale+w/2+pan[0]
        p[...,1]=-p[...,1]*scale+h/2+pan[1]
        return p
    return basis,project,lo,center,span

class MaterialViewport:
    def __init__(self):
        self.data_ref=None;self.prepared=None;self.image_ref=None;self.images={}
    def decode_images(self,data):
        images=data.get('images',{})
        if self.image_ref is images:return
        self.image_ref=images;self.images={}
        for key,img in images.items():
            try:
                w,h=int(img['width']),int(img['height'])
                if not 0<w<=1024 or not 0<h<=1024:continue
                obj=zlib.decompressobj();raw=obj.decompress(base64.b64decode(img['rgba_zlib']),w*h*4+1)
                if len(raw)!=w*h*4:continue
                self.images[key]=np.frombuffer(raw,np.uint8).reshape(h,w,4)
            except (ValueError,KeyError,zlib.error):continue
    def prepare(self,data):
        # A live stroke changes triangle coordinates in place; don't cache these.
        live=data.get('live_geometry',False)
        self.decode_images(data)
        if not live and self.data_ref is data:return self.prepared
        verts=[];normals=[];smooth=[];uv=[];base=[];props=[];matids=[];lookup=[None];objects=[];faces=[];materials=[];stickers=[]
        for o in data.get('objects',[]):
            rows=o.get('triangles',[])
            if not rows:continue
            cols=o.get('colors') or [[140,150,156]]
            infos=o.get('material_info') or [{} for c in cols]
            start=len(materials);materials.extend(infos)
            geom=np.asarray([r[2:11] for r in rows],np.float32).reshape(-1,3,3)
            n=len(rows);verts.append(geom)
            faces.extend(r[0] for r in rows);objects.extend([o['name']]*n);stickers.extend([bool(o.get('is_sticker'))]*n)
            original_normals=o.get('tri_normals') or [None]*n
            sm=np.asarray([x is not None for x in original_normals]);smooth.extend(sm)
            cn=np.asarray([x if x is not None else [0]*9 for x in original_normals],np.float32).reshape(-1,3,3)
            if live and o.get('live_deform') and np.any(sm) and o.get('vertex_ids'):
                # Recompute smoothly averaged normals on deforming triangles.
                ids=np.asarray(o['vertex_ids'],np.int32);keys,inv=np.unique(ids,return_inverse=True);inv=inv.reshape(ids.shape)
                fn=np.cross(geom[:,1]-geom[:,0],geom[:,2]-geom[:,0]);acc=np.zeros((len(keys),3),np.float32)
                for j in range(3):np.add.at(acc,inv[sm,j],fn[sm])
                cn[sm]=normalized(acc)[inv[sm]]
            normals.append(cn)
            original_uvs=o.get('tri_uvs') or [None]*n
            uv.append(np.asarray([x if x is not None else [0]*6 for x in original_uvs],np.float32).reshape(-1,3,2))
            overrides=o.get('preview_painted',set())
            for i,r in enumerate(rows):
                mi=min(len(infos)-1,max(0,int(r[1])));d=infos[mi]
                is_override=i in overrides
                color=r[11:14] if len(r)>=14 else cols[min(mi,len(cols)-1)]
                base.append(color)
                # A live face-paint stroke should obscure the previous image.
                matids.append(-1 if is_override or original_uvs[i] is None else start+mi)
                props.append((.65 if is_override else d.get('roughness',.5),0. if is_override else d.get('metallic',0),d.get('specular',.5),1. if is_override else d.get('alpha',1)))
                lookup.append((o['name'],int(r[0]),int(r[1])))
        if not verts:result=None
        else:result=dict(verts=np.concatenate(verts),normals=np.concatenate(normals),smooth=np.asarray(smooth),uv=np.concatenate(uv),base=np.asarray(base,np.float32)/255.,props=np.asarray(props,np.float32),matids=np.asarray(matids,np.int32),lookup=lookup,objects=np.asarray(objects),faces=np.asarray(faces),materials=materials,stickers=np.asarray(stickers,bool))
        if not live:self.data_ref=data;self.prepared=result
        return result
    def render(self,data,width,height,az,el,zoom,pan=(0,0),selected=None,face=None,grid=True,background='#192126',lighting='Studio',show_selection=True,finish_override=None):
        w,h=max(2,int(width)),max(2,int(height))
        img=Image.new('RGB',(w,h),background);d=ImageDraw.Draw(img)
        basis,project,lo,center,span=camera(data,w,h,az,el,zoom,pan)
        if grid:
            r=span*.85
            for k in range(-5,6):
                a=r*k/5
                for v1,v2 in [((center[0]+a,center[1]-r,lo[2]),(center[0]+a,center[1]+r,lo[2])),((center[0]-r,center[1]+a,lo[2]),(center[0]+r,center[1]+a,lo[2]))]:
                    p=project(v1);q=project(v2);d.line((tuple(p[:2]),tuple(q[:2])),fill=(48,60,64))
        p=self.prepare(data)
        if p is None:return img,Image.new('RGB',(w,h)),[None]
        images=self.images if not data.get('live_images') else {**self.images,**data['live_images']}
        verts=p['verts'];screen=project(verts);n=len(verts)
        props=p['props']
        if finish_override:
            target,rough,metal=finish_override
            mask=np.ones(n,bool) if target=='*' else p['objects']==target
            props=props.copy();props[mask,0]=rough;props[mask,1]=metal
        x,y=screen[:,:,0],screen[:,:,1]
        # Bounding boxes clipped to viewport; each row corresponds to a full triangle.
        x0=np.maximum(0,np.floor(x.min(1)).astype(np.int32));y0=np.maximum(0,np.floor(y.min(1)).astype(np.int32))
        x1=np.minimum(w-1,np.ceil(x.max(1)).astype(np.int32));y1=np.minimum(h-1,np.ceil(y.max(1)).astype(np.int32))
        bw=np.maximum(0,x1-x0+1);bh=np.maximum(0,y1-y0+1)
        e1=screen[:,1]-screen[:,0];e2=screen[:,2]-screen[:,0]
        det=e1[:,0]*e2[:,1]-e1[:,1]*e2[:,0]
        counts=bw.astype(np.int64)*bh
        visible=np.flatnonzero((counts>0)&(np.abs(det)>1e-7))
        normal=normalized(np.cross(verts[:,1]-verts[:,0],verts[:,2]-verts[:,0])@basis.T)
        normal=np.where(normal[:,2:3]<0,-normal,normal)
        corner=p['normals']@basis.T
        # Orient two-sided surface normals toward the camera.
        corner=np.where(corner[:,:,2:3]<0,-corner,corner)
        transparent=props[:,3]<.999
        for mi,mat in enumerate(p['materials']):
            if (mat.get('use_image_alpha') or mat.get('extension')=='CLIP') and mat.get('image') in images:transparent|=(p['matids']==mi)
        rgba=np.array(img,np.uint8).reshape(-1,3);zbuf=np.full(w*h,-np.inf,np.float32);pick=np.zeros(w*h,np.uint32)
        selected_mask=(p['objects']==selected) if show_selection and selected is not None else np.zeros(n,bool)
        highlight_mask=selected_mask & (p['faces']==face) if face is not None else np.zeros(n,bool)
        light=np.array([-.42,.56,.72] if lighting=='Studio' else [.55,.26,.8] if lighting=='Warm side' else [0.,.1,1.],np.float32)
        light=normalized(light);halfvec=normalized(light+np.array([0,0,1],np.float32));fill=normalized(np.array([.65,-.22,.72],np.float32))
        def samples(ids,a,b):
            c=1-a-b;uvs=p['uv'][ids]
            tex_uv=uvs[:,0]*c[:,None]+uvs[:,1]*a[:,None]+uvs[:,2]*b[:,None]
            color=p['base'][ids].copy();alpha=props[ids,3].copy()
            mi=p['matids'][ids]
            for j in np.unique(mi):
                if j<0:continue
                info=p['materials'][j];tex=images.get(info.get('image'))
                if tex is None:continue
                mask=mi==j;uv=tex_uv[mask];ext=info.get('extension','REPEAT')
                outside=np.any((uv<0)|(uv>1),axis=1)
                if ext=='REPEAT':uv=uv%1.
                elif ext=='MIRROR':uv=1-np.abs(uv%2-1)
                else:uv=np.clip(uv,0,1)
                th,tw=tex.shape[:2];tx=uv[:,0]*(tw-1);ty=uv[:,1]*(th-1)
                ix=tx.astype(np.int32);iy=ty.astype(np.int32);dx=(tx-ix)[:,None];dy=(ty-iy)[:,None]
                ix1=np.minimum(ix+1,tw-1);iy1=np.minimum(iy+1,th-1)
                v=(tex[iy,ix]*(1-dx)+tex[iy,ix1]*dx)*(1-dy)+(tex[iy1,ix]*(1-dx)+tex[iy1,ix1]*dx)*dy
                color[mask]=v[:,:3]/255.
                aa=v[:,3]/255. if info.get('use_image_alpha') else np.ones(len(v))
                if ext=='CLIP':aa[outside]=0
                alpha[mask]*=aa
            return color,alpha
        def shade(ids,a,b,color):
            c=1-a-b;nn=normal[ids].copy();sm=p['smooth'][ids]
            if np.any(sm):
                v=corner[ids[sm]]
                nn[sm]=normalized(v[:,0]*c[sm,None]+v[:,1]*a[sm,None]+v[:,2]*b[sm,None])
            # Studio lighting: ambient/fill and a specular lobe, plus a simple
            # reflection environment whose highlights broaden with roughness.
            rough=np.clip(props[ids,0],.045,1);metal=np.clip(props[ids,1],0,1);spec=np.clip(props[ids,2],0,1)
            diffuse=.29+.62*np.maximum(np.einsum('ij,j->i',nn,light),0)+.18*np.maximum(np.einsum('ij,j->i',nn,fill),0)
            exponent=2+92*(1-rough)**2
            glint=np.maximum(np.einsum('ij,j->i',nn,halfvec),0)**exponent
            reflected=2*nn*nn[:,2:3];reflected[:,2]-=1
            ridge=np.maximum(0,1-np.abs(reflected[:,0]+.43)/(rough*.55+.13)) * np.maximum(0,1-np.abs(reflected[:,1]-.32)/(rough*.45+.24))
            env=.22+.20*np.maximum(reflected[:,1],0)+(.52-.22*rough)*ridge
            # mix dielectric white specular and metallic, base-tinted reflection
            result=color*(diffuse*(1-metal*.82))[:,None]+color*(metal*(env+.62*glint*(1-rough*.75)))[:,None]
            result+=(spec*(1-metal)*(.58*(1-rough)**1.6*glint+.055*ridge*(1-rough)))[:,None]
            if lighting=='Warm side':result*=np.array([1.05,1.,.90],np.float32)
            elif lighting=='Texture only':result=color.copy()
            # Highlight selected mesh gently so the actual texture remains visible.
            m=selected_mask[ids]
            if np.any(m):result[m]=result[m]*.92+np.array([.40,.70,.60],np.float32)*.08
            result[highlight_mask[ids]]=[1.,.76,.24]
            return np.clip(result*255+.5,0,255).astype(np.uint8)
        def candidates(indices):
            # Batch by bounding-box area to keep memory predictable, even on zoom.
            if not len(indices):return
            cs=np.cumsum(counts[indices]);start=0
            while start<len(indices):
                prev=cs[start-1] if start else 0
                stop=min(len(indices),max(start+1,int(np.searchsorted(cs,prev+250000,side='right'))))
                ts=indices[start:stop];sizes=counts[ts];ct=int(sizes.sum())
                # A single oversized triangle is processed in the same bounded loop.
                prefix=np.cumsum(sizes)-sizes
                for off in range(0,ct,250000):
                    end=min(ct,off+250000);r=np.arange(off,end,dtype=np.int64)
                    k=np.searchsorted(prefix,r,side='right')-1;ids=ts[k];offset=r-prefix[k]
                    px=x0[ids]+offset%bw[ids];py=y0[ids]+offset//bw[ids];dx=px+.5-x[ids,0];dy=py+.5-y[ids,0]
                    a=(dx*e2[ids,1]-dy*e2[ids,0])/det[ids];b=(e1[ids,0]*dy-e1[ids,1]*dx)/det[ids]
                    ok=(a>=-1e-6)&(b>=-1e-6)&(a+b<=1.000001)
                    if not np.any(ok):continue
                    ids=ids[ok];a=a[ok].astype(np.float32);b=b[ok].astype(np.float32);pix=(py[ok]*w+px[ok]).astype(np.int32)
                    z=screen[ids,0,2]+a*e1[ids,2]+b*e2[ids,2]
                    # Tiny depth allowance prevents old conforming decals from flickering across polygon seams.
                    z+=p['stickers'][ids]*span*.0015
                    yield ids,a,b,pix,z
                start=stop
        def nearest(ids,a,b,pix,z,depth):
            # Keep nearest fragment for each pixel within each batch.
            valid=z>=depth[pix]
            if not np.any(valid):return None
            ids,a,b,pix,z=[v[valid] for v in (ids,a,b,pix,z)]
            order=np.lexsort((z,pix));keep=np.r_[pix[order][1:]!=pix[order][:-1],True];ind=order[keep]
            return ids[ind],a[ind],b[ind],pix[ind],z[ind]
        for ids,a,b,pix,z in candidates(visible[~transparent[visible]]):
            top=nearest(ids,a,b,pix,z,zbuf)
            if top is None:continue
            ids,a,b,pix,z=top;color,alpha=samples(ids,a,b)
            rgba[pix]=shade(ids,a,b,color);zbuf[pix]=z;pick[pix]=ids+1
        # Transparent image layers: depth test against opaque geometry; render
        # back-to-front triangles, preserving alpha in the viewport and picking.
        trans=visible[transparent[visible]]
        trans=trans[np.argsort(screen[trans,:,2].mean(1))]
        # Retain the nearest visible layer for each pixel per batch. For most
        # sticker geometry this is exact; intersecting translucent layers approximate.
        tz=zbuf.copy()
        for ids,a,b,pix,z in candidates(trans):
            color,alpha=samples(ids,a,b);ok=(alpha>.03)&(z>=zbuf[pix])
            if not np.any(ok):continue
            ids,a,b,pix,z,color,alpha=[v[ok] for v in (ids,a,b,pix,z,color,alpha)]
            valid=z>=tz[pix]
            if not np.any(valid):continue
            ids,a,b,pix,z,color,alpha=[v[valid] for v in (ids,a,b,pix,z,color,alpha)]
            order=np.lexsort((z,pix));keep=np.r_[pix[order][1:]!=pix[order][:-1],True];ind=order[keep]
            ids,a,b,pix,z,color,alpha=[v[ind] for v in (ids,a,b,pix,z,color,alpha)]
            rgb=shade(ids,a,b,color);rgba[pix]=(rgb*alpha[:,None]+rgba[pix]*(1-alpha[:,None])+.5).astype(np.uint8);tz[pix]=z
            pick[pix[alpha>.12]]=ids[alpha>.12]+1
        out=Image.fromarray(rgba.reshape(h,w,3),'RGB')
        rgb_pick=np.stack([pick&255,(pick>>8)&255,(pick>>16)&255],axis=1).astype(np.uint8)
        return out,Image.fromarray(rgb_pick.reshape(h,w,3),'RGB'),p['lookup']
