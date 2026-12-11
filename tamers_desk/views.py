from __future__ import annotations
import tkinter as tk
from tkinter import ttk, messagebox, filedialog, simpledialog
from datetime import date
import calendar
import time
from companion import window_title
from companion.field_sprites import ACTIONS,DIRECTIONS
from .backend import visible_quests, booster_matches

BG='#0B0A17'; PANEL='#110F27'; BORDER='#3A3560'; MINT='#5CF2C8'; GOLD='#FFCF75'; MUTED='#B9B4D6'; TEXT='#F5F5FC'; BLUE='#699BE8'

def label(parent,text='',color=TEXT,size=10,bold=False,**kw):
    return tk.Label(parent,text=text,bg=BG,fg=color,font=('Segoe UI',size,'bold' if bold else 'normal'),**kw)
def frame(parent): return ttk.Frame(parent)
def button(parent,text,command): return ttk.Button(parent,text=text,command=command)
def heading(parent,text): label(parent,text,MINT,12,True).pack(anchor='w',pady=(6,4))
def info(parent,text): label(parent,text,MUTED,10,wraplength=470,justify='left').pack(anchor='w',pady=3)
def line(parent): ttk.Separator(parent).pack(fill='x',pady=8)
def combo(parent,values,var,callback=None):
    w=ttk.Combobox(parent,values=values,textvariable=var,state='readonly',width=19)
    if callback: w.bind('<<ComboboxSelected>>',lambda _:callback())
    return w

def table(parent,cols,rows,callback=None,height=8):
    wrap=frame(parent); wrap.pack(fill='both',expand=True,pady=4)
    tree=ttk.Treeview(wrap,columns=[str(i) for i in range(len(cols))],show='headings',height=height,selectmode='browse')
    for i,c in enumerate(cols): tree.heading(str(i),text=c); tree.column(str(i),width=100,minwidth=38,stretch=True)
    scroll=ttk.Scrollbar(wrap,orient='vertical',command=tree.yview); tree.configure(yscrollcommand=scroll.set)
    tree.pack(side='left',fill='both',expand=True); scroll.pack(side='right',fill='y')
    for key,vals in rows: tree.insert('', 'end',iid=str(key),values=vals)
    if callback: tree.bind('<<TreeviewSelect>>',lambda _:callback(tree.selection()[0]) if tree.selection() else None)
    return tree

def tabs(parent,names,current,change):
    bar=frame(parent); bar.pack(fill='x',pady=(3,8))
    for n in names: ttk.Button(bar,text=n,style='Active.TButton' if n==current else 'TButton',command=lambda x=n:change(x)).pack(side='left',fill='x',expand=True,padx=1)

def search(parent,var,callback):
    row=frame(parent); row.pack(fill='x',pady=3); label(row,'Search',MUTED).pack(side='left',padx=(0,8)); e=ttk.Entry(row,textvariable=var); e.pack(side='left',fill='x',expand=True); e.bind('<KeyRelease>',lambda _:callback()); return e

def detail(parent,title,body):
    heading(parent,title); t=tk.Text(parent,height=6,bg=PANEL,fg=TEXT,insertbackground=TEXT,wrap='word',relief='flat',padx=8,pady=8,font=('Segoe UI',10)); t.insert('1.0',body or 'No data available.'); t.configure(state='disabled'); t.pack(fill='both',expand=True,pady=4); return t

def replace_text(t,body): t.configure(state='normal'); t.delete('1.0','end'); t.insert('1.0',body or 'No data available.'); t.configure(state='disabled')
def format_value(v):
    if v is None or v==[] or v=={}: return 'Not available'
    if isinstance(v,dict): return '\n'.join(f'{k}: {format_value(x)}' for k,x in v.items())
    if isinstance(v,list): return '\n'.join(format_value(x) for x in v)
    return str(v)

class View:
    def __init__(self,app,window,key):
        self.app=app; self.window=window; self.key=key; self.state=app.state.data; self.tab=''; self.sub='All'; self.query=tk.StringVar(window); self.filter=tk.StringVar(window); self.selected=None; self.dev=False; self.saved=False; self.date=date.today().isoformat(); self.map_zoom=1.; self.pan=[0,0]; self.map_canvas=None; self.details=True; self.map_names=True; self.map_paths=True; self.map_position=True; self.map_layers={k:True for k in ('NPC','Boss','Tree','Fishing','Exit','Travel')}; self.only_owned=False; self.only_matches=True; self.only_team=False; self.missing=False; self.sort='Game order'; self.fav_only=False
        self.body=frame(window); self.body.pack(fill='both',expand=True,padx=12,pady=10)
        self.render()
    @property
    def data(self): return self.app.snapshot
    def rows(self,key): return self.data.get(key,[]) or []
    def redraw(self): self.render()
    def switch(self,t): self.tab=t; self.sub='All'; self.selected=None; self.query.set(''); self.render()
    def mode_text(self):
        if self.data.get('mode') in ('log','log_history') and (self.key in ('World Map','Team Zone','Inventory') or self.key.startswith('Team:')):
            if self.key=='World Map' and self.data.get('local_log',{}).get('fields',{}).get('map',{}).get('status')=='historical':return 'LOG HISTORY · Last recorded map, not live'
            if self.key=='Inventory' and self.data.get('local_log',{}).get('bits_status') in ('historical','awaiting_report'):return 'LOCAL LOG · Previous Bits report; awaiting update'
            if (self.key=='Team Zone' or self.key.startswith('Team:')) and self.data.get('local_log',{}).get('team_status') in ('awaiting_report','historical'):
                return 'LOCAL LOG · Previous team report; awaiting update'
            return 'LOG HISTORY · Last recorded, not live' if self.data['mode']=='log_history' else 'LOCAL LOG · Last reported, not continuous'
        if self.data.get('integration')=='rc10_single_owner':
            if self.key=='Inventory' and self.data.get('inventory',{}).get('catalog_ready'):return 'EXPERIMENTAL LIVE INVENTORY' if self.data['inventory'].get('ownership_candidate') else 'INVENTORY · Ownership unknown'
            if self.key=='Inventory' and self.data.get('inventory',{}).get('bits') is not None:return 'EXPERIMENTAL BIT · Catalog pending'
            if self.key=='Deckbox' and self.data.get('cards'):return 'EXPERIMENTAL LIVE COLLECTION' if self.data.get('card_collection',{}).get('status')=='stable_candidate' else 'LOCAL CARD CATALOG · Collection unknown'
            if self.key=='Quest Journal':return 'EXPERIMENTAL LIVE QUEST FLAGS + LOCAL JOURNAL' if self.data.get('quest_live_candidate') else 'LOCAL JOURNAL · Manually recorded quests only'
            if self.key=='Activity Calendar' and self.data.get('activity_catalog_ready'):return 'LOCAL ACTIVITY CATALOG · Experimental personal tracker'
            if self.key in ('Rankings','News & Updates','Activity Calendar','Inventory','Deckbox'):return 'NOT CONNECTED · No live provider'
            if self.key=='Digipedia':return 'LOCAL CATALOG · Digi-API portraits'
        return {'demo':'DEMO DATA · No game access','offline':'OFFLINE · No live data','log':'LOCAL LOG · Event reports','log_history':'LOG HISTORY · Not live'}.get(self.data.get('mode'),'LIVE DATA')
    def refresh(self):
        if self.key=='Activity Calendar' and hasattr(self,'activity_status_label') and self.activity_status_label.winfo_exists() and self.activity_rows_signature==self.rows('activities'):
            self.update_activity_status();return
        if self.key=='World Map' and getattr(self,'live_map_canvas',None) is not None and self.live_map_canvas.winfo_exists():
            d=self.data.get('map',{});signature={k:v for k,v in d.items() if k not in ('position','reported_position')}
            if signature==getattr(self,'live_map_signature',None):
                self.mode_banner.configure(text=self.mode_text());self.draw_live_position();return
        if self.key=='Inventory' and hasattr(self,'bits_label') and self.bits_label.winfo_exists():
            inv=self.data.get('inventory',{}) or {}
            if (inv.get('items'),inv.get('rules'),inv.get('catalog_ready'),inv.get('bag'),inv.get('ownership_candidate'),inv.get('last_item_use'),inv.get('equipment_reports'))==self.inventory_static:
                self.bits_label.configure(text=f"BITS   {inv['bits'] if inv.get('bits') is not None else '—'}")
                self.mode_banner.configure(text=self.mode_text());return
        if self.key.startswith('Team:') and hasattr(self,'team_widgets') and self.team_widgets:
            self.mode_banner.configure(text=self.mode_text(),fg=MINT if self.data.get('mode')=='live' else GOLD)
            self.update_team_member();return
        self.render()
    def persist(self): self.app.state.save()
    def render(self):
        self.team_widgets=None;self.team_zone_sprites={}
        for w in self.body.winfo_children(): w.destroy()
        p=self.body
        title=self.key if not self.key.startswith('Team:') else 'TEAM MEMBER'
        label(p,title.upper(),MINT,17,True).pack(anchor='w')
        self.mode_banner=label(p,self.mode_text(),GOLD if self.data.get('mode')!='live' else MINT,9);self.mode_banner.pack(anchor='w',pady=(0,6))
        line(p)
        if self.data.get('integration')=='rc10_single_owner' and (self.key in ('Rankings','News & Updates') or self.key=='Activity Calendar' and not self.data.get('activity_catalog_ready') or self.key=='Inventory' and not self.data.get('inventory',{}).get('catalog_ready') and self.data.get('inventory',{}).get('bits') is None):
            info(p,'This module has a prototype layout but no verified live data source yet. Run --demo to inspect its example interface.');return
        fn={'Rankings':self.rankings,'News & Updates':self.news,'Activity Calendar':self.activities,'Digipedia':self.digipedia,'Inventory':self.inventory,'Quest Journal':self.quests,'World Map':self.world_map,'Deckbox':self.deckbox,'Tools & Diagnostics':self.tools,'Settings':self.settings,'Team Zone':self.team}.get(self.key,self.team_member)
        fn(p)
    def search_rows(self,rows,field='name'): return [r for r in rows if self.query.get().casefold() in str(r.get(field,'')).casefold()]
    def filtered_table(self,p,rows,cols,values,select,field='name',height=8,row_icon=None):
        s=frame(p); s.pack(fill='x'); label(s,'Search',MUTED).pack(side='left',padx=(0,8)); e=ttk.Entry(s,textvariable=self.query); e.pack(side='left',fill='x',expand=True)
        tree=table(p,cols,[(r['id'],values(r)) for r in self.search_rows(rows,field)],select,height)
        if row_icon is not None:
            tree.configure(show='tree headings')
            tree.heading('#0',text='Done');tree.column('#0',width=48,minwidth=48,stretch=False,anchor='center')
            tree.row_icons=[row_icon(r) for r in rows]
            for r in self.search_rows(rows,field):
                image=row_icon(r)
                if image:tree.item(str(r['id']),image=image)
        def update(*_):
            tree.delete(*tree.get_children())
            for r in self.search_rows(rows,field):
                image=row_icon(r) if row_icon is not None else None
                tree.insert('','end',iid=str(r['id']),values=values(r),image=image or '')
        if row_icon is not None:
            # Wishlist also responds to paste/programmatic changes without relying on focus.
            trace=self.query.trace_add('write',update)
            e.bind('<Destroy>',lambda event:self.query.trace_remove('write',trace) if event.widget is e else None,add='+')
        else:e.bind('<KeyRelease>',update)
        return tree
    def rankings(self,p):
        if not self.tab: self.tab='Digimon Level'
        if self.sub=='All': self.sub='All Time'
        var=tk.StringVar(value=self.tab); period=tk.StringVar(value=self.sub)
        row=frame(p); row.pack(fill='x'); combo(row,['Digimon Level','Story','Bosses & Leaders','Duels','Collection','Hours Played','Clans'],var,lambda:self._rank(var,period)).pack(side='left',fill='x',expand=True); combo(row,['All Time','Weekly'],period,lambda:self._rank(var,period)).pack(side='right')
        rows=[dict(r,id=str(i)) for i,r in enumerate(self.rows('rankings')) if r.get('category')==self.tab and r.get('period')==self.sub]
        rows=sorted(rows,key=lambda r:r.get('rank',999))[:50]
        self.filtered_table(p,rows,['Rank','Player','Score'],lambda r:(r.get('rank'),r.get('name'),r.get('score')),None)
        info(p,'Source: official rankings feed (not connected in demo).')
    def _rank(self,v,p): self.tab=v.get(); self.sub=p.get(); self.render()
    def news(self,p):
        if not self.tab: self.tab='Events'
        tabs(p,['Events','News','Updates','Tamers Desk Updates'],self.tab,self.switch)
        rows=[r for r in self.rows('news') if r.get('category')==self.tab]
        body=detail(p,'Article','Select an article.')
        def select(k):
            r=next((x for x in rows if str(x['id'])==k),None)
            if not r:return
            if k not in self.state['read_news']:
                self.state['read_news'].append(k);self.persist();tree.set(k,'2','Yes');self.app.draw_desk()
            replace_text(body,r.get('title','')+'\n'+str(r.get('date',''))+'\n\n'+str(r.get('body','')))
        tree=self.filtered_table(p,rows,['Date','Article','Read'],lambda r:(r.get('date'),r.get('title'),'Yes' if r['id'] in self.state['read_news'] else 'New'),select,'title',5)
    def activities(self,p):
        if self.data.get('integration')=='rc10_single_owner':
            self.live_activities(p);return
        self.demo_activities(p)
    def live_activities(self,p):
        rows=self.rows('activities');self.activity_rows_signature=rows
        info(p,'Catalog rules are not personal availability. No reset or reward is inferred from a battle alone.')
        bar=frame(p);bar.pack(fill='x')
        categories=['All','Leader','Raid','NPC Boss','Card Duel','PvP','One-time reward']
        category=tk.StringVar(value=self.sub if self.sub in categories else 'All')
        combo(bar,categories,category,lambda:self._activity_category(category.get())).pack(side='left')
        show_inactive=tk.BooleanVar(value=getattr(self,'activity_show_inactive',False))
        def toggle():self.activity_show_inactive=show_inactive.get();self.render()
        ttk.Checkbutton(bar,text='Show inactive',variable=show_inactive,command=toggle).pack(side='right')
        rows=[r for r in rows if (category.get()=='All' or r['type']==category.get()) and (r.get('active') or show_inactive.get())]
        byid={r['id']:r for r in rows}
        def select(k):self.selected=k;display()
        tree=self.filtered_table(p,rows,['Name','Category','Map','Reward rule'],lambda r:(r['name'],r['type'],r.get('stage') or '—',r.get('reset','Unknown')),select,height=7)
        self.activity_details=detail(p,'Activity details','Select an activity.')
        def display():
            r=byid.get(self.selected)
            if r:
                eligibility='Unknown' if r.get('cooldown_hours') is None else 'Unknown. See any local timer estimate below.'
                replace_text(self.activity_details,f"{r['name']} · {r['type']}\nMap: {r.get('stage') or 'Unknown'} · {r.get('reset','Unknown')}\nSource: {r.get('source')}\nPersonal eligibility: {eligibility}")
            else:replace_text(self.activity_details,'Select an activity.')
            self.update_activity_status()
        line(p);heading(p,'Live test')
        self.activity_status_label=label(p,'',GOLD,10,wraplength=460,justify='left');self.activity_status_label.pack(anchor='w')
        self.activity_auto_label=label(p,'',MUTED,10,wraplength=460,justify='left');self.activity_auto_label.pack(anchor='w')
        bar=frame(p);bar.pack(fill='x')
        def start():
            if self.selected in byid:self.app.request('activity_start',{'id':self.selected})
        def finish():
            victory=messagebox.askyesnocancel('Activity result','Did you win? Yes = victory, No = defeat, Cancel = unknown.',parent=self.window)
            reward=messagebox.askyesnocancel('Activity reward','Did you receive the activity reward? Yes / No / Cancel = unknown.',parent=self.window)
            self.app.request('activity_finish',{'victory':victory,'reward':reward})
        self.activity_start_button=button(bar,'Start before fight',start);self.activity_start_button.pack(side='left')
        self.activity_finish_button=button(bar,'Finish after reward',finish);self.activity_finish_button.pack(side='left',padx=4)
        self.activity_cancel_button=button(bar,'Cancel test',lambda:self.app.request('activity_cancel',{}));self.activity_cancel_button.pack(side='left')
        actions=frame(p);actions.pack(fill='x',pady=4)
        button(actions,'Battle history',self.activity_history_window).pack(side='left')
        button(actions,'Log battles',self.log_battle_window).pack(side='left',padx=4)
        button(actions,'Export diagnostics',lambda:self.app.request('export_diagnostics',{'include_encounters':True,'include_system':True})).pack(side='right')
        self.activity_available_ids={r['id'] for r in rows if r.get('active')}
        if self.selected in byid and tree.exists(self.selected):tree.selection_set(self.selected)
        display()
    def _activity_category(self,value):
        self.sub=value;self.selected=None;self.query.set('');self.render()
    def update_activity_status(self):
        if not hasattr(self,'activity_start_button') or not self.activity_start_button.winfo_exists():return
        test=self.data.get('activity_test',{});running=test.get('status')=='running';ready=self.data.get('activity_ready') is True
        name=test.get('activity',{}).get('name','')
        self.activity_status_label.configure(text=f"{'Reader ready' if ready else 'Waiting for stable personal reader'} | {name} | {test.get('message','No test running')} | {test.get('events',0)} samples with changes")
        self.activity_start_button.configure(state='normal' if ready and not running and self.selected in self.activity_available_ids else 'disabled')
        self.activity_finish_button.configure(state='normal' if ready and running else 'disabled')
        self.activity_cancel_button.configure(state='normal' if running else 'disabled')
        auto=self.data.get('activity_intelligence',{});cur=auto.get('current',{});cd=auto.get('cooldowns',{}).get(self.selected)
        remain=cd.get('remaining_seconds',0) if cd else None
        cooldown='Unknown' if remain is None else ('Window elapsed (local estimate)' if remain<=0 else f'{remain//3600}h {(remain%3600)//60}m (local estimate)')
        candidates=', '.join(x['name']+' / '+x['type'] for x in cur.get('candidates',[])) or 'Unclassified'
        if hasattr(self,'activity_auto_label') and self.data.get('mode') in ('log','log_history'):
            log=self.data.get('local_log',{});matches=log.get('last_activity_candidates',[])
            names=', '.join(x['name']+' / '+x['type'] for x in matches) or 'Unclassified'
            self.activity_auto_label.configure(text=f"Log session: {self.data.get('log_battle_statistics',{}).get('completed',0)} battles | Activity candidates: {log.get('activity_match_count',0)}\nLast battle: {names} | Cooldown: unknown")
        elif hasattr(self,'activity_auto_label'):
            self.activity_auto_label.configure(text=f"Auto: {auto.get('error') or auto.get('status','Waiting')} | Recorded: {auto.get('total',0)}\\nCandidates: {candidates} | Cooldown: {cooldown}")
    def log_battle_window(self):
        w=tk.Toplevel(self.window);w.title('Tamers Desk – Log battle statistics');w.geometry('760x510')
        p=frame(w);p.pack(fill='both',expand=True,padx=12,pady=10)
        info(p,'Snapshot of up to 100 completed battles since attaching to the current log. Not persistent history. Reported damage is not personal raid damage.')
        data=self.data.get('local_log',{});rows=data.get('completed_battles',[]);stats=self.data.get('log_battle_statistics',{})
        info(p,f"Completed: {stats.get('completed',0)} | Wins: {stats.get('victories',0)} | Losses: {stats.get('defeats',0)} | Credited: {stats.get('credited',0)}")
        info(p,f"Raids: {stats.get('raids',0)} | Raid losses: {stats.get('raid_defeats',0)} | Raid credit unknown: {stats.get('raid_credit_unknown',0)}")
        info(p,f"Credited non-group result Bits: {stats.get('bits',0)} ({stats.get('bits_samples',0)} reports) | Reported EXP: {stats.get('exp',0)} ({stats.get('exp_samples',0)} reports)")
        def select(k):replace_text(t,format_value(rows[int(k)]))
        table(p,['Map','Outcome','Credit','Reported Bits','Hits','Activity candidate'],[(str(i),(r.get('stage') or '—',r.get('outcome'),r.get('reward_confirmation') or 'Unknown',(r.get('reported_result') or {}).get('bits'),r.get('hit_count'),', '.join(a['name'] for a in r.get('activity_candidates',[])) or '—')) for i,r in reversed(list(enumerate(rows)))],select,height=8)
        t=detail(p,'Reported battle details','Select a completed log battle. No cooldown is inferred.')

    def activity_history_window(self):
        w=tk.Toplevel(self.window);w.title('Tamers Desk – Battle history');w.geometry('760x510')
        p=frame(w);p.pack(fill='both',expand=True,padx=12,pady=10)
        info(p,'Observed candidates only. Bits/EXP are net changes, HP drop is not personal raid damage. Server eligibility unknown.')
        a=self.data.get('activity_intelligence',{});rows=a.get('history',[])
        byid={r['id']:r for r in rows}
        def select(k):replace_text(t,format_value(byid[k]))
        tree=table(p,['Started (UTC)','Map','State','Bits delta','Outcome candidate'],[(r['id'],(r.get('started','')[:19],r.get('stage'),r.get('status'),r.get('bits_delta'),r.get('outcome_candidate') or 'Unknown')) for r in reversed(rows)],select,height=8)
        t=detail(p,'Evidence','Select a recorded battle.')
        stats=a.get('statistics',{})
        info(p,f"Observed: {stats.get('observed',0)} | confirmed W/L: {stats.get('confirmed_victories',0)}/{stats.get('confirmed_defeats',0)} | net Bits: {stats.get('bits_net',0)} ({stats.get('bits_samples',0)} samples) | net EXP: {stats.get('exp_net',0)} ({stats.get('exp_samples',0)} samples)")
        info(p,'Online: '+format_value(a.get('online',{})))
        def confirm():
            if not tree.selection():return
            r=byid[tree.selection()[0]];matches=r.get('candidates',[])
            if not matches or r.get('status')!='observed':
                messagebox.showinfo('Confirmation','No completed activity candidate to confirm.',parent=w);return
            choices=[f"{i+1}: {x['name']} / {x['type']}" for i,x in enumerate(matches)]
            idx=simpledialog.askinteger('Activity','Select activity number:\\n'+'\\n'.join(choices),minvalue=1,maxvalue=len(choices),parent=w)
            if idx is None:return
            win=messagebox.askyesnocancel('Result','Victory? Yes = victory, No = defeat, Cancel = unknown.',parent=w)
            reward=messagebox.askyesnocancel('Reward','Activity reward received?',parent=w) if win is True else None
            self.app.request('activity_confirm',{'id':r['id'],'activity_id':matches[idx-1]['id'],'outcome':'victory' if win is True else 'defeat' if win is False else 'unknown','reward':reward})
            w.destroy()
        button(p,'Confirm selected activity',confirm).pack(anchor='e')


    def demo_activities(self,p):
        row=frame(p);row.pack(fill='x'); day=tk.StringVar(value=self.date)
        ttk.Entry(row,textvariable=day,width=12).pack(side='left');button(row,'Show date',lambda:self._day(day.get())).pack(side='left',padx=4);button(row,'Today',lambda:self._day(date.today().isoformat())).pack(side='left')
        info(p,'Participation, victory and reward are tracked separately. Unknown resets are never guessed.')
        rows=[r for r in self.rows('activities') if r.get('date')==self.date]
        for r in rows:
            heading(p,r.get('name','Activity')); label(p,str(r.get('type',''))+' · Reset: '+str(r.get('reset','Unknown')),MUTED).pack(anchor='w')
            bar=frame(p);bar.pack(fill='x'); key=f"{self.date}:{r['id']}"
            for field in ['participated','victory','reward']:
                val=tk.BooleanVar(value=self.state['activity_overrides'].get(key,{}).get(field,r.get(field,False)))
                def save(v=val,k=key,f=field): self.state['activity_overrides'].setdefault(k,{})[f]=v.get(); self.persist()
                ttk.Checkbutton(bar,text=field.title(),variable=val,command=save).pack(side='left',padx=4)
        if not rows: info(p,'No activity records for this date.')
    def _day(self,d):
        try: date.fromisoformat(d)
        except ValueError: messagebox.showwarning(window_title('Date'),'Use YYYY-MM-DD.',parent=self.window);return
        self.date=d;self.render()
    def digipedia(self,p):
        if not self.tab:self.tab='Overview'
        allrows=self.rows('digimon');team=self.rows('team');team_names={r.get('name') for r in team};team_species={str(r.get('species_id')) for r in team if r.get('species_id') is not None}
        unified=self.data.get('world_knowledge') is True
        filters=frame(p);filters.pack(fill='x')
        v=tk.BooleanVar(value=self.only_team);ttk.Checkbutton(filters,text='My Team only',variable=v,command=lambda:self._bool('only_team',v.get())).pack(side='left')
        rows=[r for r in allrows if not self.only_team or ((str(r.get('species_id')) in team_species and r.get('type')=='Partner / form') if unified else r.get('name') in team_names)]
        if unified:
            if self.sub not in ('All','Partner / form','Enemy'):self.sub='All'
            fv=tk.StringVar(value=self.sub);combo(filters,['All','Partner / form','Enemy'],fv,lambda:self._sub(fv.get())).pack(side='right')
            rows=[r for r in rows if self.sub=='All' or r.get('type')==self.sub]
        if self.data.get('integration')=='rc10_single_owner':
            button(p,'Import / update Digipedia portraits',lambda:self.app.request('open_legacy_settings',{})).pack(anchor='e',pady=2)
        def sel(k): self.selected=k; show()
        tree=self.filtered_table(p,rows,['Name','Type','Source'] if unified else ['Name','Type','Stage'],lambda r:(r.get('name'),r.get('type'),r.get('source') if unified else r.get('stage')),sel,height=6)
        current=self.selected; names=['Overview','Stats','Resistances','Locations','Drops','Digivolution','Techniques']
        if unified:names+=['Growth / EXP','Training']
        nb=ttk.Notebook(p);nb.pack(fill='both',expand=True); texts={}
        self.digipedia_portrait=None
        for n in names:
            f=frame(nb);nb.add(f,text=n)
            if n=='Overview' and self.data.get('integration')=='rc10_single_owner':
                self.digipedia_portrait=label(f,'No portrait selected',MUTED,9);self.digipedia_portrait.pack(anchor='center',pady=2)
            texts[n]=detail(f,n,'Select a Digimon.')
        nb.select(names.index(self.tab) if self.tab in names else 0);nb.bind('<<NotebookTabChanged>>',lambda _:setattr(self,'tab',names[nb.index('current')]))
        def show():
            row=next((x for x in rows if str(x['id'])==self.selected),None)
            if not row:return
            d=self.app.backend.digipedia_detail(row['id']) if unified and hasattr(self.app.backend,'digipedia_detail') else None
            d=d or row
            if self.digipedia_portrait is not None:
                img=self.app.backend.digipedia_image(d['id'],d['name']) if hasattr(self.app.backend,'digipedia_image') else None
                self.digipedia_portrait.configure(image=img if img else '',text='Digi-API' if img else 'No matched Digi-API portrait',compound='top');self.digipedia_portrait.image=img
            members=[x for x in team if x.get('species_id') is not None and str(x.get('species_id'))==str(d.get('species_id'))] if d.get('type')=='Partner / form' else []
            personal=members[0] if len(members)==1 else None
            for n,t in texts.items():
                if n=='Overview':
                    txt=f"{d.get('name')} · {d.get('type') or '—'}"
                    if unified:
                        txt+=f"\nSource: {d.get('source') or 'Observed'}\nStatic profile; not current combat statistics."
                        if 'profile_id' in d:txt+=f"\nProfile ID: {d['profile_id']} · Species ID: {d.get('species_id')}"
                        elif 'enemy_definition_id' in d:txt+=f"\nEnemy definition ID: {d['enemy_definition_id']} (not runtime species ID)"
                        if d.get('family_id') is not None:txt+=f"\nFamily ID: {d['family_id']}"
                        if personal:txt+=f"\nMy team · Lv. {personal.get('level','?')}"
                    else:txt+=f" · {d.get('stage','—')}"
                elif n=='Locations':
                    lines=[]
                    for a in d.get('locations',[]):
                        lo,hi=a.get('min_level'),a.get('max_level');level=str(lo) if lo==hi else f'{lo}–{hi}'
                        r=f"{a.get('area','—')} [{a.get('stage_id','')}] | {a.get('method','—')} | Lv. {level}"
                        bounds=a.get('area_level_rule')
                        if bounds:r+=f" | configured range {bounds[0]}–{bounds[1]}"
                        lines.append(r)
                    txt='\n'.join(lines)
                elif n=='Resistances' and unified:txt='Static raw resistance values (not percentages / not live buffs).\n\n'+format_value(d.get('resistances'))
                elif n=='Drops' and unified:
                    txt='Static drop definitions; raw rates, not percentages.\n'+format_value(d.get('drops'))+'\n\nGroup rewards (BIT / EXP; not live-scaled):\n'+format_value(d.get('rewards'))
                elif n=='Digivolution' and unified:
                    lines=[]
                    for a in d.get('digivolution',[]):
                        lines.append(f"{a['target']}  [profile {a['profile_id']}] · {a['source']}")
                        for req in a['requirements']:
                            need=req.get('value',req.get('level'));suffix=''
                            if personal and req.get('kind')==7 and type(personal.get('level')) is int and type(need) is int:suffix=f"  {'✓' if personal['level']>=need else '○'} ({personal['level']}/{need})"
                            lines.append(f"  {req['requirement']}: {need}{suffix}")
                        lines.append('')
                    txt='\n'.join(lines) or 'No active evolution definition for this profile.'
                    txt+='\nOnly the matching partner level is compared live. Other requirements are not yet verified.'
                elif n=='Techniques' and unified:
                    lines=[]
                    for a in d.get('techniques',[]):
                        lines.append(f"{a['name']} [#{a['id']}] · MP {a.get('MP','?')} · Power {a.get('power','?')} · Element {a.get('element',a.get('element_id','?'))}")
                        if a.get('learn_level') is not None:lines.append(f"  Learn {a['learn_level']} · Master {a.get('master_level','?')}")
                        if a.get('signature_level') is not None:lines.append(f"  Signature level {a['signature_level']}")
                        if a.get('description'):lines.append('  '+a['description'])
                    txt='\n'.join(lines)
                elif n=='Growth / EXP':
                    txt='Growth (raw source coefficients)\n'+format_value(d.get('growth'))+'\n\nEXP table (source indices; not a live forecast)\n'+'\n'.join(f'{i}: {a}' for i,a in enumerate(d.get('progression') or []))
                elif n=='Training':
                    tr=d.get('training') or {};txt='Training rules\n'+format_value(tr.get('rules'))+'\n\nStarter packs: '+format_value(tr.get('starter_packs'))+'\n\nTraining locations:\n'+format_value(tr.get('locations'))+'\n\n'+ '\n'.join(f"{a['name']}: {a.get('description') or ''}" for a in tr.get('types',[]))
                else:txt=format_value(d.get(n.lower()))
                replace_text(t,txt)
                if n=='Digivolution':
                    t.tag_configure('fulfilled',foreground=MINT)
                    for i,line in enumerate(txt.splitlines(),1):
                        if '✓' in line:t.tag_add('fulfilled',f'{i}.0',f'{i}.end')
        if current and tree.exists(current):tree.selection_set(current);show()
        elif unified and tree.get_children():self.selected=tree.get_children()[0];tree.selection_set(self.selected);show()
    def _bool(self,attr,v):setattr(self,attr,v);self.render()
    def inventory(self,p):
        if not self.tab:self.tab='Items'
        inv=self.data.get('inventory',{}) or {}; self.inventory_static=(inv.get('items'),inv.get('rules'),inv.get('catalog_ready'),inv.get('bag'),inv.get('ownership_candidate'),inv.get('last_item_use'),inv.get('equipment_reports'));self.bits_label=label(p,f"BITS   {inv.get('bits') if inv.get('bits') is not None else '—'}",GOLD,16,True);self.bits_label.pack(anchor='w',pady=4)
        tabs(p,['Items','Equip','Special Items'],self.tab,self.switch)
        if self.tab!='Special Items': tabs(p,['All']+(['Consumables','Booster Packs'] if self.tab=='Items' else ['Weapons','Armor','Accessories']),self.sub,lambda x:self._sub(x))
        if inv.get('catalog_ready'):info(p,'Owned items only · Live quantities. Compare in game. Unmapped IDs are separate.' if inv.get('ownership_candidate') else 'Waiting for verified inventory quantities. No items are displayed until the live reader confirms ownership.')
        if self.data.get('mode') in ('log','log_history'):
            used=inv.get('last_item_use')
            if used:
                info(p,"Last reported use: "+used['item_name']+' → '+used['target']+' · '+('historical' if used['source']=='historical' else 'event report'))
            if inv.get('equipment_reports'):
                info(p,f"{len(inv['equipment_reports'])} reported equipment slots · see Team details. Stock unknown.")
        if inv.get('bag'):
            b=inv['bag'];info(p,f"Live bag candidate: {b['used'] if b['used'] is not None else '—'}/{b['capacity']} slots · {b['expansions']} expansions")
        rules=inv.get('rules',{});bag=rules.get('mochila',{});bank=rules.get('banco',{})
        if isinstance(bag,dict) and bag.get('base') is not None:info(p,f"Catalog: base bag {bag['base']} slots, +{bag.get('por_expansor','?')} per expander (max {bag.get('source_max_slots','?')}); bank {bank.get('max_objetos','?')} slots. Catalog values, not live capacity.")
        # Reference catalog is not the player's inventory. Demo remains visibly labelled.
        ready=inv.get('ownership_candidate') is True or self.data.get('mode')=='demo'
        rows=[r for r in inv.get('items',[]) if ready and type(r.get('quantity')) is int and r['quantity']>0 and r.get('category')==self.tab and (self.sub=='All' or r.get('subcategory')==self.sub)]
        if ready and not rows:info(p,'No confirmed owned items in this category.')
        bar=frame(p);bar.pack(fill='x'); sort=tk.StringVar(value=self.sort);combo(bar,['Game order','Name A–Z'] if inv.get('catalog_ready') and not inv.get('ownership_candidate') else ['Game order','Name A–Z','Quantity'],sort,lambda:self._sort(sort.get())).pack(side='left');v=tk.BooleanVar(value=self.fav_only);ttk.Checkbutton(bar,text='Favorites only',variable=v,command=lambda:self._bool('fav_only',v.get())).pack(side='right')
        if self.fav_only:rows=[r for r in rows if r['id'] in self.state['favorites']]
        if self.sort=='Name A–Z':rows.sort(key=lambda r:r.get('name',''))
        if self.sort=='Quantity':rows.sort(key=lambda r:-(r.get('quantity') or 0))
        tree=self.filtered_table(p,rows,['Item','Type','Quantity'],lambda r:((('◆ ' if r.get('quest_requirements') else '')+r['name']),r.get('subcategory'),r.get('quantity') if r.get('quantity') is not None else '—'),lambda k:select(k),height=7)
        tree.column('0',width=240,minwidth=100);tree.column('1',width=130,minwidth=65);tree.column('2',width=76,minwidth=70,stretch=False,anchor='e')
        preview=frame(p);preview.pack(fill='both',expand=True);art=label(preview,'');art.pack(side='left',anchor='n',padx=(0,8));details=frame(preview);details.pack(side='left',fill='both',expand=True);text=detail(details,'Item details','Select an item.'); bar=frame(p);bar.pack(fill='x')
        def select(k):
            self.selected=k;r=next((x for x in rows if x['id']==k),None)
            if r:
                image=self.app.backend.local_catalog_image('items',k) if hasattr(self.app.backend,'local_catalog_image') else None
                art.configure(image=image or '',text='' if image else '');art.image=image
                replace_text(text,format_value({a:b for a,b in r.items() if a not in ('id','category','subcategory','art')}));limit.set(str(self.state['stock_limits'].get(k,0)))
        def favorite():
            k=self.selected
            if not k:return
            f=self.state['favorites']; f.remove(k) if k in f else f.append(k);self.persist();self.render()
        button(bar,'Toggle favorite',favorite).pack(side='left'); label(bar,'Low stock limit',MUTED).pack(side='left',padx=4);limit=tk.StringVar(value='0');ttk.Entry(bar,textvariable=limit,width=5).pack(side='left')
        def setlimit():
            if self.selected:
                try:self.state['stock_limits'][self.selected]=max(0,int(limit.get()));self.persist()
                except ValueError:pass
        button(bar,'Save',setlimit).pack(side='left')
        children=tree.get_children()
        if self.selected not in children:self.selected=children[0] if children else None
        if self.selected:tree.selection_set(self.selected);tree.see(self.selected);select(self.selected)
    def _sub(self,s):self.sub=s;self.render()
    def _sort(self,s):self.sort=s;self.render()
    def manual_journal(self):
        scope=self.app.backend.journal_scope() if hasattr(self.app.backend,'journal_scope') else None
        if not scope:return None
        return self.state['manual_journals'].setdefault(scope,{})
    def add_known_quest(self):
        journal=self.manual_journal()
        if journal is None:return
        if not messagebox.askyesno(window_title('Known quest'),'Only record a quest already revealed in your game. Continue?',parent=self.window):return
        key=simpledialog.askstring(window_title('Known quest'),'Exact mission ID, if known (optional):',parent=self.window)
        if key is None:return
        known=self.app.backend.revealed_quest(key) if key and hasattr(self.app.backend,'revealed_quest') else None
        prompt='Name as revealed in your game:'
        if known and 'minimum_scenario' in known:prompt+=f"\nMinimum scenario in the local definition: {known['minimum_scenario']}"
        if known and known.get('conditional_reward'):prompt+='\nThe definition includes a conditional reward.'
        name=simpledialog.askstring(window_title('Known quest'),prompt,initialvalue=known['name'] if known else '',parent=self.window)
        if not name or not name.strip():return
        objective=simpledialog.askstring(window_title('Known quest'),'Current revealed objective (optional):',parent=self.window)
        if objective is None:return
        import uuid
        k='manual:'+uuid.uuid4().hex
        journal[k]={'id':k,'name':name.strip()[:200],'objective':objective.strip()[:1000],'kind':'Side','state':'Active','visible':True,'objective_visible':True,'mission_id':key.strip()[:100] if known else None}
        self.persist();self.selected=k;self.render()
    def edit_known_quest(self,k,completed=False):
        journal=self.manual_journal()
        if journal is None or k not in journal:return
        if completed:journal[k]['state']='Completed'
        else:
            value=simpledialog.askstring(window_title('Current objective'),'Only enter already revealed information:',initialvalue=journal[k].get('objective',''),parent=self.window)
            if value is None:return
            journal[k]['objective']=value[:1000]
        self.persist();self.render()
    def quests(self,p):
        journal=self.manual_journal()
        if self.data.get('integration')=='rc10_single_owner':
            info(p,'Experimental live flags; only accepted or claimed quests appear. Local notes remain separate.' if self.data.get('quest_live_candidate') else 'Automatic quest progress is not verified. Add only quests already revealed in the game. Local notes, not the game save.')
            if journal is not None:button(p,'Add known quest',self.add_known_quest).pack(anchor='w')
        live_rows=self.rows('quests');live_ids={q['id'] for q in live_rows};rows=visible_quests(live_rows+[q for k,q in (journal or {}).items() if k not in live_ids]);main=[r for r in rows if r.get('kind')=='Main' and r.get('state')=='Active']; others=[r for r in rows if r not in main]
        heading(p,'MAIN QUEST')
        if main:
            for r in main:
                label(p,r.get('name','Main Quest'),GOLD,14,True).pack(anchor='w');info(p,r.get('objective','No revealed objective available.'))
                self.note_field(p,r['id'],compact=True)
        else:info(p,'No revealed active main quest available.')
        line(p); heading(p,'ADDITIONAL QUESTS')
        if not self.tab:self.tab='Active'
        tabs(p,['Active','Side','Repeatable','Completed'],self.tab,self.switch)
        others=[r for r in others if (r['state']=='Completed' if self.tab=='Completed' else r['state']=='Active' and (self.tab=='Active' or r.get('kind')==self.tab))]
        def select(k):self.selected=k;show()
        tree=self.filtered_table(p,others,['Quest','Type','Progress'],lambda r:(r.get('name'),r.get('kind'),f"{r['progress']}/{r['total']}" if r.get('total') else r.get('state')),select,height=5)
        panel=frame(p);panel.pack(fill='both',expand=True)
        def show():
            for w in panel.winfo_children():w.destroy()
            r=next((r for r in others if r['id']==self.selected),None)
            if not r:return
            info(panel,r.get('objective','No revealed objective available.'))
            if r.get('reward') is not None:info(panel,'Known reward: '+str(r['reward']))
            if r.get('requirements'):
                heading(panel,'KNOWN TURN-IN ITEMS')
                for req in r['requirements']:
                    owned=req.get('owned');target=req.get('required')
                    status='✓' if type(owned) is int and owned>=target else '—' if owned is None else '○'
                    label(panel,f"{status} {req.get('name')} · {owned if owned is not None else '—'}/{target}",MINT if status=='✓' else TEXT,10).pack(anchor='w')
                info(panel,'Item possession is not quest completion.')
            self.note_field(panel,r['id']);button(panel,'Toggle tracking',lambda:self._track(r['id'])).pack(anchor='w')
            if journal is not None and r['id'] in journal and r['state']=='Active':
                bar=frame(panel);bar.pack(fill='x');button(bar,'Edit objective',lambda:self.edit_known_quest(r['id'])).pack(side='left');button(bar,'Mark complete locally',lambda:self.edit_known_quest(r['id'],True)).pack(side='left')
        children=tree.get_children()
        if self.selected not in children:self.selected=children[0] if children else None
        if self.selected:tree.selection_set(self.selected);tree.see(self.selected)
        show();info(p,'Spoiler-free by design. Only explicitly revealed information is displayed.')
    def note_field(self,p,k,compact=False):
        var=tk.StringVar(value=self.state['notes'].get(k,''));r=frame(p);r.pack(fill='x',pady=2);label(r,'Notes',MUTED).pack(side='left');e=ttk.Entry(r,textvariable=var);e.pack(side='left',fill='x',expand=True,padx=4)
        def save():self.state['notes'][k]=var.get();self.persist()
        e.bind('<FocusOut>',lambda _:save());button(r,'Save',save).pack(side='right')
    def _track(self,k):
        l=self.state['tracked'];l.remove(k) if k in l else l.append(k);self.persist();self.app.notify('Quest tracking updated.')
    def live_world_map(self,p,d,r):
        geo=r['geometry'];stage=r['id'];self.live_map_signature={k:v for k,v in d.items() if k not in ('position','reported_position')}
        if getattr(self,'live_map_stage',None)!=stage:self.map_zoom=1.;self.pan=[0,0];self.live_map_stage=stage
        heading(p,f"{r.get('name',stage)}  [{stage}]  ·  {'Last reported area' if self.data.get('mode') in ('log','log_history') else 'Last confirmed area' if d.get('stale') else 'Current area'}")
        bar=frame(p);bar.pack(fill='x');button(bar,'−',lambda:self.live_zoom(.8)).pack(side='left');button(bar,'+',lambda:self.live_zoom(1.25)).pack(side='left');button(bar,'Reset',self.live_reset).pack(side='left');button(bar,'Locate',self.live_locate).pack(side='left')
        layerbar=frame(p);layerbar.pack(fill='x',pady=3)
        self.live_map_vars={}
        for k in self.map_layers:
            v=tk.BooleanVar(value=self.map_layers[k]);self.live_map_vars[k]=v
            ttk.Checkbutton(layerbar,text=k,variable=v,command=lambda k=k,v=v:(self.map_layers.__setitem__(k,v.get()),self.draw_live_map())).pack(side='left')
        self.live_position_label=label(p,'Player position not validated',MUTED,9);self.live_position_label.pack(anchor='w')
        row=frame(p);row.pack(fill='both',expand=True)
        self.live_map_canvas=tk.Canvas(row,bg='#172C40',highlightthickness=1,highlightbackground=BORDER);self.live_map_canvas.pack(side='left',fill='both',expand=True)
        self.live_map_canvas.bind('<Configure>',lambda _:self.draw_live_map());self.live_map_canvas.bind('<MouseWheel>',lambda e:self.live_zoom(1.15 if e.delta>0 else 1/1.15));self.live_map_canvas.bind('<Button-4>',lambda _:self.live_zoom(1.15));self.live_map_canvas.bind('<Button-5>',lambda _:self.live_zoom(1/1.15));self.live_map_canvas.bind('<ButtonPress-1>',lambda e:setattr(self,'drag',(e.x,e.y)));self.live_map_canvas.bind('<B1-Motion>',self.live_drag)
        side=frame(row);side.pack(side='right',fill='y',padx=(8,0));heading(side,'AREA KNOWLEDGE')
        t=tk.Text(side,width=32,height=8,bg=PANEL,fg=TEXT,wrap='word',relief='flat',padx=6,pady=6,font=('Segoe UI',9));scroll=ttk.Scrollbar(side,command=t.yview);t.configure(yscrollcommand=scroll.set);scroll.pack(side='right',fill='y');t.pack(fill='both',expand=True)
        lines=['Static candidates · not live enemy identity','']
        for a in r.get('static_encounters',[]):
            lo,hi=a.get('min_level'),a.get('max_level');rule=a.get('area_level_rule');lines.append(f"{a['name']} · {a['method'].split(' · ')[0]} · Lv. {lo if lo==hi else str(lo)+'–'+str(hi)}"+(f" · range {rule[0]}–{rule[1]}" if rule else ''))
        lines+=['','Observed levels (method unknown)']+[f"{a['name']} · {a['min_level']}–{a['max_level']}" for a in r.get('encounters',[])]
        lines+=['','Connections (destination, not exit coordinates)']+[a['name']+' ['+a['id']+']' for a in r.get('connections',[])]
        if r.get('unresolved_destinations'):lines+=['','Unresolved destinations',*r['unresolved_destinations']]
        if r.get('regions'):lines+=['','Regions',*(' · '.join(region) for region in r['regions'])]
        lines+=['',f"Fishing doors: {geo.get('fishing_points',0)}",'Conditional NPCs require verified flags; map marker availability depends on local PNG/mask.']
        replace_text(t,'\n'.join(lines))
        self.live_map_geo=geo;self.live_map_image=None;self.live_map_photo_key=None;self.live_map_transform=None
        self.draw_live_map()

    def live_zoom(self,f):self.map_zoom=max(.6,min(4,self.map_zoom*f));self.draw_live_map()
    def live_reset(self):self.map_zoom=1.;self.pan=[0,0];self.draw_live_map()
    def live_locate(self):
        pos=self.data.get('map',{}).get('position');g=self.live_map_geo;c=self.live_map_canvas
        if not pos or not g:return
        scale=min(max(1,c.winfo_width())/g['width'],max(1,c.winfo_height())/g['height'])*self.map_zoom
        self.pan=[(g['width']/2-pos['x'])*scale,(g['height']/2-pos['z'])*scale];self.draw_live_map()
    def live_drag(self,e):
        if hasattr(self,'drag'):self.pan[0]+=e.x-self.drag[0];self.pan[1]+=e.y-self.drag[1];self.drag=(e.x,e.y);self.draw_live_map()
    def draw_live_map(self):
        c=getattr(self,'live_map_canvas',None);g=getattr(self,'live_map_geo',None)
        if not c or not c.winfo_exists() or not g:return
        w,h=max(1,c.winfo_width()),max(1,c.winfo_height());ow,oh=g['width'],g['height']
        scale=min(w/ow,h/oh)*self.map_zoom;scale=min(scale,4096/ow,4096/oh,(8_000_000/(ow*oh))**.5)
        sw,sh=max(1,round(ow*scale)),max(1,round(oh*scale));ox=(w-sw)/2+self.pan[0];oz=(h-sh)/2+self.pan[1];self.live_map_transform=(ox,oz,sw/ow,sh/oh)
        def xy(x,z):return ox+x*sw/ow,oz+z*sh/oh
        c.delete('all')
        key=(self.live_map_stage,sw,sh)
        if key!=self.live_map_photo_key:
            self.live_map_image=self.app.backend.map_image(self.live_map_stage,(sw,sh)) if hasattr(self.app.backend,'map_image') else None;self.live_map_photo_key=key
        if self.live_map_image:c.create_image(ox,oz,image=self.live_map_image,anchor='nw',tags='map_art')
        else:
            c.create_rectangle(ox,oz,ox+sw,oz+sh,fill='#23374a',outline=MUTED,tags='map_art');c.create_text(ox+sw/2,oz+sh/2,text='Local map PNG unavailable\nCoordinates only',fill=MUTED,justify='center')
        markers=list(g.get('markers',[]))
        if hasattr(self.app.backend,'map_mask_markers'):markers+=self.app.backend.map_mask_markers(self.live_map_stage)
        colors={'NPC':BLUE,'Boss':'#f46676','Tree':'#72cb75','Fishing':'#42d5d5','Exit':GOLD,'Travel':'#b49af2'}
        for a in markers:
            kind=a['kind']
            if not self.map_layers.get(kind):continue
            x,z=xy(a['x'],a['z']);tag='marker:'+str(a['x'])+':'+str(a['z'])+':'+kind
            c.create_oval(x-4,z-4,x+4,z+4,fill=colors.get(kind,MUTED),outline='#101010',tags=tag)
            c.tag_bind(tag,'<Button-3>',lambda e,a=a:self.live_position_label.configure(text=f"{a['kind']} · {a['name']} · X {a['x']:.1f} Z {a['z']:.1f}"))
            if kind in ('Boss','Exit','Travel') and self.map_zoom>=1:c.create_text(x,z-8,text=a['name'],anchor='s',fill=TEXT,font=('Segoe UI',8),tags=tag)
        self.draw_live_position()
    def draw_live_position(self):
        c=getattr(self,'live_map_canvas',None);t=getattr(self,'live_map_transform',None)
        if not c or not c.winfo_exists() or not t:return
        c.delete('player_marker');pos=self.data.get('map',{}).get('position')
        if not pos or pos.get('stage')!=self.live_map_stage:
            self.live_position_label.configure(text='Player position not validated');return
        ox,oz,sx,sz=t;x=ox+pos['x']*sx;z=oz+pos['z']*sz
        c.create_oval(x-8,z-8,x+8,z+8,fill='',outline='#ffffff',width=2,tags='player_marker');c.create_oval(x-4,z-4,x+4,z+4,fill=GOLD if self.data.get('mode') in ('log','log_history') else MINT,outline='#101010',tags='player_marker')
        self.live_position_label.configure(text=f"{'Last reported position' if self.data.get('mode') in ('log','log_history') else 'Player candidate'} · X {pos['x']:.1f} · Z {pos['z']:.1f}")

    def world_map(self,p):
        d=self.data.get('map',{}) or {}; areas=[r for r in d.get('areas',[]) if r.get('visible') is True]; self.map_areas=areas
        if self.data.get('integration')=='rc10_single_owner':
            if areas and areas[0].get('geometry'):
                self.live_world_map(p,d,areas[0]);return
            self.live_map_canvas=None
            info(p,'Last reported area from local log; coordinates are event-based.' if self.data.get('mode') in ('log','log_history') else 'Last confirmed area · refreshing after battle.' if d.get('stale') else 'Official map and coordinates not connected. Only the current validated area is shown.')
            if self.data.get('mode') in ('log','log_history') and d.get('reported_position'):
                pos=d['reported_position'];info(p,f"Last reported position · X {pos['x']} · Z {pos['z']}")
            for r in areas:
                heading(p,r.get('name') or r['id']);info(p,'Locally observed encounters (method unknown)')
                for e in r.get('encounters',[]):info(p,f"{e['name']} · Lv. {e['min_level']}–{e['max_level']}")
                if r.get('static_encounters'):
                    heading(p,'Static encounter candidates')
                    for e in r['static_encounters']:info(p,f"{e['name']} · Lv. {e['min_level']}–{e['max_level']} · {e['method']}")
                field=r.get('field_reference',{});
                if field:
                    heading(p,'Field reference (static)');info(p,', '.join(f'{k.replace("_"," " )}: {v}' for k,v in field.items() if type(v) is int))
                    if field.get('fishing_candidates'):
                        heading(p,'Fishing encounters · catalog/script match')
                        for e in field['fishing_candidates']:info(p,f"{e['name']} · Lv. {e['level']} (not live confirmed)")
                    if field.get('tree_objects'):info(p,'Tree objects are mapped; kicking opponents not yet verified.')
            return
        bar=frame(p);bar.pack(fill='x');button(bar,'−',lambda:self._zoom(.8)).pack(side='left');button(bar,'+',lambda:self._zoom(1.25)).pack(side='left');button(bar,'Locate',lambda:self._locate(d.get('current_id'))).pack(side='left');button(bar,'Reset',self._resetmap).pack(side='left');button(bar,'Area panel',lambda:self._bool('details',not self.details)).pack(side='right')
        for attr,n in [('map_names','Names'),('map_paths','Paths'),('map_position','Position')]:
            var=tk.BooleanVar(value=getattr(self,attr));ttk.Checkbutton(bar,text=n,variable=var,command=lambda a=attr,v=var:(setattr(self,a,v.get()),self.drawmap())).pack(side='left',padx=3)
        row=frame(p);row.pack(fill='both',expand=True);self.map_canvas=tk.Canvas(row,bg='#172C40',highlightthickness=1,highlightbackground=BORDER);self.map_canvas.pack(side='left',fill='both',expand=True)
        self.map_canvas.bind('<Configure>',lambda _:self.drawmap());self.map_canvas.bind('<MouseWheel>',lambda e:self._zoom(1.15 if e.delta>0 else 1/1.15));self.map_canvas.bind('<Button-4>',lambda _:self._zoom(1.15));self.map_canvas.bind('<Button-5>',lambda _:self._zoom(1/1.15));self.map_canvas.bind('<ButtonPress-1>',lambda e:setattr(self,'drag',(e.x,e.y)));self.map_canvas.bind('<B1-Motion>',self._dragmap)
        if self.details:
            side=frame(row);side.pack(side='right',fill='y',padx=7);heading(side,'AREA'); names=[r.get('name') for r in areas]; v=tk.StringVar(value=next((r['name'] for r in areas if r['id']==self.selected),names[0] if names else 'Unknown'));combo(side,names,v,lambda:self._mapselect(next(r['id'] for r in areas if r['name']==v.get()))).pack(fill='x');r=next((r for r in areas if r['name']==v.get()),{});info(side,str(r.get('type','—')));heading(side,'Wild Digimon');info(side,format_value(r.get('encounters')));heading(side,'Connected areas');info(side,format_value(r.get('connections')))
        info(p,'Generic placeholder map · official artwork and coordinates pending.' if d.get('placeholder',True) else 'Map data supplied by backend.')
    def _mapselect(self,k):self.selected=k;self.render()
    def _zoom(self,f):self.map_zoom=max(.6,min(4,self.map_zoom*f));self.drawmap()
    def _resetmap(self):self.map_zoom=1;self.pan=[0,0];self.drawmap()
    def _locate(self,k):self.selected=k;self._resetmap();self.render()
    def _dragmap(self,e):
        if hasattr(self,'drag'): self.pan[0]+=e.x-self.drag[0];self.pan[1]+=e.y-self.drag[1];self.drag=(e.x,e.y);self.drawmap()
    def drawmap(self):
        c=self.map_canvas
        if not c or not c.winfo_exists():return
        c.delete('all');w=max(1,c.winfo_width());h=max(1,c.winfo_height());z=self.map_zoom
        def point(x,y):return ((x-.5)*w*z+w/2+self.pan[0],(y-.5)*h*z+h/2+self.pan[1])
        def poly(coords,fill):c.create_polygon([v for x,y in coords for v in point(x,y)],fill=fill,outline='#92A99D',width=1)
        poly([(.08,.27),(.16,.15),(.34,.08),(.52,.05),(.71,.14),(.87,.18),(.95,.37),(.90,.55),(.95,.76),(.79,.88),(.58,.93),(.34,.87),(.17,.8),(.05,.6)],'#657D69')
        poly([(.16,.15),(.34,.08),(.52,.05),(.71,.14),(.63,.35),(.44,.30),(.28,.4)],'#777B87');poly([(.71,.14),(.87,.18),(.95,.37),(.90,.55),(.68,.53),(.63,.35)],'#426451');poly([(.68,.53),(.90,.55),(.95,.76),(.79,.88),(.58,.93),(.64,.74)],'#A29472');poly([(.05,.6),(.17,.8),(.34,.87),(.58,.93),(.64,.74),(.42,.64),(.27,.60)],'#78928C')
        current=self.data.get('map',{}).get('current_id')
        if self.map_paths:
            by_name={r.get('name'):r for r in self.map_areas};by_id={r.get('id'):r for r in self.map_areas}
            for a in self.map_areas:
                for name in a.get('connections',[]):
                    b=by_name.get(name) or by_id.get(name)
                    if b:c.create_line(*point(a.get('x',.5),a.get('y',.5)),*point(b.get('x',.5),b.get('y',.5)),fill='#DDD0A1',dash=(4,4),width=2)
        for r in self.map_areas:
            x,y=point(r.get('x',.5),r.get('y',.5));col=MINT if r['id']==current and self.map_position else GOLD
            c.create_oval(x-5,y-5,x+5,y+5,fill=col,outline=TEXT,tags=('area',str(r['id'])))
            if self.map_names:c.create_text(x,y+15,text=r.get('name'),fill=TEXT,font=('Segoe UI',9),tags=('area',str(r['id'])))
            c.tag_bind(str(r['id']),'<Double-Button-1>',lambda e,k=r['id']:self._mapselect(k))
    def deckbox(self,p):
        if not self.tab:self.tab='Card Library' if self.data.get('integration')=='rc10_single_owner' else 'My Collection'
        cards=self.rows('cards'); wish=self.state['wishlist']; draft=self.state['deck_draft']; inv=(self.data.get('inventory') or {}).get('items',[])
        known=bool(cards) and all(type(c.get('owned')) is int for c in cards)
        label(p,(f"COLLECTION  {sum(c['owned']>0 for c in cards)}/{len(cards)}    |    TOTAL  {sum(c['owned'] for c in cards)}" if known else f'LIBRARY  {len(cards)} cards · COLLECTION UNKNOWN'),GOLD,12,True).pack(anchor='w',pady=4)
        if not known:info(p,'Card ownership not available · '+str(self.data.get('card_collection',{}).get('status','waiting')).replace('_',' ')+'. Wishlist and decks remain local plans.')
        elif self.data.get('integration')=='rc10_single_owner':info(p,'Experimental live counts. Compare with the in-game collection.')
        nb=frame(p);nb.pack(fill='x');
        for i,n in enumerate(['My Collection','Card Library','Deck Builder','My Decks','Wishlist','Booster Packs']):ttk.Button(nb,text=n,style='Active.TButton' if n==self.tab else 'TButton',command=lambda x=n:self.switch(x)).grid(row=i//3,column=i%3,sticky='ew',padx=1,pady=1)
        for i in range(3):nb.columnconfigure(i,weight=1)
        if self.tab=='Booster Packs':
            if not wish:self.only_matches=False
            pack_ids={p['id'] for p in self.rows('boosters')};known_packs={r['id'] for r in inv if r['id'] in pack_ids and type(r.get('quantity')) is int};pack_stock_known=bool(known_packs)
            if not pack_stock_known:self.only_owned=False
            v=tk.BooleanVar(value=self.only_matches);ttk.Checkbutton(p,text='Wishlist matches only',variable=v,command=lambda:self._bool('only_matches',v.get())).pack(anchor='w');v2=tk.BooleanVar(value=self.only_owned);ttk.Checkbutton(p,text='In my inventory only' if pack_ids==known_packs else 'Known owned packs only',variable=v2,command=lambda:self._bool('only_owned',v2.get()),state='normal' if pack_stock_known else 'disabled').pack(anchor='w')
            rows=[r for r in booster_matches(cards,self.rows('boosters'),wish,inv) if (not self.only_matches or r['matches']) and (not self.only_owned or r['owned'])];t=detail(p,'Possible contents','Select a booster pack.')
            def pack_detail(k):
                r=next(r for r in rows if r['id']==k);rates=r.get('rates',{});names={c['id']:c['name'] for c in cards}
                matches='\n'.join(f'{c[1]} · '+('Need' if known else 'Target')+f' ×{c[2]}' for c in r['matches'])
                content='\n'.join(names.get(i,i)+(f" · {rates[i]['at_least_one_pct']:.2f}% ≥1" if i in rates else '') for i in r['card_ids'])
                replace_text(t,matches+'\n\nPossible contents:\n'+content+'\n\n'+('Original-game model (uniform independent slots); not verified on server.' if rates else 'Pull rates: Unknown'))
            table(p,['Pack','Owned','Wishlist matches'],[(r['id'],(r['name'],r['owned'] if r['owned'] is not None else '—',len(r['matches']))) for r in rows],pack_detail,height=5);return
        if self.tab=='My Decks':
            game_decks=self.data.get('card_collection',{}).get('decks')
            if game_decks is not None:
                heading(p,'In-game decks (read-only)');names={c['id']:c['name'] for c in cards}
                game_text=detail(p,'Game deck contents','Select a game deck.')
                def game_detail(k):
                    from collections import Counter
                    d=next(x for x in game_decks if str(x['slot'])==k)
                    replace_text(game_text,'\n'.join(f'{names.get(i,i)} ×{q}' for i,q in Counter(d['cards']).items()))
                table(p,['Game deck','Cards'],[(str(d['slot']),(d['name'],len(d['cards']))) for d in game_decks],game_detail,height=2)
                heading(p,'Local planned decks')
            elif self.data.get('integration')=='rc10_single_owner':info(p,'In-game deck data unavailable. Local planned decks below.')
            decks=self.state['decks'];t=table(p,['Deck','Cards','Missing copies'],[(k,(k,sum(d.values()),sum(max(0,q-next((c['owned'] for c in cards if c['id']==i),0)) for i,q in d.items()) if known else '—')) for k,d in decks.items()],lambda k:setattr(self,'selected',k))
            def load():
                if self.selected in decks:self.state['deck_draft']=dict(decks[self.selected]);self.state['deck_name']=self.selected;self.persist();self.switch('Deck Builder')
            def new():self.state['deck_draft']={};self.state['deck_name']='New deck';self.persist();self.switch('Deck Builder')
            button(p,'Edit selected',load).pack(fill='x');button(p,'New Deck',new).pack(fill='x');return
        if self.tab=='Deck Builder':
            row=frame(p);row.pack(fill='x');name=tk.StringVar(value=self.state['deck_name']);ttk.Entry(row,textvariable=name).pack(side='left',fill='x',expand=True)
            def save():
                if name.get().strip():self.state['deck_name']=name.get().strip();self.state['decks'][name.get().strip()]=dict(draft);self.persist();self.switch('My Decks')
            name.trace_add('write',lambda *_:self.state.update(deck_name=name.get()))
            button(row,'Save Deck',save).pack(side='right');rules=self.data.get('deck_rules') or {};info(p,f"{sum(draft.values())} cards planned · Deck legality not verified." + (f" Original examples: {rules.get('example_sizes',[])} cards." if rules else ''))
            if rules.get('client_deck_size'):
                size=rules['client_deck_size'];limit=rules['client_max_copies'];valid=sum(draft.values())==size and all(q<=limit for q in draft.values());info(p,f"Client limits: {size} cards, max {limit} copies each · {'matches limits' if valid else 'outside limits'} (server rules unverified).")
            def missing_to_wish():
                for c in cards:
                    q=draft.get(c['id'],0)
                    if known and q>c['owned']:wish[c['id']]=max(q,wish.get(c['id'],0))
                self.persist();self.switch('Wishlist')
            if known:button(p,'Add missing deck cards to Wishlist',missing_to_wish).pack(fill='x')
        rows=[c for c in cards if (self.tab!='My Collection' or (c.get('owned') or 0)>0) and (self.tab!='Wishlist' or wish.get(c['id'],0)>0)]
        # A wish is fulfilled only by current, known ownership, not a local plan.
        collection_current=known and (self.data.get('mode')=='demo' or (self.data.get('mode')=='live' and self.data.get('card_collection',{}).get('status')=='stable_candidate'))
        def fulfilled(c):
            target=wish.get(c['id'],0);owned=c.get('owned')
            return collection_current and type(target) is int and target>0 and type(owned) is int and owned>=target
        if self.tab=='Wishlist':
            available={c['id'] for c in cards}
            rows += [{'id':k,'name':k,'owned':None,'type':'Catalog unavailable'} for k,q in wish.items() if k not in available and type(q) is int and q>0]
            info(p, (f'{sum(fulfilled(c) for c in rows)}/{len(rows)} wishes fulfilled · ' if collection_current else 'Fulfilment unknown · ') + 'Set target copies or remove selected card.' if rows else 'Wishlist is empty. Select a card in Card Library and use Add to Wishlist.')
            button(p,'Browse Card Library',lambda:self.switch('Card Library')).pack(anchor='w')
        elif self.tab=='My Collection' and not known:
            info(p,'Collection is not connected. Browse Card Library to plan your wishlist.')
        if self.tab=='Card Library':
            colors=['All']+sorted({c['color'] for c in cards if isinstance(c.get('color'),str)})
            if len(colors)>1:
                color=tk.StringVar(value=self.sub if self.sub in colors else 'All');combo(p,colors,color,lambda:self._sub(color.get())).pack(anchor='w');rows=[c for c in rows if color.get()=='All' or c.get('color')==color.get()]
            if known:
                v=tk.BooleanVar(value=self.missing);ttk.Checkbutton(p,text='Missing only',variable=v,command=lambda:self._bool('missing',v.get())).pack(anchor='w'); rows=[c for c in rows if not self.missing or not c.get('owned',0)]
        # Pack controls first: the expanding table/preview must not push buttons outside the window.
        controls=frame(p);controls.pack(fill='x',pady=3)
        qty=tk.StringVar(value='1');label(controls,'Target copies',MUTED,9).pack(side='left')
        ttk.Spinbox(controls,from_=1,to=999,textvariable=qty,width=5).pack(side='left',padx=4)
        def change_wish(remove=False):
            k=self.selected
            if k not in tree.selection():return
            if remove:wish.pop(k,None)
            else:
                try:q=int(qty.get())
                except ValueError:return
                if not 1<=q<=999:return
                wish[k]=q
            self.persist();self.render()
        button(controls,'Remove' if self.tab=='Wishlist' else 'Add to Wishlist',lambda:change_wish(self.tab=='Wishlist')).pack(side='left',padx=2)
        if self.tab=='Wishlist':button(controls,'Set target',change_wish).pack(side='left',padx=2)
        else:button(controls,'Open Wishlist',lambda:self.switch('Wishlist')).pack(side='left',padx=2)
        if self.tab=='Deck Builder':
            def modify(delta):
                k=self.selected
                if k not in tree.selection():return
                draft[k]=max(0,draft.get(k,0)+delta)
                if not draft[k]:draft.pop(k,None)
                self.persist();self.render()
            bar=frame(p);bar.pack(fill='x');button(bar,'Deck +',lambda:modify(1)).pack(side='left');button(bar,'Deck −',lambda:modify(-1)).pack(side='left')
        # Preview above the growing list; image is read from the installed game only.
        preview=frame(p);preview.pack(fill='x',pady=3);art=label(preview,'Select a card',MUTED,9);art.pack(side='left',anchor='n',padx=(0,8));self.card_art=art
        details=frame(preview);details.pack(side='left',fill='both',expand=True)
        t=tk.Text(details,height=6,bg=PANEL,fg=TEXT,wrap='word',relief='flat',padx=6,pady=4,font=('Segoe UI',9));scroll=ttk.Scrollbar(details,orient='vertical',command=t.yview);t.configure(yscrollcommand=scroll.set);scroll.pack(side='right',fill='y');t.pack(side='left',fill='both',expand=True);self.card_details=t
        def show():
            c=next((c for c in rows if c['id']==self.selected),None)
            image=self.app.backend.local_catalog_image('cards',c['id']) if c and hasattr(self.app.backend,'local_catalog_image') else None
            art.configure(image=image or '',text='' if image else 'Local PNG unavailable' if c else 'Select a card');art.image=image
            if not c:replace_text(t,'Select a card.');qty.set('1');return
            qty.set(str(wish.get(c['id'],1)))
            content=[c['name'],f"Type: {c.get('type','—')} · Color: {c.get('color') or '—'}",f"Owned: {c['owned'] if c.get('owned') is not None else 'Unknown'} · Target: {wish.get(c['id'],0)}" + (f" · Missing: {max(0,wish.get(c['id'],0)-c['owned'])}" if known and type(c.get('owned')) is int else '')]
            if self.tab=='Wishlist':content.append('Wishlist: '+('Fulfilled' if fulfilled(c) else 'Open' if collection_current and type(c.get('owned')) is int else 'Ownership unknown'))
            for k in ('ap','hp','points','level','effect','original_price','original_shop_references'):
                if c.get(k) is not None:content.append(f'{k}: {format_value(c[k])}')
            packs=[b for b in self.rows('boosters') if c['id'] in b.get('card_ids',[])]
            if packs:
                content.append('Possible booster sources (original-game model):')
                for b in packs:
                    r=b.get('rates',{}).get(c['id'],{});pct=r.get('at_least_one_pct');content.append(b['name']+(f' · {pct:.2f}% ≥1' if isinstance(pct,(int,float)) else '')+f" · In inventory: {b['owned'] if b.get('owned') is not None else '—'}")
            replace_text(t,'\n'.join(content))
        def select(k):
            if self.selected!=k:self.selected=k;show()
        icon_for=None
        if self.tab=='Wishlist':
            # Render the check as a green image so selection/theme colours cannot hide it.
            from PIL import Image,ImageDraw,ImageTk
            check=Image.new('RGBA',(18,18));ImageDraw.Draw(check).line([(3,9),(7,13),(15,4)],fill='#50DF89',width=3,joint='curve')
            self.wishlist_check=ImageTk.PhotoImage(check,master=p)
            icon_for=lambda c:self.wishlist_check if fulfilled(c) else None
        tree=self.filtered_table(p,rows,['Card','Type','Owned','Target','In deck'],lambda c:(c['name'],c.get('type'),c.get('owned') if c.get('owned') is not None else '—',wish.get(c['id'],0),draft.get(c['id'],0)),select,height=4,row_icon=icon_for);self.card_tree=tree
        children=tree.get_children()
        if self.selected not in children:self.selected=children[0] if children else None
        if self.selected:tree.selection_set(self.selected);tree.see(self.selected)
        show()
    def tools(self,p):
        v=tk.BooleanVar(value=self.dev);ttk.Checkbutton(p,text='Developer Mode',variable=v,command=lambda:self._bool('dev',v.get())).pack(anchor='e')
        conn=self.data.get('connection',{});status=self.data.get('status',{});reader=self.data.get('reader',{})
        connected=reader.get('connection_validated',conn.get('connected'))
        if connected:heading_text='Reader connected'
        elif reader.get('process_detected'):heading_text='Game detected'
        else:heading_text=self.data.get('reader_progress',{}).get('label','Game disconnected')
        label(p,heading_text,MINT if connected else GOLD,17,True).pack(pady=12)
        if reader.get('process_detected') and not connected:
            info(p,self.data.get('reader_progress',{}).get('label','Reader unavailable'))
        if self.data.get('mode') in ('log','log_history'):
            info(p,'Local log reports only. Native Reader remains unsupported; position and enemy HP update on reported events, not continuously.');info(p,format_value(self.data.get('local_log',{}).get('observed_at')))
        health=reader.get('component_health',{})
        if health:
            info(p,'Reader components (observation availability, not native validation)')
            unavailable=sum(v.get('status')=='unavailable' for v in health.values())
            info(p,f'{len(health)} readers · {unavailable} unavailable · details in Developer Mode / Reader')
            if reader.get('local_log_monitor'):
                info(p,'Log monitor: '+str(reader['local_log_monitor'].get('status','unknown')))
        info(p,'Application: '+str(status.get('application','Unknown'))+'  |  Database: '+str(status.get('database','Unknown')))
        button(p,'Update Database',lambda:self.app.request('update_database',{})).pack(fill='x',pady=8)
        live_bridge=self.data.get('integration')=='rc10_single_owner'
        if live_bridge:
            info(p,str(status.get('last_action') or ''))
            button(p,'Open advanced Tamers Desk controls',lambda:self.app.request('open_legacy',{})).pack(fill='x')
            enabled=self.data.get('battle',{}).get('enabled',False)
            button(p,'Disable Battle Reader' if enabled else 'Enable Battle Reader',lambda:self.app.request('set_battle_enabled',{'enabled':not enabled})).pack(fill='x')
        if self.dev:
            nb=ttk.Notebook(p);nb.pack(fill='both',expand=True)
            for n,k in [('Overview','modules'),('Databases','databases'),('Performance','status'),('Live Logs','logs'),('Reader','reader'),('Data Manager','databases'),('Troubleshoot','modules')]:
                f=frame(nb);nb.add(f,text=n);detail(f,n,format_value(self.data.get(k)))
                if n=='Data Manager' and not live_bridge:
                    for action in ['verify_database','rebuild_cache','export_database','import_database','backup_database']:button(f,action.replace('_',' ').title(),lambda a=action:self.app.request(a,{})).pack(fill='x')
                if n=='Troubleshoot':
                    for action in ['reconnect_game','restart_readers','reload_battle']:button(f,action.replace('_',' ').title(),lambda a=action:self.app.request(a,{})).pack(fill='x')
            button(p,'Export Diagnostic ZIP',lambda:self.app.request('export_diagnostics',self.app.diagnostic_payload())).pack(fill='x')
        line(p)
        if live_bridge:
            info(p,'Local diagnostic ZIP only. No authorized upload endpoint configured.')
            button(p,'Export Logs',lambda:self.app.request('export_diagnostics',self.app.diagnostic_payload())).pack(fill='x',side='bottom',pady=5);return
        info(p,'Experiencing a problem? Send a diagnostic report to the Tamers Desk team.')
        def send():
            payload=self.app.diagnostic_payload()
            if messagebox.askyesno(window_title('Send Logs'),'Send diagnostic logs, nickname and language? Optional encounter/system data follows Privacy settings. No credentials. Continue?',parent=self.window):self.app.request('send_logs',payload)
        button(p,'Send Logs',send).pack(fill='x',side='bottom',pady=5)
    def settings(self,p):
        if not self.tab:self.tab='General'
        tabs(p,['General','Appearance','Notifications','Game & Data','Privacy'],self.tab,self.switch)
        def field(k,n,folder=False,choices=None):
            label(p,n,MUTED).pack(anchor='w',pady=(7,2));v=tk.StringVar(value=self.state[k]);row=frame(p);row.pack(fill='x');w=combo(row,choices,v) if choices else ttk.Entry(row,textvariable=v);w.pack(side='left',fill='x',expand=True)
            if folder:
                def choose():
                    s=filedialog.askdirectory(title=window_title('Select folder'),parent=self.window);v.set(s) if s else None
                button(row,'Browse',choose).pack(side='right')
            v.trace_add('write',lambda *_:self.state.update({k:v.get()}))
        def toggle(k,n):
            v=tk.BooleanVar(value=self.state.get(k,False));ttk.Checkbutton(p,text=n,variable=v,command=lambda:self.state.update({k:v.get()})).pack(anchor='w',pady=5)
        if self.tab=='General':
            field('nickname','Nickname (required for live setup)');field('language','Preferred language (interface currently English)',choices=['English','Deutsch','Español','Português']);toggle('auto_connect','Automatically connect to game (backend hook)');toggle('remember','Remember window layouts')
        elif self.tab=='Appearance':
            heading(p,'Asuka Server');info(p,'Blue retro-tech theme · Amaterasu planned.');toggle('animations','Animate team minis');button(p,'Reset window layouts',self.app.reset_layouts).pack(fill='x',pady=4)
        elif self.tab=='Notifications':
            for k in ['News','Events','Updates','Activities','Inventory','Quests','Cards','Wishlist','Warnings']:
                v=tk.BooleanVar(value=self.state['notifications'].get(k,True));ttk.Checkbutton(p,text=k,variable=v,command=lambda k=k,v=v:self.state['notifications'].update({k:v.get()})).pack(anchor='w',pady=3)
            toggle('windows_notifications','Windows notifications (backend hook)')
        elif self.tab=='Game & Data':field('client_folder','PranexWorld client folder',True);field('original_folder','Original game data (optional)',True);info(p,'Database update actions are in Tools & Diagnostics.')
        else:toggle('include_encounters','Include encounter database in reports');toggle('include_system','Include system information in reports');info(p,'No automatic uploads. Quest spoiler protection cannot be disabled.')
        def save():
            if not self.state['nickname'].strip(): messagebox.showwarning(window_title('Settings'),'Enter a nickname before live setup. Demo mode can run without it.',parent=self.window)
            self.persist();self.app.request('settings_changed',{k:self.state[k] for k in ['nickname','language','client_folder','original_folder','auto_connect','windows_notifications','notifications']});self.app.draw_desk()
        button(p,'Save Settings',save).pack(side='bottom',fill='x',pady=8)
        if self.data.get('integration')=='rc10_single_owner':
            button(p,'Advanced Tamers Desk settings / Digipedia import',lambda:self.app.request('open_legacy_settings',{})).pack(side='bottom',fill='x',pady=4)
            self.settings_status=label(p,str(self.data.get('status',{}).get('last_action') or ''),MUTED,9,wraplength=460,justify='left');self.settings_status.pack(anchor='w',pady=3)
    def team(self,p):
        for r in self.rows('team'):
            row=frame(p);row.pack(fill='x',pady=3);sprite=label(row,'◇',MUTED,18);sprite.pack(side='left',padx=(0,8));self.team_zone_sprites[str(r['id'])]=sprite
            button(row,f"{r.get('name')} · Lv. {r.get('level','—')}",lambda k=r['id']:self.app.open('Team:'+k)).pack(side='left',fill='x',expand=True)
        if not self.rows('team'):info(p,'No team data.')
        self.update_team_zone_sprites()
    def update_team_zone_sprites(self):
        backend=self.app.backend
        for r in self.rows('team'):
            widget=self.team_zone_sprites.get(str(r['id']))
            if not widget or not widget.winfo_exists():continue
            im=None
            if self.data.get('mode') in ('live','log','log_history'):
                if hasattr(backend,'team_animation'):im=backend.team_animation(r,'Idle',6,64,time.monotonic()-self.app.clock if self.state['animations'] else 0)
                if im is None and hasattr(backend,'image'):im=backend.image('digimon',r.get('name'))
            if getattr(widget,'image',None) is not im:
                widget.configure(image=im or '',text='' if im else '◇');widget.image=im
    def team_member(self,p):
        header=frame(p);header.pack(fill='x');sprite=label(header,'◇',MUTED,18);sprite.pack(side='left',padx=(0,8));text=frame(header);text.pack(side='left',fill='x',expand=True)
        name=label(text,'',GOLD,16,True);name.pack(anchor='w');meta=label(text,'',MUTED);meta.pack(anchor='w');gauges={}
        controls=frame(p);controls.pack(fill='x',pady=3)
        action=tk.StringVar(self.window,value='Idle');direction=tk.StringVar(self.window,value='E');clock=time.monotonic()
        label(controls,'Sprite preview',MUTED,9).pack(side='left');action_box=combo(controls,ACTIONS,action,self.reset_team_animation);action_box.configure(width=7);action_box.pack(side='left',padx=4);direction_box=combo(controls,DIRECTIONS,direction,self.reset_team_animation);direction_box.configure(width=5);direction_box.pack(side='left')
        for n,k,m in [('HP','hp','max_hp'),('MP','mp','max_mp'),('EXP','exp_pct',None)]:
            v=label(p,'',MINT if n=='HP' else BLUE if n=='MP' else GOLD);v.pack(anchor='w');bar=ttk.Progressbar(p,maximum=1,value=0);bar.pack(fill='x',pady=3);gauges[n]=(k,m,v,bar)
        stats=detail(p,'Stats & equipment','Not available');btn=button(p,'Open Digipedia',lambda:self.app.open_digimon(self.team_widgets['name']));btn.pack(fill='x')
        self.team_widgets=dict(name_label=name,meta=meta,gauges=gauges,stats=stats,button=btn,name=None,last_stats=None,sprite=sprite,action=action,direction=direction,clock=clock)
        self.update_team_member()
    def update_team_member(self):
        w=self.team_widgets;r=next((r for r in self.rows('team') if self.key=='Team:'+str(r['id'])),{})
        def set_text(widget,value):
            if widget.cget('text')!=value:widget.configure(text=value)
        name=r.get('name');w['name']=name;set_text(w['name_label'],f"{name} · Lv. {r.get('level','—')}" if name else 'Team member not available')
        set_text(w['meta'],' · '.join(str(r.get(k) or '—') for k in ('type','stage','status')))
        for n,(k,m,v,bar) in w['gauges'].items():
            val=r.get(k);mx=r.get(m) if m else 100 if val is not None else None
            set_text(v,f'{n}: {val if val is not None else "—"} / {mx if mx is not None else "—"}'+(f" · EXP {r['exp']}" if n=='EXP' and r.get('exp') is not None else ''))
            maximum=mx if isinstance(mx,(int,float)) and mx>0 else 1;value=val if isinstance(val,(int,float)) and mx else 0
            if float(bar.cget('maximum'))!=maximum or float(bar.cget('value'))!=value:bar.configure(maximum=maximum,value=value)
        txt=format_value(r.get('stats'))+'\n'+format_value(r.get('equipment'))
        if r.get('equipment_reports'):
            txt+='\nReported equipment slots (partial, not complete):'
            for eq in r['equipment_reports']:
                txt+=f"\nSlot {eq['slot']}: {eq.get('item_name') or 'Item ID '+str(eq['item_id'])} · {eq['source']}"
        if r.get('species_source')=='unique_catalog_name_candidate':txt+='\nSpecies: '+str(r.get('species_id'))+' (catalog name candidate)'
        if r.get('battle_form'):
            form=r['battle_form'];txt+='\nBattle slot report: '+form['name']+' · species '+str(form.get('species') if form.get('species') is not None else 'Unknown')+'\nHP: '+str(form.get('hp'))+' / '+str(form.get('hp_max'))+' | MP: '+str(form.get('mp'))+' / '+str(form.get('mp_max'))
            if form.get('stat_modifiers'):txt+='\nReported battle stat modifiers:\n'+format_value(form['stat_modifiers'])

        if txt!=w['last_stats']:replace_text(w['stats'],txt);w['last_stats']=txt
        w['button'].configure(state='normal' if name else 'disabled');self.update_team_sprite()
    def reset_team_animation(self):
        if self.team_widgets:self.team_widgets['clock']=time.monotonic();self.update_team_sprite()
    def update_team_sprite(self):
        w=self.team_widgets;r=next((r for r in self.rows('team') if self.key=='Team:'+str(r['id'])),{});backend=self.app.backend;im=None
        if r and self.data.get('mode') in ('live','log','log_history'):
            if hasattr(backend,'team_animation'):
                im=backend.team_animation(r,w['action'].get(),DIRECTIONS.index(w['direction'].get()),84,time.monotonic()-w['clock'] if self.state['animations'] else 0)
            if im is None and hasattr(backend,'image'):im=backend.image('digimon',r.get('name'))
        widget=w['sprite']
        if getattr(widget,'image',None) is not im or (im is None and widget.cget('text')!='◇'):
            widget.configure(image=im or '',text='' if im else '◇');widget.image=im
