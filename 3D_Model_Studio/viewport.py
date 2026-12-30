"""Lightweight, mouse-orbitable CPU preview. No Blender or OpenGL imports."""
import math
from PIL import Image, ImageDraw

BG=(25,33,38)
def render_proxy(data,width,height,az,el,zoom,pan=(0,0),selected=None,face=None,grid=True,background=BG):
    w=max(2,int(width));h=max(2,int(height));im=Image.new('RGB',(w,h),background);pick=Image.new('RGB',(w,h),(0,0,0));d=ImageDraw.Draw(im);pd=ImageDraw.Draw(pick)
    low,high=data.get('bounds',[[-1]*3,[1]*3]);center=[(a+b)/2 for a,b in zip(low,high)]
    span=max(max(b-a for a,b in zip(low,high)),1e-6)
    az=math.radians(az);el=math.radians(el)
    rt=(-math.sin(az),math.cos(az),0);up=(-math.sin(el)*math.cos(az),-math.sin(el)*math.sin(az),math.cos(el));back=(math.cos(el)*math.cos(az),math.cos(el)*math.sin(az),math.sin(el))
    s=min(w,h)*.67/span*zoom;cx=w/2+pan[0];cy=h/2+pan[1]
    def proj(x,y,z):
        x-=center[0];y-=center[1];z-=center[2]
        return (cx+(rt[0]*x+rt[1]*y)*s,cy-(up[0]*x+up[1]*y+up[2]*z)*s,back[0]*x+back[1]*y+back[2]*z)
    if grid:
        z=low[2]
        radius=span*.85
        for k in range(-5,6):
            a=radius*k/5
            for v1,v2 in [((center[0]+a,center[1]-radius,z),(center[0]+a,center[1]+radius,z)),((center[0]-radius,center[1]+a,z),(center[0]+radius,center[1]+a,z))]:
                p=proj(*v1);q=proj(*v2);d.line((p[:2],q[:2]),fill=(48,60,64),width=1)
    faces=[];lookup=[None]
    for i,o in enumerate(data.get('objects',[])):
        for row in o['triangles']:
            f,mat,*v=row[:11]
            a=proj(*v[:3]);b=proj(*v[3:6]);c=proj(*v[6:9])
            # Camera-facing brightness based on projected normal; shaded approximate colors.
            dx1=b[0]-a[0];dy1=b[1]-a[1];dz1=(b[2]-a[2])*s
            dx2=c[0]-a[0];dy2=c[1]-a[1];dz2=(c[2]-a[2])*s
            nx=dy1*dz2-dz1*dy2;ny=dz1*dx2-dx1*dz2;nz=dx1*dy2-dy1*dx2
            norm=math.sqrt(nx*nx+ny*ny+nz*nz) or 1
            light=.64+.36*abs((nx*.24-ny*.40+nz*.88)/norm)
            color=row[11:14] if len(row)>=14 else o['colors'][mat]
            col=tuple(min(255,int(ch*light)) for ch in color)
            if o['name']==selected:
                col=tuple(round(ch*.78+sel*.22) for ch,sel in zip(col,(111,223,193)))
                if face==f:col=(255,211,90)
            idx=len(lookup);lookup.append((o['name'],f,mat));rgb=(idx&255,(idx>>8)&255,(idx>>16)&255)
            pts=(a[:2],b[:2],c[:2]);faces.append(((a[2]+b[2]+c[2])/3,pts,col,rgb))
    for _,pts,col,rgb in sorted(faces,key=lambda x:x[0]):
        # For tiny sampled foliage, 1-pixel polygons ensure a pickable mark.
        d.polygon(pts,fill=col);pd.polygon(pts,fill=rgb)
    return im,pick,lookup
