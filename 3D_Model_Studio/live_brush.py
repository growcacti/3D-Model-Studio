"""Interactive brush edits on the viewport mesh; never modifies committed data."""
import math
from collections import defaultdict

def add(a,b):return tuple(x+y for x,y in zip(a,b))
def sub(a,b):return tuple(x-y for x,y in zip(a,b))
def mul(a,s):return tuple(x*s for x in a)
def dot(a,b):return sum(x*y for x,y in zip(a,b))
def cross(a,b):return (a[1]*b[2]-a[2]*b[1],a[2]*b[0]-a[0]*b[2],a[0]*b[1]-a[1]*b[0])
def unit(a):return mul(a,1/(math.sqrt(dot(a,a)) or 1))
def lin(c):
    c=c/255
    return c/12.92 if c<=.04045 else ((c+.055)/1.055)**2.4
def rgb(c):
    c=max(0,min(1,c))
    return round(255*(12.92*c if c<=.0031308 else 1.055*c**(1/2.4)-.055))

CELL=48
def cell(x,y):return math.floor(x/CELL),math.floor(y/CELL)

class LiveStroke:
    def __init__(self,data,cfg):
        self.data=dict(data,objects=[],live_geometry=True);self.cfg=cfg;self.mode=cfg['brush'];self.grab=None;self.grab_started=False
        c=cfg['camera'];lo,hi=c['bounds'];self.center=mul(add(lo,hi),.5)
        a,e=map(math.radians,(c['azimuth'],c['elevation']))
        self.rt=(-math.sin(a),math.cos(a),0)
        self.up=(-math.sin(e)*math.cos(a),-math.sin(e)*math.sin(a),math.cos(e))
        self.back=(math.cos(e)*math.cos(a),math.cos(e)*math.sin(a),math.sin(e))
        self.scale=min(c['width'],c['height'])*.67/max(max(sub(hi,lo)),1e-6)*c['zoom']
        self.cx=c['width']/2+c['pan'][0];self.cy=c['height']/2+c['pan'][1]
        self.radius=cfg['radius']/self.scale;self.strength=cfg['strength']
        self.swatch=tuple(int(cfg['color'][i:i+2],16) for i in (1,3,5));self.color=tuple(map(lin,self.swatch))
        self.tri_bins=defaultdict(list);self.states=[]
        for o in data['objects']:
            if cfg.get('object') and cfg['object']!=o['name']:
                self.data['objects'].append(o);continue
            rows=[list(r) for r in o['triangles']]
            paint_override=set();self.data['objects'].append(dict(o,triangles=rows,preview_painted=paint_override,live_deform=self.mode not in ('Vertex paint','Face paint')))
            s={'rows':rows,'orig':{},'pos':{},'norm':{},'proj':{},'refs':defaultdict(list),'neighbors':defaultdict(set),'faces':defaultdict(list),'bins':defaultdict(list),'colors':{},'paintable':o.get('vertex_paintable',True),'paint_override':paint_override}
            self.states.append(s)
            ids=o.get('vertex_ids');normals=o.get('vertex_normals',{});corners=o.get('corner_colors')
            for ri,row in enumerate(rows):
                pts=[tuple(row[i:i+3]) for i in (2,5,8)]
                keys=tuple(ids[ri]) if ids else tuple(pts)
                n=unit(cross(sub(pts[1],pts[0]),sub(pts[2],pts[0])))
                s['faces'][row[0]].append(ri)
                for j,(k,p) in enumerate(zip(keys,pts)):
                    if k not in s['orig']:
                        s['orig'][k]=s['pos'][k]=p;s['proj'][k]=self.project(p)
                        s['bins'][cell(*s['proj'][k][:2])].append(k)
                    s['norm'][k]=add(s['norm'].get(k,(0,0,0)),n)
                    s['refs'][k].append((ri,j))
                    s['neighbors'][k].update(x for x in keys if x!=k)
                if self.mode=='Vertex paint':
                    base=tuple(map(lin,row[11:14] if len(row)>=14 else o['colors'][row[1]]))
                    s['colors'][ri]=[tuple(v) for v in corners[ri]] if corners and corners[ri] else [base]*3
                pp=[s['proj'][k] for k in keys]
                # Clip grid insertion to canvas; giant triangles need not flood the bins.
                lx,ly=cell(max(0,min(p[0] for p in pp)),max(0,min(p[1] for p in pp)))
                hx,hy=cell(min(c['width'],max(p[0] for p in pp)),min(c['height'],max(p[1] for p in pp)))
                item=(s,ri,keys,n,pp)
                for bx in range(lx,hx+1):
                    for by in range(ly,hy+1):self.tri_bins[bx,by].append(item)
            for k,n in s['norm'].items():s['norm'][k]=tuple(normals[str(k)]) if str(k) in normals else unit(n)

    def project(self,p):
        v=sub(p,self.center)
        return self.cx+dot(v,self.rt)*self.scale,self.cy-dot(v,self.up)*self.scale,dot(v,self.back)
    def hit(self,pt):
        x,y=pt;best=None
        for s,ri,ks,n,pp in self.tri_bins.get(cell(x,y),()):
            a,b,c=pp;dx=b[0]-a[0];dy=b[1]-a[1];ex=c[0]-a[0];ey=c[1]-a[1]
            det=dx*ey-dy*ex
            if abs(det)<1e-9:continue
            u=((x-a[0])*ey-(y-a[1])*ex)/det;v=(dx*(y-a[1])-dy*(x-a[0]))/det
            if u<-1e-7 or v<-1e-7 or u+v>1.0000001:continue
            z=a[2]*(1-u-v)+b[2]*u+c[2]*v
            if best is None or z>best[0]:
                h=add(add(mul(s['orig'][ks[0]],1-u-v),mul(s['orig'][ks[1]],u)),mul(s['orig'][ks[2]],v))
                best=(z,s,ri,h,n)
        return best

    def weights(self,s,pt,h,n):
        r=self.cfg['radius'];lo=cell(pt[0]-r,pt[1]-r);hi=cell(pt[0]+r,pt[1]+r);out={}
        for bx in range(lo[0],hi[0]+1):
            for by in range(lo[1],hi[1]+1):
                for k in s['bins'].get((bx,by),()):
                    d=sub(s['orig'][k],h);dist=math.sqrt(dot(d,d))
                    if dist>=self.radius:continue
                    if self.cfg['front'] and (dot(d,self.back)<-.46*self.radius or dot(s['norm'][k],n)<-.35):continue
                    q=1-dist/self.radius;out[k]=q*q*(3-2*q)
        return out

    def dab(self,pt):
        if self.mode=='Grab' and self.grab is not None:
            s,w,start=self.grab
            d=mul(sub(mul(self.rt,pt[0]-start[0]),mul(self.up,pt[1]-start[1])),self.strength/self.scale)
            for k,f in w.items():s['pos'][k]=add(s['orig'][k],mul(d,f))
            self.update_rows(s,w);return bool(w)
        if self.mode=='Grab':
            if self.grab_started:return False
            self.grab_started=True
        hit=self.hit(pt)
        if hit is None:return False
        _,s,ri,h,n=hit;w=self.weights(s,pt,h,n)
        if self.mode=='Grab':
            self.grab=(s,w,pt);return False
        if self.mode=='Face paint':
            faces={s['rows'][ri][0]}
            for k,f in w.items():
                if f>.02:faces.update(s['rows'][i][0] for i,j in s['refs'][k])
            for face in faces:
                rr=s['faces'][face];p=s['rows'][rr[0]]
                center=tuple(sum(p[j+i] for j in (2,5,8))/3 for i in range(3))
                if face!=s['rows'][ri][0] and self.cfg['front'] and dot(sub(center,h),self.back)<-.46*self.radius:continue
                for i in rr:s['rows'][i][11:14]=self.swatch;s['paint_override'].add(i)
            return True
        if self.mode=='Vertex paint':
            if not s['paintable']:return False
            changed=set()
            for k,f in w.items():
                f*=self.strength*.7
                for i,j in s['refs'][k]:
                    s['colors'][i][j]=add(mul(s['colors'][i][j],1-f),mul(self.color,f));changed.add(i)
            for i in changed:s['rows'][i][11:14]=[rgb(sum(c[j] for c in s['colors'][i])/3) for j in range(3)]
            return bool(changed)
        n=n if dot(n,self.back)>=0 else mul(n,-1)
        new={}
        for k,f in w.items():
            p=s['pos'][k];f*=self.strength
            if self.mode in ('Inflate','Deflate'):
                normal=s['norm'][k];normal=normal if dot(normal,n)>=0 else mul(normal,-1)
                delta=mul(normal,self.radius*f*.19*(1 if self.mode=='Inflate' else -1))
            elif self.mode=='Flatten':delta=mul(n,-dot(sub(p,h),n)*f*.42)
            elif self.mode=='Smooth':
                nei=s['neighbors'][k]
                if not nei:continue
                mean=tuple(sum(s['pos'][j][i] for j in nei)/len(nei) for i in range(3))
                delta=mul(sub(mean,p),f*.48)
            else:continue
            new[k]=add(p,delta)
        s['pos'].update(new);self.update_rows(s,new);return bool(new)

    @staticmethod
    def update_rows(s,keys):
        for k in keys:
            for i,j in s['refs'][k]:s['rows'][i][2+j*3:5+j*3]=s['pos'][k]
