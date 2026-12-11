import json
import queue
import sys
import threading
import time
import tkinter as tk
from tkinter import ttk, filedialog, messagebox, simpledialog
from pathlib import Path
from . import VERSION, APP_NAME, window_title
from .core import *
from .locale import t, LANGUAGES
from . import live, knowledge, observations, digi_api, beta_features, process_discovery
from .sprites import Sprites, asset_report

BG='#101826'; PANEL='#1c293b'; FG='#e9eef6'; MUTED='#aab9ce'; ACCENT='#72b5ff'
HP_COLOR='#48ad7d'; MP_COLOR='#72a6e8'; TRACK='#304056'
DEMO_NAMES={'map':{'en':'Example area','de':'Beispielgebiet','es':'Zona de ejemplo','pt':'Área de exemplo'},'enemy':{'en':'Example opponent','de':'Beispielgegner','es':'Enemigo de ejemplo','pt':'Inimigo de exemplo'}}

class App:
    def __init__(self,root,home):
        self.started_at=time.monotonic();self.startup_metrics={};self.cached_start=False;self.import_started=None
        self.root=root; self.home=home; self.cfg=read_config(home); self.log=Log(home,self.cfg); self.db=Catalog(home); self.events=queue.Queue(); self.demo=False; self.battle=False; self.catalog_map=None; self.selected=None; self.reports=[]; self.updating=False; self.detecting=False; self.process='waiting'; self.db_status=''; self.last_scan=float('-inf'); self.last_detect=0; self.last_process=None; self.closed=False
        self.worker=None; self.retired_workers=[]; self.live_generation=0; self.live_state={"state":"idle"}; self.live_at=0; self.live_next=0; self.reader_key=None; self.live_history=[]; self.live_signature=None; self.last_team=[]; self.observation_seen=set(); self.observation_error=False
        self.last_connection_attempt=None;self.last_successful_observation=None
        try:
            self.reports=load_json(home/'translation_reports.json')
            if not isinstance(self.reports,list): self.reports=[]
        except (OSError,ValueError): pass
        self.digi_job=None;self.digi_stop=None;self.digi_status=None;self.digi_result=None
        self.ui_counts={"layout_builds":0,"area_builds":0,"live_refreshes":0}; self.area_key=None; self.battle_revision=0; self.compact_width=410; self.side_width=390; self.sprites=Sprites(root,self.db)
        self.root.title(f'{APP_NAME} {VERSION}'); self.resize_panels(initial=True); self.root.configure(bg=BG); self.root.protocol('WM_DELETE_WINDOW',self.close)
        self.root.report_callback_exception=self.exception
        self.scroll_context=None; self.team_scroll_canvas=None; self.scroll_canvas=None; self.battle_scroll_canvas=None; self.asset_fingerprint=None; self.after_tick=None; self.after_setup=None
        style=ttk.Style(); style.theme_use('clam'); style.configure('TButton',padding=6); style.configure('TProgressbar',background='#48ad7d',troughcolor=PANEL,bordercolor=PANEL)
        style.configure('TamersDesk.TButton',font=('Segoe UI',9),padding=(8,5),background='#263a51',foreground=FG,bordercolor='#34495f',lightcolor='#263a51',darkcolor='#263a51')
        self.setup_switch_style(style)
        style.map('TamersDesk.TButton',background=[('active','#36536e'),('pressed','#203148')],foreground=[('disabled',MUTED)])
        for name,color in [('HP',HP_COLOR),('MP',MP_COLOR),('Stale',MUTED)]:
            style.configure(name+'.Horizontal.TProgressbar',background=color,troughcolor=TRACK,bordercolor=TRACK,lightcolor=color,darkcolor=color,thickness=7)
        self.log.event('app_start'); self.render(); self.fit_start_height(); self.after_tick=self.root.after(150,self.tick)
        if not self.cfg['configured'] or not valid_game(Path(self.cfg['game_dir'])): self.after_setup=self.root.after(250,self.settings)
    def tr(self,key): return t(key,self.cfg['language'])
    def exception(self,typ,value,tb):
        self.log.event('ui_exception',error_type=typ.__name__); messagebox.showerror(APP_NAME,self.tr('error'),parent=self.root)
    def close(self):
        self.closed=True
        if self.digi_stop:self.digi_stop.set()
        for token in (self.after_tick,self.after_setup):
            if token:
                try:self.root.after_cancel(token)
                except tk.TclError:pass
        self.stop_reader(); self.log.event('app_stop'); self.root.destroy()
    def label(self,parent,text,size=10,color=FG,bg=BG,bold=False):
        return tk.Label(parent,text=text,font=('Segoe UI',size,'bold' if bold else 'normal'),fg=color,bg=bg,anchor='w',justify='left',wraplength=330)
    def button(self,parent,text,command,side=None):
        b=ttk.Button(parent,text=text,command=command,style='TamersDesk.TButton'); b.pack(side=side or 'top',fill='x' if not side else 'none',padx=2,pady=2); return b
    def setup_switch_style(self,style):
        # A native checkbutton retains keyboard, focus, variable and invoke behavior.
        # Only the indicator is replaced by a compact on/off track.
        self.switch_images=[]
        for selected in (False,True):
            image=tk.PhotoImage(master=self.root,width=38,height=20)
            track='#399963' if selected else '#526170';image.put(track,to=(5,1,33,19));image.put(track,to=(1,5,37,15))
            for x in range(38):
                for y in range(20):
                    if (x-(28 if selected else 10))**2+(y-10)**2<=7**2:image.put('#ffffff',(x,y))
            self.switch_images.append(image)
        # Use a unique element name per Tcl interpreter; images live as long as App.
        try:style.element_create('TamersDesk.Switch.indicator','image',self.switch_images[0],('selected',self.switch_images[1]),sticky='w')
        except tk.TclError:pass
        style.layout('TamersDesk.Switch.TCheckbutton',[('Checkbutton.padding',{'sticky':'nswe','children':[('TamersDesk.Switch.indicator',{'side':'left','sticky':''}),('Checkbutton.focus',{'side':'left','sticky':'w','children':[('Checkbutton.label',{'sticky':'nswe'})]})]})])
        style.configure('TamersDesk.Switch.TCheckbutton',padding=(2,3))

    def resource_pair(self,parent):
        row=tk.Frame(parent,bg=PANEL);row.pack(fill='x',pady=(2,0));row.columnconfigure(0,weight=1);row.columnconfigure(1,weight=1)
        gauges=[]
        for i,key in enumerate(('HP','MP')):
            col=tk.Frame(row,bg=PANEL);col.grid(row=0,column=i,sticky='ew',padx=(0,5) if i==0 else (5,0))
            value=self.label(col,key+' —',9,MUTED,PANEL);value.pack(fill='x')
            bar=ttk.Progressbar(col,style=key+'.Horizontal.TProgressbar',maximum=100,value=0);bar.pack(fill='x',pady=(1,1))
            gauges.append((value,bar))
        return gauges
    @staticmethod
    def set_options(widget,**options):
        changes={k:v for k,v in options.items() if str(widget.cget(k))!=str(v)}
        if changes:widget.configure(**changes)
    @staticmethod
    def set_resources(gauges,data=None,stale=False):
        for key,(label,bar) in zip(('HP','MP'),gauges):
            name=key.lower();v=(data or {}).get(name);m=(data or {}).get(name+'_max')
            valid=type(v) is int and type(m) is int and 0<=v<=m
            App.set_options(label,text=f'{key} {v}/{m}' if valid else key+' —',fg=MUTED if stale or not valid else FG)
            value=100*v/m if valid and m>0 else 0
            style=('Stale' if stale else key)+'.Horizontal.TProgressbar'
            if float(bar.cget('value'))!=value:bar.configure(value=value)
            App.set_options(bar,style=style)
    def render(self):
        # Explicit layout changes only; Reader events update existing widgets.
        self.ui_counts["layout_builds"]+=1
        context=(self.demo,self.cfg['language'],self.live_state.get('map_id'),self.live_state.get('battle_state')=='candidate' or (self.demo and self.battle))
        y=0
        if self.scroll_context==context and self.scroll_canvas is not None and self.scroll_canvas.winfo_exists():
            y=self.scroll_canvas.yview()[0]
        battle_y=0
        if self.scroll_context==context and self.battle_scroll_canvas is not None and self.battle_scroll_canvas.winfo_exists():battle_y=self.battle_scroll_canvas.yview()[0]
        team_y=0
        if self.team_scroll_canvas is not None and self.team_scroll_canvas.winfo_exists():team_y=self.team_scroll_canvas.yview()[0]
        self.scroll_context=context
        self.battle_scroll_canvas=None
        try:self.asset_fingerprint=self.db.info().get('fingerprint')
        except sqlite3.Error:self.asset_fingerprint=None
        self.root.unbind_all('<MouseWheel>')
        for w in self.root.winfo_children():
            if not isinstance(w,tk.Toplevel): w.destroy()
        body=tk.Frame(self.root,bg=BG);body.pack(fill='both',expand=True)
        # Grid distributes remaining width equally across the visible side panels.
        # Sequential pack could exhaust the available width before the area panel.
        sides=int(self.cfg['battle_enabled'])+int(self.cfg['area_expanded'])
        body.rowconfigure(0,weight=1)
        body.columnconfigure(0,weight=0 if sides else 1,minsize=self.compact_width if sides else 0)
        for column in range(1,sides+1):
            body.columnconfigure(column,weight=1,uniform='tamers_desk_side')
        left_outer=tk.Frame(body,bg=BG,width=self.compact_width);left_outer.grid(row=0,column=0,sticky='nsew')
        left_outer.pack_propagate(False);self.left_panel=left_outer
        # Normally the entire team column fits. At high DPI or on short screens,
        # keep every control reachable rather than letting pack hide lower rows.
        team_canvas=tk.Canvas(left_outer,bg=BG,highlightthickness=0,width=1,height=1)
        team_sb=ttk.Scrollbar(left_outer,command=team_canvas.yview)
        team_canvas.configure(yscrollcommand=team_sb.set);team_canvas.pack(side='left',fill='both',expand=True)
        left=tk.Frame(team_canvas,bg=BG);self.team_scroll_canvas=team_canvas;self.team_content=left
        team_window=team_canvas.create_window(0,0,anchor='nw',window=left)
        def fit_team(event=None):
            width=max(1,team_canvas.winfo_width());height=max(1,team_canvas.winfo_height());needed=left.winfo_reqheight()
            if needed>height and not team_sb.winfo_manager():team_sb.pack(side='right',fill='y',before=team_canvas)
            elif needed<=height and team_sb.winfo_manager():team_sb.pack_forget()
            content_height=max(needed,height)
            if int(float(team_canvas.itemcget(team_window,'width')))!=width or int(float(team_canvas.itemcget(team_window,'height')))!=content_height:
                team_canvas.itemconfigure(team_window,width=width,height=content_height)
            team_canvas.configure(scrollregion=(0,0,width,content_height))
        left.bind('<Configure>',fit_team);team_canvas.bind('<Configure>',fit_team)
        team_canvas.bind('<Enter>',lambda e:team_canvas.bind_all('<MouseWheel>',lambda ev:team_canvas.yview_scroll(-int(ev.delta/120),'units')))
        team_canvas.bind('<Leave>',lambda e:team_canvas.unbind_all('<MouseWheel>'))
        header=tk.Frame(left,bg=BG); header.pack(fill='x',padx=12,pady=(8,4))
        self.label(header,APP_NAME,18,ACCENT,bold=True).pack(fill='x'); self.label(header,f'PranexWorld  /  {VERSION}'+('  ·  '+self.cfg['nickname'] if self.cfg['nickname'] else ''),9,MUTED).pack(fill='x')
        self.status=self.label(header,self.tr('demo') if self.demo else self.tr(self.process),10,'#ffc56c' if self.demo else MUTED); self.status.pack(fill='x',pady=(4,0))
        if not self.demo:
            scan_frame=tk.Frame(header,bg=BG);scan_frame.pack(fill='x',pady=(4,0))
            self.reader_status=self.label(scan_frame,'',9,MUTED);self.reader_status.pack(fill='x')
            self.reader_progress=ttk.Progressbar(scan_frame,mode='determinate',maximum=100,value=0);self.reader_progress.pack(fill='x',pady=(3,2))
            self.reader_detail=self.label(scan_frame,'',9,MUTED);self.reader_detail.pack(fill='x')
            self.refresh_progress()
        self.label(left,self.tr('team'),13,bold=True).pack(fill='x',padx=12,pady=(0,4))
        self.team_labels=[];self.team_gauges=[];self.team_sprites=[]
        for i in range(3):
            f=tk.Frame(left,bg=PANEL,padx=8,pady=4); f.pack(fill='x',padx=12,pady=2)
            sprite=self.sprite_widget(f,42);sprite.pack(side='left',padx=(0,8));self.team_sprites.append(sprite)
            f=tk.Frame(f,bg=PANEL);f.pack(side='left',fill='both',expand=True)
            label=self.label(f,f'{i+1}   ·   —',10,MUTED,PANEL,bold=True);label.pack(fill='x');self.team_labels.append(label)
            gauges=self.resource_pair(f);self.team_gauges.append(gauges)
            if self.demo:
                name,lv,hp,mp=[('Agumon',18,425,140),('Renamon',16,380,270),('Kotemon',15,260,160)][i]
                label.configure(text=f'{name}   ·   Lv. {lv}',fg=FG)
                self.set_resources(gauges,dict(hp=hp,hp_max=[500,380,400][i],mp=mp,mp_max=[200,300,200][i]))
        if not self.demo:
            self.team_status=self.label(left,self.tr('party_wait'),9,MUTED);self.team_status.pack(fill='x',padx=12);self.refresh_team()
        controls=tk.Frame(left,bg=BG); controls.pack(fill='x',padx=10,pady=5)
        self.button(controls,self.tr('demo_off' if self.demo else 'demo_on'),self.toggle_demo,'left'); self.button(controls,self.tr('settings'),self.settings,'right')
        self.button(left,self.tr('battle_disable' if self.cfg['battle_enabled'] else 'battle_enable'),self.toggle_battle_reader)
        # Team stays fixed. All area/catalog content can be folded independently.
        self.area_button=self.button(left,self.tr('area_collapse' if self.cfg['area_expanded'] else 'area_expand'),self.toggle_area)
        outer=tk.Frame(body,bg=BG,width=self.side_width); self.area_outer=outer
        outer.pack_propagate(False)
        tk.Frame(left,bg=BG).pack(fill='both',expand=True)
        canvas=tk.Canvas(outer,bg=BG,highlightthickness=0); self.scroll_canvas=canvas; sb=ttk.Scrollbar(outer,command=canvas.yview); canvas.configure(yscrollcommand=sb.set); sb.pack(side='right',fill='y'); canvas.pack(side='left',fill='both',expand=True)
        panel=tk.Frame(canvas,bg=BG); wid=canvas.create_window(0,0,anchor='nw',window=panel)
        panel.bind('<Configure>',lambda e: canvas.configure(scrollregion=canvas.bbox('all'))); canvas.bind('<Configure>',lambda e:canvas.itemconfigure(wid,width=e.width))
        canvas.bind('<Enter>',lambda e:canvas.bind_all('<MouseWheel>',lambda ev:canvas.yview_scroll(-int(ev.delta/120),'units'))); canvas.bind('<Leave>',lambda e:canvas.unbind_all('<MouseWheel>'))
        self.area_content=panel;self.area_key=None
        self.refresh_area(force=True)
        foot=tk.Frame(left,bg=BG); foot.pack(fill='x',padx=10,pady=7)
        self.db_label=self.label(foot,self.db_status or self.db_summary(),9,MUTED); self.db_label.pack(fill='x')
        row=tk.Frame(foot,bg=BG); row.pack(fill='x'); self.button(row,self.tr('update'),self.update,'left'); self.button(row,self.tr('diagnostics'),self.diagnostics,'right')
        for child in left.winfo_children():child.bind('<Configure>',fit_team,add='+')
        if self.cfg['battle_enabled']:
            self.render_battle_panel(body)
            if battle_y:self.battle_scroll_canvas.update_idletasks();self.battle_scroll_canvas.yview_moveto(battle_y)
        if self.cfg['area_expanded']:outer.grid(row=0,column=1+int(self.cfg['battle_enabled']),sticky='nsew',padx=(2,10),pady=8)
        if y:
            canvas.update_idletasks();canvas.yview_moveto(y)
        if team_y:
            team_canvas.update_idletasks();team_canvas.yview_moveto(team_y)
    def refresh_area(self,force=False):
        """Only replace area content when displayed context or catalog changes."""
        state=self.live_state.get('state','idle')
        if not force and self.live_state.get('display_map_stale') is True and self.area_key and self.area_key[3]==self.live_state.get('display_map_id') and time.monotonic()-self.live_at<2.5:return
        stage=self.live_state.get('map_id') if state=='live_candidate' and time.monotonic()-self.live_at<2.5 else None
        key=(self.demo,self.cfg['language'],state if not self.demo else None,stage,self.live_state.get('build') if stage else None,self.asset_fingerprint)
        if not force and key==self.area_key:return
        panel=self.area_content;canvas=self.scroll_canvas
        old=self.area_key; y=canvas.yview()[0] if old and old[4]==key[4] and old[3]==stage else 0
        self.area_key=key;self.ui_counts['area_builds']+=1
        for child in panel.winfo_children():child.destroy()
        self.label(panel,self.tr('map'),12,bold=True).pack(fill='x',pady=(8,2)); self.selected=None
        if self.demo:
            lang=self.cfg['language']; resolved=lang if lang in DEMO_NAMES['map'] else 'en'; name=DEMO_NAMES['map'][resolved]; self.label(panel,name,12,ACCENT).pack(fill='x'); self.selected=('map','DEMO_MAP',name,resolved,'demo'); self.button(panel,self.tr('report'),lambda:self.report(('map','DEMO_MAP',name,resolved,'demo')))
            self.label(panel,self.tr('wild'),12,bold=True).pack(fill='x',pady=(10,2)); self.label(panel,'Kunemon  ·  Betamon  ·  Goburimon').pack(fill='x'); self.label(panel,self.tr('demo_note'),9,'#ffc56c').pack(fill='x')
        else:
            state=self.live_state.get('state','idle'); stage=self.live_state.get('map_id') if state=='live_candidate' and time.monotonic()-self.live_at<2.5 else None
            self.label(panel,self.tr('reader_'+state),10,MUTED).pack(fill='x')
            area=None
            if stage:
                self.label(panel,stage,12,ACCENT,bold=True).pack(fill='x')
                lang='pt-BR' if self.cfg['language']=='pt' else self.cfg['language']
                try:area=live.area_data(self.db,stage,lang)
                except (sqlite3.Error,ValueError):pass
                if area and area['language']!='unknown':
                    name=area['name']; self.label(panel,name,12,ACCENT).pack(fill='x'); self.button(panel,self.tr('report'),lambda:self.report(('map',stage,name,area['language'],self.db.info().get('fingerprint','')),requested_language=lang))
                else:
                    local=next((x for x in beta_features.map_names(self.db,self.live_state.get('build',''),stage) if x['language']==lang),None)
                    self.label(panel,local['name']+' · '+self.tr('user_map_name') if local else self.tr('map_name_unmapped'),10 if local else 9,MUTED).pack(fill='x')
                    self.button(panel,self.tr('edit_map_name'),lambda:self.edit_map_name(stage,lang))
            else:self.label(panel,'—',12,MUTED).pack(fill='x')
            self.label(panel,self.tr('wild'),12,bold=True).pack(fill='x',pady=(10,2))
            candidates=[];unmatched=[];observed_groups=[]
            if stage:
                lang='pt-BR' if self.cfg['language']=='pt' else self.cfg['language']
                map_row=self.db.entity('encounter_map',stage) or {}
                for candidate in (area or {}).get('candidates') or []:
                    candidate['knowledge']=knowledge.map_candidate(self.db,stage,candidate['id'],lang,row=map_row)
                    candidate['handbook']=(self.db.entity('enemy',candidate['id']) or {}).get('handbook',{})
                    candidates.append(candidate)
                candidates,unmatched,observed_groups=knowledge.merge_area_levels(self.db,stage,self.live_state.get('build',''),candidates)
            if area is not None and area['candidates'] is not None:
                self.label(panel,self.tr('candidate_note'),9,'#ffc56c').pack(fill='x')
                if not candidates:self.label(panel,self.tr('no_candidates'),10,MUTED).pack(fill='x')
                if area['unresolved']:self.label(panel,f"{self.tr('unresolved')}: {area['unresolved']}",9,MUTED).pack(fill='x')
                for candidate in candidates:
                    frame=tk.Frame(panel,bg=PANEL,padx=8,pady=5);frame.pack(fill='x',pady=2)
                    k=candidate['knowledge']; suffix=' · Lv. '+k['level_span'] if k['level_span'] else ''
                    self.label(frame,candidate['name']+suffix,11,bg=PANEL,bold=True).pack(fill='x')
                    if k['observed_levels']:
                        self.label(frame,self.tr('level_name_match')+': '+knowledge.level_span(k['observed_levels']),9,MUTED,PANEL).pack(fill='x')
                    if candidate['language']=='unknown':self.label(frame,self.tr('source_name'),9,MUTED,PANEL).pack(fill='x')
                    self.button(frame,self.tr('stats'),lambda c=candidate:self.candidate_details(c))
                    if candidate['language']!='unknown':self.button(frame,self.tr('report'),lambda c=candidate:self.report(('enemy',c['id'],c['name'],c['language'],self.db.info().get('fingerprint','')),requested_language=lang))
            else:self.label(panel,self.tr('empty'),10,MUTED).pack(fill='x')
            if stage:
                self.label(panel,self.tr('knowledge_fishing'),9,MUTED).pack(fill='x',pady=(4,0))
                self.label(panel,self.tr('observed_shared_title' if any('shared' in g['sources'] for g in observed_groups) else 'observed_title'),12,bold=True).pack(fill='x',pady=(10,2))
                self.label(panel,self.tr('observed_note'),9,MUTED).pack(fill='x')
                for g in unmatched[:100]:
                    # No static definition or ambiguous mapping: preserve the runtime identity.
                    label=g['name']+' · Lv. '+knowledge.level_span(g['levels'])
                    if sum(x['name']==g['name'] for x in unmatched)>1:label+=f" · ID {g['species_id']}"
                    self.label(panel,label,10,ACCENT).pack(fill='x')
                if not observed_groups:self.label(panel,self.tr('observed_none'),9,MUTED).pack(fill='x')
                elif not unmatched:self.label(panel,self.tr('observed_linked'),9,MUTED).pack(fill='x')
                if len(unmatched)>100:self.label(panel,self.tr('observed_limit'),9,MUTED).pack(fill='x')
                annotated=beta_features.annotations(self.db,self.live_state.get('build',''),stage)
                self.label(panel,self.tr('encounter_types_note'),9,MUTED).pack(fill='x',pady=(8,0))
                for kind in beta_features.TYPES:
                    self.label(panel,self.tr('encounter_'+kind),11,bold=True).pack(fill='x',pady=(5,0))
                    rows=[x for x in annotated if x['encounter_type']==kind]
                    for g in observations.level_groups(rows):
                        self.label(panel,g['name']+' · Lv. '+knowledge.level_span(g['levels']),10,ACCENT).pack(fill='x')
                    if not rows:self.label(panel,self.tr('encounter_not_annotated'),9,MUTED).pack(fill='x')
        self.button(panel,self.tr('catalog'),self.browse_catalog)
        # No update()/update_idletasks() in live callbacks: let Tk paint once.
        canvas.yview_moveto(y)

    def refresh_live(self,force_area=False):
        if self.demo:return
        self.ui_counts['live_refreshes']+=1
        self.refresh_team();self.refresh_progress();self.refresh_battle();self.refresh_area(force=force_area)

    def fit_start_height(self):
        # Measure actual Tk font/widget metrics after layout, not assumed pixels.
        self.root.update_idletasks()
        cap=max(1,self.root.winfo_screenheight()-70)
        height=min(cap,max(500,self.team_content.winfo_reqheight()+12))
        width=self.compact_width+(int(self.cfg['battle_enabled'])+int(self.cfg['area_expanded']))*self.side_width
        self.root.geometry(f'{width}x{height}')
        self.root.update_idletasks()
    def resize_panels(self,initial=False):
        # The two right-hand columns are independent; keep height and team width stable.
        n=int(self.cfg['battle_enabled'])+int(self.cfg['area_expanded'])
        screen=max(1,self.root.winfo_screenwidth()); screen_h=max(1,self.root.winfo_screenheight())
        available=max(1,screen-16)
        self.compact_width=min(self.compact_width,available)
        self.side_width=min(390,max(1,(available-self.compact_width)//n)) if n else 390
        # On unusually narrow screens, distribute limited width across all columns.
        if n and self.side_width<240:
            self.compact_width=max(1,available//(n+1));self.side_width=max(1,(available-self.compact_width)//n)
        width=self.compact_width+n*self.side_width
        height=min(max(460,500 if initial else self.root.winfo_height()),max(1,screen_h-70))
        self.root.minsize(min(width,350+n*min(280,self.side_width)),min(height,460))
        if initial:self.root.geometry(f'{width}x{height}');return
        x=self.root.winfo_x();y=self.root.winfo_y()
        if 0<=x<screen and x+width>screen:x=max(0,screen-width)
        self.root.geometry(f'{width}x{height}{x:+d}{y:+d}')
    def toggle_area(self):
        self.root.update_idletasks()
        if not self.cfg['area_expanded'] and not self.cfg['battle_enabled']:self.compact_width=max(350,self.root.winfo_width())
        self.cfg['area_expanded']=not self.cfg['area_expanded']
        try:atomic_json(self.home/'config.json',self.cfg)
        except OSError as e:self.log.event('area_setting_save_failed',error_type=type(e).__name__)
        self.resize_panels();self.render()
    def sprite_widget(self,parent,size):
        frame=tk.Frame(parent,bg=TRACK,width=size+6,height=size+6);frame.pack_propagate(False)
        widget=tk.Label(frame,text='◇',bg=TRACK,fg=MUTED,font=('Segoe UI',16));widget.pack(fill='both',expand=True);frame.image_label=widget
        return frame
    def set_sprite(self,frame,kind,name,size):
        key=(self.cfg['data_dir'],self.asset_fingerprint,kind,name,size,self.cfg['sprite_dir']) if name and not self.demo else None
        if self.updating and key is not None and not self.cached_start:
            if getattr(frame,'sprite_key',None)==key:return
            key=None
        if hasattr(frame,'sprite_key') and frame.sprite_key==key:return
        frame.sprite_key=key;img=None;frame.sprite_status='no_sample'
        if key:
            try:
                img=self.sprites.image(*key);frame.sprite_status=self.sprites.last_status
            except sqlite3.Error:frame.sprite_status='database_error'
        frame.image_label.configure(image=img if img else '',text='' if img else '◇');frame.image_label.image=img
    def toggle_battle_reader(self):
        self.root.update_idletasks(); enabled=not self.cfg['battle_enabled']
        if enabled and not self.cfg['area_expanded']:self.compact_width=max(350,self.root.winfo_width())
        self.cfg['battle_enabled']=enabled;self.battle_revision+=1
        try:atomic_json(self.home/'config.json',self.cfg)
        except OSError as e:self.log.event('battle_setting_save_failed',error_type=type(e).__name__)
        if self.worker:self.worker.set_battle_enabled(enabled,self.battle_revision)
        self.live_state=self.without_battle(self.live_state);self.live_signature=None
        self.log.event('battle_mode_changed',enabled=enabled)
        self.resize_panels();self.render()
    @staticmethod
    def without_battle(snapshot):
        return {k:v for k,v in snapshot.items() if not k.startswith('battle_')}
    def render_battle_panel(self,parent):
        side=tk.Frame(parent,bg=BG,width=self.side_width);side.grid(row=0,column=1,sticky='nsew',padx=(2,10),pady=8);side.pack_propagate(False)
        self.label(side,self.tr('enemy'),16,ACCENT,bold=True).pack(fill='x',pady=(0,5))
        canvas=tk.Canvas(side,bg=BG,highlightthickness=0);self.battle_scroll_canvas=canvas;sb=ttk.Scrollbar(side,command=canvas.yview);canvas.configure(yscrollcommand=sb.set);sb.pack(side='right',fill='y');canvas.pack(side='left',fill='both',expand=True)
        panel=tk.Frame(canvas,bg=BG);wid=canvas.create_window(0,0,anchor='nw',window=panel)
        panel.bind('<Configure>',lambda e:canvas.configure(scrollregion=canvas.bbox('all')));canvas.bind('<Configure>',lambda e:canvas.itemconfigure(wid,width=e.width))
        canvas.bind('<Enter>',lambda e:canvas.bind_all('<MouseWheel>',lambda ev:canvas.yview_scroll(-int(ev.delta/120),'units')));canvas.bind('<Leave>',lambda e:canvas.unbind_all('<MouseWheel>'))
        card=tk.Frame(panel,bg=PANEL,padx=9,pady=8);card.pack(fill='x')
        self.battle_label=self.label(card,'',10,MUTED,PANEL);self.battle_label.pack(fill='x')
        self.battle_progress=ttk.Progressbar(card,maximum=100,mode='determinate',value=0)
        self.enemy_sprite=self.sprite_widget(card,112);self.enemy_sprite.pack(pady=(8,2))
        self.sprite_hint=self.label(card,self.tr('sprite_missing'),9,MUTED,PANEL);self.sprite_hint.pack(fill='x',pady=(0,5))
        self.battle_details=self.label(card,'',12,FG,PANEL,bold=True);self.battle_details.pack(fill='x')
        self.battle_gauge_frame=tk.Frame(card,bg=PANEL);self.battle_gauges=self.resource_pair(self.battle_gauge_frame)
        self.battle_stat_frame=tk.Frame(panel,bg=PANEL,padx=9,pady=7);self.battle_stat_frame.pack(fill='x',pady=6)
        self.label(self.battle_stat_frame,self.tr('stats'),11,FG,PANEL,bold=True).pack(fill='x')
        self.battle_stats={}
        for field,label in (('str','STR'),('defense','DEF'),('spt','SPT'),('wis','WIS'),('spd','SPD')):
            row=tk.Frame(self.battle_stat_frame,bg=PANEL);row.pack(fill='x',pady=2)
            self.label(row,label,10,MUTED,PANEL).pack(side='left');v=self.label(row,'—',11,FG,PANEL,bold=True);v.pack(side='right');self.battle_stats[field]=v
        self.battle_knowledge=self.label(panel,'',10,MUTED);self.battle_knowledge.pack(fill='x',pady=6)
        if self.demo:self.button(panel,self.tr('explore' if self.battle else 'battle'),self.toggle_battle)
        else:
            self.button(panel,self.tr('battle_reload'),self.start_battle_probe)
            self.button(panel,self.tr('encounter_mark'),self.encounter_marker)
        self.refresh_battle()
    def edit_map_name(self,stage,lang):
        if self.demo or self.updating:return
        build=self.live_state.get('build','')
        if self.live_state.get('map_id')!=stage or self.live_state.get('state')!='live_candidate' or time.monotonic()-self.live_at>=2.5:return
        old=next((x['name'] for x in beta_features.map_names(self.db,build,stage) if x['language']==lang),'')
        name=simpledialog.askstring(window_title(self.tr('edit_map_name')),self.tr('map_name_help')+'\n'+stage,initialvalue=old,parent=self.root)
        if name is None:return
        if beta_features.set_map_name(self.db,build,stage,lang,name):
            self.log.event('map_name_annotation',map_id=stage,language=lang,removed=not name.strip());self.refresh_area(force=True)

    def encounter_marker(self):
        win=tk.Toplevel(self.root);win.title(window_title(self.tr('encounter_mark')));win.transient(self.root);win.grab_set()
        ttk.Label(win,text=self.tr('encounter_mark_help'),wraplength=400).pack(padx=12,pady=8)
        def mark(kind):
            self.record_marker(kind);win.destroy()
        for kind in beta_features.TYPES:self.button(win,self.tr('encounter_'+kind),lambda k=kind:mark(k))

    def record_marker(self,kind):
        if self.demo or kind not in beta_features.TYPES:return False
        snapshot=self.live_state;fresh=time.monotonic()-self.live_at<2.5 and snapshot.get('state')=='live_candidate'
        key=observations.sample_key(snapshot) if fresh and not self.updating and self.cfg['battle_enabled'] else None
        if key and self.db.info().get('game_build')!=key[0]:key=None
        # No implicit association of a pre-battle marker with a later opponent.
        stored=beta_features.annotate(self.db,key,kind) if key else False
        fields=dict(encounter_type=kind,map_id=snapshot.get('map_id') if fresh else None,battle_state=snapshot.get('battle_state','unknown'),linked_candidate=bool(key),new_annotation=stored)
        if key:fields.update(species_id=key[2],enemy_level=key[4])
        self.log.event('encounter_test_marker',**fields)
        if stored:self.refresh_area(force=True)
        return stored

    def start_battle_probe(self):
        if self.cfg['battle_enabled'] and self.worker and self.worker.thread.is_alive():self.worker.battle_request.set()
    def stop_battle_probe(self):
        if self.cfg['battle_enabled']:self.toggle_battle_reader()
    def refresh_battle(self):
        if not self.cfg['battle_enabled'] or not hasattr(self,'battle_label') or not self.battle_label.winfo_exists():return
        from .battle import catalog_match
        s=self.live_state;phase=s.get('battle_state','unknown');enemy=s.get('battle_enemy') if time.monotonic()-self.live_at<2.5 else None
        if self.demo:
            phase='candidate' if self.battle else 'idle';enemy=dict(name=DEMO_NAMES['enemy'][self.cfg['language']],level=10,hp=520,hp_max=800,mp=60,mp_max=100,str=125,defense=90,spt=80,wis=95,spd=110) if self.battle else None
        self.set_options(self.battle_label,text=self.tr('demo') if self.demo else self.tr('battle_probe_'+phase))
        text='';extra=''
        if phase in ('request_search','class_name_search','class_reference_search','controller_search'):
            total=s.get('battle_total',0);done=s.get('battle_scanned',0)
            text=f'{done//1048576}/{total//1048576} MiB'
            if phase=='controller_search':text+='\n'+self.tr('battle_reference_counts').format(objects=s.get('battle_controllers',0),refs=s.get('battle_reference_hits',0))
        elif phase=='unavailable':text=s.get('battle_reason','')
        elif phase=='idle':
            if s.get('battle_reason') in ('completion_evidence','activity_unknown','ambiguous_controllers'):text=self.tr('battle_activity_'+s['battle_reason'])
            if s.get('battle_passive'):
                if text:text+='\n'
                text+=self.tr('battle_observer_hint' if s.get('battle_hint_pending') else 'battle_passive_wait')
                if s.get('battle_fallback_seconds') is not None:text+='\n'+self.tr('battle_safety_fallback').format(seconds=s['battle_fallback_seconds'])
        if phase in ('request_search','class_name_search','class_reference_search','controller_search'):
            value=min(100,100*done/total) if total else 0
            if float(self.battle_progress.cget('value'))!=value:self.battle_progress.configure(value=value)
            if not self.battle_progress.winfo_manager():self.battle_progress.pack(fill='x',after=self.battle_label,pady=(4,0))
        elif self.battle_progress.winfo_manager():self.battle_progress.pack_forget()
        active=phase=='candidate' and bool(enemy)
        if active:
            e=enemy;text=f"{e['name']} · Lv. {e['level']}"
            if not self.demo:
                try:
                    key=(e['name'],e.get('species'),self.cfg['game_language'],self.asset_fingerprint)
                    if getattr(self,'battle_catalog_key',None)!=key:
                        self.battle_catalog_match=catalog_match(self.db,e,self.cfg['game_language']);self.battle_catalog_key=key
                    match=self.battle_catalog_match
                    if match:
                        lines=[self.tr('battle_catalog_candidate')]
                        for field in ('res_elementales','res_estados'):
                            part=match.get(field);label='knowledge_elements' if field=='res_elementales' else 'knowledge_status'
                            if isinstance(part,dict):
                                lines.extend(['',self.tr(label),self.tr('knowledge_raw')])
                                labelled=match.get('handbook_resistance',{}).get(field,{}).get('labelled_values',[])
                                if labelled:
                                    lines.append(self.tr('knowledge_order_unverified'));lines.extend(f"{v['label']}: {v['value']}" for v in labelled)
                                else:
                                    lines.append(str(part.get('raw_values',[])))
                                    if part.get('candidate_order'):lines.append(self.tr('knowledge_order')+': '+', '.join(part['candidate_order']))
                        if 'inmunidades' in match:lines.extend(['',self.tr('battle_immunities'),str(match['inmunidades'])])
                        extra='\n'.join(lines)
                    else:extra=self.tr('battle_no_catalog')
                except (sqlite3.Error,ValueError,TypeError):extra=self.tr('battle_no_catalog')
        self.set_options(self.battle_details,text=text or self.tr('battle_waiting'))
        self.set_options(self.battle_knowledge,text=extra)
        self.set_sprite(self.enemy_sprite,'enemy',enemy['name'] if active else None,112)
        self.set_options(self.sprite_hint,text=self.tr('sprite_preview' if getattr(self.enemy_sprite.image_label,'image',None) else 'sprite_missing'))
        self.set_resources(self.battle_gauges,enemy if active else None)
        for field,widget in self.battle_stats.items():self.set_options(widget,text=str(enemy.get(field,'—')) if active else '—')
        if active and not self.battle_gauge_frame.winfo_manager():self.battle_gauge_frame.pack(fill='x',pady=(4,0))
        elif not active and self.battle_gauge_frame.winfo_manager():self.battle_gauge_frame.pack_forget()
    def refresh_team(self):
        if self.demo or not hasattr(self,'team_labels'):return
        current=self.live_state.get('party',[]) if self.live_state.get('state')=='live_candidate' and time.monotonic()-self.live_at<2.5 else []
        team=current or self.last_team
        for i,label in enumerate(self.team_labels):
            if i>=len(team):
                self.set_options(label,text=f'{i+1}   ·   —',fg=MUTED);self.set_resources(self.team_gauges[i]);self.set_sprite(self.team_sprites[i],'digimon',None,42);continue
            d=team[i];self.set_options(label,text=f"{d['name']}  ·  Lv. {d['level']}  ·  EXP {d['exp']}",fg=FG)
            self.set_resources(self.team_gauges[i],d);self.set_sprite(self.team_sprites[i],'digimon',d['name'],42)
        state=self.live_state.get('state','idle');ps=self.live_state.get('party_status')
        key='party_candidate' if current else 'party_stale' if team else 'party_stabilizing' if state=='live_candidate' and ps=='stabilizing' else 'party_sample_unavailable' if state=='live_candidate' else 'party_wait_anchor'
        self.set_options(self.team_status,text=self.tr(key))

    def refresh_progress(self):
        if self.demo or not hasattr(self,'reader_progress'):return
        s=self.live_state;state=s.get('state','idle');phase=s.get('phase');total=s.get('total_bytes',0);done=s.get('processed_bytes',0)
        mode='determinate';value=0
        label=self.tr('reader_'+state);detail=''
        if state=='scanning' and phase:
            steps={'class_names':1,'class_references':2,'object_references':3};label=f"{self.tr('scan_phase')} {steps.get(phase,'?')}/3 · {self.tr('phase_'+phase)}"
            if total>0:
                pct=min(100,max(0,100*done/total));value=pct
                detail=f"{pct:.1f}% · {done/1024**2:,.0f}/{total/1024**2:,.0f} MiB · {s.get('elapsed_seconds',0):.0f} s"
                if s.get('complete') is True:detail+=' · '+self.tr('phase_done')
                elif s.get('complete') is False:detail+=' · '+self.tr('scan_interrupted')
            else:
                mode='indeterminate';detail=self.tr('scan_preparing')
        elif state=='validating':
            n=min(3,max(0,s.get('samples',0)));value=n/3*100;detail=self.tr('stable_samples')+f' {n}/3'
        elif state=='live_candidate':
            value=100;detail=self.tr('scan_finished')
        elif state in ('checking_build','connecting'):
            mode='indeterminate';detail=self.tr('scan_preparing')
        elif state in ('recovering','unavailable','disconnected'):
            detail=live.reader_build.unsupported_message(s) or (self.tr('scan_interrupted') if state=='disconnected' else self.tr('scan_not_ready'))
        bar=self.reader_progress
        if str(bar.cget('mode'))!=mode:
            bar.stop();bar.configure(mode=mode,value=0)
            if mode=='indeterminate':bar.start(80)
        if mode=='determinate' and float(bar.cget('value'))!=value:bar.configure(value=value)
        self.set_options(self.reader_status,text=label);self.set_options(self.reader_detail,text=detail)


    def db_summary(self):
        info=self.db.info(); return f"{self.tr('db')}: {info['files']} · {self.tr('db_ok')}\n" + (self.tr('raw_only') if info.get('normalized')!='yes' else f"{info['entities']} {self.tr('entries')} · {info['encounters']} {self.tr('links')}" + (' · '+self.tr('partial') if info.get('catalog_mode')=='native_partial' else ''))
    def toggle_demo(self): self.stop_reader(); self.demo=not self.demo; self.battle=False; self.log.event('demo_mode',enabled=self.demo); self.render()
    def toggle_battle(self): self.battle=not self.battle; self.log.event('demo_battle',active=self.battle); self.render()
    def settings(self):
        win=tk.Toplevel(self.root); win.title(window_title(self.tr('setup'))); win.geometry('730x650'); win.transient(self.root); win.grab_set(); win.columnconfigure(1,weight=1)
        nickname=tk.StringVar(value=self.cfg['nickname']); language=tk.StringVar(value=self.cfg['language']); game_lang=tk.StringVar(value=self.cfg['game_language']); game=tk.StringVar(value=self.cfg['game_dir']); extra=tk.StringVar(value=self.cfg['data_dir']); sprite_dir=tk.StringVar(value=self.cfg['sprite_dir']); auto=tk.BooleanVar(value=self.cfg['auto_update'])
        labels=[]
        def label(key,row):
            w=ttk.Label(win,text=t(key,language.get())); w.grid(row=row,column=0,sticky='w',padx=10,pady=8); labels.append((w,key))
        label('language',0); lang_combo=ttk.Combobox(win,textvariable=language,values=list(LANGUAGES),state='readonly'); lang_combo.grid(row=0,column=1,sticky='ew',padx=8)
        label('game_language',1); gl=ttk.Combobox(win,textvariable=game_lang,values=sorted(set(['unknown',*LANGUAGES,*native.LANG.values(),*self.db.languages()]))); gl.grid(row=1,column=1,sticky='ew',padx=8)
        label('nickname',2); ttk.Entry(win,textvariable=nickname).grid(row=2,column=1,sticky='ew',padx=8)
        hint=ttk.Label(win,text=self.tr('nickname_help'),wraplength=690); hint.grid(row=3,column=0,columnspan=3,sticky='w',padx=10,pady=4); labels.append((hint,'nickname_help'))
        for row,key,var in [(4,'client_folder',extra),(5,'advanced_exe',game)]:
            label(key,row); ttk.Entry(win,textvariable=var).grid(row=row,column=1,sticky='ew',padx=8); b=ttk.Button(win,text='…',width=4,command=lambda v=var: self.choose_folder(win,v)); b.grid(row=row,column=2,padx=8)
        hint=ttk.Label(win,text=self.tr('client_help'),wraplength=690); hint.grid(row=6,column=0,columnspan=3,sticky='w',padx=10,pady=4); labels.append((hint,'client_help'))
        # A new installation root invalidates the old explicit EXE path.
        extra.trace_add('write',lambda *_:game.set(''))
        a=ttk.Checkbutton(win,text=self.tr('auto'),variable=auto,style='TamersDesk.Switch.TCheckbutton'); a.grid(row=7,column=0,columnspan=3,sticky='w',padx=10,pady=8); labels.append((a,'auto'))
        p=ttk.Button(win,text=self.tr('sprite_database'),command=lambda:self.sprite_manager(win));p.grid(row=8,column=0,sticky='ew',padx=10,pady=8);labels.append((p,'sprite_database'))
        label('sprite_dir',9);ttk.Entry(win,textvariable=sprite_dir).grid(row=9,column=1,sticky='ew',padx=8);ttk.Button(win,text='…',width=4,command=lambda:self.choose_folder(win,sprite_dir)).grid(row=9,column=2,padx=8)
        hint=ttk.Label(win,text=self.tr('sprite_dir_help'),wraplength=690);hint.grid(row=10,column=0,columnspan=3,sticky='w',padx=10,pady=4);labels.append((hint,'sprite_dir_help'))
        api=ttk.Button(win,text=self.tr('digi_import'),command=lambda:self.import_digi_portraits(win));api.grid(row=8,column=1,columnspan=2,sticky='ew',padx=10,pady=8);labels.append((api,'digi_import'))
        def save(demo=False):
            if not valid_nickname(nickname.get()): messagebox.showerror(APP_NAME,t('nickname_invalid',language.get()),parent=win); return
            if not demo:
                if game.get().strip():
                    if not valid_setup_paths(game.get(),extra.get()):messagebox.showerror(APP_NAME,t('root_invalid',language.get()),parent=win);return
                else:
                    try:exe,client=beta_features.resolve_client(extra.get())
                    except (OSError,ValueError) as e:messagebox.showerror(APP_NAME,t(e.code if isinstance(e,SetupError) else 'client_folder_invalid',language.get()),parent=win);return
                    extra.set(client);game.set(exe)
            if not re.fullmatch(r'unknown|[a-z]{2,3}(?:-[A-Za-z0-9]{2,8})*',game_lang.get()): messagebox.showerror(APP_NAME,'Invalid language code',parent=win); return
            if self.updating: messagebox.showinfo(APP_NAME,self.tr('scan'),parent=win); return
            if sprite_dir.get().strip() and not Path(sprite_dir.get().strip()).is_dir():messagebox.showerror(APP_NAME,t('sprite_dir_invalid',language.get()),parent=win);return
            self.save_settings(dict(sprite_dir=sprite_dir.get().strip(),nickname=nickname.get().strip(),language=language.get(),game_language=game_lang.get(),game_dir=game.get(),data_dir=extra.get(),auto_update=auto.get(),configured=not demo),demo)
            win.destroy();self.render()
        save_b=ttk.Button(win,text=self.tr('save'),command=save); save_b.grid(row=11,column=1,sticky='ew',padx=8,pady=8); labels.append((save_b,'save'))
        demo_b=ttk.Button(win,text=self.tr('demo_without'),command=lambda:save(True)); demo_b.grid(row=12,column=0,columnspan=3,padx=10,pady=8,sticky='ew'); labels.append((demo_b,'demo_without'))
        def change(e):
            win.title(window_title(t('setup',language.get())))
            for w,key in labels: w.configure(text=t(key,language.get()))
        lang_combo.bind('<<ComboboxSelected>>',change)
    def import_digi_portraits(self,parent):
        if self.digi_job is not None:
            messagebox.showinfo(APP_NAME,self.tr('digi_running'),parent=parent);return
        if self.updating or not self.cfg['configured'] or self.demo:
            messagebox.showinfo(APP_NAME,self.tr('sprite_index_empty'),parent=parent);return
        try:
            fp=self.db.info().get('fingerprint');self.sprites.sync(self.cfg['data_dir'],fp,self.cfg['sprite_dir'])
            index={k:v for k,v in self.sprites.index.items() if k[0]=='digimon'};aliases=digi_api.targets(self.db,index)
        except (OSError,ValueError,sqlite3.Error):index={}
        if not index:
            messagebox.showinfo(APP_NAME,self.tr('sprite_index_empty'),parent=parent);return
        if not messagebox.askyesno(APP_NAME,self.tr('digi_consent'),parent=parent):return
        win=tk.Toplevel(parent);win.title(window_title(self.tr('digi_import')));win.geometry('480x210');win.transient(parent);win.grab_set()
        label=ttk.Label(win,text=self.tr('digi_catalogue'),wraplength=450);label.pack(fill='x',padx=12,pady=12)
        bar=ttk.Progressbar(win,mode='indeterminate');bar.pack(fill='x',padx=12,pady=6);bar.start(100)
        stop=threading.Event();self.digi_stop=stop
        button=ttk.Button(win,text=self.tr('digi_cancel'),command=stop.set);button.pack(pady=8)
        self.digi_status=(win,label,bar,button)
        def close_import():
            stop.set();win.destroy()
            if parent.winfo_exists():parent.grab_set()
        win.protocol('WM_DELETE_WINDOW',close_import)
        win.close_import=close_import
        def run():
            try:
                result=digi_api.import_portraits(self.home,index,aliases,stop,lambda **kw:self.events.put(('digi_progress',kw)))
                self.events.put(('digi_done',result))
            except Exception as e:self.events.put(('digi_done',{'error_type':type(e).__name__}))
        self.digi_job=threading.Thread(target=run,daemon=True);self.digi_job.start()
    def digi_event(self,kind,value):
        widgets=self.digi_status
        if widgets and widgets[0].winfo_exists():
            win,label,bar,button=widgets
            if kind=='digi_progress' and value.get('phase')=='images':
                bar.stop();bar.configure(mode='determinate',maximum=max(1,value['total']),value=value['processed'])
                label.configure(text=f"{value['processed']}/{value['total']} · {self.tr('digi_downloaded')}: {value['downloaded']} · {self.tr('digi_reused')}: {value['reused']} · {self.tr('digi_failed')}: {value['failed']}")
            elif kind=='digi_done':
                bar.stop();button.configure(text=self.tr('digi_close'),command=win.close_import)
                if 'error_type' in value:label.configure(text=self.tr('digi_error')+' ('+value['error_type']+')')
                else:label.configure(text=f"{self.tr('digi_finished')} · {self.tr('digi_downloaded')}: {value['downloaded']} · {self.tr('digi_reused')}: {value['reused']} · {self.tr('digi_failed')}: {value['failed']} · {self.tr('digi_unmatched')}: {value['unmatched']}")
        if kind=='digi_done':
            self.digi_job=None;self.digi_result=dict(value);self.log.event('digi_api_import',**value)
            self.sprites.external=digi_api.manifest(self.home)
            self.sprites.portrait_images.clear()
            self.sprites.registry.sync_external(self.sprites.external)

    def sprite_manager(self,parent):
        # Edit the currently saved installation only. No reader restart or game writes.
        try:
            root=self.cfg['data_dir'];fingerprint=self.db.info().get('fingerprint');self.sprites.sync(root,fingerprint,self.cfg['sprite_dir'])
            models=self.sprites.model_choices();atlases=self.sprites.atlas_choices()
        except (sqlite3.Error,OSError,ValueError,TypeError):models={};atlases=[]
        if not models or not atlases:
            messagebox.showinfo(APP_NAME,self.tr('sprite_index_empty'),parent=parent);return
        win=tk.Toplevel(parent);win.title(window_title(self.tr('sprite_database')));win.geometry('680x390');win.transient(parent);win.columnconfigure(0,weight=1);win.grab_set()
        choices={f'{model} — {names}':model for model,names in models.items()}
        model_var=tk.StringVar();atlas_var=tk.StringVar()
        ttk.Label(win,text=self.tr('sprite_assignment_help'),wraplength=640).grid(row=0,column=0,sticky='ew',padx=12,pady=8)
        ttk.Label(win,text=self.tr('sprite_model')).grid(row=1,column=0,sticky='w',padx=12)
        combo=ttk.Combobox(win,textvariable=model_var,values=list(choices),state='readonly');combo.grid(row=2,column=0,sticky='ew',padx=12,pady=4)
        ttk.Label(win,text=self.tr('sprite_atlas')).grid(row=3,column=0,sticky='w',padx=12)
        atlas_combo=ttk.Combobox(win,textvariable=atlas_var,values=atlases,state='readonly');atlas_combo.grid(row=4,column=0,sticky='ew',padx=12,pady=4)
        preview=tk.Label(win,bg=TRACK,fg=FG,text='◇');preview.grid(row=5,column=0,pady=6);preview.configure(width=16,height=5)
        status=ttk.Label(win,text='');status.grid(row=6,column=0,sticky='w',padx=12)
        def show_preview(*args):
            img=self.sprites.preview(root,atlas_var.get(),112);preview.image=img
            preview.configure(image=img or '',text='' if img else '◇',width=112 if img else 16,height=112 if img else 5)
        def select_model(*args):
            code=choices.get(model_var.get());value=self.sprites.manual.get(code,'')
            atlas_combo.configure(values=self.sprites.ordered_atlases(code));atlas_var.set(value);status.configure(text=value or self.tr('sprite_auto'));show_preview()
        def commit(remove=False):
            model=choices.get(model_var.get());manifest=None if remove else atlas_var.get()
            try:
                if not model or (not remove and (not manifest or not getattr(preview,'image',None))):raise ValueError('invalid selection')
                self.sprites.assign(root,model,manifest)
            except (OSError,ValueError,TypeError):messagebox.showerror(APP_NAME,self.tr('sprite_assignment_error'),parent=win);return
            self.render();select_model();status.configure(text=self.tr('sprite_assignment_saved'))
        actions=ttk.Frame(win);actions.grid(row=7,column=0,sticky='ew',padx=12,pady=6)
        ttk.Button(actions,text=self.tr('sprite_assign'),command=commit).pack(side='left')
        ttk.Button(actions,text=self.tr('sprite_reset'),command=lambda:commit(True)).pack(side='right')
        combo.bind('<<ComboboxSelected>>',select_model);atlas_combo.bind('<<ComboboxSelected>>',show_preview)
        # Open at the first currently missing model if possible.
        missing=set(self.sprites.missing_assets);start=next((k for k,v in choices.items() if v in missing),next(iter(choices)))
        model_var.set(start);select_model()
        def close():
            win.destroy()
            if parent.winfo_exists():parent.grab_set()
        win.protocol('WM_DELETE_WINDOW',close)

    def save_settings(self,changes,demo=False):
        previous=dict(self.cfg)
        changed_install=any(changes.get(k,previous.get(k))!=previous.get(k) for k in ('game_dir','data_dir','configured'))
        restart=changed_install or demo!=self.demo
        if restart:
            self.stop_reader();self.observation_seen.clear();self.last_scan=0;self.live_next=0;self.cached_start=False
        self.cfg.update({k:v for k,v in changes.items() if k!='always_on_top'});self.cfg.pop('always_on_top',None);atomic_json(self.home/'config.json',self.cfg);self.demo=demo
        self.db_status='';self.log.event('settings_saved',demo=demo,reader_restarted=restart,installation_changed=changed_install)
        if restart and not demo and self.cfg['auto_update']:self.update()

    @staticmethod
    def choose_folder(win,var):
        p=filedialog.askdirectory(title=window_title(self.tr('setup')),parent=win,initialdir=var.get() or None)
        if p: var.set(p)
    def update(self,force_full=True):
        if self.updating or not self.cfg['configured']: return
        self.updating=True; self.last_scan=time.monotonic();self.import_started=self.last_scan; self.db_status=self.tr('scan'); self.db_label.configure(text=self.db_status)
        game=Path(self.cfg['game_dir']); extra=Path(self.cfg['data_dir']) if self.cfg['data_dir'] else None
        self.cached_start=bool(not force_full and extra and beta_features.cached_start_allowed(self.db,game,extra))
        if 'first_import_started_s' not in self.startup_metrics:self.startup_metrics.update(first_import_started_s=round(self.last_scan-self.started_at,3),cached_parallel_start=self.cached_start)
        def run():
            try:
                def progress(n,total):
                    if n==total or n%50==0: self.events.put(('progress',(n,total)))
                self.events.put(('updated',self.db.update(game,extra,progress,force_full=force_full)))
            except Exception as e: self.events.put(('failed',{'error_type':type(e).__name__,'reason':e.code if isinstance(e,SetupError) else 'unexpected_import_error'}))
        threading.Thread(target=run,daemon=True).start()
    def tick(self):
        if self.closed:return
        if self.after_tick:
            try:self.root.after_cancel(self.after_tick)
            except tk.TclError:pass
            self.after_tick=None
        while True:
            try: kind,value=self.events.get_nowait()
            except queue.Empty: break
            if kind=='process':
                self.detecting=False
                game,value=value
                if game==self.cfg['game_dir']:self.apply_process(value)
            elif kind=='reader':
                generation,snapshot,emitted=value
                if generation==self.live_generation:self.apply_reader(snapshot,observed_at=emitted)
            elif kind in ('digi_progress','digi_done'):self.digi_event(kind,value)
            elif kind=='progress': self.db_label.configure(text=f'{self.tr("scan")} {value[0]}/{value[1]}')
            elif kind=='updated':
                self.startup_metrics.setdefault('first_import_finished_s',round(time.monotonic()-self.started_at,3));self.startup_metrics.setdefault('first_import_duration_s',round(time.monotonic()-self.import_started,3) if self.import_started is not None else None)
                self.cached_start=False;self.updating=False; self.db_status=self.db_summary()+(' · '+self.tr('index_reused') if value.get('cache_mode')=='installation_index' else ''); self.db_label.configure(text=self.db_status); self.log.event('database_update',**value)
                self.sprites.invalidate(rebuild=value.get('changed',False) or value.get('cache_mode')=='full_check')
                for frame in [*self.team_sprites,*([self.enemy_sprite] if self.cfg['battle_enabled'] and hasattr(self,'enemy_sprite') else [])]:
                    if hasattr(frame,'sprite_key'):del frame.sprite_key
                try:self.asset_fingerprint=self.db.info().get('fingerprint')
                except sqlite3.Error:self.asset_fingerprint=None
                if value.get('changed'):
                    self.stop_reader(); self.live_next=0
                self.refresh_live(force_area=bool(value.get('changed')))
            elif kind=='failed':
                self.startup_metrics.setdefault('first_import_error',value.get('reason'));self.cached_start=False;self.updating=False; self.db_status=self.tr('db_fail'); self.db_label.configure(text=self.db_status); self.log.event('database_update_failed',**value)
        n=time.monotonic()
        if (self.live_state.get('state')=='live_candidate' or self.live_state.get('battle_enemy') or self.live_state.get('display_map_id')) and n-self.live_at>=live.reader_build.SAMPLE_MAX_AGE:
            evidence={key:self.live_state[key] for key in live.reader_build.BUILD_REPORT_KEYS if key in self.live_state}
            self.apply_reader(dict(evidence,state='recovering',reason='sample_expired',profile=live.PROFILE))
        if n-self.last_detect>=3 and not self.detecting:
            self.last_detect=n; self.detecting=True
            game=self.cfg['game_dir']
            threading.Thread(target=lambda:self.events.put(('process',(game,detect_game(game)))),daemon=True).start()
        if self.cfg['auto_update'] and self.cfg['configured'] and not self.updating and n-self.last_scan>=120: self.update(force_full=False)
        self.ensure_reader(n)
        self.after_tick=self.root.after(250,self.tick)
    def apply_process(self,result):
        previous=self.last_process or {}
        if process_discovery.selected_identity(previous)!=process_discovery.selected_identity(result):
            self.stop_reader();self.live_next=0
        self.last_process=result;self.process=result['state']
        self.status.configure(text=self.tr('demo') if self.demo else self.tr(self.process))
        fields=('state','reason','pid','created','candidates','launchers','winerror')
        if any(previous.get(k)!=result.get(k) for k in fields):
            self.log.event('process_state',state=self.process,reason=result.get('reason'),pid=result.get('pid'),
                           candidates=len(result.get('candidates',[])),windows_session_id=result.get('session_id'))
            self.refresh_live()

    def runtime_report(self):
        info=self.last_process or {}
        sample=self.live_state
        reason=sample.get('reason')
        state=sample.get('state')
        connected=bool(self.cfg['configured'] and not self.demo and self.process=='detected' and state=='live_candidate' and sample.get('map_id')
                       and sample.get('validation')=='campo_root_crosscheck'
                       and 0<=time.monotonic()-self.live_at<live.reader_build.SAMPLE_MAX_AGE)
        components=sample.get('reader_components') or dict.fromkeys(live.reader_build.COMPONENTS,'untested')
        if reason in ('unsupported_assembly','unsupported_build'):compatibility='unsupported'
        elif reason=='catalog_build_mismatch':compatibility='catalog_build_mismatch'
        elif any(v in ('experimental','verified') for v in components.values()):compatibility='supported_profile'
        else:compatibility='unestablished'
        connection='connected' if connected else 'stale' if reason=='sample_expired' or state=='live_candidate' else state
        evidence={key:dict(item) for key,item in sample.get('reader_evidence',{}).items()}
        for item in evidence.values():
            if item['enabled'] and connection in ('stale','unavailable','disconnected'):
                status=live.reader_build.Status.STALE if connection=='stale' else live.reader_build.Status.UNAVAILABLE
                item['runtime_status']=status.value
        return dict(configured_installation=self.cfg['data_dir'] or None,
                    configured_client_folder=self.cfg['game_dir'] or None,
                    process_discovery=dict(info,state=self.process),
                    process_detected=self.process=='detected',connection_validated=connected,
                    reader_connection=connection,build_fingerprint=sample.get('build'),
                    build_compatibility=compatibility,reader_components=components,
                    reader_evidence=evidence,metadata_version=sample.get('metadata_version'),
                    last_successful_observation=self.last_successful_observation,
                    last_connection_attempt=self.last_connection_attempt,
                    unavailable_reason=reason or info.get('reason'))

    def stop_reader(self):
        if self.worker:
            self.worker.close();self.retired_workers.append(self.worker)
        self.worker=None; self.live_generation+=1;self.live_state={'state':'idle'};self.live_at=0;self.live_signature=None;self.reader_key=None;self.last_team=[]
    def apply_reader(self,snapshot,*,observed_at=None):
        now_tick=time.monotonic()
        if observed_at is not None and (snapshot.get('state')=='live_candidate' or snapshot.get('battle_enemy') or snapshot.get('display_map_id')):
            if not 0<=now_tick-observed_at<live.reader_build.SAMPLE_MAX_AGE:return
        snapshot=live.reader_build.filter_observations(snapshot)
        if not self.cfg['battle_enabled'] or snapshot.get('battle_revision',self.battle_revision)!=self.battle_revision:snapshot=self.without_battle(snapshot)
        self.live_at=now_tick if observed_at is None else observed_at;self.live_state=snapshot
        if snapshot.get('state')=='live_candidate':
            if snapshot.get('map_id'):self.startup_metrics.setdefault('first_map_s',round(self.live_at-self.started_at,3))
            if snapshot.get('party'):self.startup_metrics.setdefault('first_team_s',round(self.live_at-self.started_at,3))
            if snapshot.get('map_id') and snapshot.get('validation')=='campo_root_crosscheck':
                self.last_successful_observation=now()
        if not live.reader_build.permits(snapshot,'live_team_tracker') or snapshot.get('state') in ('idle','checking_build','disconnected','unavailable') or snapshot.get('reason') in ('ambiguous_objects','save_binding_changed'):self.last_team=[]
        elif snapshot.get('state')=='live_candidate' and snapshot.get('party'):self.last_team=snapshot['party']
        new_observation=False
        key=observations.sample_key(snapshot) if not self.demo and not self.updating else None
        if key is not None and key not in self.observation_seen:
            try:
                # Build check prevents a stale sample from contaminating the new installation.
                if self.db.info().get('game_build')==key[0]:
                    new_observation=self.db.record_observation(key)
                    self.observation_seen.add(key)
                    if new_observation:self.log.event('encounter_observed',map_id=key[1],build=key[0])
            except (OSError,sqlite3.Error,ValueError) as e:
                if not self.observation_error:self.log.event('observation_write_failed',error_type=type(e).__name__);self.observation_error=True
        # Progress and heartbeats are not logged repeatedly; map transitions and failures are.
        signature=tuple(snapshot.get(k) for k in ('state','phase','map_id','reason','build','scan_summary','class_cache_reused','class_slots_reused','name_cache_reused','object_candidates','party_status','party_count','class_slots_saved','session_binding_reused','session_binding_saved','partial_profile','battle_state','battle_reason','battle_requests','battle_controllers','battle_classes','battle_class_names','battle_scan_complete','battle_anchor_wait','battle_profile_reused','battle_session_reused','battle_profile_saved','battle_session_saved','battle_discovery_source','battle_target_hits','battle_target_scope','battle_target_wide_runs','battle_hint_to_candidate_seconds','battle_validation_seconds','battle_full_passes','battle_observer_state','battle_observer_hints','battle_hint_pending','battle_search_trigger','battle_scan_starts','battle_map_profile','battle_map_match','battle_map_search_runs','battle_map_search_hits','battle_direct_revision','encounter_method_hint','player_position_status','observation_map_valid','recovery_scope'))+(str(snapshot.get('personal_probe')),str(snapshot.get('card_probe')),str(snapshot.get('personal_report')),str(snapshot.get('battle_rejections')), (snapshot.get('battle_evidence') or [{}])[-1].get('time'))
        if signature!=self.live_signature:
            self.live_signature=signature
            safe={k:v for k,v in snapshot.items() if k not in ('party','battle_enemy','personal_bits','card_collection','personal_data','player_position')}
            record=dict(safe,time=now());self.live_history=(self.live_history+[record])[-100:]
            self.log.event('reader_state',**safe)
        self.refresh_live(force_area=new_observation)
    def ensure_reader(self,n):
        if self.demo or not self.cfg['configured'] or self.process!='detected' or not self.last_process or (self.updating and not self.cached_start):return
        self.retired_workers=[w for w in self.retired_workers if w.thread.is_alive()]
        if self.retired_workers:return
        if self.worker and self.worker.thread.is_alive():return
        if n<self.live_next:return
        self.live_next=n+15
        try:
            if (self.worker and self.worker.rejected_stamp is not None
                    and self.worker.pid==self.last_process['pid']
                    and self.worker.game==Path(self.cfg['game_dir'])
                    and self.worker.rejected_stamp==live.stamps(self.worker.game)):
                return
            info=self.db.info();known=live.catalog_stages(self.db)
            self.live_generation+=1;generation=self.live_generation
            from .map_battle import profile_for
            db=self.db;build=info.get('game_build')
            self.last_connection_attempt=now()
            self.worker=live.LiveWorker(self.last_process['pid'],self.cfg['game_dir'],known,build,lambda snap:self.events.put(('reader',(generation,snap,time.monotonic()))),profile_path=self.home/'reader_class_slots.json',battle_enabled=self.cfg['battle_enabled'],battle_revision=self.battle_revision,map_profile_provider=lambda stage:profile_for(db,build,stage),expected_creation=self.last_process.get('created'))
            self.startup_metrics.setdefault('first_reader_started_s',round(time.monotonic()-self.started_at,3))
            self.worker.start()
        except (OSError,ValueError,sqlite3.Error) as e:self.apply_reader(dict(state='unavailable',reason=type(e).__name__,profile=live.PROFILE))
    def candidate_details(self,candidate):
        win=tk.Toplevel(self.root);win.title(window_title(candidate['name']));win.geometry('480x420');ttk.Label(win,text=self.tr('candidate_note'),wraplength=440).pack(padx=10,pady=10)
        content=tk.Text(win,wrap='word');content.pack(fill='both',expand=True,padx=10,pady=8)
        lang='pt-BR' if self.cfg['language']=='pt' else self.cfg['language']
        content.insert('end',knowledge.render_candidate(knowledge.named_links(self.db,candidate,lang),self.tr));content.configure(state='disabled')
    def report(self,entry,requested_language=None):
        kind,id,name,resolved,fp=entry
        suggestion=simpledialog.askstring(window_title(self.tr('report')),f'{resolved} · {id}\n{name}\n\n{self.tr("suggestion")}',parent=self.root)
        if not suggestion or not suggestion.strip():return
        report=translation_report(kind,id,'name',name,suggestion.strip(),requested_language or self.cfg['language'],resolved,self.cfg['game_language'],fp,app_lang=self.cfg['language'],nickname=self.cfg['nickname'] or None); self.reports.append(report); atomic_json(self.home/'translation_reports.json',self.reports); self.log.event('translation_report_saved',entity_id=id,entity_type=kind,resolved_language=resolved,correction_scope=report['correction_scope'],demo=fp=='demo'); messagebox.showinfo(APP_NAME,self.tr('saved'),parent=self.root)
    def browse_catalog(self):
        win=tk.Toplevel(self.root); win.title(window_title(self.tr('catalog'))); win.geometry('760x620'); ttk.Label(win,text=self.tr('static'),wraplength=730).pack(pady=5)
        ttk.Label(win,text=self.tr('native_note'),wraplength=730).pack(padx=10,pady=4)
        kinds=self.db.kinds(); report=self.db.native_report()
        build=self.db.info().get('game_build','')
        if self.db.combined_observed(build):kinds=[*kinds,'observed_encounters']
        ttk.Label(win,text=f"{len(report['sources'])} {self.tr('sources')} · {report['translations']} {self.tr('translations')}").pack()
        self.button(win,self.tr('inspect_sources'),self.inspect_sources)
        if not kinds: ttk.Label(win,text=self.tr('raw_only'),wraplength=650).pack(pady=20); return
        controls=ttk.Frame(win); controls.pack(fill='x',padx=10,pady=5)
        category=tk.StringVar(value=kinds[0]); search=tk.StringVar(); lang=tk.StringVar(value='pt-BR' if self.cfg['language']=='pt' else self.cfg['language'])
        ttk.Combobox(controls,textvariable=category,values=kinds,state='readonly',width=22).pack(side='left')
        ttk.Combobox(controls,textvariable=lang,values=sorted(set([*native.LANG.values(),*self.db.languages(),lang.get()])),state='readonly',width=12).pack(side='left',padx=4)
        ttk.Label(controls,text=self.tr('search')).pack(side='left',padx=4); ttk.Entry(controls,textvariable=search).pack(side='left',fill='x',expand=True)
        top=ttk.Frame(win); top.pack(fill='both',expand=True,padx=10,pady=4)
        tree=ttk.Treeview(top,columns=('name','id','lang'),show='headings',height=10)
        for col,key,w in [('name','name',220),('id','source_id',320),('lang','language',75)]:tree.heading(col,text=self.tr(key));tree.column(col,width=w)
        sb=ttk.Scrollbar(top,command=tree.yview);tree.configure(yscrollcommand=sb.set);sb.pack(side='right',fill='y');tree.pack(side='left',fill='both',expand=True)
        detail=tk.Text(win,height=13,wrap='word');detail.pack(fill='both',expand=True,padx=10,pady=4);detail.configure(state='disabled')
        selected={}; current=[]
        def fill(*_):
            selected.clear();tree.delete(*tree.get_children());current.clear(); report_btn.configure(state='disabled')
            kind=category.get(); q=search.get().casefold(); language=lang.get()
            if kind=='observed_encounters':
                for g in observations.level_groups(self.db.combined_observed(self.db.info().get('game_build',''))):
                    identifier=f"{g['stage']} · {g['species_id']}"
                    name=g['name']+' · Lv. '+knowledge.level_span(g['levels'])
                    if q and q not in (' '.join(g['names'])+' '+identifier).casefold():continue
                    if len(current)>=3000:break
                    current.append((kind,identifier,name,'unknown',g));tree.insert('','end',iid=str(len(current)-1),values=(name,identifier,'—'))
                detail.configure(state='normal');detail.delete('1.0','end');detail.insert('end',self.tr('observed_note')+'\n'+self.tr('level_range_note'));detail.configure(state='disabled');return
            with self.db.connect() as db, connection(self.db.user_path) as user:
                rows=db.execute('SELECT id,payload FROM entities WHERE kind=? ORDER BY id',(kind,)).fetchall()
                tx={(i,l):v for i,l,v in db.execute("SELECT id,language,value FROM translations WHERE kind=? AND field='name'",(kind,))}
                tx.update({(i,l):v for i,l,v in user.execute("SELECT id,language,value FROM corrections WHERE kind=? AND field='name'",(kind,))})
            for id,payload in rows:
                data=json.loads(payload); name=id; resolved='unknown'
                for l in dict.fromkeys((language, 'pt-BR' if language=='pt' else language.split('-')[0], 'en')):
                    if (id,l) in tx:name=tx[id,l];resolved=l;break
                if resolved=='unknown' and isinstance(data.get('raw'),dict) and isinstance(data['raw'].get('nombre'),str):name=data['raw']['nombre']
                if q and q not in (name+' '+id).casefold():continue
                if len(current)>=3000:break
                current.append((kind,id,name,resolved,data)); tree.insert('','end',iid=str(len(current)-1),values=(name if name!=id else '—',id,resolved))
            detail.configure(state='normal');detail.delete('1.0','end');detail.insert('end',f"{len(current)} {self.tr('entries')} (max. 3000)");detail.configure(state='disabled')
        def choose(*_):
            selection=tree.selection(); selected.clear();report_btn.configure(state='disabled')
            if not selection:return
            kind,id,name,resolved,data=current[int(selection[0])];fp=self.db.info().get('fingerprint','')
            if kind=='map' and self.db.info().get('catalog_mode')=='explicit':data=dict(data,encounters=self.db.enemies(id))
            if kind=='encounter_map':
                candidates=[]
                for enemy_id in data.get('candidate_enemy_definitions',[]):
                    enemy=self.db.entity('enemy',enemy_id) or {}; enemy_name,enemy_lang=self.db.name('enemy',enemy_id,lang.get())
                    if enemy_lang=='unknown':enemy_name=enemy.get('raw',{}).get('nombre',enemy_id)
                    candidates.append({'definition':enemy_id,'name':enemy_name,'name_language':enemy_lang,'static_details':enemy.get('enemy_details',{}),'knowledge':knowledge.map_candidate(self.db,id,enemy_id,lang.get(),row=data)})
                build=self.db.info().get('game_build','')
                merged,unmatched,groups=knowledge.merge_area_levels(self.db,id,build,[dict(c,id=c['definition']) for c in candidates])
                data=dict(data,candidate_enemies=merged,observed_only=unmatched,observed_level_groups=groups,locally_observed=self.db.observed(build,id))
            elif kind in ('enemy','digimon') and data.get('handbook'):
                data=knowledge.named_links(self.db,data,lang.get())
            if kind=='enemy':
                data=dict(data,encounter_level_ranges=knowledge.enemy_map_ranges(self.db,id,self.db.info().get('game_build','')))
            detail.configure(state='normal');detail.delete('1.0','end');detail.insert('end',json.dumps(data,ensure_ascii=False,indent=2));detail.configure(state='disabled')
            if resolved!='unknown':selected['entry']=(kind,id,name,resolved,fp);report_btn.configure(state='normal')
        def report_current():
            if 'entry' in selected:self.report(selected['entry'],requested_language=lang.get())
        report_btn=self.button(win,self.tr('report'),report_current); report_btn.configure(state='disabled')
        tree.bind('<<TreeviewSelect>>',choose)
        for var in (category,search,lang):var.trace_add('write',fill)
        fill()
    def inspect_sources(self):
        win=tk.Toplevel(self.root);win.title(window_title(self.tr('inspect_sources')));win.geometry('760x580')
        ttk.Label(win,text=self.tr('source_note'),wraplength=730).pack(pady=5)
        rows=self.db.native_report()['sources']; paths=[r['file'] for r in rows]
        if not paths:ttk.Label(win,text=self.tr('empty')).pack();return
        selector=ttk.Combobox(win,values=paths,state='readonly');selector.pack(fill='x',padx=10)
        info=ttk.Label(win);info.pack(fill='x',padx=10,pady=4)
        frame=ttk.Frame(win);frame.pack(fill='both',expand=True,padx=10,pady=5)
        content=tk.Text(frame,wrap='word');bar=ttk.Scrollbar(frame,command=content.yview);content.configure(yscrollcommand=bar.set);bar.pack(side='right',fill='y');content.pack(side='left',fill='both',expand=True)
        def show(*_):
            i=selector.current()
            if i<0:return
            row=rows[i];data=self.db.source_preview(row['file']);content.configure(state='normal');content.delete('1.0','end');content.insert('end',data['text'] if data else '—');content.configure(state='disabled');info.configure(text=f"{row['status']} · {row['records']} {self.tr('entries')}"+(' · '+self.tr('truncated') if data and data['truncated'] else ''))
        selector.bind('<<ComboboxSelected>>',show);selector.current(0);show()
    def diagnostics(self, include_observed_default=True, include_system_default=True, extra_report=None, activity_report=None):
        win=tk.Toplevel(self.root)
        win.title(window_title(self.tr('diagnostics')))
        win.geometry('760x640')
        win.columnconfigure(0,weight=1)
        win.rowconfigure(6,weight=1)
        heading=ttk.Label(win,text=self.tr('description'),wraplength=690)
        heading.grid(row=0,column=0,columnspan=2,sticky='ew',padx=10,pady=(8,4))
        desc=tk.Text(win,height=4,wrap='word')
        desc.grid(row=1,column=0,columnspan=2,sticky='ew',padx=10,pady=(0,6))
        snapshot={}
        include_schema=tk.BooleanVar(master=win,value=True)
        include_observed=tk.BooleanVar(master=win,value=include_observed_default)
        include_system=tk.BooleanVar(master=win,value=include_system_default)
        include_activity=tk.BooleanVar(master=win,value=False)
        system_label={'de':'Systemübersicht beilegen','en':'Include system summary','es':'Incluir resumen del sistema','pt':'Incluir resumo do sistema'}.get(self.cfg['language'],'Include system summary')
        activity_label={'de':'Aktivitätstestberichte beilegen','en':'Include activity test reports','es':'Incluir informes de pruebas de actividad','pt':'Incluir relatórios de testes de atividade'}.get(self.cfg['language'],'Include activity test reports')
        options=[(self.tr('include_schema'),include_schema),(self.tr('include_observed'),include_observed),(system_label,include_system)]
        if activity_report is not None: options.append((activity_label,include_activity))
        for row,(label,var) in enumerate(options,2):
            ttk.Checkbutton(win,text=label,variable=var,style='TamersDesk.Switch.TCheckbutton').grid(row=row,column=0,columnspan=2,sticky='w',padx=10,pady=1)
        preview=tk.Text(win,wrap='none',height=5,width=1,state='disabled')
        vertical=ttk.Scrollbar(win,orient='vertical',command=preview.yview)
        horizontal=ttk.Scrollbar(win,orient='horizontal',command=preview.xview)
        preview.configure(yscrollcommand=vertical.set,xscrollcommand=horizontal.set)
        preview.grid(row=6,column=0,sticky='nsew',padx=(10,0),pady=(6,0))
        vertical.grid(row=6,column=1,sticky='ns',padx=(0,10),pady=(6,0))
        horizontal.grid(row=7,column=0,sticky='ew',padx=(10,0))
        def resize_heading(event):
            if event.widget is win:
                heading.configure(wraplength=max(200,event.width-24))
        win.bind('<Configure>',resize_heading,add='+')
        def prepare():
            if not valid_nickname(self.cfg['nickname']): messagebox.showerror(APP_NAME,self.tr('nickname_invalid'),parent=win); return
            desc.edit_modified(False); snapshot.clear(); snapshot.update(self.log.package(dict(database=self.db.info(),process_state=self.process,reader_state=self.live_state.get('state','idle'),demo=self.demo,battle_enabled=self.cfg['battle_enabled'],ui_refresh=dict(self.ui_counts),sprite_view={'team_images':sum(bool(getattr(f.image_label,'image',None)) for f in self.team_sprites),'enemy_image':bool(self.cfg['battle_enabled'] and hasattr(self,'enemy_sprite') and getattr(self.enemy_sprite.image_label,'image',None))}),desc.get('1.0','end-1c'),self.reports));
            snapshot['reader_report.json']=dump(dict(profile=live.PROFILE,latest={k:v for k,v in self.live_state.items() if k not in ('party','battle_enemy','personal_bits','card_collection','personal_data','player_position')},history=self.live_history,battle_reader='experimental_passive_counter_observer',party_reader='experimental'))
            snapshot['runtime_report.json']=dump(self.runtime_report())
            snapshot['diagnostic_summary.json']=dump(beta_features.summary(snapshot,self.log.session_id,self.startup_metrics))
            if include_observed.get():
                snapshot['observed_encounters.json']=dump(self.db.observation_export())
                build=self.db.info().get('game_build','')
                snapshot['encounter_annotations.json']=dump(dict(build=build,rows=beta_features.annotations(self.db,build),evidence='user_annotation'))
                snapshot['map_name_annotations.json']=dump(dict(build=build,rows=beta_features.map_names(self.db,build),evidence='user_annotation'))
            if include_schema.get():
                try:snapshot['sprite_report.json']=dump(asset_report(self.cfg['data_dir'],self.db,self.sprites,[getattr(f,'sprite_status','no_sample') for f in self.team_sprites],getattr(getattr(self,'enemy_sprite',None),'sprite_status','no_sample') if self.cfg['battle_enabled'] else 'disabled',bool(self.cfg['sprite_dir'])))
                except (OSError,ValueError,TypeError,sqlite3.Error):snapshot['sprite_report.json']=dump({'status':'inventory_unavailable'})
                snapshot['data_schema.json']=dump(self.db.schema_summary()); snapshot['native_import_report.json']=dump(self.db.native_report())
                try:snapshot['encounter_source_report.json']=dump(beta_features.source_evidence(self.db))
                except (sqlite3.Error,ValueError,TypeError):snapshot['encounter_source_report.json']=dump({'status':'unavailable'})
            if include_system.get() and extra_report is not None:snapshot['desk_integration_report.json']=dump(extra_report())
            if activity_report is not None and include_activity.get():snapshot['activity_tests.json']=dump(activity_report())
            if not include_system.get():snapshot.pop('system_info.json',None)
            preview.configure(state='normal'); preview.delete('1.0','end')
            for name,content in snapshot.items(): preview.insert('end',f'\n--- {name} ---\n{content}\n')
            preview.configure(state='disabled'); export.configure(state='normal')
        def save():
            p=filedialog.asksaveasfilename(title=window_title(self.tr('diagnostics')),parent=win,defaultextension='.zip',filetypes=[('ZIP','*.zip')],initialfile=diagnostic_filename(self.cfg['nickname']))
            if p: self.log.export(Path(p),snapshot); messagebox.showinfo(APP_NAME,self.tr('saved'),parent=win)
        # Fixed footer: only the preview row expands or contracts.
        footer=ttk.Frame(win)
        footer.grid(row=8,column=0,columnspan=2,sticky='ew',padx=10,pady=(8,10))
        footer.columnconfigure((0,1),weight=1,uniform='diagnostic_actions')
        preview_button=ttk.Button(footer,text=self.tr('preview'),command=prepare,style='TamersDesk.TButton')
        preview_button.grid(row=0,column=0,sticky='ew',padx=(0,4))
        export=ttk.Button(footer,text=self.tr('export'),command=save,style='TamersDesk.TButton',state='disabled')
        export.grid(row=0,column=1,sticky='ew',padx=(4,0))
        win.update_idletasks()
        # Reserve enough space for labels, toggles, scrollbars and footer at the current DPI.
        win.minsize(max(560,win.winfo_reqwidth()),max(350,win.winfo_reqheight()))
        def invalidate_preview(*_):
            snapshot.clear(); preview.configure(state='normal'); preview.delete('1.0','end'); preview.configure(state='disabled'); export.configure(state='disabled')
        include_activity.trace_add('write',invalidate_preview);include_schema.trace_add('write',invalidate_preview);include_observed.trace_add('write',invalidate_preview);include_system.trace_add('write',invalidate_preview)
        desc.bind('<<Modified>>',lambda _event: (invalidate_preview(),desc.edit_modified(False)) if desc.edit_modified() else None)


def main():
    root=tk.Tk(); App(root,data_home()); root.mainloop()

if __name__=='__main__': main()
