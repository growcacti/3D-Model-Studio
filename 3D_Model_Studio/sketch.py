"""Measured sketch canvas and shared drag geometry."""
import math
import tkinter as tk
from tkinter import ttk, messagebox, colorchooser, filedialog
from PIL import Image, ImageDraw

INK='#82e1cd'
UNITS={'m':1,'cm':100,'mm':1000,'ft':1/.3048,'in':1/.0254}
SHAPES=['Freehand','Polygon','Rectangle','Ellipse','Triangle','Diamond','Pentagon','Hexagon','Octagon','Star','Heart','Arrow','Cross','Trapezoid','Leaf','Crescent','Tube']
def bbox(points):
    x,y=zip(*points)
    return min(x),min(y),max(x),max(y)

def handles(b):
    l,t,r,d=b
    return {(i,j):(l+(r-l)*i/2,t+(d-t)*j/2) for i in range(3) for j in range(3) if (i,j)!=(1,1)}

def hit(b,p):
    if b:
        return next((k for k,v in handles(b).items() if math.dist(p,v)<=9),None)

def resize(b,key,dx,dy):
    """Return x/y factors, fixed corner and translation, in drawing coordinates."""
    l,t,r,d=b
    if key=='move':return 1,1,0,0,dx,dy
    i,j=key
    w,h=r-l,d-t
    ax=r if i==0 else l
    ay=d if j==0 else t
    u,v=i-1,j-1
    clamp=lambda f:max(.01,min(100.,f))
    fx=clamp(1+u*dx/w) if w>1e-6 else 1
    fy=clamp(1+v*dy/h) if h>1e-6 else 1
    if u and v:
        fx=fy=clamp(1+(u*dx*w+v*dy*h)/max(w*w+h*h,1e-10))
    return fx,fy,ax,ay,0,0

def mapped(points,drag):
    fx,fy,x,y,dx,dy=drag
    return [(x+(a-x)*fx+dx,y+(b-y)*fy+dy) for a,b in points]

def frame(c,b):
    c.create_rectangle(*b,outline=INK,dash=(5,3),width=1)
    for (i,j),(x,y) in handles(b).items():
        c.create_rectangle(x-5,y-5,x+5,y+5,fill=INK if i!=1 and j!=1 else '#ffffff',outline='#103d36',width=1)

def rulers(c,ox,oy,scale,unit,grid=False):
    w,h=c.winfo_width(),c.winfo_height()
    step=10**math.floor(math.log10(60/scale))
    step*=next(k for k in (1,2,5,10) if k*step*scale>=59)
    for axis,origin,limit in ((0,ox,w),(1,oy,h)):
        tick=step*scale/5
        for n in range(math.ceil(-origin/tick),math.floor((limit-origin)/tick)+1):
            p=origin+n*tick
            if grid and n%5==0:
                c.create_line(*((p,0,p,h) if axis==0 else (0,p,w,p)),fill='#34464d' if n else '#59747b')
    c.create_rectangle(0,0,w,23,fill='#26373c',outline='')
    c.create_rectangle(0,0,36,h,fill='#26373c',outline='')
    for axis,origin,limit in ((0,ox,w),(1,oy,h)):
        tick=step*scale/5
        for n in range(math.ceil(-origin/tick),math.floor((limit-origin)/tick)+1):
            p=origin+n*tick
            if p<(46 if axis==0 else 32):continue
            major=n%5==0
            c.create_line(*((p,23,p,15 if major else 19) if axis==0 else (36,p,29 if major else 32,p)),fill='#aec7c8')
            if major:
                c.create_text(*((p,8) if axis==0 else (14,p)),text=f'{n*step/5*(1 if axis==0 else -1):.4g}',font=('Sans',8),fill='#d1e0e1',angle=0 if axis==0 else 90)
    c.create_text(17,11,text=unit,fill=INK,font=('Sans',9,'bold'))

def preset(name):
    p={'Rectangle':[(0,0),(1,0),(1,1),(0,1)],'Diamond':[(.5,0),(1,.5),(.5,1),(0,.5)],
       'Arrow':[(0,.3),(.58,.3),(.58,0),(1,.5),(.58,1),(.58,.7),(0,.7)],
       'Cross':[(.33,0),(.67,0),(.67,.33),(1,.33),(1,.67),(.67,.67),(.67,1),(.33,1),(.33,.67),(0,.67),(0,.33),(.33,.33)],
       'Trapezoid':[(.22,0),(.78,0),(1,1),(0,1)]}.get(name)
    if p:return p
    n={'Triangle':3,'Pentagon':5,'Hexagon':6,'Octagon':8,'Star':10}.get(name,80)
    p=[]
    for i in range(n):
        a=i*math.tau/n
        r=.44 if name=='Star' and i%2 else 1
        x,y=math.sin(a)*r,-math.cos(a)*r
        if name=='Heart':x,y=16*math.sin(a)**3,-13*math.cos(a)+5*math.cos(2*a)+2*math.cos(3*a)+math.cos(4*a)
        if name=='Leaf':x,y=math.cos(a),math.sin(a)*abs(math.sin(a))**.6
        if name=='Crescent':x,y=(math.sin(a) if i<40 else -.38*math.sin(a)),-math.cos(a)
        p.append((x,y))
    l,t,r,b=bbox(p)
    return [((x-l)/(r-l),(y-t)/(b-t)) for x,y in p]

def rounded(points,closed=True):
    p=list(points)
    for _ in range(2):
        q=[] if closed else [p[0]]
        for a,b in zip(p,p[1:]+(p[:1] if closed else [])):
            q.extend([(a[0]*f+b[0]*(1-f),a[1]*f+b[1]*(1-f)) for f in (.75,.25)])
        p=q if closed else q+[p[-1]]
    return p

def simplify(p,tolerance):
    if len(p)<3:return p
    a,b=p[0],p[-1];dx,dy=b[0]-a[0],b[1]-a[1]
    def distance(v):
        u=max(0,min(1,((v[0]-a[0])*dx+(v[1]-a[1])*dy)/max(1e-15,dx*dx+dy*dy)))
        return math.dist(v,(a[0]+u*dx,a[1]+u*dy))
    d,k=max((distance(v),i) for i,v in enumerate(p[1:-1],1))
    if d<=tolerance:return [a,b]
    return simplify(p[:k+1],tolerance)[:-1]+simplify(p[k:],tolerance)

class Sketch(tk.Toplevel):
    def __init__(self,app):
        super().__init__(app);self.app=app;self.transient(app);self.title('Draw shapes and tubes')
        self.geometry(f'{min(1020,self.winfo_screenwidth()-50)}x{min(720,self.winfo_screenheight()-65)}')
        self.minsize(730,570);self.points=[];self.drag=None;self.closed=False;self.history=[];self.scale=145.;self.color=app.color
        self.unit=app.measure_unit.get();self.factor=UNITS[self.unit]
        self.shape=tk.StringVar(value='Freehand');self.edge=tk.StringVar(value='Sharp');self.kind=tk.StringVar(value='3D solid')
        self.sizes=[tk.StringVar(value=f'{v*self.factor:.5g}') for v in (2,1.5,.25,.12)]
        self.note=tk.StringVar();self.info=tk.StringVar();self.last_tool='Freehand'
        side=ttk.Frame(self,padding=10);side.pack(side='right',fill='y')
        for name,var,values in [('Tool',self.shape,SHAPES),('Output',self.kind,['2D flat','3D solid']),('Edges',self.edge,['Sharp','Soft'])]:
            ttk.Label(side,text=name).pack(anchor='w')
            cb=ttk.Combobox(side,textvariable=var,values=values,state='readonly',width=20,height=18);cb.pack(fill='x',pady=(0,5))
            cb.bind('<<ComboboxSelected>>',self.choose if name=='Tool' else lambda e:self.draw())
        for txt,var in zip(['Width','Height','3D depth','Tube diameter'],self.sizes):
            row=ttk.Frame(side);row.pack(fill='x',pady=2)
            ttk.Label(row,text=f'{txt} ({self.unit})').pack(side='left')
            ttk.Entry(row,textvariable=var,width=9).pack(side='right')
        for label,fn in [('Set width / height',self.exact),('Choose color…',self.pick),('Finish path',self.finish),('Save 2D PNG…',self.png),('Add to scene',self.commit)]:
            ttk.Button(side,text=label,command=fn,style='Accent.TButton' if label=='Add to scene' else 'TButton').pack(fill='x',pady=2)
        self.thumb=tk.Canvas(side,width=185,height=106,bg='#182429',highlightthickness=0)
        self.thumb.pack(fill='both',expand=True,pady=5)
        bar=ttk.Frame(self);bar.pack(fill='x')
        for label,fn in [('Undo',self.undo),('Clear',self.clear),('−',lambda:self.zoom(.8)),('+',lambda:self.zoom(1.25)),('Fit',self.fit)]:
            ttk.Button(bar,text=label,width=6,command=fn).pack(side='left',padx=2)
        ttk.Label(self,textvariable=self.note,wraplength=470).pack(side='bottom',pady=5)
        ttk.Label(self,textvariable=self.info,style='Muted.TLabel').pack(side='bottom')
        self.c=tk.Canvas(self,bg='#182429',highlightthickness=0,cursor='crosshair');self.c.pack(fill='both',expand=True)
        for key,fn in [('<Configure>',lambda e:self.draw()),('<Button-1>',self.down),('<B1-Motion>',self.motion),('<ButtonRelease-1>',self.up),('<Button-3>',lambda e:self.finish()),('<Button-4>',lambda e:self.zoom(1.2)),('<Button-5>',lambda e:self.zoom(1/1.2)),('<MouseWheel>',lambda e:self.zoom(1.2 if e.delta>0 else 1/1.2))]:self.c.bind(key,fn)
        self.bind('<Control-z>',lambda e:self.undo());self.bind('<Return>',lambda e:self.finish());self.bind('<Escape>',lambda e:self.cancel())
        self.thumb.bind('<Configure>',lambda e:self.draw())
        self.sizes[2].trace_add('write',lambda *_:self.draw())
        self.sizes[3].trace_add('write',lambda *_:self.draw())
        self.choose()
    def choose(self,e=None):
        tool=self.shape.get()
        if self.points:self.history.append((list(self.points),self.closed,self.last_tool))
        self.points=[];self.closed=False;self.drag=None;self.last_tool=tool
        self.note.set('Click each corner. Press Enter or right-click to finish.' if tool=='Polygon' else 'Drag a centerline. Set diameter before adding your tube.' if tool=='Tube' else 'Draw a closed outline. Release to join the ends.' if tool=='Freehand' else 'Drag on empty space to redraw. Drag inside to move or pull a square to resize.')
        if tool not in ('Freehand','Polygon','Tube'):
            self.points=[((x-.5)*2,(y-.5)*1.5) for x,y in preset(tool)];self.closed=True;self.sync()
        self.draw()
    def origin(self):return self.c.winfo_width()/2+18,self.c.winfo_height()/2+11
    def project(self,pts):
        a,b=self.origin();return [(a+x*self.scale,b+y*self.scale) for x,y in pts]
    def pos(self,e):
        a,b=self.origin();return ((e.x-a)/self.scale,(e.y-b)/self.scale)
    def snapshot(self):return (list(self.points),self.closed,self.shape.get())
    def remember(self):
        self.history.append(self.snapshot());self.history=self.history[-30:]
    def undo(self):
        if self.history:
            self.points,self.closed,name=self.history.pop();self.shape.set(name);self.last_tool=name;self.drag=None;self.sync();self.draw()
    def clear(self):
        if self.points:self.remember()
        self.points=[];self.closed=False;self.drag=None;self.draw()
    def cancel(self):
        if self.drag:self.undo()
        else:self.destroy()
    def zoom(self,f):self.scale=max(.01,min(100000,self.scale*f));self.draw()
    def fit(self):
        if self.points:
            l,t,r,b=bbox(self.points);self.scale=min((self.c.winfo_width()-80)/max(.001,2*max(abs(l),abs(r))),(self.c.winfo_height()-65)/max(.001,2*max(abs(t),abs(b))))
            self.zoom(1)
    def pick(self):
        color=colorchooser.askcolor(self.color,parent=self)[1]
        if color:self.color=color;self.draw()
    def path(self):
        pts=self.points
        if self.edge.get()=='Soft' and len(pts)>2 and self.closed:
            pts=rounded(pts,self.shape.get()!='Tube')
            # Keep measured width and height after smoothing.
            l,t,r,b=bbox(self.points);x,y,z,w=bbox(pts)
            pts=[(l+(i-x)*(r-l)/max(z-x,1e-12),t+(j-y)*(b-t)/max(w-y,1e-12)) for i,j in pts]
        return pts
    def dimension(self,i):
        try:v=float(self.sizes[i].get())/self.factor
        except ValueError:v=0
        if not 1e-6<=v<=1e5:raise ValueError('Enter positive dimensions within the supported range.')
        return v
    def sync(self):
        if self.points:
            l,t,r,b=bbox(self.points)
            for var,n in zip(self.sizes,(r-l,b-t)):var.set(f'{n*self.factor:.6g}')
    def exact(self):
        if not self.points:return
        try:
            l,t,r,b=bbox(self.points)
            w=self.dimension(0) if r>l else 0;h=self.dimension(1) if b>t else 0
            self.remember();self.points=mapped(self.points,(w/max(1e-15,r-l),h/max(1e-15,b-t),(l+r)/2,(t+b)/2,0,0));self.fit();self.sync()
        except ValueError as e:messagebox.showinfo('Size',str(e),parent=self)
    def thumbnail(self):
        c=self.thumb;c.delete('all')
        if len(self.points)<2:return
        w,h=c.winfo_width(),c.winfo_height()
        if min(w,h)<30:return
        tube=self.shape.get()=='Tube';flat=self.kind.get()=='2D flat'
        try:
            depth=0 if flat or tube else self.dimension(2)
            diam=self.dimension(3) if tube else 0
        except ValueError:return
        p=[(x-.32*y,y*.57+.13*x) for x,y in self.path()]
        l,t,r,b=bbox(p);s=min((w-16)/max(.00001,r-l+diam),(h-14)/max(.00001,b-t+depth+diam))
        p=[(w/2+s*(x-(l+r)/2),h/2+s*(y-(t+b+depth)/2)) for x,y in p]
        dark='#'+''.join(f'{int(int(self.color[i:i+2],16)*.56):02x}' for i in (1,3,5))
        if tube:
            width=max(1,diam*s)
            c.create_line(p,fill=dark,width=width,joinstyle='round')
            c.create_line([(x,y-width*.09) for x,y in p],fill=self.color,width=max(1,width*.78),joinstyle='round')
        elif len(p)>=3:
            if depth:
                for a,b in zip(p,p[1:]+p[:1]):
                    c.create_polygon(a,b,(b[0],b[1]+depth*s),(a[0],a[1]+depth*s),fill=dark,outline=dark)
            c.create_polygon(p,fill=self.color)
    def draw(self):
        self.thumbnail()
        c=self.c;c.delete('all');rulers(c,*self.origin(),self.scale/self.factor,self.unit,True);self.info.set('')
        if len(self.points)==1:
            x,y=self.project(self.points)[0];c.create_oval(x-4,y-4,x+4,y+4,fill=INK);return
        if len(self.points)<2:return
        pts=self.project(self.path());tube=self.shape.get()=='Tube'
        try:diam=self.dimension(3)
        except ValueError:diam=.12
        if self.closed and not tube and len(pts)>2:c.create_polygon(pts,fill=self.color,outline='#bcf2de',tags='body')
        else:c.create_line(pts,fill=self.color,width=min(600,max(2,diam*self.scale)) if tube else 3,joinstyle='round' if self.edge.get()=='Soft' else 'bevel',capstyle='round' if self.edge.get()=='Soft' else 'butt',tags='body')
        if self.closed:frame(c,bbox(self.project(self.points)))
        l,t,r,b=bbox(self.points);length=sum(math.dist(a,z) for a,z in zip(self.path(),self.path()[1:]))
        self.info.set(f'{"Path span" if tube else "Size"}  {(r-l)*self.factor:.4g} × {(b-t)*self.factor:.4g} {self.unit}'+(f'   Length {length*self.factor:.4g} {self.unit}' if tube else ''))
    def down(self,e):
        p=self.pos(e);self.remember();key=None
        if self.closed:
            key=hit(bbox(self.project(self.points)),(e.x,e.y))
            if key is None and any('body' in self.c.gettags(i) for i in self.c.find_overlapping(e.x-2,e.y-2,e.x+2,e.y+2)):key='move'
        if key is not None:self.drag=(key,p,list(self.points));return
        if self.closed:self.points=[];self.closed=False
        if self.shape.get()=='Polygon':
            if len(self.points)>=3 and math.dist(p,self.points[0])*self.scale<10:self.finish();return
            self.points.append(p);self.draw();return
        self.points=[p];self.drag=('new',p,[]);self.draw()
    def motion(self,e):
        if not self.drag:return
        key,start,original=self.drag;p=self.pos(e)
        if key!='new':self.points=mapped(original,resize(bbox(original),key,p[0]-start[0],p[1]-start[1]))
        elif self.shape.get() in ('Tube','Freehand'):
            if math.dist(p,self.points[-1])*self.scale>=3 and len(self.points)<550:self.points.append(p)
        else:self.points=[(start[0]+x*(p[0]-start[0]),start[1]+y*(p[1]-start[1])) for x,y in preset(self.shape.get())]
        self.sync();self.draw()
    def up(self,e):
        if not self.drag:return
        self.motion(e);new=self.drag[0]=='new';self.drag=None
        if new:self.finish()
    def finish(self):
        if self.closed:return
        if self.shape.get() in ('Tube','Freehand'):
            if len(self.points)>2 and self.shape.get()=='Freehand' and math.dist(self.points[0],self.points[-1])*self.scale<4:self.points.pop()
            if self.points:self.points=simplify(self.points,1.8/self.scale)
        self.closed=len(self.points)>=(2 if self.shape.get()=='Tube' else 3)
        if self.closed:self.note.set('Drag the shape to move. Corners scale proportionally. Side squares stretch one direction.')
        self.sync();self.draw()
    def png(self):
        self.finish()
        if not self.closed:return
        path=filedialog.asksaveasfilename(parent=self,defaultextension='.png',filetypes=[('Transparent PNG','*.png')])
        if not path:return
        try:
            im=Image.new('RGBA',(self.c.winfo_width()*2,self.c.winfo_height()*2));d=ImageDraw.Draw(im)
            p=[(2*x,2*y) for x,y in self.project(self.path())]
            if self.shape.get()=='Tube':d.line(p,fill=self.color,width=max(1,round(2*self.dimension(3)*self.scale)),joint='curve')
            else:d.polygon(p,fill=self.color)
            im.resize((im.width//2,im.height//2),Image.Resampling.LANCZOS).save(path)
        except (OSError,ValueError) as e:messagebox.showerror('PNG',str(e),parent=self)
    def commit(self):
        self.finish()
        if not self.closed:messagebox.showinfo('Draw','Draw or select a shape first.',parent=self);return
        if not self.app.ready():return
        try:
            tube=self.shape.get()=='Tube';flat=self.kind.get()=='2D flat'
            pts=self.path();l,t,r,b=bbox(pts)
            if not tube and min(r-l,b-t)<1e-6:raise ValueError('The outline needs width and height.')
            if len(pts)>600:
                pts=simplify(pts,.45/self.scale)
                if len(pts)>600:raise ValueError('Please simplify the outline or draw fewer turns.')
            center=((l+r)/2,(t+b)/2)
            loc=self.app.new_location(r-l);loc[0]+=center[0];loc[1]-=center[1]
            self.app.action('sketch',label='Adding '+self.shape.get(),points=[(x-center[0],center[1]-y) for x,y in pts],location=loc,color=self.color,flat=flat,soft=self.edge.get()=='Soft',tube=tube,depth=self.dimension(2) if not flat and not tube else 0,diameter=self.dimension(3) if tube else 0)
            if self.app.job:self.destroy()
        except ValueError as e:messagebox.showinfo('Drawing',str(e),parent=self)
