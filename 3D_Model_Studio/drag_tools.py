"""Pointer controls for the orthographic scene view."""
import math, tkinter as tk
from tkinter import ttk
from sketch import UNITS, Sketch, bbox, frame, hit, resize, rulers

def basis(az,el):
    a,e=map(math.radians,(az,el))
    return (-math.sin(a),math.cos(a),0),(math.sin(e)*math.cos(a),math.sin(e)*math.sin(a),-math.cos(e))
def dot(a,b):return sum(x*y for x,y in zip(a,b))
def transform(mat,p):return [dot(row[:3],p)+row[3] for row in mat[:3]]

def matrix(cam,key,params):
    right,down,scale,center,cx,cy=cam
    fx,fy,ax,ay,dx,dy=params
    anchor=[center[i]+((ax-cx)*right[i]+(ay-cy)*down[i])/scale for i in range(3)]
    out=[]
    for i in range(3):
        row=[int(i==j)+(fx-1)*right[i]*right[j]+(fy-1)*down[i]*down[j] for j in range(3)]
        row.append(anchor[i]-dot(row,anchor)+(dx*right[i]+dy*down[i])/scale)
        out.append(row)
    return out+[[0,0,0,1]]

def preview(data,name,mat):
    names={name}
    while True:
        new={o['name'] for o in data['objects'] if o.get('parent_name') in names}
        if new<=names:break
        names.update(new)
    objs=[]
    for o in data['objects']:
        if o['name'] not in names:objs.append(o);continue
        rows=[]
        for row in o['triangles']:
            coords=[v for k in (2,5,8) for v in transform(mat,row[k:k+3])]
            rows.append(row[:2]+coords+row[11:])
        objs.append(dict(o,triangles=rows,live_deform=True))
    return dict(data,objects=objs,live_geometry=True)

class DragTools:
    def setup_handles(self,left,toolbar):
        self.drag_state=None;self.drag_data=None;self.edit_box=None
        self.handles_on=tk.BooleanVar(value=True);self.rulers_on=tk.BooleanVar(value=True)
        self.measure_unit=tk.StringVar(value='m')
        self.button(left,'Draw shapes / tubes…',self.sketch_window,True,fill='x',pady=3)
        tools=self.row(left)
        ttk.Checkbutton(tools,text='Handles',variable=self.handles_on,command=self.schedule_draw).pack(side='left')
        ttk.Checkbutton(tools,text='Rulers',variable=self.rulers_on,command=self.schedule_draw).pack(side='left')
        units=self.row(left);ttk.Label(units,text='Measure in').pack(side='left')
        cb=ttk.Combobox(units,textvariable=self.measure_unit,values=list(UNITS),state='readonly',width=5);cb.pack(side='right')
        cb.bind('<<ComboboxSelected>>',lambda e:self.schedule_draw())
        self.measure_text=tk.StringVar()
        ttk.Label(left,textvariable=self.measure_text,wraplength=186,style='Muted.TLabel').pack(fill='x')
    def sketch_window(self):
        if self.ready() and self.cursor>=0:Sketch(self)
    def preserve_camera(self,new_data):
        # The original renderer frames the scene bounds on every edit. Keep the
        # same world-to-screen mapping while the selected object moves or scales.
        old_lo,old_hi=self.data['bounds']
        lo,hi=new_data['bounds']
        old_span=max(1e-6,max(y-x for x,y in zip(old_lo,old_hi)))
        new_span=max(1e-6,max(y-x for x,y in zip(lo,hi)))
        right,down,s,old_center,_,_=self.view_camera()
        shift=[(a+b)/2-c for a,b,c in zip(lo,hi,old_center)]
        self.zoom=max(.0001,min(10000,self.zoom*new_span/old_span))
        self.pan=[self.pan[0]+s*dot(right,shift),self.pan[1]+s*dot(down,shift)]
    def view_camera(self):
        w,h=self.canvas.winfo_width(),self.canvas.winfo_height()
        lo,hi=self.data['bounds'];center=[(x+y)/2 for x,y in zip(lo,hi)]
        scale=min(w,h)*.67/max(1e-6,max(y-x for x,y in zip(lo,hi)))*self.zoom
        return (*basis(self.az,self.el),scale,center,w/2+self.pan[0],h/2+self.pan[1])
    def show_handles(self,data):
        self.edit_box=None;self.measure_text.set('')
        u=self.measure_unit.get();factor=UNITS[u]
        right,down,s,center,cx,cy=self.view_camera()
        if self.rulers_on.get():
            rulers(self.canvas,cx-s*dot(right,center),cy-s*dot(down,center),s/factor,u)
        if self.brush_enabled.get() or self.sticker_pending or self.mode.get()!='Object':return
        ob=next((o for o in data['objects'] if o['name']==self.selected),None)
        if not ob or not ob['triangles']:return
        pts=set(tuple(row[i:i+3]) for row in ob['triangles'] for i in (2,5,8))
        xx=cx-s*dot(right,center);yy=cy-s*dot(down,center)
        l,t,r,b=bbox([(xx+dot(v,right)*s,yy+dot(v,down)*s) for v in pts])
        self.measure_text.set(f'View size  {(r-l)*factor/s:.4g} × {(b-t)*factor/s:.4g} {u}')
        if self.handles_on.get() and self.scope.get()=='Selection':
            self.edit_box=(l,t,r,b);frame(self.canvas,self.edit_box)
    def start_drag(self,e):
        if self.job or self.brush_enabled.get() or e.state&1 or not self.handles_on.get() or self.scope.get()!='Selection' or self.mode.get()!='Object':return False
        key=hit(self.edit_box,(e.x,e.y))
        if key is None:
            if not self.pick:return False
            w,h=self.display_hw;pw,ph=self.pick.size
            x=int(e.x*pw/max(w,1));y=int(e.y*ph/max(h,1))
            if not 0<=x<pw or not 0<=y<ph:return False
            a,b,c=self.pick.getpixel((x,y));idx=a+(b<<8)+(c<<16)
            if not 0<idx<len(self.lookup):return False
            name,_,slot=self.lookup[idx];self.set_selection(name,None,slot);key='move'
        self.press=None
        self.drag_state=dict(key=key,box=self.edit_box or (0,0,1,1),x=e.x,y=e.y,cam=self.view_camera(),name=self.selected,mat=None)
        return True
    def update_drag(self,e):
        d=self.drag_state;dx,dy=e.x-d['x'],e.y-d['y']
        if d['mat'] is None and abs(dx)+abs(dy)<3:return
        args=resize(d['box'],d['key'],dx,dy);d['mat']=matrix(d['cam'],d['key'],args)
        self.drag_data=preview(self.data,d['name'],d['mat'])
        self.status.set(('Moving '+d['name'] if d['key']=='move' else f'Width {args[0]*100:.1f}%   Height {args[1]*100:.1f}%')+'   •   Release to apply or Esc to cancel')
        self.schedule_draw()
    def finish_drag(self,e):
        self.update_drag(e);d=self.drag_state;self.drag_state=None
        if d['mat'] is not None:
            moving=d['key']=='move'
            self.action('drag_object',label='Moving object' if moving else 'Resizing object',object=d['name'],moving=moving,matrix=d['mat'])
        if not self.job:self.drag_data=None
        self.schedule_draw()
    def abort_drag(self):
        if self.drag_state:
            self.drag_state=None;self.drag_data=None;self.status.set('Drag canceled.');self.schedule_draw()
