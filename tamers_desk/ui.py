from __future__ import annotations
from companion import APP_NAME, DISPLAY_VERSION, window_title
import tkinter as tk
from tkinter import ttk, messagebox
from pathlib import Path
import math,time,sys
from PIL import Image,ImageTk,ImageDraw
from .state import State
from .views import View,BG,PANEL,BORDER,MINT,GOLD,MUTED,TEXT,BLUE

ASSETS=Path(__file__).resolve().parent.parent/'assets'
# Positions measured against the approved 1000x563 reference; normalized at runtime.
HOTSPOTS={
 'Rankings':[(86,130,220,165),(112,165,245,251)],'News & Updates':[(330,120,521,155),(299,113,615,303)],
 'Activity Calendar':[(66,249,239,285),(111,285,237,348)],'Digipedia':[(65,430,208,464),(16,353,236,510)],
 'Quest Journal':[(210,324,315,356),(166,339,320,423)],'World Map':[(695,23,830,59),(674,43,953,174)],
 'Inventory':[(754,175,892,211),(685,197,851,328)],'Live Battle':[(677,309,821,342),(593,335,727,418)],
 'Deckbox':[(853,429,991,464),(742,366,890,479)],'Tools & Diagnostics':[(875,331,994,365),(817,220,999,386)],
 'Team Zone':[(389,454,538,491)],'Settings':[(887,527,1000,563)],
 'Minimize':[(899,2,928,32)],'Maximize':[(933,2,962,32)],'Close':[(966,2,995,32)]}
SIZES={'Rankings':(610,530),'News & Updates':(660,560),'Activity Calendar':(580,530),'Digipedia':(720,650),'Live Battle':(360,460),'Inventory':(620,590),'Quest Journal':(650,640),'World Map':(960,540),'Deckbox':(700,650),'Tools & Diagnostics':(600,490),'Settings':(650,520),'Team Zone':(430,300)}

class Desk:
    def __init__(self,root,backend,state_path=None):
        self.root=root;self.backend=backend;self.state=State(state_path);self.snapshot={};self.windows={};self.views={};self.photo=None;self.pets={};self.hover=None;self.scale=1;self.offset=(0,0);self.resize_job=None;self.closed=False;self.clock=time.monotonic();self.status_message='';self.maximized=False;self.poll_job=None;self.animation_job=None;self.last_error=''
        self.art=Image.open(ASSETS/'asuka.png').convert('RGB');self.images={};self.pet_photos={};self.live_pet_photos={};self._art_key=None
        if hasattr(backend,'initial_settings'):self.state.data.update(backend.initial_settings())
        for name in ['agumon','gabumon','renamon']:
            path=ASSETS/(name+'.png')
            if path.exists():self.images[name]=Image.open(path).convert('RGBA')
        self.styles();root.title(f'{APP_NAME} · Asuka · {DISPLAY_VERSION}');root.configure(bg=BG);root.minsize(680,390);self.geometry(root,'hub',(1120,630));root.protocol('WM_DELETE_WINDOW',self.close)
        self.canvas=tk.Canvas(root,bg='#18253a',highlightthickness=0,takefocus=True);self.canvas.pack(fill='both',expand=True)
        self.canvas.bind('<Configure>',self.resize);self.canvas.bind('<Motion>',self.motion);self.canvas.bind('<Leave>',lambda _:self.highlight(None));self.canvas.bind('<Button-1>',self.click);self.canvas.bind('<Double-Button-1>',self.double_click);self.canvas.bind('<Tab>',self.keyboard_cycle);self.canvas.bind('<Return>',lambda _:self.activate(self.hover) if self.hover else None);self.canvas.bind('<Escape>',lambda _:self.highlight(None));self.canvas.focus_set()
        self.poll(initial=True);self.draw_desk();self.animate()
        if self.state.data['remember']:
            for k in self.state.data['open_windows'][:20]:
                if k in SIZES or k.startswith('Team:'):self.open(k)
        self.poll_job=self.root.after(500,self.poll)
    def styles(self):
        s=ttk.Style(self.root);s.theme_use('clam');s.configure('.',background=BG,foreground=TEXT,font=('Segoe UI',10),fieldbackground=PANEL,bordercolor=BORDER,lightcolor=BORDER,darkcolor=BORDER,troughcolor=PANEL,selectbackground='#234b55',selectforeground=TEXT)
        s.configure('TFrame',background=BG);s.configure('TButton',background=PANEL,foreground=TEXT,padding=(7,5),borderwidth=1);s.map('TButton',background=[('active','#214449'),('disabled','#171624')],foreground=[('disabled',MUTED)])
        s.configure('Active.TButton',background=MINT,foreground=BG);s.map('Active.TButton',background=[('active','#a0f4dd')]);s.configure('TCheckbutton',background=BG,foreground=TEXT);s.map('TCheckbutton',background=[('active',BG)])
        s.configure('TEntry',fieldbackground=PANEL,foreground=TEXT,insertcolor=TEXT);s.configure('TCombobox',fieldbackground=PANEL,foreground=TEXT,arrowcolor=MINT);s.map('TCombobox',fieldbackground=[('readonly',PANEL)],foreground=[('readonly',TEXT)]);self.root.option_add('*TCombobox*Listbox.background',PANEL);self.root.option_add('*TCombobox*Listbox.foreground',TEXT)
        s.configure('Treeview',background=PANEL,fieldbackground=PANEL,foreground=TEXT,rowheight=26);s.configure('Treeview.Heading',background='#25213e',foreground=MUTED);s.map('Treeview',background=[('selected','#234b55')]);s.configure('TNotebook',background=BG,borderwidth=0);s.configure('TNotebook.Tab',background=PANEL,foreground=TEXT,padding=(8,5));s.map('TNotebook.Tab',background=[('selected','#234b55')]);s.configure('Horizontal.TProgressbar',background=MINT,troughcolor=BORDER);s.configure('TSeparator',background=BORDER)
    def geometry(self,w,key,size):
        sw,sh=w.winfo_screenwidth(),w.winfo_screenheight();ww,hh=min(size[0],max(340,sw-50)),min(size[1],max(300,sh-85));x=max(0,(sw-ww)//2);y=max(0,(sh-hh)//2)
        g=self.state.data['windows'].get(key) if self.state.data['remember'] else None
        if isinstance(g,list) and len(g)==4 and all(isinstance(v,int) for v in g):
            ww,hh,x,y=g;ww=max(320,min(ww,sw));hh=max(240,min(hh,sh));x=max(0,min(x,sw-ww));y=max(0,min(y,sh-hh))
        w.geometry(f'{ww}x{hh}+{x}+{y}')
    def record(self,w,k):
        if self.state.data['remember'] and w.winfo_exists() and w.state()=='normal':self.state.data['windows'][k]=[w.winfo_width(),w.winfo_height(),w.winfo_x(),w.winfo_y()]
    def resize(self,e):
        if self.resize_job:self.root.after_cancel(self.resize_job)
        self.resize_job=self.root.after(45,self.draw_desk)
    def xy(self,x,y):return (self.offset[0]+x*self.scale,self.offset[1]+y*self.scale)
    def rect(self,b):return (*self.xy(b[0],b[1]),*self.xy(b[2],b[3]))
    def font(self,size,bold=False):return ('Segoe UI',max(7,round(size*self.scale)),'bold' if bold else 'normal')
    def draw_desk(self):
        if self.closed:return
        if self.resize_job:
            try:self.root.after_cancel(self.resize_job)
            except tk.TclError:pass
            self.resize_job=None
        c=self.canvas;w=max(1,c.winfo_width());h=max(1,c.winfo_height());self.scale=min(w/1000,h/563);self.offset=((w-1000*self.scale)/2,(h-563*self.scale)/2)
        if self.scale<.05:return
        size=(max(1,round(1000*self.scale)),max(1,round(563*self.scale)));key=(size,self.offset)
        if key!=self._art_key:
            self.photo=ImageTk.PhotoImage(self.art.resize(size,Image.Resampling.LANCZOS));c.delete('all');c.create_image(*self.offset,image=self.photo,anchor='nw',tags='art');self._art_key=key
            self.pet_photos={k:ImageTk.PhotoImage(im.resize((max(1,round(im.width*self.scale*.66)),max(1,round(im.height*self.scale*.66))),Image.Resampling.NEAREST)) for k,im in self.images.items()}
        c.delete('desk-overlay');before=set(c.find_all())
        # Baked demo text on monitor and status strip replaced by runtime data, not presented as live.
        c.create_rectangle(*self.rect((327,161,591,280)),fill='#142b49',outline='#36739d');c.create_rectangle(*self.rect((333,165,585,192)),fill='#233e65',outline='#75b5ea');
        news=self.snapshot.get('news',[]) or [];headline=news[0].get('title','News & Updates') if news else 'No news available'
        c.create_text(*self.xy(341,177),text=headline[:35],anchor='w',fill=TEXT,font=self.font(12,True))
        for i,r in enumerate(news[:4]):c.create_text(*self.xy(343,207+i*17),text='▪ '+r.get('title','')[:34],anchor='w',fill='#C6D9EB',font=self.font(9))
        if not news:c.create_text(*self.xy(343,208),text='Connect a news provider',anchor='w',fill=MUTED,font=self.font(9))
        c.create_rectangle(*self.rect((0,528,887,563)),fill='#122847',outline='')
        conn=self.snapshot.get('connection',{});mode=self.snapshot.get('mode','offline');team=self.snapshot.get('team',[]) or []
        reader=self.snapshot.get('reader',{})
        connected=reader.get('connection_validated',conn.get('connected'))
        detected=reader.get('process_detected',self.snapshot.get('reader_progress',{}).get('busy'))
        process=reader.get('process_discovery',{}).get('state')
        unavailable={'installation_missing':'INSTALLATION MISSING','waiting':'NO CLIENT VISIBLE',
                     'error':'DISCOVERY UNAVAILABLE','access_denied':'PROCESS ACCESS DENIED',
                     'multiple':'MULTIPLE GAME CLIENTS'}
        status='DEMO MODE' if mode=='demo' else 'LOG HISTORY' if mode=='log_history' else 'LOG EVENTS' if mode=='log' else 'GAME CONNECTED' if connected else 'GAME DETECTED' if detected else unavailable.get(process,'GAME DISCONNECTED')
        c.create_text(*self.xy(15,536),text=status,anchor='w',font=self.font(10,True),fill=GOLD if mode=='demo' else MINT if connected else '#E590A9')
        c.create_text(*self.xy(175,536),text='Area: '+str(conn.get('area') or '—')[:28],anchor='w',font=self.font(9),fill='#C5DEF2');c.create_text(*self.xy(380,536),text='Team: '+(' / '.join(str(x.get('name','?')) for x in team) or '—')[:45],anchor='w',font=self.font(9),fill='#C5DEF2')
        unread=sum(r.get('id') not in self.state.data['read_news'] for r in news);c.create_text(*self.xy(690,536),text=f'News: {unread} unread',anchor='w',font=self.font(9),fill='#C5DEF2')
        msg=self.snapshot.get('status',{}).get('last_action') or self.status_message
        if msg:c.create_text(*self.xy(500,505),text=msg[:100],fill=GOLD,font=self.font(9,True))
        for item in set(c.find_all())-before:c.addtag_withtag('desk-overlay',item)
        self.draw_reader_progress();self.draw_pets();self.highlight(self.hover)
    def draw_reader_progress(self):
        if self.closed or self.scale<.05:return
        c=self.canvas;c.delete('reader-progress')
        progress=self.snapshot.get('reader_progress',{}) or {}
        text=str(progress.get('label','Demo mode' if self.snapshot.get('mode')=='demo' else 'Waiting for reader'))
        pct=progress.get('percent');known=type(pct) in (int,float) and math.isfinite(pct) and 0<=pct<=100
        caption=f'Reader · {text}'+(f' · {pct:g}%' if known else '…' if progress.get('busy') else '')
        c.create_text(*self.xy(15,553),text=caption[:66],anchor='w',font=self.font(9),fill=MINT if known and pct==100 and not progress.get('busy') else '#C5DEF2',tags=('reader-progress','reader-label'))
        x1,x2=460,872;y1,y2=549,558
        c.create_rectangle(*self.rect((x1,y1,x2,y2)),fill='#283e5c',outline='#416386',tags='reader-progress')
        if known and pct>0:
            c.create_rectangle(*self.rect((x1,y1,x1+(x2-x1)*pct/100,y2)),fill=MINT,outline='',tags=('reader-progress','reader-fill'))
        elif not known and progress.get('busy'):
            # Moving segment explicitly means unknown progress, not a percent.
            width=66;offset=((time.monotonic()-self.clock)*150)%(2*(x2-x1-width));offset=min(offset,2*(x2-x1-width)-offset)
            c.create_rectangle(*self.rect((x1+offset,y1,x1+offset+width,y2)),fill=BLUE,outline='',tags=('reader-progress','reader-fill'))
    def pet_positions(self):
        team=self.snapshot.get('team',[]) or [];t=time.monotonic()-self.clock;active=self.state.data['animations'];out=[]
        for i,p in enumerate(team[:3]):
            x=340+115*i;y=442+4*(i%2)
            if active and self.snapshot.get('mode')=='demo':x+=20*math.sin(t/(2.4+i*.5)+i*2);y+=5*math.sin(t/(1.9+i*.6)+i)
            out.append((p,x,y))
        return sorted(out,key=lambda a:a[2])
    def draw_pets(self):
        c=self.canvas;c.delete('pet');self.pets={};self.live_pet_photos={}
        for p,x,y in self.pet_positions():
            k=str(p.get('id',''));asset=p.get('asset') or str(p.get('name','')).lower();im=self.pet_photos.get(asset) if self.snapshot.get('mode')=='demo' else self.backend.image('digimon',p.get('name')) if hasattr(self.backend,'image') else None;tag='pet:'+k;xx,yy=self.xy(x,y);s=self.scale
            if self.snapshot.get('mode') in ('live','log','log_history') and hasattr(self.backend,'team_animation'):
                animated=self.backend.team_animation(p,'Idle',6,max(24,min(160,round(76*s))),time.monotonic()-self.clock if self.state.data['animations'] else 0)
                if animated:im=animated
            if im:self.live_pet_photos[k]=im
            c.create_oval(xx-18*s,yy-3*s,xx+18*s,yy+4*s,fill='#493940',outline='',tags=('pet',tag))
            if im:c.create_image(xx,yy,image=im,anchor='s',tags=('pet',tag));pw=im.width()/s;ph=im.height()/s
            else:
                c.create_oval(xx-14*s,yy-34*s,xx+14*s,yy-5*s,fill='#526680',outline=MINT,tags=('pet',tag));c.create_text(xx,yy-19*s,text='?',fill=TEXT,font=self.font(13,True),tags=('pet',tag));pw=30;ph=35
            self.pets[tag]=(x-pw/2,y-ph,x+pw/2,y+4)
            if self.hover==tag:
                bx,by=self.xy(x,y-ph-10);text=f"{p.get('name','?')}  Lv.{p.get('level','—')}";id=c.create_text(bx,by,text=text,fill=TEXT,font=self.font(10,True),tags=('pet','pettooltip'));b=c.bbox(id);c.create_rectangle(b[0]-5,b[1]-3,b[2]+5,b[3]+3,fill=PANEL,outline=MINT,tags=('pet',));c.tag_raise(id)
    def animate(self):
        if self.closed:return
        if self.scale>.05 and self.state.data['animations'] and self.root.winfo_viewable():self.draw_pets()
        if self.state.data['animations']:
            for v in list(self.views.values()):
                if getattr(v,'team_widgets',None) and v.window.winfo_viewable():v.update_team_sprite()
                elif getattr(v,'key',None)=='Team Zone' and v.window.winfo_viewable():v.update_team_zone_sprites()
        progress=self.snapshot.get('reader_progress',{}) or {}
        if progress.get('busy') and progress.get('percent') is None:self.draw_reader_progress()
        self.animation_job=self.root.after(85,self.animate)
    def find(self,e):
        if self.scale<.05:return None
        x=(e.x-self.offset[0])/self.scale;y=(e.y-self.offset[1])/self.scale
        for k,b in reversed(list(self.pets.items())):
            if b[0]<=x<=b[2] and b[1]<=y<=b[3]:return k
        # All labels take priority over overlapping object areas.
        for i in [0,1]:
            for k,boxes in HOTSPOTS.items():
                if i<len(boxes):
                    a,b,c,d=boxes[i]
                    if a<=x<=c and b<=y<=d:return k
        return None
    def motion(self,e):self.highlight(self.find(e))
    def highlight(self,k):
        self.hover=k;self.canvas.delete('hover');self.canvas.configure(cursor='hand2' if k else 'arrow')
        if k in HOTSPOTS:self.canvas.create_rectangle(*self.rect(HOTSPOTS[k][0]),outline=MINT,width=max(1,int(2*self.scale)),tags='hover')
    def click(self,e):
        k=self.find(e)
        if k:self.activate(k)
    def double_click(self,e):
        k=self.find(e)
        if k and k.startswith('pet:'):
            r=next((x for x in self.snapshot.get('team',[]) if str(x['id'])==k[4:]),None)
            if r:self.open_digimon(r.get('name'))
    def keyboard_cycle(self,e):
        keys=list(HOTSPOTS)+list(self.pets);self.highlight(keys[(keys.index(self.hover)+1)%len(keys)] if self.hover in keys else keys[0]);return 'break'
    def activate(self,k):
        if k=='Close':self.close()
        elif k=='Minimize':self.root.iconify()
        elif k=='Maximize':
            self.maximized=not self.maximized
            try:self.root.state('zoomed' if self.maximized else 'normal')
            except tk.TclError:self.root.attributes('-zoomed',self.maximized)
        elif k.startswith('pet:'):self.open('Team:'+k[4:])
        else:self.open(k)
    def open(self,key):
        if key in self.windows:
            w=self.windows[key];w.deiconify();w.lift();w.focus_set();return self.views[key]
        if key not in SIZES and not key.startswith('Team:'):return
        w=tk.Toplevel(self.root);w.title(window_title(key if not key.startswith('Team:') else 'Team Member'));w.configure(bg=BG);w.minsize(*( (306,391) if key=='Live Battle' else (420,380) if key.startswith('Team:') else (360,270) if key=='Team Zone' else (600,570) if key=='Deckbox' else (500,380) ));self.geometry(w,key,SIZES.get(key,(460,570)));self.windows[key]=w;w.protocol('WM_DELETE_WINDOW',lambda:self.close_window(key))
        v=Scanner(self,w) if key=='Live Battle' else View(self,w,key);self.views[key]=v
        if key=='Live Battle' and hasattr(self.backend,'initial_settings') and not self.snapshot.get('battle',{}).get('enabled'):self.backend.request('set_battle_enabled',{'enabled':True})
        return v
    def open_digimon(self,name):
        v=self.open('Digipedia');matches=[x for x in self.snapshot.get('digimon',[]) if x.get('name')==name]
        members={str(x.get('species_id')) for x in self.snapshot.get('team',[]) if x.get('name')==name and x.get('species_id') is not None}
        exact=[x for x in matches if x.get('type')=='Partner / form' and str(x.get('species_id')) in members]
        r=exact[0] if len(exact)==1 else matches[0] if len(matches)==1 else None
        if r:v.selected=str(r['id']);v.tab='Overview';v.sub='All';v.only_team=False;v.query.set('');v.render()
    def close_window(self,key):
        w=self.windows.pop(key,None);self.views.pop(key,None)
        if w:self.record(w,key);w.destroy();self.state.data['open_windows']=list(self.windows);self.state.save()
    def diagnostic_payload(self):return {k:self.state.data[k] for k in ['nickname','language','include_encounters','include_system']}
    def request(self,action,payload):
        try:
            r=self.backend.request(action,payload);msg=str(r.get('message','No response'))
            if hasattr(self.backend,'initial_settings'):
                self.status_message=msg;self.draw_desk()
                if r.get('state')=='error':messagebox.showwarning('Tamers Desk',msg,parent=self.root)
            else:self.notify(msg)
            self.poll(initial=True)
        except Exception as e:self.notify('Request failed: '+str(e))
    def notify(self,msg):
        self.status_message=msg;self.draw_desk();messagebox.showinfo('Tamers Desk',msg,parent=self.root)
    def poll(self,initial=False):
        if self.closed:return
        try:new=dict(self.backend.snapshot());self.last_error=''
        except Exception as e:
            self.last_error=str(e);new={'mode':'offline','connection':{'connected':False},'status':{'application':'Reader unavailable','database':'Unknown'},'team':[]}
        if new!=self.snapshot:
            old=self.snapshot;self.snapshot=new
            def identity(rows):return [(r.get('id'),r.get('name'),r.get('level'),r.get('asset'),r.get('species_id')) for r in rows or []]
            reader_keys=('process_detected','connection_validated')
            reader_changed=any(new.get('reader',{}).get(k)!=old.get('reader',{}).get(k) for k in reader_keys)
            reader_changed=reader_changed or (new.get('reader',{}).get('process_discovery',{}).get('state')!=old.get('reader',{}).get('process_discovery',{}).get('state'))
            if hasattr(self,'canvas') and (reader_changed or any(new.get(f)!=old.get(f) for f in ('mode','connection','news','status','image_revision')) or identity(new.get('team'))!=identity(old.get('team')) or bool(new.get('reader_progress',{}).get('busy'))!=bool(old.get('reader_progress',{}).get('busy'))):self.draw_desk()
            if new.get('reader_progress')!=old.get('reader_progress') and hasattr(self,'canvas'):self.draw_reader_progress()
            deps={'Rankings':['rankings'],'News & Updates':['news'],'Activity Calendar':['activities','activity_test','activity_ready','activity_catalog_ready','log_battle_statistics','local_log'],'Digipedia':['digimon','team','portrait_revision','world_revision'],'Inventory':['inventory'],'Quest Journal':['quests','journal_scope','quest_live_candidate'],'World Map':['map'],'Deckbox':['cards','boosters','deck_rules','card_collection'],'Tools & Diagnostics':['status','connection','modules','databases','logs','reader','local_log'],'Live Battle':['battle','connection'],'Team Zone':['team'],'Settings':[]}
            for k,v in list(self.views.items()):
                if k=='Settings':
                    if hasattr(v,'settings_status'):v.settings_status.configure(text=new.get('status',{}).get('last_action') or '')
                    continue
                fields=deps.get(k,['team']);
                changed=new.get('mode')!=old.get('mode') or any((identity(new.get(f))!=identity(old.get(f)) if f=='team' and k in ('Digipedia','Team Zone') else new.get(f)!=old.get(f)) for f in fields)
                if k=='Live Battle':
                    changed=changed or scanner_available(new)!=scanner_available(old)
                if changed:v.refresh()
                elif k=='Live Battle' and scanner_available(new) and hasattr(self.backend,'image'):
                    name=(new.get('battle',{}).get('enemy') or {}).get('name');image=self.backend.image('enemy',name)
                    if getattr(v,'source_image',None) is not image:v.refresh()
        if not initial:self.poll_job=self.root.after(500,self.poll)
    def reset_layouts(self):
        if not messagebox.askyesno(window_title('Reset layouts'),'Restore default window sizes and positions?',parent=self.root):return
        self.state.data['windows']={};self.geometry(self.root,'hub',(1120,630))
        for k,w in self.windows.items():self.geometry(w,k,SIZES.get(k,(430,440)))
        self.state.save()
    def close(self):
        if self.closed:return
        self.record(self.root,'hub');self.state.data['open_windows']=list(self.windows)
        for k,w in self.windows.items():self.record(w,k)
        self.state.save();self.closed=True
        for job in (self.poll_job,self.animation_job,self.resize_job):
            if job:
                try:self.root.after_cancel(job)
                except tk.TclError:pass
        if hasattr(self.backend,'close'):self.backend.close()
        self.root.destroy()

def scanner_available(snapshot):
    if snapshot.get('mode')=='log' and snapshot.get('local_log',{}).get('source')=='local_game_log':return True
    reader=snapshot.get('reader',{})
    if 'reader_components' not in reader:return True
    components=reader['reader_components']
    return isinstance(components,dict) and components.get('tech_scanner') in ('experimental','verified')


class Scanner:
    """Fixed logical display; all contents scale as one unit. No data-driven resizing."""
    def __init__(self,app,w):
        self.app=app;self.w=w;self.s=1;self.o=(0,0);self.transparent=sys.platform=='win32';self.bg='#010203' if self.transparent else BG
        if self.transparent:
            try:w.overrideredirect(True);w.wm_attributes('-transparentcolor',self.bg)
            except tk.TclError:self.transparent=False;w.overrideredirect(False);self.bg=BG
        self.enemy_image=None;self.enemy_asset=Image.open(ASSETS/'numemon.png').convert('RGBA');self.c=tk.Canvas(w,bg=self.bg,highlightthickness=0);self.c.pack(fill='both',expand=True);self.c.bind('<Configure>',lambda _:self.refresh());self.c.bind('<Button-1>',self.press);self.c.bind('<B1-Motion>',self.drag);self.c.bind('<ButtonRelease-1>',lambda _:setattr(self,'drag_mode',None));self.c.bind('<Escape>',lambda _:app.close_window('Live Battle'));self.drag_mode=None;self.refresh()
    def refresh(self):
        c=self.c;w=max(c.winfo_width(),1);h=max(c.winfo_height(),1);self.s=min(w/360,h/460);self.o=((w-360*self.s)/2,(h-460*self.s)/2);c.delete('all')
        if self.s<.05:return
        s=self.s
        def xy(x,y):return (self.o[0]+x*s,self.o[1]+y*s)
        def poly(coords,fill,outline='',width=1):return c.create_polygon([v for p in coords for v in xy(*p)],fill=fill,outline=outline,width=max(1,width*s))
        def rect(x,y,x2,y2,fill,outline=''):return c.create_rectangle(*xy(x,y),*xy(x2,y2),fill=fill,outline=outline)
        def text(x,y,t,col=TEXT,size=10,anchor='w',bold=False):return c.create_text(*xy(x,y),text=str(t),anchor=anchor,fill=col,font=('Segoe UI',max(5,int(size*s)), 'bold' if bold else 'normal'))
        def ellipse(x,y,r,col,outline=''):return c.create_oval(*xy(x-r,y-r),*xy(x+r,y+r),fill=col,outline=outline)
        poly([(56,5),(304,5),(355,55),(355,396),(302,455),(58,455),(5,396),(5,55)],'#303D54','#8190A4',2)
        poly([(5,110),(17,110),(23,119),(23,204),(17,213),(5,213)],'#64878B','#94ADB0');poly([(355,110),(343,110),(337,119),(337,204),(343,213),(355,213)],'#64878B','#94ADB0')
        text(64,29,'DIGIVICE',TEXT,15,bold=True);text(64,44,'TECH-SCANNER',MUTED,8);text(303,35,'×',TEXT,18,'center',True);rect(30,58,330,397,BG,BORDER);rect(31,59,329,86,PANEL);text(41,73,'LOG BATTLE' if self.app.snapshot.get('mode')=='log' else 'LIVE BATTLE',MINT,10,bold=True)
        d=self.app.snapshot.get('battle',{}) or {}
        if not scanner_available(self.app.snapshot):d={}
        state=d.get('state','offline');enemy=d.get('enemy') or {};mode=self.app.snapshot.get('mode');self.source_image=self.app.backend.image('enemy',enemy.get('name')) if hasattr(self.app.backend,'image') else None;text(318,73,state.upper(),GOLD,10,'e');ellipse(282,35,3,MINT if state!='offline' else '#FF4655')
        if state=='active' and enemy:
            rect(41,97,120,180,PANEL,BORDER);
            if mode=='demo' and enemy.get('name')=='Numemon':
                self.enemy_image=ImageTk.PhotoImage(self.enemy_asset.resize((max(1,int(70*s)),max(1,int(70*s))),Image.Resampling.NEAREST));c.create_image(*xy(80,138),image=self.enemy_image)
            else:
                img=self.app.backend.image('enemy',enemy.get('name')) if hasattr(self.app.backend,'image') else None
                if img:
                    limit=max(1,int(70*s));factor=max(1,math.ceil(max(img.width(),img.height())/limit));self.enemy_image=img.subsample(factor,factor) if factor>1 else img;c.create_image(*xy(80,138),image=self.enemy_image)
                else:text(80,138,'SPRITE',MUTED,8,'center')
            name=str(enemy.get('name','Unknown'));text(132,105,name[:17],TEXT,13 if len(name)>13 else 16,bold=True);text(318,105,('Zone Lv.'+str(enemy['encounter_level'])) if enemy.get('encounter_level') is not None else 'Lv.'+str(enemy.get('level') if enemy.get('level') is not None else '—'),GOLD,11,'e');text(132,125,str(enemy.get('model') or f"{enemy.get('type') or '—'} · {enemy.get('stage') or '—'}")[:25],MUTED,9);text(318,125,str(enemy.get('status','—'))[:14],MINT,9,'e')
            for i,(k,m,col) in enumerate([('hp','max_hp',MINT),('mp','max_mp',BLUE)]):
                y=145+22*i;val=enemy.get(k);mx=enemy.get(m);text(132,y,k.upper(),col,10,bold=True);text(318,y,f'{val if val is not None else "—"} / {mx if mx else "—"}',TEXT,10,'e');rect(132,y+8,318,y+13,BORDER)
                if isinstance(val,(int,float)) and isinstance(mx,(int,float)) and mx>0:rect(132,y+8,132+186*max(0,min(1,val/mx)),y+13,col)
            text(41,194,'STAT MODIFIERS · REPORTED' if enemy.get('stat_modifiers') else 'BATTLE STATS',MUTED,9,bold=True)
            for i,(k,v) in enumerate(list((enemy.get('stat_modifiers') or enemy.get('stats',{})).items())[:6]):
                x=41+i%3*94;y=205+i//3*22;rect(x,y,x+90,y+19,PANEL);text(x+5,y+9,str(k)[:6],MUTED,9);text(x+85,y+9,str(v)[:8],TEXT,10,'e')
            text(41,263,'RESISTANCES · STATIC RAW' if enemy.get('resistance_source') else 'RESISTANCES',MUTED,9,bold=True)
            for i,(k,v) in enumerate(list(enemy.get('resistances',{}).items())[:8]):
                x=41+i%2*142;y=274+i//2*20;rect(x,y,x+136,y+17,PANEL);text(x+4,y+8,str(k)[:12],TEXT,9);text(x+132,y+8,str(v)[:11],GOLD,9,'e')
            text(41,383,'DEMO · Enemy identified' if mode=='demo' else ('LOG · event HP, not continuous' if enemy.get('log_kind')=='event_report' else 'LOG · initial HP/MP, not live') if mode=='log' else 'Reader candidate · live sample',MINT,9)
        else:
            for r in [20,40,60,80]:ellipse(180,204,r,'','#294a48')
            text(180,204,'+' if state!='offline' else '×',MINT,25,'center');text(180,317,'OPPONENT UNKNOWN' if mode=='log' and state=='active' else 'AWAITING BATTLE' if state!='offline' else 'SIGNAL LOST',MINT if state!='offline' else GOLD,13,'center',True);text(180,339,'Reader disabled · Reload to enable' if d.get('enabled') is False else 'Waiting for game data',MUTED,9,'center')
        poly([(106,411),(254,411),(263,420),(263,431),(254,440),(106,440),(97,431),(97,420)],'#43576A','#71869A');text(180,425,'RELOAD BATTLE',TEXT,10,'center',True);text(302,424,'◢',MUTED,16,'center')
    def press(self,e):
        x=(e.x-self.o[0])/self.s;y=(e.y-self.o[1])/self.s
        if 288<x<325 and 15<y<52:self.app.close_window('Live Battle');return
        if 97<x<263 and 411<y<440:self.app.request('reload_battle',{});return
        self.drag_mode='resize' if x>275 and y>400 else 'move' if y<58 else None;self.start=(e.x_root,e.y_root,self.w.winfo_x(),self.w.winfo_y(),self.w.winfo_width(),self.w.winfo_height())
    def drag(self,e):
        if not self.drag_mode:return
        x,y,wx,wy,ww,hh=self.start;dx=e.x_root-x;dy=e.y_root-y
        if self.drag_mode=='move':self.w.geometry(f'+{max(0,wx+dx)}+{max(0,wy+dy)}')
        else:
            scale=max(.85,min(2.5,(ww+dx)/360));self.w.geometry(f'{int(360*scale)}x{int(460*scale)}')

def run(backend,state_path=None):
    root=tk.Tk();Desk(root,backend,state_path);root.mainloop()
