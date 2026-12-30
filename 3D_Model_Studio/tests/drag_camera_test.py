from pathlib import Path
import sys,math
sys.path.insert(0,str(Path(__file__).resolve().parents[1]))
from drag_tools import DragTools,dot
from sketch import preset,rounded,bbox
class Mock(DragTools):
    def winfo_width(self):return 800
    def winfo_height(self):return 600
    def screen(self,p):
        r,d,s,c,x,y=self.view_camera()
        q=[a-b for a,b in zip(p,c)]
        return x+dot(r,q)*s,y+dot(d,q)*s
m=Mock();m.canvas=m;m.zoom=1.23;m.pan=[34,-17]
for m.az,m.el in [(40,25),(90,90),(0,0),(-90,0)]:
    m.data={'bounds':[[-1,-2,-3],[1,2,3]]}
    new={'bounds':[[4,3,1],[5,6,8]]}
    p=[.4,.7,.5];before=m.screen(p)
    m.preserve_camera(new);m.data=new
    assert math.dist(before,m.screen(p))<1e-6
print('PASS fixed world projection while moving, resizing and undoing')
