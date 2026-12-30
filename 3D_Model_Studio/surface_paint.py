"""Interactive texture brush: project visible screen strokes into real mesh UVs.

The transparent UV layer is updated in memory while drawing. On mouse-up the
worker applies only these paint pixels to a private copy of the material image.
"""
import math
from pathlib import Path
import numpy as np
from PIL import Image
from material_viewport import camera

ART_BRUSHES=('Paintbrush','Crayon','Pixel Pen','Calligraphy','Oil Paint','Airbrush')

def brush_pattern(style,dx,dy,tx,ty,radius,angle):
    """Return stamp alpha and simulated pigment brightness per texel."""
    r=max(1.,radius);x=dx/r;y=dy/r
    d=np.sqrt(x*x+y*y);edge=np.clip((1-d)*6,0,1)
    # Grain is deterministic in the texture, so it stays put across dabs.
    def grain(x,y):
        z=x.astype(np.uint32)*np.uint32(374761393)+y.astype(np.uint32)*np.uint32(668265263)
        z=(z^(z>>np.uint32(13)))*np.uint32(1274126177)
        return ((z^(z>>np.uint32(16)))&np.uint32(1023)).astype(np.float32)/1023.
    noise=.68*grain(tx,ty)+.32*grain(tx//3,ty//3)
    if style=='Crayon':
        mask=edge*np.where(noise>.44,.26+.74*noise,0.)
        tone=.81+.24*noise
    elif style=='Pixel Pen':
        block=max(2,round(r/3));qx=np.floor((dx+r)/block)*block-r+block/2;qy=np.floor((dy+r)/block)*block-r+block/2
        mask=((np.abs(qx)<=r*.85)&(np.abs(qy)<=r*.85)).astype(np.float32);tone=np.ones_like(mask)
    elif style=='Calligraphy':
        cs, sn=.70710678,-.70710678;u=x*cs+y*sn;v=-x*sn+y*cs
        mask=np.clip((1-np.sqrt((u/.98)**2+(v/.27)**2))*8,0,1);tone=np.ones_like(mask)
    elif style=='Oil Paint':
        u=x*math.cos(angle)+y*math.sin(angle);v=-x*math.sin(angle)+y*math.cos(angle)
        d=np.sqrt((u/1.0)**2+(v/.77)**2);ridge=(np.sin(v*32+u*3)+1)/2
        mask=np.clip((1-d)*8,0,1)*(.58+.42*ridge);tone=.74+.33*ridge+.07*noise
    elif style=='Airbrush':
        mask=np.clip(1-d*d,0,1)**2*.55;tone=np.ones_like(mask)
    else:
        mask=edge;tone=np.ones_like(mask)
    return mask.astype(np.float32),tone.astype(np.float32)

class SurfacePaintStroke:
    def __init__(self,data,renderer,cam,point,color,style,radius,strength,target=None):
        self.original=data;self.style=style;self.color=np.array([int(color[i:i+2],16) for i in (1,3,5)],np.float32)/255.
        self.radius=float(radius);self.strength=float(strength);self.last=None;self.angle=0.;self.cache={};self.cache_count=0
        self.layers={};self.dirty=False;self.warned=False
        self.dw,self.dh=cam['width'],cam['height'];factor=min(1,850/max(self.dw,self.dh))
        self.w=max(2,int(self.dw*factor));self.h=max(2,int(self.dh*factor))
        pan=(cam['pan'][0]*factor,cam['pan'][1]*factor)
        _,pick,lookup=renderer.render(data,self.w,self.h,cam['azimuth'],cam['elevation'],cam['zoom'],pan,grid=False)
        pkt=np.asarray(pick,np.uint32);self.pick=pkt[:,:,0]+(pkt[:,:,1]<<8)+(pkt[:,:,2]<<16)
        x,y=self.to_screen(point);xi=int(x);yi=int(y)
        if not (0<=xi<self.w and 0<=yi<self.h):raise ValueError('Start a brush stroke directly on a visible object.')
        key=int(self.pick[yi,xi])
        if not key:raise ValueError('Start the brush on a visible object.')
        name,face,slot=lookup[key]
        if target and name!=target:raise ValueError('Click the selected mesh, or change Target to All meshes.')
        self.name=name
        self.obj=next(o for o in data['objects'] if o['name']==name)
        self.infos=self.obj['material_info']
        info=self.infos[slot]
        if info.get('paint_needs_uv'):
            raise PaintNeedsUV(name)
        if not info.get('paintable'):
            raise ValueError(info.get('paint_reason') or 'This material cannot be painted directly.')
        self.renderer=renderer;self.source_images=dict(renderer.images)
        self.data=dict(data,objects=[],live_images={})
        self.material_info=[dict(m) for m in self.infos]
        
        offset=1
        for o in data['objects']:
            n=len(o.get('triangles',[]))
            if o is self.obj:
                self.data['objects'].append(dict(o,material_info=self.material_info))
                self.start=offset;self.end=offset+n
            else:self.data['objects'].append(o)
            offset+=n
        _,project,_,_,_=camera(data,self.w,self.h,cam['azimuth'],cam['elevation'],cam['zoom'],pan)
        rows=self.obj['triangles']
        self.screen=project(np.asarray([row[2:11] for row in rows],np.float32).reshape(-1,3,3))[:,:,:2]
        self.slots=np.asarray([row[1] for row in rows],np.int32)
        self.faces=np.asarray([row[0] for row in rows],np.int32)
        self.uvs=self.obj.get('tri_uvs') or [None]*len(rows)
        hit_uv=self.uvs[key-self.start]
        if hit_uv is None or min(hit_uv)<-.0001 or max(hit_uv)>1.0001:
            raise ValueError('This face has an invalid or tiled UV layout. Surface paint needs UV coordinates within the main texture tile.')
        self.rscale=min(self.w/self.dw,self.h/self.dh)
    def to_screen(self,pt):return pt[0]*self.w/self.dw,pt[1]*self.h/self.dh
    def get_layer(self,slot):
        if slot in self.layers:return self.layers[slot]
        info=self.infos[slot]
        if not info.get('paintable'):return None
        source=self.source_images.get(info.get('image'))
        if info.get('image') is not None and source is None:return None
        if source is None:
            w=h=1024;base=np.empty((h,w,4),np.uint8);base[:,:,:3]=self.obj['colors'][slot];base[:,:,3]=255
        else:
            sh,sw=source.shape[:2];scale=1024/max(sw,sh);w=max(1,round(sw*scale));h=max(1,round(sh*scale))
            # Nearest upscale keeps low-resolution art crisp; brush mask has its own detail.
            base=np.array(Image.fromarray(source,'RGBA').resize((w,h),Image.Resampling.NEAREST),np.uint8)
        overlay=np.zeros((h,w,4),np.float32);live=base.copy()
        k='surface-paint:'+self.name+':'+str(slot)
        self.data['live_images'][k]=live
        self.material_info[slot]['image']=k
        if source is None:self.material_info[slot]['extension']='CLIP'
        self.layers[slot]={'base':base,'overlay':overlay,'live':live,'changed':False}
        return self.layers[slot]
    def map_triangle(self,local,layer):
        if local in self.cache:return self.cache[local]
        raw=self.uvs[local]
        if raw is None:return None
        uv=np.asarray(raw,np.float32).reshape(3,2)
        # Tiled/repeating UVs may share the same pixels across unrelated faces.
        # Skip out-of-tile triangles rather than paint unexpectedly elsewhere.
        if np.any(uv<-.0001) or np.any(uv>1.0001):return None
        h,w=layer['base'].shape[:2];uv=uv*np.array([w-1,h-1],np.float32)
        u0=uv[0];a=uv[1]-u0;b=uv[2]-u0;det=a[0]*b[1]-a[1]*b[0]
        if abs(det)<1e-7:return None
        low=np.maximum(0,np.floor(uv.min(0)).astype(int));hi=np.minimum([w-1,h-1],np.ceil(uv.max(0)).astype(int))
        if (hi<low).any():return None
        yy,xx=np.mgrid[low[1]:hi[1]+1,low[0]:hi[0]+1];dx=xx-u0[0];dy=yy-u0[1]
        v=(dx*b[1]-dy*b[0])/det;t=(a[0]*dy-a[1]*dx)/det
        ok=(v>=-1e-5)&(t>=-1e-5)&(v+t<=1.00001)
        if not np.any(ok):return None
        tx=xx[ok].astype(np.int32);ty=yy[ok].astype(np.int32);v=v[ok];t=t[ok]
        s=self.screen[local];xy=s[0]+(s[1]-s[0])*v[:,None]+(s[2]-s[0])*t[:,None]
        sx,sy=xy[:,0].astype(np.float32),xy[:,1].astype(np.float32)
        ix=np.floor(sx).astype(np.int32);iy=np.floor(sy).astype(np.int32)
        valid=(ix>=0)&(ix<self.w)&(iy>=0)&(iy<self.h)
        ix=np.clip(ix,0,self.w-1);iy=np.clip(iy,0,self.h-1)
        key=local+self.start;visible=self.pick[iy,ix]==key
        # Adjacent triangles of the same polygon share one surface. Allow only a
        # one-pixel edge tolerance to avoid missing strokes at UV island seams.
        for ox,oy in ((-1,0),(1,0),(0,-1),(0,1)):
            visible|=self.pick[np.clip(iy+oy,0,self.h-1),np.clip(ix+ox,0,self.w-1)]==key
        good=valid&visible
        result=(tx[good],ty[good],sx[good],sy[good])
        if self.cache_count+len(result[0])>2400000:self.cache.clear();self.cache_count=0
        self.cache[local]=result;self.cache_count+=len(result[0]);return result
    def dab(self,pt):
        x,y=self.to_screen(pt);r=max(1,self.radius*self.rscale)
        if self.last is not None:
            px,py=self.to_screen(self.last)
            if math.hypot(x-px,y-py)>.5:self.angle=math.atan2(y-py,x-px)
        self.last=tuple(pt)
        extent=r*1.45
        x0=max(0,int(x-extent));x1=min(self.w,int(x+extent)+1);y0=max(0,int(y-extent));y1=min(self.h,int(y+extent)+1)
        if x0>=x1 or y0>=y1:return False
        ids=np.unique(self.pick[y0:y1,x0:x1]);ids=ids[(ids>=self.start)&(ids<self.end)]
        changed=False
        for key in ids:
            local=int(key)-self.start;slot=int(self.slots[local]);layer=self.get_layer(slot)
            if layer is None:continue
            mapped=self.map_triangle(local,layer)
            if mapped is None:continue
            tx,ty,sx,sy=mapped
            area=(np.abs(sx-x)<=extent)&(np.abs(sy-y)<=extent)
            if not np.any(area):continue
            tx,ty,dx,dy=tx[area],ty[area],sx[area]-x,sy[area]-y
            alpha,tone=brush_pattern(self.style,dx,dy,tx,ty,r,self.angle)
            alpha=np.clip(alpha*self.strength,0,1);ok=alpha>.001
            if not np.any(ok):continue
            tx,ty,alpha,tone=tx[ok],ty[ok],alpha[ok,None],tone[ok,None]
            # UV patch uses premultiplied RGB for accumulation. The overlay
            # PNG is straight alpha and worker commits it over the source.
            pigment=np.clip(self.color[None,:]*tone,0,1)
            over=layer['overlay'][ty,tx];over[:,:3]=pigment*alpha+over[:,:3]*(1-alpha);over[:,3:4]=alpha+over[:,3:4]*(1-alpha)
            layer['overlay'][ty,tx]=over
            base=layer['base'][ty,tx,:3].astype(np.float32)/255.
            layer['live'][ty,tx,:3]=np.clip((over[:,:3]+base*(1-over[:,3:4]))*255+.5,0,255).astype(np.uint8)
            layer['changed']=True;changed=True
        self.dirty|=changed
        return changed
    def stroke_to(self,pt):
        if self.last is None:return self.dab(pt)
        a=self.last;dist=math.dist(a,pt)
        if dist<1:return False
        count=min(96,max(1,math.ceil(dist/max(1.5,self.radius*.25))));changed=False
        for i in range(1,count+1):
            f=i/count;changed|=self.dab((a[0]+(pt[0]-a[0])*f,a[1]+(pt[1]-a[1])*f))
        return changed
    def save_layers(self,folder):
        folder=Path(folder);folder.mkdir(parents=True,exist_ok=True);result=[]
        for slot,layer in self.layers.items():
            if not layer['changed']:continue
            over=layer['overlay'];a=over[:,:,3:4]
            straight=np.divide(over[:,:,:3],a,out=np.zeros_like(over[:,:,:3]),where=a>1e-7)
            rgba=np.clip(np.concatenate((straight,a),2)*255+.5,0,255).astype(np.uint8)
            path=folder/('slot_%d.png'%slot)
            # Blender's image pixel arrays are bottom-up; PNG rows are top-down.
            Image.fromarray(rgba[::-1].copy(),'RGBA').save(path)
            result.append({'slot':slot,'path':str(path)})
        return result

class PaintNeedsUV(ValueError):
    def __init__(self,name):self.name=name;super().__init__('This mesh needs a UV layout before surface painting.')
