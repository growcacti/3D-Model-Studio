"""Add-on controls for the original desktop Studio."""
import math, tkinter as tk
from tkinter import ttk, colorchooser, filedialog, messagebox, simpledialog
from creative_canvas import DrawingWindow, texture_preset
from PIL import Image

class CreativeTools:
    def creative_controls(self,create,paint):
        self.sticker_pending=None
        g=self.group(create,'Create from text or drawing')
        self.button(g,'Raised 3D text…',self.create_text,True,fill='x',pady=2)
        self.button(g,'Draw shapes / tubes…',self.sketch_window,fill='x',pady=2)
        self.button(g,'2D drawing & brushes…',lambda:self.open_drawing(False),fill='x',pady=2)
        g=self.group(create,'Stickers & artwork')
        self.button(g,'Wrap image onto selected mesh…',lambda:self.picture_file(True),fill='x',pady=2)
        self.button(g,'Add flat image…',lambda:self.picture_file(False),fill='x',pady=2)
        ttk.Label(g,text='Wrap: select a mesh, orient the view, choose an image and click the surface.',wraplength=240).pack(fill='x')
        g=self.group(paint,'Surface finish & texture')
        self.finish_name=tk.StringVar(value='Matte');self.texture_name=tk.StringVar(value='Keep existing')
        ttk.Label(g,text='Finish').pack(anchor='w')
        finish_combo=ttk.Combobox(g,textvariable=self.finish_name,values=['Matte','Glossy','Polished metal','Dull metal','Satin'],state='readonly');finish_combo.pack(fill='x')
        self.finish_preview_on=tk.BooleanVar(value=True);self.finish_preview_active=False
        finish_combo.bind('<<ComboboxSelected>>',self.preview_finish_changed)
        ttk.Checkbutton(g,text='Preview finish before applying',variable=self.finish_preview_on,command=self.preview_finish_changed).pack(anchor='w')
        ttk.Label(g,text='Texture').pack(anchor='w',pady=(5,0))
        ttk.Combobox(g,textvariable=self.texture_name,values=['Keep existing','Marble','Wood','Stone','Brushed metal','Checkerboard','Custom image…'],state='readonly').pack(fill='x')
        self.button(g,'Apply surface',self.apply_surface,True,fill='x',pady=3)
        ttk.Label(g,text='The Materials viewport displays the surface as you edit. Click Apply surface to save changes. A new texture replaces the old base image.',wraplength=240).pack(fill='x')
    def preview_finish_changed(self,event=None):
        self.finish_preview_active=self.finish_preview_on.get()
        self.schedule_draw()
    def finish_override(self):
        if not self.finish_preview_active or self.mode.get()!='Object' or self.brush_enabled.get():return None
        target='*' if self.scope.get()=='All meshes' else self.selected
        if not target:return None
        finishes={'Matte':(.85,0),'Glossy':(.19,0),'Polished metal':(.16,1),'Dull metal':(.65,1),'Satin':(.42,0)}
        return (target,*finishes[self.finish_name.get()])
    def new_location(self,size):
        return [self.data['bounds'][1][0]+size*.65 if self.data['objects'] else 0,0,0]
    def create_text(self):
        if not self.ready() or self.cursor<0:return
        win=tk.Toplevel(self);win.title('Create raised 3D text');win.transient(self);win.grab_set()
        body=ttk.Frame(win,padding=15);body.pack(fill='both',expand=True)
        vals={k:tk.StringVar(value=v) for k,v in [('Text','My Text'),('Size','1.0'),('Depth','0.18'),('Bevel','0.02'),('Font','')]}
        for k,var in vals.items():
            ttk.Label(body,text=k+(' (optional .ttf/.otf)' if k=='Font' else '')).pack(anchor='w')
            ttk.Entry(body,textvariable=var,width=36).pack(fill='x',pady=3)
        ttk.Button(body,text='Choose font…',command=lambda:vals['Font'].set(filedialog.askopenfilename(parent=win,filetypes=[('Fonts','*.ttf *.otf'),('All files','*')]))).pack(fill='x')
        upright=tk.BooleanVar(value=True);ttk.Checkbutton(body,text='Stand text upright',variable=upright).pack(anchor='w')
        def apply():
            try:
                t=vals['Text'].get().strip();size,dep,bev=[float(vals[k].get()) for k in ('Size','Depth','Bevel')]
                if not t or len(t)>200 or not all(math.isfinite(x) for x in (size,dep,bev)) or size<=0 or dep<=0 or bev<0:raise ValueError()
            except ValueError:messagebox.showerror('Text','Enter visible text (up to 200 characters), positive size and depth, and nonnegative bevel.',parent=win);return
            self.action('text',label='Creating raised text',text=t,size=size,depth=dep,bevel=bev,font=vals['Font'].get(),upright=upright.get(),color=self.color,location=self.new_location(size))
            win.destroy()
        ttk.Button(body,text='Create text',command=apply).pack(fill='x',pady=8)
    def open_drawing(self,doodle):
        if not self.ready() or self.cursor<0:return
        DrawingWindow(self,doodle)
    def apply_surface(self):
        if not self.ready():return
        if self.mode.get()!='Object' or (not self.selected and self.scope.get()!='All meshes'):
            messagebox.showinfo('Surface','Select a mesh in Object mode.');return
        kind=self.texture_name.get();image=None
        if kind=='Custom image…':
            image=filedialog.askopenfilename(filetypes=[('Images','*.png *.jpg *.jpeg *.webp *.bmp'),('All files','*')])
            if not image:return
        elif kind!='Keep existing':
            image=str(self.root/('texture_'+str(self.seq+1)+'.png'));texture_preset(kind,image)
        self.action('surface',label='Applying '+self.finish_name.get(),object=self.selected,all=self.scope.get()=='All meshes',image=image,finish=self.finish_name.get())
    def picture_file(self,wrap):
        p=filedialog.askopenfilename(filetypes=[('Image','*.png *.jpg *.jpeg *.webp *.bmp'),('All files','*')])
        if p:self.add_picture(p,wrap)
    def add_picture(self,path,wrap,parent=None):
        if not self.ready() or self.cursor<0:return False
        if wrap and not self.selected:messagebox.showinfo('Sticker','Select the target mesh in Scene Objects first.',parent=parent or self);return False
        try:
            # Normalize to packed-compatible RGBA, even for WebP or other Pillow formats.
            with Image.open(path) as im:
                im=im.convert('RGBA');im.thumbnail((2048,2048));p=self.root/('art_'+str(self.seq+1)+'.png');im.save(p)
        except Exception as e:messagebox.showerror('Image',str(e),parent=parent or self);return False
        ob=next((o for o in self.data['objects'] if o['name']==self.selected),None)
        size=max(ob['dimensions'])*.6 if wrap and ob else 2
        width=simpledialog.askfloat('Image size','Width in model units:',initialvalue=max(.001,size),minvalue=.00001,parent=parent or self)
        if width is None:return False
        if wrap:
            self.brush_enabled.set(False);self.sticker_pending=dict(image=str(p),width=width,object=self.selected,wrap=True)
            self.canvas.configure(cursor='crosshair');self.status.set('Sticker ready: click the selected mesh surface. Escape cancels.');self.view_help.set('Click selected mesh to place sticker  •  Esc: cancel')
        else:self.action('picture',label='Adding flat artwork',image=str(p),width=width,location=self.new_location(width),wrap=False)
        return True
    def place_sticker(self,e):
        if not self.sticker_pending:return False
        if self.job:return True
        cfg=self.sticker_pending;self.cancel_sticker()
        cfg['camera']={'width':self.canvas.winfo_width(),'height':self.canvas.winfo_height(),'azimuth':self.az,'elevation':self.el,'zoom':self.zoom,'pan':list(self.pan),'bounds':self.data['bounds']}
        self.action('picture',label='Wrapping sticker',point=[e.x,e.y],**cfg)
        return True
    def cancel_sticker(self):
        if getattr(self,'sticker_pending',None):
            self.sticker_pending=None;self.canvas.configure(cursor='');self.status.set('Sticker placement ended.');self.view_help.set('Drag: orbit  •  Click: select  •  Wheel: zoom  •  Right drag: pan')
    def canvas_settings(self):
        _,color=colorchooser.askcolor(self.canvas_bg,parent=self,title='Viewport background')
        if color:
            self.canvas_bg=color;self.schedule_draw()
            try:
                import json
                from model_studio import config_read,CONFIG
                data=config_read();data['canvas_bg']=color;CONFIG.write_text(json.dumps(data,indent=2))
            except OSError:pass
