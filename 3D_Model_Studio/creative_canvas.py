"""Local 2D drawing tools, texture presets and custom shape editor."""
import math, random, tkinter as tk
from tkinter import ttk, colorchooser, filedialog, messagebox, simpledialog
from PIL import Image, ImageTk, ImageDraw, ImageFilter, ImageColor

def texture_preset(name,path):
    rng=random.Random(492);n=512
    noise=Image.new('L',(32,32));noise.putdata([rng.randrange(256) for _ in range(1024)])
    noise=noise.resize((n,n),Image.Resampling.BICUBIC).filter(ImageFilter.GaussianBlur(3))
    im=Image.new('RGB',(n,n));data=[]
    for i,a in enumerate(noise.getdata()):
        x,y=i%n,i//n
        if name=='Marble':
            v=abs(math.sin(x*.045+y*.026+a*.039));t=min(1,v*5)
            c=tuple(round(d+(e-d)*t) for d,e in zip((67,79,85),(239,237,225)))
        elif name=='Wood':
            t=.5+.5*math.sin(x*.16+a*.065+math.sin(y*.018)*2)
            c=(int(105+80*t),int(54+63*t),int(25+34*t))
        elif name=='Stone':
            v=int(a*.4+rng.randrange(35)+95);c=(v,v,max(0,v-8))
        elif name=='Brushed metal':
            v=int(150+40*math.sin(y*2.9)+a*.15);c=(v,v,min(255,v+7))
        else:
            v=28 if (x//64+y//64)%2 else 232;c=(v,v,v)
        data.append(c)
    im.putdata(data);im.save(path)

class DrawingWindow(tk.Toplevel):
    def __init__(self,studio,doodle=False):
        super().__init__(studio);self.studio=studio;self.doodle=doodle
        self.title('3D Doodle — closed outline' if doodle else '2D Drawing Studio');self.transient(studio)
        self.geometry('760x640');self.minsize(680,580)
        self.w,self.h=640,400;self.display_size=(640,400);self.display_map=(1,0,0);self.image=Image.new('RGBA',(self.w,self.h));self.points=[];self.history=[];self.future=[];self.last=None
        self.color='#db6348';self.rng=random.Random();self.brush=tk.StringVar(value='Paintbrush');self.width=tk.IntVar(value=18)
        self.opacity=tk.IntVar(value=100);self.status=tk.StringVar(value='Draw a closed outline with the mouse.' if doodle else 'Draw on a transparent canvas. Artwork can become a plane or sticker.')
        controls=ttk.Frame(self,padding=8);controls.pack(fill='x')
        if not doodle:
            ttk.Combobox(controls,textvariable=self.brush,state='readonly',values=['Paintbrush','Crayon','Pixel Pen','Calligraphy','Oil Paint','Eraser'],width=14).pack(side='left')
            ttk.Label(controls,text='Size').pack(side='left',padx=5);ttk.Spinbox(controls,from_=1,to=100,textvariable=self.width,width=5).pack(side='left')
            ttk.Label(controls,text='Opacity %').pack(side='left',padx=5);ttk.Spinbox(controls,from_=1,to=100,textvariable=self.opacity,width=5).pack(side='left')
            self.swatch=tk.Button(controls,text='Color',bg=self.color,command=self.pick_color);self.swatch.pack(side='left',padx=5)
            ttk.Button(controls,text='Open image',command=self.open_image).pack(side='left',padx=5)
        bar=ttk.Frame(self,padding=(8,0,8,8));bar.pack(fill='x')
        if not doodle:
            ttk.Button(bar,text='Undo',command=self.undo).pack(side='left',padx=2);ttk.Button(bar,text='Redo',command=self.redo).pack(side='left',padx=2)
            ttk.Button(bar,text='Save PNG',command=self.save).pack(side='left',padx=2)
            ttk.Button(bar,text='Canvas size',command=self.resize_canvas).pack(side='left',padx=2)
        ttk.Button(bar,text='Clear',command=self.clear).pack(side='left',padx=2)
        ttk.Button(bar,text='Close',command=self.destroy).pack(side='right',padx=2)
        if doodle:ttk.Button(bar,text='Close outline & make 3D',command=self.extrude).pack(side='right',padx=2)
        else:
            ttk.Button(bar,text='Wrap on mesh',command=lambda:self.send(True)).pack(side='right',padx=2)
            ttk.Button(bar,text='Add as 2D artwork',command=lambda:self.send(False)).pack(side='right',padx=2)
        self.canvas=tk.Canvas(self,width=self.w,height=self.h,bg='#dddddd',highlightthickness=1,highlightbackground='#777777',cursor='crosshair')
        self.canvas.pack(padx=10,pady=8,anchor='center')
        ttk.Label(self,textvariable=self.status,wraplength=645).pack(padx=10,pady=5)
        self.canvas.bind('<Button-1>',self.down);self.canvas.bind('<B1-Motion>',self.move);self.canvas.bind('<ButtonRelease-1>',self.up)
        self.bind('<Escape>',lambda e:self.destroy());self.bind('<Control-z>',lambda e:self.undo());self.bind('<Control-y>',lambda e:self.redo())
        self.refresh()
    def pick_color(self):
        _,c=colorchooser.askcolor(self.color,parent=self)
        if c:self.color=c;self.swatch.configure(bg=c)
    def refresh(self):
        self.canvas.delete('all')
        if self.doodle:
            if len(self.points)>1:self.canvas.create_line(*[z for p in self.points for z in p],fill='#245c74',width=3)
            if self.points:
                x,y=self.points[0];self.canvas.create_oval(x-5,y-5,x+5,y+5,fill='#2c9960',outline='')
            return
        scale=min(self.display_size[0]/self.w,self.display_size[1]/self.h);dw=max(1,round(self.w*scale));dh=max(1,round(self.h*scale));ox=(self.display_size[0]-dw)//2;oy=(self.display_size[1]-dh)//2;self.display_map=(scale,ox,oy)
        bg=Image.new('RGBA',(dw,dh),'#e2e2e2');d=ImageDraw.Draw(bg)
        for y in range(0,dh,16):
            for x in range(0,dw,16):
                if (x//16+y//16)%2:d.rectangle((x,y,x+15,y+15),fill='#c7c7c7')
        self.photo=ImageTk.PhotoImage(Image.alpha_composite(bg,self.image.resize((dw,dh),Image.Resampling.BILINEAR)));self.canvas.create_image(ox,oy,anchor='nw',image=self.photo)
    def checkpoint(self):
        self.history.append(self.image.copy());self.history=self.history[-min(25,max(3,16000000//max(1,self.w*self.h))):];self.future.clear()
    def undo(self):
        if self.doodle:self.points=[];self.refresh();return
        if self.history:self.future.append(self.image);self.image=self.history.pop();self.w,self.h=self.image.size;self.refresh()
    def redo(self):
        if not self.doodle and self.future:self.history.append(self.image);self.image=self.future.pop();self.w,self.h=self.image.size;self.refresh()
    def clear(self):
        if self.doodle:self.points=[]
        else:self.checkpoint();self.image=Image.new('RGBA',(self.w,self.h))
        self.refresh()
    def point(self,e):
        scale,ox,oy=self.display_map
        return max(0,min(self.w-1,round((e.x-ox)/scale))),max(0,min(self.h-1,round((e.y-oy)/scale)))
    def resize_canvas(self):
        w=simpledialog.askinteger('Canvas width','Width in pixels:',initialvalue=self.w,minvalue=32,maxvalue=2048,parent=self)
        if w is None:return
        h=simpledialog.askinteger('Canvas height','Height in pixels:',initialvalue=self.h,minvalue=32,maxvalue=2048,parent=self)
        if h is None:return
        self.checkpoint();new=Image.new('RGBA',(w,h));new.paste(self.image,((w-self.w)//2,(h-self.h)//2));self.image=new;self.w=w;self.h=h;self.refresh();self.status.set(f'Canvas: {w} × {h} pixels. Existing artwork centered, cropped at edges if needed.')
    def down(self,e):
        p=self.point(e);self.last=p
        if self.doodle:self.points=[p]
        else:self.checkpoint();self.stroke(p,p)
        self.refresh()
    def move(self,e):
        if self.last is None:return
        p=self.point(e)
        if self.doodle:
            if len(self.points)<590 and math.dist(self.points[-1],p)>3:self.points.append(p)
        else:self.stroke(self.last,p)
        self.last=p;self.refresh()
    def up(self,e):
        if self.doodle and self.points:
            if len(self.points)>4 and math.dist(self.points[0],self.points[-1])<13:self.points.pop();self.status.set('Outline ready — click Close outline & make 3D.')
            else:self.status.set('Close outline & make 3D joins the last point to the first.')
        self.last=None;self.refresh()
    def stroke(self,a,b):
        try:r=max(1,min(100,self.width.get()))/2;alpha=int(max(1,min(100,self.opacity.get()))*2.55)
        except (ValueError,tk.TclError):return
        kind=self.brush.get();rgb=ImageColor.getrgb(self.color);layer=Image.new('RGBA',self.image.size);d=ImageDraw.Draw(layer)
        steps=max(1,math.ceil(math.dist(a,b)/max(1,r*.3)))
        for t in range(steps+1):
            f=t/steps;x=a[0]+(b[0]-a[0])*f;y=a[1]+(b[1]-a[1])*f
            if kind=='Pixel Pen':
                size=max(1,int(r));x=int(x//size)*size;y=int(y//size)*size;d.rectangle((x,y,x+size-1,y+size-1),fill=(*rgb,alpha))
            elif kind=='Crayon':
                for _ in range(max(3,int(r*2))):
                    ang=self.rng.random()*math.tau;rr=r*math.sqrt(self.rng.random());px=x+math.cos(ang)*rr;py=y+math.sin(ang)*rr
                    d.ellipse((px,py,px+2,py+2),fill=(*rgb,int(alpha*.55)))
            elif kind=='Calligraphy':
                d.line((x-r*.75,y+r*.65,x+r*.75,y-r*.65),fill=(*rgb,alpha),width=max(1,int(r*.45)))
            elif kind=='Oil Paint':
                d.ellipse((x-r,y-r*.65,x+r,y+r*.65),fill=(*rgb,alpha))
                for j in range(5):
                    yy=y+r*(j-2)*.23;c=tuple(max(0,min(255,k+(j-2)*12)) for k in rgb)
                    d.line((x-r*.75,yy,x+r*.75,yy+1),fill=(*c,alpha),width=max(1,int(r*.14)))
            else:d.ellipse((x-r,y-r,x+r,y+r),fill=(*rgb,alpha))
        if kind=='Eraser':
            from PIL import ImageChops
            self.image.putalpha(ImageChops.multiply(self.image.getchannel('A'),ImageChops.invert(layer.getchannel('A'))))
        else:self.image=Image.alpha_composite(self.image,layer)
    def open_image(self):
        p=filedialog.askopenfilename(parent=self,filetypes=[('Images','*.png *.jpg *.jpeg *.webp *.bmp'),('All files','*')])
        if not p:return
        try:
            im=Image.open(p).convert('RGBA');im.thumbnail((self.w,self.h));self.checkpoint();self.image.alpha_composite(im,((self.w-im.width)//2,(self.h-im.height)//2));self.refresh()
        except Exception as e:messagebox.showerror('Image',str(e),parent=self)
    def save(self):
        p=filedialog.asksaveasfilename(parent=self,defaultextension='.png',filetypes=[('PNG image','*.png')])
        if p:self.image.save(p)
    def send(self,wrap):
        if not self.studio.ready():return
        box=self.image.getbbox()
        if not box:messagebox.showinfo('Drawing','Draw something first.',parent=self);return
        path=self.studio.root/('drawing_'+str(self.studio.seq+1)+'.png');self.image.crop(box).save(path)
        if self.studio.add_picture(str(path),wrap,parent=self):self.destroy()
    def extrude(self):
        if len(self.points)<3:messagebox.showinfo('Outline','Draw a closed outline first.',parent=self);return
        xs,ys=zip(*self.points);span=max(max(xs)-min(xs),max(ys)-min(ys))
        if span<10:return
        size=simpledialog.askfloat('Doodle size','Overall width/height in model units:',initialvalue=2,minvalue=.001,parent=self)
        if size is None:return
        depth=simpledialog.askfloat('Doodle depth','Extrusion thickness in model units:',initialvalue=.25,minvalue=.0001,parent=self)
        if depth is None:return
        cx=(max(xs)+min(xs))/2;cy=(max(ys)+min(ys))/2
        pts=[[(x-cx)*size/span,(cy-y)*size/span] for x,y in self.points]
        if not self.studio.ready():return
        self.studio.action('doodle',label='Extruding 3D doodle',points=pts,depth=depth,color=self.studio.color,location=self.studio.new_location(size))
        self.destroy()
