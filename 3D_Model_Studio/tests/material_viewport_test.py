"""Synthetic UV, alpha, finish and live viewport rendering checks (no Blender required)."""
import sys, pathlib, base64,zlib,time
from PIL import Image,ImageDraw
import numpy as np
sys.path.insert(0,str(pathlib.Path(__file__).resolve().parents[1]))
from material_viewport import MaterialViewport

# Camera Front is at -Y, so use an X/Z picture plane.
def quad(name,y,material,image=None):
    xyz=[(-1,y,-1),(1,y,-1),(1,y,1),(-1,y,1)]
    inds=[(0,1,2),(0,2,3)]
    uv=[(0,0),(1,0),(1,1),(0,1)]
    return dict(name=name,triangles=[[i,0,*[c for j in tri for c in xyz[j]]] for i,tri in enumerate(inds)],
                colors=[[128,128,128]],material_info=[material],tri_uvs=[[c for j in tri for c in uv[j]] for tri in inds],
                tri_normals=[None,None])
tex=np.zeros((4,4,4),np.uint8);tex[:2,:2]=[230,30,20,255];tex[:2,2:]=[40,220,45,255];tex[2:,:2]=[40,60,230,255];tex[2:,2:]=[230,220,25,0]
img={'width':4,'height':4,'rgba_zlib':base64.b64encode(zlib.compress(tex.tobytes())).decode()}
d={'objects':[quad('base',0,{'roughness':.9}),quad('sticker',-.02,{'image':'0','use_image_alpha':True,'extension':'EXTEND'})],'images':{'0':img},'bounds':[[-1,-.02,-1],[1,0,1]]}
r=MaterialViewport();im,pick,lk=r.render(d,400,400,-90,0,1,grid=False,lighting='Texture only')
# UV quadrants are mapped, including bottom-up Blender origin and transparent alpha.
assert im.getpixel((110,290))[0]>180
assert im.getpixel((290,290))[1]>180
assert im.getpixel((110,110))[2]>180
assert max(im.getpixel((290,110)))-min(im.getpixel((290,110)))<10
def selected(x,y):
    a,b,c=pick.getpixel((x,y));return lk[a+(b<<8)+(c<<16)][0]
assert selected(110,290)=='sticker' and selected(290,110)=='base'
# The exact same geometry changes under metal/roughness lighting.
matte={'objects':[quad('panel',0,{'roughness':.85,'metallic':0})],'bounds':[[-1,0,-1],[1,0,1]]}
metal={'objects':[quad('panel',0,{'roughness':.16,'metallic':1})],'bounds':matte['bounds']}
m1,_,_=r.render(matte,320,240,-90,0,1,grid=False)
m2,_,_=r.render(metal,320,240,-90,0,1,grid=False)
assert np.abs(np.asarray(m1,dtype=float)-np.asarray(m2,dtype=float)).mean()>2
# Different camera angles update actual raster/picking.
turned,_,_=r.render(d,400,400,-55,20,1,grid=False,lighting='Texture only')
assert np.asarray(im).shape==np.asarray(turned).shape and np.any(np.asarray(im)!=np.asarray(turned))
# Live data mutated in place must be picked up instead of using stale vertices/colors.
d['live_geometry']=True
d['objects'][1]['preview_painted']={0,1}
for row in d['objects'][1]['triangles']:row.extend([255,80,140])
live,_,_=r.render(d,400,400,-90,0,1,grid=False,lighting='Texture only')
assert live.getpixel((110,110))[0]>240
print('PASS: UV raster, alpha/pick-through, material changes, camera rotation and in-place live edits.')
