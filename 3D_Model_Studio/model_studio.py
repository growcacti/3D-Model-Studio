#!/usr/bin/env python3
"""3D Model Studio — standalone Tk/Blender desktop model editor."""
import json, math, os, re, shutil, subprocess, sys, tempfile, time
from pathlib import Path
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, colorchooser, simpledialog
try:
    from PIL import Image,ImageTk
    from viewport import render_proxy
    from live_brush import LiveStroke
    from creative_ui import CreativeTools
except ImportError:
    root=tk.Tk();root.withdraw()
    messagebox.showerror('Pillow is required','Install Pillow with your Python interpreter:\npython3.14 -m pip install pillow')
    root.destroy();raise SystemExit(1)
try:
    from material_viewport import MaterialViewport
    from surface_paint import SurfacePaintStroke,PaintNeedsUV,ART_BRUSHES
except ImportError:
    MaterialViewport=None;SurfacePaintStroke=None
    ART_BRUSHES=('Paintbrush','Crayon','Pixel Pen','Calligraphy','Oil Paint','Airbrush')
HERE=Path(__file__).resolve().parent
WORKER=HERE/'blender_worker.py'
CONFIG=Path.home()/'.3d_model_studio.json'
FORMATS=[('3D models','*.glb *.gltf *.obj *.stl *.ply *.blend'),('GLB','*.glb'),('All files','*')]
EXPORTS=[('GLB model','*.glb'),('glTF (separate files)','*.gltf'),('Wavefront OBJ','*.obj'),('STL mesh','*.stl'),('PLY mesh','*.ply'),('Blender project','*.blend')]
BG='#182126';PANEL='#253137';FG='#e4eceb';MUTED='#a8b9b8';ACC='#7ac4af'
EMPTY={'objects':[],'bounds':[[-1,-1,-1],[1,1,1]],'triangles':0,'preview_triangles':0}

def config_read():
    try:
        data=json.loads(CONFIG.read_text(encoding='utf8'))
        return data if isinstance(data,dict) else {}
    except (OSError,ValueError):return {}

def config_write(path):
    # Preserve other settings and never save an unvalidated selection.
    data=config_read();data['blender']=path
    try:CONFIG.write_text(json.dumps(data,indent=2),encoding='utf8')
    except OSError:return False
    return True

def executable_file(path):
    """Cheap path check; does not run a selected file."""
    if not isinstance(path,(str,os.PathLike)) or not path:return False
    try:
        p=Path(path).expanduser()
        return p.name.lower() in ('blender','blender.exe') and p.is_file() and os.access(p,os.X_OK)
    except (OSError,ValueError,RuntimeError):return False

def validate_blender(path):
    """Reject models and unrelated programs before using them as the engine."""
    if not executable_file(path):
        return '', 'Select the actual Blender executable (blender or blender.exe), not a GLB, image, .blend file or folder.'
    p=str(Path(path).expanduser().absolute())
    try:
        result=subprocess.run([p,'--version'],stdout=subprocess.PIPE,stderr=subprocess.STDOUT,
            text=True,errors='replace',timeout=8,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0) if sys.platform=='win32' else 0)
    except (OSError,subprocess.TimeoutExpired) as e:
        return '', f'Blender could not be checked: {e}'
    match=re.search(r'^Blender\s+(\d+)\.(\d+)(?:\.(\d+))?\b',result.stdout,re.MULTILINE)
    if result.returncode or not match:return '', 'The selected program did not report a valid Blender version.'
    if int(match.group(1))<4:return '', '3D Model Studio requires Blender 4.x or newer.'
    return p,match.group(0)

def blender_candidates():
    """Bounded discovery: PATH, standard installations, and common portable folders."""
    home=Path.home()
    names=('blender.exe',) if sys.platform=='win32' else ('blender',)
    for name in names:
        found=shutil.which(name)
        if found:yield found
    if sys.platform=='win32':
        roots=[Path(os.environ[k]) for k in ('ProgramFiles','ProgramFiles(x86)','LOCALAPPDATA') if os.environ.get(k)]
        for root in roots:
            for parent in (root,root/'Programs',root/'Blender Foundation',root/'Programs'/'Blender Foundation'):
                yield parent/'Blender'/'blender.exe'
                yield from sorted(parent.glob('Blender */blender.exe'),reverse=True)
    elif sys.platform=='darwin':
        yield Path('/Applications/Blender.app/Contents/MacOS/Blender')
        yield home/'Applications/Blender.app/Contents/MacOS/Blender'
    else:
        for path in ('/usr/bin/blender','/usr/local/bin/blender','/snap/bin/blender','/opt/blender/blender','/usr/local/blender/blender'):
            yield Path(path)
        yield home/'.local/bin/blender'
    roots=[home,home/'Downloads',home/'Desktop',home/'Applications',home/'Programs',home/'opt',home/'.local/opt',HERE,HERE.parent]
    if sys.platform!='win32':roots.extend([Path('/opt'),Path('/usr/local')])
    # Portable archives commonly extract to blender-4.x-linux-x64.
    # Inspect only immediate Blender-named folders, not the whole disk.
    for root in roots:
        for name in names:yield root/'blender'/name
        try:
            children=sorted(root.iterdir(),key=lambda p:p.name.lower(),reverse=True)
        except OSError:continue
        for child in children:
            if child.name.lower().startswith('blender') and child.is_dir():
                for name in names:
                    yield child/name
                    yield child/'bin'/name
                if sys.platform=='darwin':yield child/'Contents/MacOS/Blender'

def find_blender(preferred=True):
    saved=config_read().get('blender') if preferred else None
    seen=set()
    from itertools import chain
    for candidate in chain([saved] if saved else [],blender_candidates()):
        if not executable_file(candidate):continue
        key=os.path.normcase(os.path.abspath(os.path.expanduser(candidate)))
        if key in seen:continue
        seen.add(key)
        path,detail=validate_blender(candidate)
        if path:return path,detail
    return '', 'Blender 4.x or newer was not found in the standard installation locations.'

from drag_tools import DragTools
class Studio(DragTools,CreativeTools,tk.Tk):
    def __init__(self):
        super().__init__();self.title('3D Model Studio 1.7');self.geometry(f'{min(1320,self.winfo_screenwidth()-40)}x{min(810,self.winfo_screenheight()-65)}');self.minsize(960,620);self.configure(bg=BG)
        self.temp=tempfile.TemporaryDirectory(prefix='3d_model_studio_');self.root=Path(self.temp.name);self.history=[];self.cursor=-1;self.seq=0;self.job=None;self.after_draw=None;self.process=None;self.dirty=False
        self.exe,self.blender_version=find_blender();self.data=EMPTY;self.selected=None;self.face=None;self.slot=0;self.az=40.;self.el=25.;self.zoom=1.;self.pan=[0.,0.];self.press=None;self.photo=None;self.pick=None;self.lookup=[];self.display_hw=(0,0);self.selected_path=None
        self.status=tk.StringVar(value='Open a model, add an object or try the sample scene.')
        self.stats=tk.StringVar(value='No model');self.selection=tk.StringVar(value='No selection')
        self.mode=tk.StringVar(value='Object');self.scope=tk.StringVar(value='Selection');self.pivot=tk.StringVar(value='Center');self.grid_on=tk.BooleanVar(value=True)
        self.color='#7ac4af';self.controls=[]
        self.brush_enabled=tk.BooleanVar(value=False);self.brush_type=tk.StringVar(value='Inflate')
        self.brush_radius=tk.DoubleVar(value=55);self.brush_strength=tk.DoubleVar(value=50)
        self.brush_target=tk.StringVar(value='All meshes');self.brush_front=tk.BooleanVar(value=True)
        self.live_enabled=tk.BooleanVar(value=True);self.live_stroke=None;self.brush_cfg=None
        self.brush_color='#ed7959';self.brush_points=None;self.brush_camera=None;self.brush_hover=None
        settings=config_read();self.canvas_bg=settings.get('canvas_bg','#192126')
        self.material_renderer=MaterialViewport() if MaterialViewport else None
        self.viewport_mode=tk.StringVar(value=settings.get('viewport_mode','Materials') if MaterialViewport else 'Fast solid')
        self.viewport_light=tk.StringVar(value=settings.get('viewport_light','Studio'))
        self.viewport_quality=tk.StringVar(value=settings.get('viewport_quality','Balanced'))
        self.selection_tint=tk.BooleanVar(value=settings.get('selection_tint',True))
        self.viewport_error=False;self.pan_active=False;self.restore_draw=None
        self.setup_style();self.build_ui()
        self.protocol('WM_DELETE_WINDOW',self.close)
        self.bind('<Escape>',lambda e:(self.abort_drag(),self.cancel_sticker(),self.cancel_stroke(),self.cancel_finish_preview()));self.bind('<Control-n>',lambda e:self.new());self.bind('<Control-d>',lambda e:self.duplicate());self.bind('<F5>',lambda e:self.preview_render());self.bind('<Control-o>',lambda e:self.open_model());self.bind('<Control-s>',lambda e:self.export());self.bind('<Control-z>',lambda e:self.undo());self.bind('<Control-y>',lambda e:self.redo())
        self.after(150,self.draw)
        if self.exe:
            config_write(self.exe)
            self.status.set(f'{self.blender_version} detected: {self.exe}')
            self.after(200,lambda:self.action('demo',label='Building sample scene'))
        else:self.status.set('Blender not found. Settings > Auto-detect Blender or Locate Blender manually.')
    def setup_style(self):
        st=ttk.Style(self);st.theme_use('clam')
        st.configure('.',background=PANEL,foreground=FG,fieldbackground='#34444a',bordercolor='#405259',lightcolor='#405259',darkcolor='#405259',font=('Sans',10))
        st.configure('TButton',padding=(9,7));st.map('TButton',background=[('active','#3f575b'),('disabled','#29343a')],foreground=[('disabled','#81928f')])
        st.configure('Accent.TButton',background='#30695c',foreground='#fff',font=('Sans',10,'bold'))
        st.configure('TLabel',background=PANEL,foreground=FG);st.configure('Muted.TLabel',foreground=MUTED)
        st.configure('TLabelframe',background=PANEL);st.configure('TLabelframe.Label',background=PANEL,foreground=ACC)
        st.configure('Treeview',background='#1b282d',fieldbackground='#1b282d',foreground=FG,rowheight=27);st.map('Treeview',background=[('selected','#3d7067')],foreground=[('selected','#fff')])
        st.configure('TNotebook',background=PANEL);st.configure('TNotebook.Tab',padding=(7,8),background='#314148',foreground=FG)
        st.map('TNotebook.Tab',background=[('selected','#30695c'),('active','#40575c')],foreground=[('selected','#fff')])
        st.configure('TCombobox',fieldbackground='#34444a',background='#34444a',foreground=FG,arrowcolor=FG)
        st.map('TCombobox',fieldbackground=[('readonly','#34444a')],foreground=[('readonly',FG)],selectbackground=[('readonly','#34444a')],selectforeground=[('readonly',FG)])
        self.option_add('*TCombobox*Listbox.background','#34444a');self.option_add('*TCombobox*Listbox.foreground',FG)
        self.option_add('*TCombobox*Listbox.selectBackground','#30695c')
        st.configure('Vertical.TScrollbar',background='#405259',troughcolor='#1b282d',arrowcolor=FG)
    def button(self,par,text,cmd,accent=False,**pack):
        b=ttk.Button(par,text=text,command=cmd,style='Accent.TButton' if accent else 'TButton');b.pack(**pack);self.controls.append(b);return b
    def row(self,par):
        f=ttk.Frame(par);f.pack(fill='x',pady=3);return f
    def group(self,par,text):
        f=ttk.LabelFrame(par,text=text,padding=6);f.pack(fill='x',padx=5,pady=5);return f
    def scroll_tab(self,book,title):
        shell=ttk.Frame(book);book.add(shell,text=title)
        cv=tk.Canvas(shell,bg=PANEL,highlightthickness=0,width=265)
        scroll=ttk.Scrollbar(shell,orient='vertical',command=cv.yview);cv.configure(yscrollcommand=scroll.set)
        scroll.pack(side='right',fill='y');cv.pack(side='left',fill='both',expand=True)
        content=ttk.Frame(cv,padding=4);item=cv.create_window(0,0,window=content,anchor='nw')
        content.bind('<Configure>',lambda e:cv.configure(scrollregion=cv.bbox('all')))
        cv.bind('<Configure>',lambda e:cv.itemconfigure(item,width=e.width))
        return content
    def build_ui(self):
        menu=tk.Menu(self);self.config(menu=menu)
        f=tk.Menu(menu,tearoff=False);menu.add_cascade(label='File',menu=f)
        for text,cmd in [('New scene',self.new),('Open model…',self.open_model),('Merge model…',self.merge),('Save / export as…',self.export),('Export PNG view…',self.png_dialog),('Sample scene',self.demo),('Exit',self.close)]:f.add_command(label=text,command=cmd)
        ed=tk.Menu(menu,tearoff=False);menu.add_cascade(label='Edit',menu=ed)
        for text,cmd in [('Undo',self.undo),('Redo',self.redo),('Duplicate selection',self.duplicate),('Delete selection',self.delete),('Center model',lambda:self.edit('center')),('Place on ground',lambda:self.edit('ground'))]:ed.add_command(label=text,command=cmd)
        cfg=tk.Menu(menu,tearoff=False);menu.add_cascade(label='Settings',menu=cfg);cfg.add_command(label='Auto-detect Blender',command=self.auto_detect);cfg.add_command(label='Locate Blender manually…',command=self.locate);cfg.add_command(label='Blender information',command=self.blender_info);cfg.add_command(label='Viewport background…',command=self.canvas_settings)
        helpm=tk.Menu(menu,tearoff=False);menu.add_cascade(label='Help',menu=helpm);helpm.add_command(label='Quick start',command=self.help)
        header=tk.Frame(self,bg=BG);header.pack(fill='x',padx=14,pady=(10,6))
        tk.Label(header,text='3D Model Studio',bg=BG,fg=FG,font=('Sans',18,'bold')).pack(side='left')
        tk.Label(header,text='Standalone mesh editor',bg=BG,fg=MUTED,font=('Sans',10)).pack(side='left',padx=14)
        ttk.Label(header,textvariable=self.stats,style='Muted.TLabel').pack(side='right')
        toolbar=ttk.Frame(self,padding=5);toolbar.pack(fill='x',padx=8,pady=(0,6))
        for text,cmd,accent in [('New',self.new,False),('Open model',self.open_model,True),('Merge',self.merge,False),('Save / export',self.export,True),('Undo',self.undo,False),('Redo',self.redo,False),('Export PNG',self.png_dialog,False),('Render preview',self.preview_render,False)]:
            self.button(toolbar,text,cmd,accent,side='left',padx=3)
        body=ttk.Panedwindow(self,orient='horizontal');body.pack(fill='both',expand=True,padx=8)
        left=ttk.Frame(body,padding=7,width=220);center=ttk.Frame(body);right=ttk.Frame(body,padding=4,width=300)
        body.add(left,weight=1);body.add(center,weight=5);body.add(right,weight=2)
        ttk.Label(left,text='SCENE OBJECTS',font=('Sans',11,'bold')).pack(anchor='w',pady=(0,5))
        ttk.Label(left,text='Drag a mesh to move it. Pull the squares to resize.',style='Muted.TLabel',wraplength=200).pack(anchor='w')
        treepane=ttk.Frame(left);treepane.pack(fill='both',expand=True,pady=5)
        self.tree=ttk.Treeview(treepane,show='tree',selectmode='browse',height=10);self.tree.column('#0',width=195,minwidth=110)
        sb=ttk.Scrollbar(treepane,orient='vertical',command=self.tree.yview);self.tree.configure(yscrollcommand=sb.set);sb.pack(side='right',fill='y');self.tree.pack(fill='both',expand=True)
        self.tree.bind('<<TreeviewSelect>>',self.tree_select)
        ttk.Label(left,textvariable=self.selection,wraplength=190,justify='left').pack(anchor='w',fill='x',pady=5)
        self.button(left,'Duplicate selection',self.duplicate,fill='x',pady=2);self.button(left,'Delete selection',self.delete,fill='x',pady=2)
        self.button(left,'Fit view',self.fit,fill='x',pady=2)
        self.setup_handles(left,toolbar)
        viewbar=ttk.Frame(center,padding=4);viewbar.pack(fill='x')
        for label,a,e in [('Angled',40,25),('Top',-90,90),('Front',-90,0),('Side',0,0)]:
            ttk.Button(viewbar,text=label,command=lambda a=a,e=e:self.view(a,e)).pack(side='left',padx=2)
        ttk.Checkbutton(viewbar,text='Grid',variable=self.grid_on,command=self.schedule_draw).pack(side='right')
        shadebar=ttk.Frame(center,padding=(4,2));shadebar.pack(fill='x')
        ttk.Label(shadebar,text='View').pack(side='left',padx=(2,3))
        modes=ttk.Combobox(shadebar,textvariable=self.viewport_mode,values=['Materials','Fast solid'],state='readonly',width=11);modes.pack(side='left',padx=2);modes.bind('<<ComboboxSelected>>',self.viewport_changed)
        lights=ttk.Combobox(shadebar,textvariable=self.viewport_light,values=['Studio','Warm side','Front light','Texture only'],state='readonly',width=10);lights.pack(side='left',padx=2);lights.bind('<<ComboboxSelected>>',self.viewport_changed)
        quality=ttk.Combobox(shadebar,textvariable=self.viewport_quality,values=['Speed','Balanced','High'],state='readonly',width=8);quality.pack(side='left',padx=2);quality.bind('<<ComboboxSelected>>',self.viewport_changed)
        ttk.Checkbutton(shadebar,text='Tint selection',variable=self.selection_tint,command=self.viewport_changed).pack(side='right',padx=2)
        self.canvas=tk.Canvas(center,bg='#192126',highlightthickness=0);self.canvas.pack(fill='both',expand=True)
        self.canvas.bind('<Configure>',lambda e:self.schedule_draw())
        self.canvas.bind('<Motion>',self.brush_motion)
        self.canvas.bind('<Leave>',lambda e:self.clear_brush_hover())
        self.canvas.bind('<ButtonPress-1>',self.mouse_down);self.canvas.bind('<B1-Motion>',self.mouse_move);self.canvas.bind('<ButtonRelease-1>',self.mouse_up)
        self.canvas.bind('<ButtonPress-2>',self.pan_down);self.canvas.bind('<B2-Motion>',self.pan_move);self.canvas.bind('<ButtonRelease-2>',self.pan_up);self.canvas.bind('<ButtonPress-3>',self.pan_down);self.canvas.bind('<B3-Motion>',self.pan_move);self.canvas.bind('<ButtonRelease-3>',self.pan_up)
        self.canvas.bind('<MouseWheel>',lambda e:self.zoom_by(1.13 if e.delta>0 else 1/1.13))
        self.canvas.bind('<Button-4>',lambda e:self.zoom_by(1.13));self.canvas.bind('<Button-5>',lambda e:self.zoom_by(1/1.13))
        self.view_help=tk.StringVar(value='Drag object or squares  •  Shift-drag: orbit  •  Right drag: pan')
        ttk.Label(center,textvariable=self.view_help,style='Muted.TLabel',anchor='center').pack(fill='x',pady=5)
        ttk.Label(right,text='EDIT TOOLS',font=('Sans',11,'bold')).pack(anchor='w',padx=7,pady=(5,2))
        sel=self.group(right,'Selection')
        ttk.Combobox(sel,textvariable=self.mode,values=['Object','Connected part'],state='readonly',width=18).pack(fill='x',pady=2)
        self.mode.trace_add('write',lambda *_:self.reset_component());self.scope.trace_add('write',lambda *_:self.schedule_draw())
        r=self.row(sel);ttk.Label(r,text='Apply to').pack(side='left')
        ttk.Combobox(r,textvariable=self.scope,values=['Selection','All meshes'],state='readonly',width=13).pack(side='right')
        ttk.Label(sel,text='Connected part: click a visible face. Edits act on its connected geometry.',wraplength=250,style='Muted.TLabel').pack(fill='x')
        book=ttk.Notebook(right);book.pack(fill='both',expand=True,pady=3)
        transform=self.scroll_tab(book,'Move');shape=self.scroll_tab(book,'Shape');paint=self.scroll_tab(book,'Color');create=self.scroll_tab(book,'Add');parts=self.scroll_tab(book,'Parts');brush=self.scroll_tab(book,'Brushes')
        # The toolbar switch also takes you directly to the brush controls.
        self.brush_tab=brush.master.master
        self.brush_book=book
        self.brush_toggle=ttk.Checkbutton(viewbar,text='Brush',variable=self.brush_enabled,command=self.brush_toggle_changed)
        self.brush_toggle.pack(side='right',padx=4)
        book.bind('<<NotebookTabChanged>>',self.brush_tab_changed)
        g=self.group(transform,'Move / rotate / scale')
        self.transform_type=tk.StringVar(value='Scale')
        cb=ttk.Combobox(g,textvariable=self.transform_type,values=['Move','Rotate','Scale'],state='readonly');cb.pack(fill='x');cb.bind('<<ComboboxSelected>>',lambda e:self.reset_values())
        entries=ttk.Frame(g);entries.pack(fill='x',pady=5)
        self.values=[tk.StringVar(value='1.0') for _ in range(3)];self.spinners=[]
        for i,axis in enumerate('XYZ'):
            ttk.Label(entries,text=axis).grid(row=0,column=i)
            field=ttk.Spinbox(entries,textvariable=self.values[i],width=8,from_=-10000,to=10000,increment=.1);field.grid(row=1,column=i,padx=2,sticky='ew');entries.columnconfigure(i,weight=1);self.spinners.append(field)
        r=self.row(g);ttk.Label(r,text='Pivot').pack(side='left');ttk.Combobox(r,textvariable=self.pivot,values=['Center','Base'],state='readonly',width=11).pack(side='right')
        self.button(g,'Apply transform',self.apply_transform,True,fill='x',pady=3)
        ttk.Label(g,text='Move = model units. Rotate = degrees. Scale = multiplier (1.0 unchanged).',wraplength=245,style='Muted.TLabel').pack(fill='x')
        g=self.group(transform,'Position shortcuts')
        self.button(g,'Center selection',lambda:self.edit('center'),fill='x',pady=2)
        self.button(g,'Place on ground',lambda:self.edit('ground'),fill='x',pady=2)
        self.button(g,'Mirror X',lambda:self.edit('scale',values=[-1,1,1]),fill='x',pady=2)
        g=self.group(shape,'Reshape geometry')
        self.shape_type=tk.StringVar(value='Bend');self.axis=tk.StringVar(value='Z');self.amount=tk.DoubleVar(value=25)
        ttk.Combobox(g,textvariable=self.shape_type,values=['Bend','Twist','Taper'],state='readonly').pack(fill='x',pady=2)
        r=self.row(g);ttk.Label(r,text='Along axis').pack(side='left');ttk.Combobox(r,textvariable=self.axis,values=list('XYZ'),state='readonly',width=6).pack(side='right')
        ttk.Scale(g,variable=self.amount,from_=-90,to=90,length=190).pack(fill='x',pady=5)
        ttk.Entry(g,textvariable=self.amount,width=9).pack(anchor='center')
        self.button(g,'Apply shape',self.apply_shape,True,fill='x',pady=4)
        ttk.Label(g,text='Bend and twist: degrees. Taper: percent change at the upper end. Applies to existing vertices.',wraplength=245,style='Muted.TLabel').pack(fill='x')
        g=self.group(shape,'Quick proportions')
        for text,val in [('Wider X +10%',[1.1,1,1]),('Wider Y +10%',[1,1.1,1]),('Taller Z +10%',[1,1,1.1]),('Shorter Z −10%',[1,1,.9])]:
            self.button(g,text,lambda v=val:self.edit('scale',values=v),fill='x',pady=1)
        g=self.group(paint,'Material color')
        self.swatch=tk.Label(g,text=self.color,bg=self.color,fg='#162222',font=('Sans',11,'bold'),height=2);self.swatch.pack(fill='x',pady=4)
        self.button(g,'Choose color…',self.choose_color,fill='x',pady=2)
        self.button(g,'Paint selection',lambda:self.edit('color',color=self.color),True,fill='x',pady=2)
        ttk.Label(g,text='Paint assigns a new solid material to selected faces or mesh. Original textures remain on unpainted faces.',wraplength=245,style='Muted.TLabel').pack(fill='x')
        g=self.group(paint,'Replace one material')
        self.material_combo=ttk.Combobox(g,state='readonly',width=22);self.material_combo.pack(fill='x',pady=3)
        self.button(g,'Recolor material slot',self.apply_material,fill='x',pady=2)
        g=self.group(create,'Add primitive')
        self.shape_new=tk.StringVar(value='Cube');self.size=tk.StringVar(value='1.0')
        ttk.Combobox(g,textvariable=self.shape_new,values=['Cube','Sphere','Cylinder','Cone','Plane','Torus','Icosphere','Disk'],state='readonly').pack(fill='x')
        r=self.row(g);ttk.Label(r,text='Size').pack(side='left');ttk.Entry(r,textvariable=self.size,width=10).pack(side='right')
        self.button(g,'Add to scene',self.primitive,True,fill='x',pady=3)
        ttk.Label(g,text='New primitives appear beside the current model, on the ground. Set color from Color tab.',wraplength=245,style='Muted.TLabel').pack(fill='x')
        self.creative_controls(create,paint)
        self.button(create,'Merge another model…',self.merge,fill='x',padx=5,pady=3)
        g=self.group(parts,'Resize objects and parts')
        self.parts_status=tk.StringVar(value='Select one mesh in Object mode.')
        ttk.Label(g,textvariable=self.parts_status,wraplength=245,style='Muted.TLabel').pack(fill='x')
        ttk.Label(g,text='A factor of 1 keeps the size, 0.10 is 10% of the size, and 1.10 increases size by 10%.',wraplength=245,style='Muted.TLabel').pack(fill='x',pady=3)
        self.parts_factor=tk.StringVar(value='1.10');self.parts_axis=tk.StringVar(value='All axes')
        ttk.Combobox(g,textvariable=self.parts_axis,values=['All axes','X','Y','Z'],state='readonly').pack(fill='x',pady=4)
        r=self.row(g);ttk.Label(r,text='Scale factor').pack(side='left');ttk.Entry(r,textvariable=self.parts_factor,width=9).pack(side='right')
        self.parts_resize_button=self.button(g,'Resize selection',self.resize_parts,True,fill='x',pady=3)
        self.thin_amount=tk.StringVar(value='15')
        r=self.row(g);ttk.Label(r,text='Remove %').pack(side='left');ttk.Entry(r,textvariable=self.thin_amount,width=9).pack(side='right')
        self.button(g,'Thin separate parts',self.thin_parts,fill='x',pady=3)
        ttk.Label(g,text='Parts are identified by shared vertices, not plant anatomy. Seams or separate flower filaments may be separate parts. Undo if the result is not what you intended.',wraplength=245,style='Muted.TLabel').pack(fill='x')
        g=self.group(brush,'Mouse brush')
        ttk.Checkbutton(g,text='Enable mouse brush',variable=self.brush_enabled,command=self.brush_toggle_changed).pack(anchor='w',pady=3)
        ttk.Checkbutton(g,text='Live changes while dragging',variable=self.live_enabled).pack(anchor='w',pady=2)
        ttk.Combobox(g,textvariable=self.brush_type,values=['Inflate','Deflate','Smooth','Flatten','Grab','Vertex paint','Face paint',*ART_BRUSHES],state='readonly').pack(fill='x',pady=3)
        for title,var,low,high,unit in [('Radius',self.brush_radius,8,180,'px'),('Strength',self.brush_strength,1,100,'%')]:
            r=self.row(g);ttk.Label(r,text=title).pack(side='left')
            value=ttk.Label(r,width=8,anchor='e');value.pack(side='right')
            def update(*_,v=var,l=value,u=unit):
                l.configure(text=f'{v.get():.0f} {u}')
                self.draw_brush_overlay()
            var.trace_add('write',update);value.configure(text=f'{var.get():.0f} {unit}')
            ttk.Scale(g,from_=low,to=high,variable=var).pack(fill='x',pady=2)
        ttk.Label(g,text='Target').pack(anchor='w',pady=(3,0))
        ttk.Combobox(g,textvariable=self.brush_target,values=['All meshes','Selected mesh'],state='readonly').pack(fill='x',pady=2)
        ttk.Checkbutton(g,text='Limit to near surface',variable=self.brush_front).pack(anchor='w',pady=2)
        self.brush_swatch=tk.Label(g,text=self.brush_color,bg=self.brush_color,fg='#172323',height=2)
        self.brush_swatch.pack(fill='x',pady=4)
        self.button(g,'Brush color…',self.choose_brush_color,fill='x',pady=2)
        ttk.Label(g,text='Left drag shows live changes; release commits full detail. Esc cancels. Shift + drag orbits. Face paint is solid; vertex paint blends.',wraplength=245,style='Muted.TLabel').pack(fill='x',pady=3)
        g=self.group(brush,'More geometry')
        self.button(g,'Subdivide selected mesh',self.subdivide,fill='x',pady=2)
        ttk.Label(g,text='Use on a coarse model if the brush cannot find enough vertices. Each stroke is undoable; wait for it to finish.',wraplength=245,style='Muted.TLabel').pack(fill='x')
        footer=ttk.Frame(self,padding=6);footer.pack(fill='x',padx=8,pady=5)
        ttk.Label(footer,textvariable=self.status,wraplength=900).pack(side='left',fill='x',expand=True)
        self.progress=ttk.Progressbar(footer,mode='indeterminate',length=110);self.progress.pack(side='right',padx=4)
    def set_blender(self,path,version):
        self.exe=path;self.blender_version=version
        saved=config_write(path)
        self.status.set(f'{version} selected: {path}'+('' if saved else ' (settings could not be saved)'))
    def blender_info(self):
        if self.exe:messagebox.showinfo('Blender information',f'{self.blender_version}\n\n{self.exe}',parent=self)
        else:messagebox.showinfo('Blender information','Blender is not configured. Use Settings > Auto-detect Blender.',parent=self)
    def auto_detect(self,notify=True):
        if self.job:return False
        self.status.set('Searching for Blender…');self.update_idletasks()
        path,detail=find_blender(preferred=False)
        if path:
            self.set_blender(path,detail)
            if notify:messagebox.showinfo('Blender detected',f'{detail}\n\n{path}',parent=self)
            return True
        self.status.set(detail)
        if notify:messagebox.showinfo('Blender not found',detail+'\n\nIf you extracted Blender elsewhere, use Settings > Locate Blender manually.',parent=self)
        return False
    def locate(self):
        if self.job:return False
        initial=str(Path(self.exe).parent) if self.exe and executable_file(self.exe) else str(Path('/usr/bin') if sys.platform.startswith('linux') else Path.home())
        path=filedialog.askopenfilename(parent=self,title='Locate Blender: select the program, NOT your 3D model',
             initialdir=initial,filetypes=[('Blender executable','blender blender.exe Blender'),('All files','*')])
        if not path:return False
        exe,detail=validate_blender(path)
        if not exe:
            messagebox.showerror('Not a valid Blender executable',detail+'\n\nYour existing Blender setting has not changed. Use Open model for GLB files.',parent=self)
            return False
        self.set_blender(exe,detail);return True
    def ready(self):
        if self.drag_state:return False
        if self.brush_points is not None:self.status.set('Release or cancel the active brush stroke first.');return False
        if self.job: self.status.set('Please wait for the current Blender task.');return False
        if not executable_file(self.exe):
            self.exe=''
            if not self.auto_detect(notify=False):
                messagebox.showinfo('Blender required','Blender 4.x or newer is required. Select its executable in the next window, not your GLB model.',parent=self)
                self.locate()
        return bool(self.exe)
    def confirm_discard(self):
        return not self.dirty or messagebox.askyesno('Unsaved edits','Start a different scene? Export the current model first if you want to keep it.')
    def new(self):
        if self.ready() and self.confirm_discard():self.action('new',label='Creating empty scene')
    def demo(self):
        if self.ready() and self.confirm_discard():self.action('demo',label='Creating sample scene')
    def open_model(self):
        if not self.ready() or not self.confirm_discard():return
        p=filedialog.askopenfilename(filetypes=FORMATS,title='Open 3D model')
        if p:self.action('open',path=p,label='Opening '+Path(p).name)
    def merge(self):
        if not self.ready():return
        if self.cursor<0:self.open_model();return
        p=filedialog.askopenfilename(filetypes=[('Mesh models','*.glb *.gltf *.obj *.stl *.ply')],title='Merge 3D model')
        if p:self.action('merge',path=p,label='Merging '+Path(p).name)
    def action(self,op,label=None,**kw):
        if not self.ready():return
        self.seq+=1;folder=self.root/('job_%05d'%self.seq);folder.mkdir()
        cfg={'op':op,**kw,'error':str(folder/'operation_error.json')};state=op not in ('export','render')
        if op not in ('open','new','demo'):
            if self.cursor<0:messagebox.showinfo('No model','Open or create a scene first.');return
            cfg['input']=str(self.history[self.cursor]['scene'])
        if state:cfg.update(snapshot=str(folder/'scene.blend'),preview=str(folder/'preview.json'))
        config=folder/'request.json';config.write_text(json.dumps(cfg),encoding='utf8')
        log=folder/'blender.log'
        try:
            with log.open('w',encoding='utf8') as f:
                args=[self.exe,'--background','--factory-startup','--threads',str(min(8,max(1,os.cpu_count() or 2))),'--python-exit-code','1','--python',str(WORKER),'--',str(config)]
                self.process=subprocess.Popen(args,stdout=f,stderr=subprocess.STDOUT,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0) if sys.platform=='win32' else 0)
        except OSError as e:
            self.exe='';self.status.set('Blender could not start. Auto-detect or locate it again.')
            messagebox.showerror('Blender could not start',f'{e}\n\nUse Settings > Auto-detect Blender or Locate Blender manually. Your model was not changed.',parent=self)
            shutil.rmtree(folder,ignore_errors=True);return
        self.job={'folder':folder,'cfg':cfg,'state':state,'log':log,'label':label or op}
        self.cancel_sticker();self.status.set((label or op)+'…');self.progress.start(12)
        for b in self.controls:b.state(['disabled'])
        self.after(150,self.poll)
    def poll(self):
        if not self.job:return
        code=self.process.poll()
        if code is None:self.after(150,self.poll);return
        job=self.job;self.job=None;self.process=None;self.progress.stop()
        for b in self.controls:b.state(['!disabled'])
        cfg=job['cfg'];op=cfg['op']
        if op=='drag_object':self.drag_data=None;self.schedule_draw()
        if op in ('brush','surface_paint'):self.live_stroke=None;self.schedule_draw()
        if op=='surface_paint':
            for item in cfg.get('layers',[]):
                try:Path(item['path']).unlink(missing_ok=True)
                except OSError:pass
        try:
            error=Path(cfg.get('error',str(job['folder']/'operation_error.json')))
            if error.is_file():
                reason=json.loads(error.read_text(encoding='utf8')).get('message','This operation cannot be applied to the current selection.')
                self.status.set('Operation not applied. Previous scene kept.')
                messagebox.showinfo('3D Model Studio',reason,parent=self)
                shutil.rmtree(job['folder'],ignore_errors=True);return
            if code!=0:raise RuntimeError(job['log'].read_text(errors='replace')[-3500:])
            if job['state']:
                data=json.loads(Path(cfg['preview']).read_text(encoding='utf8'))
                if data.get('operation_error'):
                    self.status.set('Operation not applied. Previous scene kept.');messagebox.showinfo('3D Model Studio',data['operation_error'],parent=self);shutil.rmtree(job['folder'],ignore_errors=True);return
                if data.get('brush_no_change'):
                    self.status.set('Brush missed editable vertices. Zoom in, increase radius, or subdivide a coarse mesh.')
                    shutil.rmtree(job['folder'],ignore_errors=True);return
                if data.get('brush_error'):
                    self.status.set('Stroke not applied. Previous scene kept.')
                    messagebox.showinfo('Brush',data['brush_error'],parent=self)
                    shutil.rmtree(job['folder'],ignore_errors=True);return
                scene=Path(cfg['snapshot'])
                if not scene.is_file():raise ValueError('Blender did not produce a scene.')
                reset=op in ('open','new','demo')
                if reset:
                    old=self.history;self.history=[];self.cursor=-1
                    for h in old:shutil.rmtree(h['scene'].parent,ignore_errors=True)
                    self.dirty=False
                else:
                    for h in self.history[self.cursor+1:]:shutil.rmtree(h['scene'].parent,ignore_errors=True)
                    self.history=self.history[:self.cursor+1];self.dirty=True
                self.history.append({'scene':scene,'preview':Path(cfg['preview']),'drag':op=='drag_object'});self.cursor=len(self.history)-1
                while len(self.history)>13:
                    h=self.history.pop(0);self.cursor-=1;shutil.rmtree(h['scene'].parent,ignore_errors=True)
                if op=='drag_object':self.preserve_camera(data)
                self.load_data(data,reset=reset)
                if op=='sketch':self.fit()
                if op in ('primitive','text','doodle','picture','sketch') and self.data['objects']:
                    name=data.get('created_object');self.set_selection(name or self.data['objects'][-1]['name'])
                self.status.set('UVs ready — choose an art brush and draw on the object.' if op=='paint_prepare' else job['label']+' — done. Export to save your changes.')
            else:
                out=Path(cfg['output'])
                if not out.is_file() or out.stat().st_size==0:raise ValueError('Output was not created.')
                if op=='export':self.dirty=False;self.status.set('Saved: '+str(out))
                else:
                    self.status.set('PNG rendered: '+str(out.name))
                    if cfg.get('show'):self.show_png(out)
                if not cfg.get('show'):shutil.rmtree(job['folder'],ignore_errors=True)
        except (OSError,ValueError,RuntimeError,KeyError) as e:
            self.status.set('Operation failed. Previous scene kept.')
            messagebox.showerror('3D Model Studio',str(e),parent=self)
            shutil.rmtree(job['folder'],ignore_errors=True)
    def load_data(self,data,reset=False):
        prev=self.selected;self.data=data;self.face=None;self.selected=None;self.finish_preview_active=False
        children=self.tree.get_children()
        if children:self.tree.delete(*children)
        self.rows={}
        for i,o in enumerate(data['objects']):
            iid=str(i);self.tree.insert('','end',iid=iid,text=o['name']);self.rows[iid]=o['name']
        names=[o['name'] for o in data['objects']]
        self.set_selection(prev if prev in names and not reset else names[0] if names else None)
        if reset:self.fit()
        self.stats.set(f"{len(names)} meshes  ·  {data.get('triangles',0):,} triangles")
        self.schedule_draw()
    def tree_select(self,event=None):
        ids=self.tree.selection()
        if ids and ids[0] in getattr(self,'rows',{}):
            n=self.rows[ids[0]]
            if n!=self.selected:self.set_selection(n,update_tree=False)
    def set_selection(self,name,face=None,slot=0,update_tree=True):
        if name!=self.selected:self.finish_preview_active=False
        self.selected=name;self.face=face;self.slot=slot
        ob=next((o for o in self.data['objects'] if o['name']==name),None)
        if hasattr(self,'parts_status'):
            count=ob.get('connected_parts') if ob else None
            if count==1:
                self.parts_status.set('One connected part. Resize will scale the entire object; thinning is not available.')
                self.parts_resize_button.configure(text='Resize whole object')
            elif count is not None and count>1:
                self.parts_status.set(f'{count:,} disconnected parts. Resize scales each piece around its own center.')
                self.parts_resize_button.configure(text='Resize each separate part')
            else:
                self.parts_status.set('Select one mesh in Object mode.')
                self.parts_resize_button.configure(text='Resize selection')
        if ob:
            self.selection.set(name+'\n'+('Connected face '+str(face)+'\n' if face is not None else '')+f"{ob['vertices']:,} vertices\n"+' × '.join(f'{v:.3g}' for v in ob['dimensions']))
            self.material_combo.configure(values=[f'{i+1}: {n}' for i,n in enumerate(ob['materials'])])
            if ob['materials']:self.material_combo.current(min(slot,len(ob['materials'])-1))
            else:self.material_combo.set('')
            if update_tree:
                for iid,n in self.rows.items():
                    if n==name:self.tree.selection_set(iid);self.tree.see(iid);break
        else:self.selection.set('No selection');self.material_combo.set('');self.material_combo.configure(values=[])
        self.schedule_draw()
    def reset_component(self):
        self.face=None
        if self.selected:self.set_selection(self.selected)
    def view(self,a,e):
        if not self.drag_state and self.brush_points is None:self.az=a;self.el=e;self.schedule_draw()
    def fit(self):
        if not self.drag_state and self.brush_points is None:self.zoom=1;self.pan=[0.,0.];self.schedule_draw()
    def zoom_by(self,f):
        if not self.drag_state and self.brush_points is None:self.zoom=max(.0001,min(10000,self.zoom*f));self.schedule_draw()
    def schedule_draw(self):
        if self.after_draw is None:self.after_draw=self.after(30,self.draw)
    def cancel_finish_preview(self):
        self.finish_preview_active=False;self.schedule_draw()
    def viewport_changed(self,event=None):
        if self.viewport_mode.get()=='Materials' and self.material_renderer is None:
            messagebox.showinfo('Live material view','The Materials viewport needs NumPy. Install it in the same Python environment as Pillow: pip install -r requirements.txt (use your virtual environment), then restart.')
            self.viewport_mode.set('Fast solid')
        cfg=config_read()
        cfg.update(viewport_mode=self.viewport_mode.get(),viewport_light=self.viewport_light.get(),viewport_quality=self.viewport_quality.get(),selection_tint=self.selection_tint.get())
        try:CONFIG.write_text(json.dumps(cfg,indent=2),encoding='utf8')
        except OSError:pass
        self.schedule_draw()
    def draw(self):
        self.after_draw=None
        w=self.canvas.winfo_width();h=self.canvas.winfo_height()
        if min(w,h)<4:return
        data=self.live_stroke.data if self.live_stroke is not None else (self.drag_data or self.data)
        material=self.viewport_mode.get()=='Materials' and self.material_renderer is not None
        # Adapt the interactive resolution on large models; restore when dragging stops.
        limit={'Speed':550,'Balanced':900,'High':1500}.get(self.viewport_quality.get(),900) if material else 1100
        moving=bool(self.drag_state or (self.press and self.moved) or self.brush_points is not None or self.pan_active)
        if material and moving and self.viewport_quality.get()!='High':
            limit=min(limit,480 if self.data.get('preview_triangles',0)>3000 else 600)
        factor=min(1,limit/max(w,h));pw=max(2,int(w*factor));ph=max(2,int(h*factor))
        selected=None if self.brush_enabled.get() or not self.selection_tint.get() else self.selected
        selected_face=None if self.brush_enabled.get() else self.face
        args=(data,pw,ph,self.az,self.el,self.zoom,(self.pan[0]*factor,self.pan[1]*factor),selected,selected_face,self.grid_on.get(),self.canvas_bg)
        override=self.finish_override() if material else None
        try:
            if material:im,self.pick,self.lookup=self.material_renderer.render(*args,lighting=self.viewport_light.get(),finish_override=override)
            else:im,self.pick,self.lookup=render_proxy(*args)
        except (ValueError,RuntimeError,IndexError,MemoryError,KeyError) as exc:
            self.viewport_mode.set('Fast solid');self.status.set('Material viewport unavailable: '+str(exc)+' — using Fast solid.')
            material=False;im,self.pick,self.lookup=render_proxy(*args)
        if (pw,ph)!=(w,h):im=im.resize((w,h),Image.Resampling.BILINEAR)
        self.display_hw=(w,h);self.photo=ImageTk.PhotoImage(im)
        self.canvas.delete('all');self.canvas.create_image(0,0,image=self.photo,anchor='nw')
        if not self.data['objects']:self.canvas.create_text(w//2,h//2,text='Open a 3D model or add a primitive',fill=MUTED,font=('Sans',15))
        if override and material:
            self.canvas.create_text(42,30,text='Finish preview — click Apply surface to commit',fill=ACC,anchor='nw')
        elif self.live_stroke is not None:
            self.canvas.create_text(42,30,text='Live surface painting' if isinstance(self.live_stroke,SurfacePaintStroke or type(None)) and self.brush_points is not None else ('Live brush preview' if self.brush_points is not None else 'Saving stroke…'),fill=ACC,anchor='nw')
        elif self.data.get('triangles',0)>self.data.get('preview_triangles',0):
            self.canvas.create_text(42,30,text='Sampled geometry • full model preserved',fill=MUTED,anchor='nw')
        self.canvas.create_text(42,h-15,text=('Live materials' if material else 'Fast solid')+'   |   Z up   |   Zoom '+f'{self.zoom:.1f}×',fill=MUTED,anchor='sw')
        self.show_handles(data)
        self.draw_brush_overlay()
    def brush_tab_changed(self,event=None):
        if not hasattr(self,'brush_tab'):return
        selected=self.brush_book.select()==str(self.brush_tab)
        if self.brush_enabled.get()!=selected:
            self.brush_enabled.set(selected);self.brush_toggle_changed(select_tab=False)
    def brush_toggle_changed(self,select_tab=True):
        if self.brush_enabled.get() and select_tab:
            self.brush_book.select(self.brush_tab)
        self.cancel_stroke()
        self.view_help.set('Left drag: brush  •  Shift + drag: orbit  •  Wheel: zoom  •  Right drag: pan' if self.brush_enabled.get() else 'Drag object or squares  •  Shift-drag: orbit  •  Right drag: pan')
        self.canvas.configure(cursor='crosshair' if self.brush_enabled.get() else '')
        self.schedule_draw()
    def cancel_stroke(self):
        if self.brush_points is not None:
            self.brush_points=None;self.brush_camera=None;self.brush_cfg=None;self.live_stroke=None
            self.status.set('Brush stroke canceled.');self.schedule_draw()
    def choose_brush_color(self):
        _,c=colorchooser.askcolor(color=self.brush_color,parent=self)
        if c:
            self.brush_color=c;self.brush_swatch.configure(text=c,bg=c,fg='white' if sum(int(c[i:i+2],16) for i in (1,3,5))<350 else '#172323')
            self.draw_brush_overlay()
    def brush_motion(self,e):
        self.brush_hover=(e.x,e.y);self.draw_brush_overlay()
    def clear_brush_hover(self):
        self.brush_hover=None;self.draw_brush_overlay()
    def draw_brush_overlay(self):
        if not hasattr(self,'canvas'):return
        self.canvas.delete('brush_overlay')
        if not self.brush_enabled.get():return
        r=float(self.brush_radius.get());col=self.brush_color if 'paint' in self.brush_type.get().lower() or self.brush_type.get() in ART_BRUSHES else '#f2d49c'
        if self.brush_points and self.live_stroke is None:
            for x,y in self.brush_points:
                self.canvas.create_oval(x-r,y-r,x+r,y+r,outline=col,width=1,tag='brush_overlay')
        if self.brush_hover:
            x,y=self.brush_hover;self.canvas.create_oval(x-r,y-r,x+r,y+r,outline=col,width=2,tag='brush_overlay')
            self.canvas.create_line(x-5,y,x+5,y,fill=col,tag='brush_overlay')
            self.canvas.create_line(x,y-5,x,y+5,fill=col,tag='brush_overlay')
    def subdivide(self):
        if not self.ready() or not self.selected:return
        if messagebox.askyesno('Subdivide mesh','Split the selected mesh faces once to give the sculpt brush more vertices? Undo is available.'):
            self.action('subdivide',object=self.selected,label='Subdividing selected mesh')
    def prepare_paint_uv(self):
        if not self.ready() or not self.selected:return
        ob=next((o for o in self.data['objects'] if o['name']==self.selected),None)
        if not ob:return
        if not any(i.get('paint_needs_uv') for i in ob.get('material_info',[])):
            self.status.set('Existing UVs are preserved. Choose an art brush to paint on a compatible material.');return
        self.action('paint_prepare',label='Preparing paint UVs',object=self.selected)
    def start_art_stroke(self,e):
        if SurfacePaintStroke is None or self.material_renderer is None:
            self.status.set('Art brushes require NumPy. Install requirements.txt in the program virtual environment.');return
        self.viewport_mode.set('Materials');self.finish_preview_active=False
        self.brush_camera={'width':self.canvas.winfo_width(),'height':self.canvas.winfo_height(),'azimuth':self.az,'elevation':self.el,'zoom':self.zoom,'pan':list(self.pan),'bounds':self.data['bounds']}
        target=self.selected if self.brush_target.get()=='Selected mesh' else None
        try:
            stroke=SurfacePaintStroke(self.data,self.material_renderer,self.brush_camera,(e.x,e.y),self.brush_color,self.brush_type.get(),self.brush_radius.get(),self.brush_strength.get()/100,target)
        except PaintNeedsUV as exc:
            self.brush_camera=None
            self.action('paint_prepare',label='Preparing paint UVs',object=exc.name);return
        except (ValueError,KeyError,IndexError,MemoryError,RuntimeError) as exc:
            self.brush_camera=None;self.status.set(str(exc));self.schedule_draw();return
        try:stroke.dab((e.x,e.y))
        except (ValueError,MemoryError,RuntimeError) as exc:
            self.brush_camera=None;self.status.set('Could not start surface paint: '+str(exc));return
        self.live_stroke=stroke;self.brush_points=[(e.x,e.y)];self.brush_hover=(e.x,e.y)
        self.brush_cfg={'brush':self.brush_type.get(),'radius':self.brush_radius.get(),'surface_art':True}
        self.schedule_draw()
        self.status.set('Painting '+stroke.name+' — release to commit texture; Esc cancels.')
    def mouse_down(self,e):
        if self.place_sticker(e):self.press=None;return
        if self.start_drag(e):return
        # Shift keeps normal orbit behavior while brush mode is active.
        if self.brush_enabled.get() and not (e.state & 1):
            self.press=None
            if self.job or self.cursor<0 or not self.data['objects']:return
            if self.brush_target.get()=='Selected mesh' and not self.selected:
                self.status.set('Select a mesh from Scene Objects first.');return
            if self.brush_type.get() in ART_BRUSHES:self.start_art_stroke(e);return
            self.brush_points=[(e.x,e.y)];self.brush_hover=(e.x,e.y)
            self.brush_camera={'width':self.canvas.winfo_width(),'height':self.canvas.winfo_height(),'azimuth':self.az,'elevation':self.el,'zoom':self.zoom,'pan':list(self.pan),'bounds':self.data['bounds']}
            self.brush_cfg=dict(brush=self.brush_type.get(),camera=self.brush_camera,radius=self.brush_radius.get(),strength=self.brush_strength.get()/100,front=self.brush_front.get(),color=self.brush_color,object=self.selected if self.brush_target.get()=='Selected mesh' else None)
            if self.live_enabled.get():
                self.live_stroke=LiveStroke(self.data,self.brush_cfg)
                self.live_stroke.dab((e.x,e.y));self.schedule_draw()
            self.status.set('Dragging '+self.brush_cfg['brush']+' — release to apply full detail; Esc cancels.')
            self.draw_brush_overlay();return
        self.press=(e.x,e.y,self.az,self.el);self.moved=False
    def mouse_move(self,e):
        if self.drag_state:self.update_drag(e);return
        if self.brush_points is not None:
            if self.brush_cfg.get('surface_art'):
                self.brush_hover=(e.x,e.y)
                # Artistic strokes are not subject to the sculpt replay point cap.
                if self.live_stroke and self.live_stroke.stroke_to((e.x,e.y)):self.schedule_draw()
                self.brush_points=[(e.x,e.y)];self.draw_brush_overlay();return
            self.brush_hover=(e.x,e.y);x,y=self.brush_points[-1];dx=e.x-x;dy=e.y-y;dist=math.hypot(dx,dy)
            step=max(3,self.brush_cfg['radius']*.3)
            if dist>=step:
                n=min(max(1,int(dist/step)),250-len(self.brush_points))
                if n>0:
                    new=[(x+dx*i/n,y+dy*i/n) for i in range(1,n+1)]
                    self.brush_points.extend(new)
                    if self.live_stroke and self.brush_cfg['brush']!='Grab':
                        for pt in new:self.live_stroke.dab(pt)
                        self.schedule_draw()
            if self.live_stroke and self.brush_cfg['brush']=='Grab':
                self.live_stroke.dab((e.x,e.y));self.schedule_draw()
            self.draw_brush_overlay();return
        if not self.press:return
        x,y,a,t=self.press
        if abs(e.x-x)+abs(e.y-y)>4:self.moved=True
        if self.moved:self.az=(a-(e.x-x)*.45)%360;self.el=max(-89,min(90,t+(e.y-y)*.45));self.schedule_draw()
    def mouse_up(self,e):
        if self.drag_state:self.finish_drag(e);return
        if self.brush_points is not None:
            if self.brush_cfg.get('surface_art'):
                stroke=self.live_stroke
                self.brush_points=None;self.brush_camera=None;self.brush_cfg=None
                if stroke:stroke.stroke_to((e.x,e.y))
                if not stroke or not stroke.dirty:
                    self.live_stroke=None;self.status.set('No paint applied. Zoom in or use a mesh with a usable UV layout.');self.schedule_draw();return
                try:layers=stroke.save_layers(self.root/('paint_%05d'%(self.seq+1)))
                except (OSError,ValueError) as exc:
                    self.live_stroke=None;self.status.set('Could not save the paint stroke: '+str(exc));self.schedule_draw();return
                self.action('surface_paint',label=stroke.style+' texture stroke',object=stroke.name,layers=layers)
                if not self.job:self.live_stroke=None
                self.schedule_draw();return
            pts=self.brush_points;cfg=self.brush_cfg;self.brush_points=None;self.brush_camera=None;self.brush_cfg=None
            if len(pts)<250 and math.hypot(e.x-pts[-1][0],e.y-pts[-1][1])>2:
                pts.append((e.x,e.y))
                if self.live_stroke and cfg['brush']!='Grab':self.live_stroke.dab(pts[-1])
            if cfg['brush']=='Grab':
                if len(pts)==250:pts[-1]=(e.x,e.y)
                if self.live_stroke:self.live_stroke.dab(pts[-1])
            self.draw_brush_overlay();self.schedule_draw()
            if not self.job:self.action('brush',label=cfg['brush']+' stroke',points=pts,**cfg)
            if not self.job:self.live_stroke=None;self.schedule_draw()
            return
        if self.press and not self.moved and self.pick:
            w,h=self.display_hw;pw,ph=self.pick.size
            x=int(e.x*pw/max(1,w));y=int(e.y*ph/max(1,h))
            if 0<=x<pw and 0<=y<ph:
                r,g,b=self.pick.getpixel((x,y));i=r+(g<<8)+(b<<16)
                if 0<i<len(self.lookup):
                    name,face,slot=self.lookup[i];self.set_selection(name,face if self.mode.get()=='Connected part' else None,slot)
                else:self.status.set('Click a colored mesh surface or choose from Scene Objects.')
        self.press=None;self.schedule_draw()
    def pan_down(self,e):self.pan_active=True;self.pan_start=(e.x,e.y,*self.pan)
    def pan_up(self,e):self.pan_active=False;self.schedule_draw()
    def pan_move(self,e):
        if not self.drag_state and self.brush_points is None and hasattr(self,'pan_start'):
            a,b,x,y=self.pan_start;self.pan=[x+e.x-a,y+e.y-b];self.schedule_draw()
    def reset_values(self):
        for v in self.values:v.set('1.0' if self.transform_type.get()=='Scale' else '0')
        for field in self.spinners:field.configure(increment=15 if self.transform_type.get()=='Rotate' else .1)
    def edit(self,op,**kw):
        if not self.ready():return
        all_mesh=self.scope.get()=='All meshes'
        if not self.data['objects'] or (not all_mesh and not self.selected):messagebox.showinfo('Select model','Choose an object or set Apply to: All meshes.');return
        face=None
        if not all_mesh and self.mode.get()=='Connected part':
            if self.face is None:messagebox.showinfo('Select a part','Click the component in the 3D view first.');return
            face=self.face
        self.action('edit',label=op.replace('_',' ').capitalize(),edit=op,all=all_mesh,object=self.selected,face=face,pivot=self.pivot.get(),**kw)
    def apply_transform(self):
        try:
            vals=[float(v.get()) for v in self.values]
            if not all(math.isfinite(v) for v in vals):raise ValueError('Enter finite numbers')
            if self.transform_type.get()=='Scale' and any(abs(v)<.00001 for v in vals):raise ValueError('Scale cannot be zero.')
        except ValueError as e:messagebox.showerror('Transform',str(e));return
        self.edit(self.transform_type.get().lower(),values=vals)
    def apply_shape(self):
        try:
            n=float(self.amount.get())
            if not math.isfinite(n) or abs(n)>360:raise ValueError()
        except (ValueError,tk.TclError):messagebox.showerror('Shape','Enter a number between -360 and 360.');return
        self.edit(self.shape_type.get().lower(),amount=n,axis='XYZ'.index(self.axis.get()))
    def choose_color(self):
        _,c=colorchooser.askcolor(color=self.color,parent=self)
        if c:self.color=c;self.swatch.configure(text=c,bg=c,fg='white' if sum(int(c[i:i+2],16) for i in (1,3,5))<350 else '#172323')
    def parts_ok(self):
        if self.scope.get()!='Selection' or self.mode.get()!='Object' or not self.selected:
            messagebox.showinfo('Parts','Choose Object mode, Selection scope, and one mesh.');return False
        return True
    def resize_parts(self):
        if not self.parts_ok():return
        try:
            f=float(self.parts_factor.get())
            if not math.isfinite(f) or not .01<=f<=10:raise ValueError()
        except ValueError:messagebox.showerror('Parts','Enter a factor between 0.01 and 10.');return
        a=self.parts_axis.get();vals=[f]*3 if a=='All axes' else [f if x==a else 1 for x in 'XYZ']
        ob=next((o for o in self.data['objects'] if o['name']==self.selected),None)
        if ob and ob.get('connected_parts')==1:
            if messagebox.askyesno('Resize whole object',f'Resize the entire {self.selected} to {f*100:g}% of its current size along {a}? You can undo this change.',parent=self):
                self.edit('scale',values=vals)
        else:self.edit('island_scale',values=vals)
    def thin_parts(self):
        if not self.parts_ok():return
        ob=next((o for o in self.data['objects'] if o['name']==self.selected),None)
        if ob and ob.get('connected_parts',2)<2:
            messagebox.showinfo('Thin parts','This mesh has only one connected part. There are no separate pieces to remove. Use Move > Scale or Shape to resize it.',parent=self);return
        try:
            n=float(self.thin_amount.get())
            if not math.isfinite(n) or not 0<n<100:raise ValueError()
        except ValueError:messagebox.showerror('Parts','Enter a percentage between 0 and 100.');return
        if messagebox.askyesno('Thin parts',f'Remove approximately {n:g}% of separate geometry groups from this mesh? Undo is available.'):
            self.edit('island_thin',amount=n)
    def apply_material(self):
        idx=self.material_combo.current()
        if idx<0:messagebox.showinfo('Material','Select a material slot.');return
        if self.scope.get()!='Selection' or self.mode.get()!='Object':messagebox.showinfo('Material','Use Object mode and Selection scope to recolor one material slot.');return
        self.edit('material_color',slot=idx,color=self.color)
    def duplicate(self):
        lo,hi=self.data['bounds'];span=max(.001,hi[0]-lo[0],hi[1]-lo[1],hi[2]-lo[2])
        default=span*(.03 if self.mode.get()=='Connected part' else .18)
        offset=simpledialog.askfloat('Duplicate selection','X offset for the copy (model units):',initialvalue=round(default,4),parent=self)
        if offset is not None and math.isfinite(offset):self.edit('duplicate',offset=[offset,0,0])
    def delete(self):
        if messagebox.askyesno('Delete','Delete the chosen mesh or connected part? You can Undo.'):self.edit('delete')
    def primitive(self):
        if not self.ready():return
        if self.cursor<0:messagebox.showinfo('New scene','Click New first.');return
        try:
            size=float(self.size.get())
            if not math.isfinite(size) or size<=0:raise ValueError()
        except ValueError:messagebox.showerror('Size','Enter a positive size.');return
        x=self.data['bounds'][1][0]+size*.6 if self.data['objects'] else 0
        self.action('primitive',shape=self.shape_new.get(),size=size,color=self.color,location=[x,0,0 if self.shape_new.get() in ('Plane','Disk') else size/2],label='Adding '+self.shape_new.get())
    def history_step(self,delta):
        if self.job or self.drag_state or self.brush_points is not None:return
        n=self.cursor+delta
        if not 0<=n<len(self.history):self.status.set('Nothing to '+('undo' if delta<0 else 'redo')+'.');return
        data=json.loads(self.history[n]['preview'].read_text(encoding='utf8'))
        if self.history[max(n,self.cursor)].get('drag'):self.preserve_camera(data)
        self.cursor=n;self.load_data(data);self.dirty=True;self.status.set('Undo' if delta<0 else 'Redo')
    def undo(self):self.history_step(-1)
    def redo(self):self.history_step(1)
    def export(self):
        if not self.ready() or not self.data['objects']:return
        f=filedialog.asksaveasfilename(defaultextension='.glb',filetypes=EXPORTS,title='Export model as')
        if f:self.action('export',output=f,label='Exporting '+Path(f).name)
    def png_dialog(self):
        if not self.ready() or not self.data['objects']:return
        win=tk.Toplevel(self);win.title('Export PNG');win.transient(self);win.grab_set()
        direction=tk.StringVar(value='Current angle');size=tk.StringVar(value='1024');trans=tk.BooleanVar(value=True)
        for title,var,values in [('View',direction,['Current angle','Top','Front','Side','Angled']),('Size (pixels)',size,['512','768','1024','2048'])]:
            r=ttk.Frame(win,padding=8);r.pack(fill='x');ttk.Label(r,text=title).pack(side='left');ttk.Combobox(r,textvariable=var,values=values,state='readonly').pack(side='right')
        ttk.Checkbutton(win,text='Transparent background',variable=trans).pack(padx=8,pady=6)
        def save():
            f=filedialog.asksaveasfilename(parent=win,defaultextension='.png',filetypes=[('PNG','*.png')],title='Save rendered view')
            if not f:return
            a,e={'Current angle':(self.az,self.el),'Top':(90,90),'Front':(-90,0),'Side':(0,0),'Angled':(40,25)}[direction.get()]
            n=int(size.get());t=trans.get();win.destroy();self.action('render',output=f,azimuth=a,elevation=e,size=n,transparent=t,samples=16,label='Rendering PNG')
        ttk.Button(win,text='Render and save',command=save).pack(pady=10)
    def preview_render(self):
        if not self.ready() or not self.data['objects']:return
        path=self.root/('render_preview_%d.png'%self.seq)
        self.action('render',output=str(path),azimuth=self.az,elevation=self.el,size=768,transparent=False,samples=12,show=True,label='Rendering full detail preview')
    def show_png(self,p):
        w=tk.Toplevel(self);w.title('Full detail render');w.transient(self)
        im=Image.open(p);im.thumbnail((min(800,self.winfo_screenwidth()-100),min(800,self.winfo_screenheight()-140)))
        w.photo=ImageTk.PhotoImage(im);ttk.Label(w,image=w.photo).pack(padx=5,pady=5);ttk.Button(w,text='Close',command=w.destroy).pack(pady=5)
    def help(self):
        messagebox.showinfo('3D Model Studio','Open a GLB or try the sample scene.\nDrag an object to move it. Pull the squares to resize. Shift-drag to orbit.\nUse Move, Shape, Color or Add on the right.\nFor a separate leaf or part, choose Connected part and click a visible face.\nClick Render preview for full materials and geometry.\nSave / export as a new GLB to keep your work.\nRead README.md for more help.')
    def close(self):
        if self.job and not messagebox.askyesno('Busy','Cancel the current operation and close?'):return
        if self.dirty and not messagebox.askyesno('Unsaved edits','Close without exporting the current changes?'):return
        if self.process:
            self.process.terminate()
            try:self.process.wait(timeout=3)
            except subprocess.TimeoutExpired:self.process.kill();self.process.wait()
        self.temp.cleanup();self.destroy()

if __name__=='__main__':Studio().mainloop()
