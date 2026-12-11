"""RC10 services, one reader owner, cached read-only Desk adapter.
Tk calls occur in the main thread. Catalog projection uses a separate worker;
request/snapshot do not perform process, file, network or Tk operations.
"""
from copy import deepcopy
from pathlib import Path
import queue
import sqlite3
import threading
import time
import tkinter as tk

from backend_example import DeskBridge
from .app import App
from . import log_projection, reader_health
from .log_monitor import LogMonitor
from .field_sprites import FieldSprites
from .core import valid_nickname, valid_setup_paths, installation_identity, load_json
from . import beta_features, observations, desk_knowledge, item_state, world_knowledge, activity, reader_build

LANG = {'English':'en', 'Deutsch':'de', 'Español':'es', 'Português':'pt'}


def normalize(sample, *, process, fresh, configured, demo=False, battle_enabled=True):
    """Never promote demo, stale, unvalidated, or wrong-process snapshots."""
    ready = bool(configured and not demo and process == 'detected' and fresh)
    stage = sample.get('map_id') if ready and sample.get('state') == 'live_candidate' and sample.get('validation') == 'campo_root_crosscheck' else None
    team = []
    if stage and sample.get('party_status') == 'candidate':
        for p in sample.get('party') or []:
            if not isinstance(p, dict) or type(p.get('index')) is not int or not p.get('name'):
                continue
            team.append(dict(id='party:'+str(p['index']), species_id=str(p['species']) if p.get('species') is not None else None,
                name=p['name'], level=p.get('level'), hp=p.get('hp'), max_hp=p.get('hp_max'), mp=p.get('mp'), max_mp=p.get('mp_max'),
                exp=p.get('exp'), exp_pct=None, type=None, stage=None, status=None, stats={}, equipment=[]))
    e=sample.get('battle_enemy')
    active = bool(ready and battle_enabled and sample.get('battle_state')=='candidate' and sample.get('battle_reason')=='structural_candidate' and isinstance(e,dict) and e.get('name') and (stage or (sample.get('state')=='recovering' and sample.get('reason')=='battle_probe')))
    enemy=None
    if active:
        enemy=dict(id='enemy:'+str(e.get('species'))+':'+str(e.get('slot')), name=e['name'], species_id=str(e['species']) if e.get('species') is not None else None,
            level=e.get('level'), hp=e.get('hp'), max_hp=e.get('hp_max'), mp=e.get('mp'), max_mp=e.get('mp_max'), type=None, stage=None, status=None,
            stats={label:e[k] for k,label in [('str','STR'),('defense','DEF'),('spt','SPT'),('wis','WIS'),('spd','SPD')] if e.get(k) is not None},resistances={})
    live=bool(stage or active)
    return dict(mode='live' if live else 'offline', connection=dict(connected=live,area=stage,map_id=stage), team=team,
        battle=dict(state='active' if active else 'idle' if live else 'offline',enemy=enemy, evidence='validated_reader_candidate' if active else None),
        quests=[],inventory={'bits':sample.get('personal_bits') if stage and sample.get('personal_probe',{}).get('bits_status')=='stable_candidate' and type(sample.get('personal_bits')) is int and sample['personal_bits']>=0 else None,'items':[]},cards=[],boosters=[],deck_rules=None,activities=[],rankings=[],news=[],map={'placeholder':True,'current_id':None,'areas':[]})


def reader_progress(sample, *, process, fresh, configured, demo=False, battle_enabled=True, discovery=None):
    """Use measured bytes for the current phase only; no fabricated ETA."""
    def result(label, percent=None, busy=False):
        return {'label':label,'percent':percent,'busy':busy}
    def fraction(done,total):
        if type(done) is int and type(total) is int and total>0 and 0<=done<=total:
            return round(100*done/total,1)
        return None
    if demo:return result('Demo mode')
    if not configured:return result('Setup required')
    if process!='detected':
        if (discovery or {}).get('reason')=='path_mismatch':
            return result('Game executable outside configured installation')
        labels={'installation_missing':'Game installation not found',
                'waiting':'No game client visible',
                'not_detected':'Waiting for game',
                'error':'Process discovery unavailable',
                'access_denied':'Game process access denied',
                'multiple':'Multiple matching game processes'}
        return result(labels.get(process,'Process discovery unavailable'))
    state=sample.get('state','idle');phase=sample.get('phase')
    if state=='scanning':
        names={'class_names':'Class names 1/3','class_references':'Class references 2/3','object_references':'Game objects 3/3'}
        return result(names.get(phase,'Searching game data'),fraction(sample.get('processed_bytes'),sample.get('total_bytes')),True)
    if state=='validating':return result('Validating game state',fraction(sample.get('samples'),3),True)
    if state in ('checking_build','connecting'):return result('Checking game build' if state=='checking_build' else 'Connecting',busy=True)
    if state=='disconnected':return result('Disconnected')
    if state=='unavailable':
        labels={'read_access_denied':'Reader access denied',
                'access_denied':'Game process access denied',
                'stale_pid':'Game process restarted. Checking again.',
                'configured_game_path_mismatch':'Game executable outside configured installation'}
        return result(reader_build.unsupported_message(sample) or labels.get(sample.get('reason'),'Reader unavailable'))
    if sample.get('reason')=='sample_expired':return result('Live observation stale',busy=True)
    if not fresh:return result('Waiting for reader',busy=True)
    battle=sample.get('battle_state')
    if battle_enabled and state in ('live_candidate','recovering') and battle in ('request_search','class_name_search','class_reference_search','controller_search'):
        names={'request_search':'Battle request','class_name_search':'Battle class names','class_reference_search':'Battle class references','controller_search':'Battle controller'}
        return result(names[battle],fraction(sample.get('battle_scanned'),sample.get('battle_total')),True)
    if state=='recovering':return result('Recovering game state',busy=True)
    if state=='live_candidate' and sample.get('validation')=='campo_root_crosscheck':
        if sample.get('party_status')!='candidate':return result('Validating team',busy=True)
        if battle_enabled and battle=='stabilizing':return result('Validating opponent',busy=True)
        return result('Ready',100)
    return result('Waiting for reader',busy=True)


def apply_personal(snap,sample,ext,current):
    """Overlay only stable live candidates; never reveal private source profiles."""
    if not current or not ext:return
    d=sample.get('personal_data');r=sample.get('personal_report') or {}
    if not isinstance(d,dict):return
    inv=snap['inventory'];items=inv.get('items',[])
    counts=d.get('items') if r.get('items')=='stable_candidate' else None
    if isinstance(counts,dict):
        projected=item_state.project_inventory(items,counts,int(r.get('object_keys_unmapped',0)))
        if projected is not None:
            inv['items'],inv['unmapped_count']=projected
            inv['ownership_candidate']=True
    if r.get('bag')=='stable_candidate' and isinstance(d.get('bag'),dict):inv['bag']=d['bag']
    if r.get('equipment')=='stable_candidate' and isinstance(d.get('equipment'),dict):
        names={str(i['source_id']):i['name'] for i in items}
        for t in snap['team']:
            vals=d['equipment'].get(t['id'].removeprefix('party:'))
            if isinstance(vals,list):t['equipment']=[names.get(str(v),f'Item ID {v}') for v in vals if type(v) is int and v>0]
    flags=d.get('flags') if r.get('flags')=='stable_candidate' else None
    if isinstance(flags,dict):
        for q in ext.get('quests_private',{}).values():
            evidence=q.get('flag_evidence',{});accepted=evidence.get('accepted_flag');claimed=evidence.get('claimed_flag')
            # Exact mission prefix from catalog, checked against live flags.
            prefix=evidence.get('flag_prefix')
            if isinstance(prefix,str) and prefix:
                accepted=accepted or prefix+'_aceptada';claimed=claimed or prefix+'_cobrada'
            done=bool(claimed and flags.get(claimed) is True)
            if not done and not (accepted and flags.get(accepted) is True):continue
            goals=[f for f in evidence.get('explicit_objective_flags',[]) if isinstance(f,str) and f]
            row=dict(id=q['id'],name=q['name'],kind='Side',state='Completed' if done else 'Active',visible=True,objective_visible=True,objective='Reward claimed (flag candidate).' if done else 'Accepted in game. Current objective not independently verified.')
            if goals and len(goals)==len(evidence.get('explicit_objective_flags',[])) and all(type(flags.get(f)) is bool for f in goals):
                row.update(progress_visible=True,progress=sum(flags.get(f) is True for f in goals),total=len(goals))
            # Only reveal turn-in requirements after all explicitly known goals
            # are met. Never reveal future quest goals or reward contents.
            gate=goals if goals and len(goals)==len(evidence.get('explicit_objective_flags',[])) else evidence.get('profile_payment_gate_flags',[])
            if not done and gate and all(flags.get(f) is True for f in gate):
                requirements=q.get('payment_items',[])
                if requirements:
                    row['requirements_visible']=True
                    row['requirements']=item_state.payment_status(requirements,inv['items'])
            snap['quests'].append(row)
        snap['quest_live_candidate']=True
    links={}
    for q in snap['quests']:
        if q.get('requirements_visible') is True:
            for req in q.get('requirements',[]):links.setdefault(req['id'],[]).append({'name':q['name'],'required':req['required']})
    if links:inv['items']=[dict(i,quest_requirements=links[i['id']]) if i['id'] in links else i for i in inv['items']]
    # The existing booster view reads these exact item IDs; add live stock to the
    # snapshot as well so open Deckbox windows refresh on inventory changes.
    if 'boosters' in snap:
        stock={i['id']:i.get('quantity') for i in inv['items']}
        snap['boosters']=[dict(b,owned=stock.get(b['id'])) for b in snap['boosters']]


def apply_collection(cards, sample, *, current):
    """Overlay only complete ID-matched live candidates; never mutate static cache."""
    probe=sample.get('card_probe') or {};data=sample.get('card_collection')
    status=probe.get('status','unavailable') if current else 'offline'
    result={'status':status,'decks':None}
    if not current or status!='stable_candidate' or not isinstance(data,dict):return cards,result
    counts=data.get('counts');ids={str(c.get('source_id')) for c in cards}
    if not isinstance(counts,dict) or not cards or len(ids)!=len(cards) or set(counts)!=ids or any(type(v) is not int or not 0<=v<=9999 for v in counts.values()):
        result['status']='catalog_id_mismatch';return cards,result
    rows=[dict(c,owned=counts[str(c['source_id'])]) for c in cards]
    decks=data.get('decks')
    if isinstance(decks,list) and all(isinstance(d,dict) and type(d.get('slot')) is int and isinstance(d.get('name'),str) and isinstance(d.get('cards'),list) and all(type(i) is int and str(i) in ids for i in d['cards']) for d in decks):
        result['decks']=[dict(slot=d['slot'],name=d['name'],cards=['card:'+str(i) for i in d['cards']]) for d in decks]
    return rows,result


def project_catalog(db, fingerprint, build, stage, language, base=None):
    """Project public encyclopedia definitions, not raw quest/plot data.
    Only *local* current-area encounters are linked; no unvisited coordinates,
    future quests, scripted enemies, shared seed locations or guessed drops.
    """
    if db.info().get('fingerprint')!=fingerprint:
        return None
    entries=[]; names={}; area=stage; seen=[]
    if stage and build and db.info().get('game_build')==build:
        name,resolved=db.name('map',stage,language)
        if resolved!='unknown':area=name
        else:
            local=next((x for x in beta_features.map_names(db,build,stage) if x['language']==language),None)
            if local:area=local['name']+' (local name)'
        seen=observations.level_groups(db.observed(build,stage,limit=500))
    if base is None:
        db_mode=db.info().get('catalog_mode')
        for key in db.entries('digimon'):
            row=db.entity('digimon',key) or {};raw=row.get('raw',{})
            name,resolved=db.name('digimon',key,language)
            if resolved=='unknown':name=raw.get('nombre') or raw.get('name') or row.get('name')
            if not isinstance(name,str) or not name.strip():continue
            # Text-only names remain a catalog alias, not a second species definition.
            if not isinstance(raw,dict):continue
            if not raw and db_mode!='explicit':continue
            h=row.get('handbook',{}); raw_stats=raw.get('stats',{})
            stats={str(k):v for k,v in raw_stats.items() if type(v) in (int,float)} if isinstance(raw_stats,dict) else {}
            resist={}
            for field in ('res_elementales','res_estados'):
                part=h.get('resistance',{}).get(field,{})
                if part.get('order_status')=='source_profile_order':
                    for v in part.get('labelled_values',[]):resist[str(v['label'])+' (raw)']=v['value']
            techniques=[]
            for link in h.get('attack_references',{}).values():
                if link.get('status')=='unique_candidate' and link.get('definition'):
                    n,l=db.name('attack',link['definition'],language)
                    if l!='unknown':techniques.append(n+' (source reference)')
            e=dict(id='digimon:'+str(key),name=name,type=None,stage=None,stats=stats,resistances=resist,locations=[],drops=[],digivolution=[],techniques=techniques)
            entries.append(e)
        base=deepcopy(entries)
    else:entries=deepcopy(base)
    for e in entries:names.setdefault(e['name'].strip().casefold(),[]).append(e)
    for g in seen:
        matches={e['id']:e for n in g['names'] for e in names.get(n.strip().casefold(),[])}
        loc=dict(area=area,method='Observed · method unknown',min_level=g['min_level'],max_level=g['max_level'],levels=g['levels'])
        if len(matches)==1:next(iter(matches.values()))['locations'].append(loc)
        else:entries.append(dict(id='observed:'+str(g['species_id']),name=g['name'],type=None,stage=None,locations=[loc],stats={},resistances={},drops=[],digivolution=[],techniques=[]))
    if db.info().get('fingerprint')!=fingerprint:return None
    return dict(base=base,digimon=sorted(entries,key=lambda r:(r['name'].casefold(),r['id'])),area=area,
        encounters=[{'name':g['name'],'min_level':g['min_level'],'max_level':g['max_level']} for g in seen])


class ServiceApp(App):
    """Compatibility host, not a second reader. Legacy widgets stay available."""
    def __init__(self,root,home,auto_connect):
        self.desk_auto_connect=auto_connect
        super().__init__(root,home)
    def ensure_reader(self,n):
        if self.desk_auto_connect:super().ensure_reader(n)


class DeskBackend(DeskBridge):
    SUPPORTED={'activity_confirm','activity_start','activity_finish','activity_cancel','reload_battle','set_battle_enabled','update_database','settings_changed','export_diagnostics','reconnect_game','restart_readers','open_legacy','open_legacy_settings'}
    def __init__(self,root,home,auto_connect=True,*,start=True):
        super().__init__();self.root=root;self.closed=False;self.job=None;self.message='';self.images={};self.catalog={};self.catalog_key=None;self.catalog_pending=None;self.results=queue.Queue();self.events=[];self.last_catalog_error=None;self.base_catalog=None;self.base_key=None;self.image_revision=0;self.portrait_revision=0;self.last_portrait_result=None;self.last_portrait_context=None;self.extended=None;self.extended_key=None;self.extended_error=None;self.art_cache={};self.art_context=None;self.card_art_status={};self.field_sprites=FieldSprites()
        self.window=tk.Toplevel(root);self.window.withdraw()
        self.app=ServiceApp(self.window,home,auto_connect)
        self.log_monitor=None;self.log_session_key=None;self.log_health={};self.log_sprite_context=None;self.log_sprite_image=None
        self.activity_probe=activity.ActivityProbe(home)
        from .activity_intelligence import ActivityIntelligence
        self.activity_intelligence=ActivityIntelligence(home)
        self.activity_manual_cache=(None,[])
        if self.app.after_setup:self.window.after_cancel(self.app.after_setup);self.app.after_setup=None
        self.window.protocol('WM_DELETE_WINDOW',self.window.withdraw)
        if not start:
            self.window.after_cancel(self.app.after_tick);self.app.after_tick=None
        self.refresh()
        if start:self.job=root.after(200,self.pump)

    def initial_settings(self):
        cfg=self.app.cfg
        if not cfg.get('configured'):return {}
        return dict(nickname=cfg['nickname'],language=next((k for k,v in LANG.items() if v==cfg['language']),'English'),client_folder=cfg['data_dir'])

    def request(self,action,payload):
        if self.closed:return {'state':'error','message':'Tamers Desk closed.'}
        if action=='send_logs':return {'state':'error','message':'No authorized upload endpoint. Use local Export Logs.'}
        if action not in self.SUPPORTED:return {'state':'error','message':'Not connected in this integration stage.'}
        return super().request(action,payload)

    def image(self,kind,name):
        # Tk main thread only. Reuse an already loaded RC10 image, no new I/O.
        return self.images.get((kind,name))

    def team_animation(self,member,action='Idle',direction=6,size=84,elapsed=0):
        a=self.app
        if self.closed or a.demo or not a.cfg['configured'] or not a.asset_fingerprint or (a.updating and not a.cached_start):return None
        if self._cache.get('mode') not in ('live','log','log_history') or member.get('species_id') is None or not any(r.get('id')==member.get('id') and r.get('species_id')==member.get('species_id') for r in self._cache.get('team',[])):return None
        world=self.world_catalog()
        context=(a.cfg['data_dir'],a.asset_fingerprint,self.extended_key if world else None)
        self.field_sprites.reset(context,world)
        return self.field_sprites.photo(member.get('species_id'),action,direction,size,elapsed)

    def digipedia_image(self,entry_id,name):
        """Explicit selection in Digipedia only. Reject duplicate catalog names."""
        if self.closed or not isinstance(name,str):return None
        world=self.world_catalog()
        if world and entry_id in world['by_id']:
            row=world['by_id'][entry_id]
            if row['name']!=name:return None
            profiles=[r for r in world['summaries'] if r.get('type')=='Partner / form' and world_knowledge.name_key(r['name'])==world_knowledge.name_key(name)]
            if len(profiles)>1:return None
        else:
            if not str(entry_id).startswith('digimon:'):return None
            rows=[r for r in self.snapshot().get('digimon',[]) if r.get('name','').strip().casefold()==name.strip().casefold()]
            if len(rows)!=1 or rows[0]['id']!=entry_id:return None
        a=self.app
        if not a.cfg['configured'] or a.demo or not a.asset_fingerprint or (a.updating and not a.cached_start):return None
        return a.sprites.digipedia_image(a.cfg['data_dir'],a.asset_fingerprint,name,128,a.cfg['sprite_dir'])

    def world_catalog(self):
        a=self.app
        if self.closed or not self.extended or not a.cfg['configured'] or a.demo or not a.asset_fingerprint or (a.updating and not a.cached_start):return None
        key=(a.asset_fingerprint,'pt-BR' if a.cfg['language']=='pt' else a.cfg['language'],(a.cfg['game_dir'],a.cfg['data_dir']))
        return self.extended.get('world') if self.extended_key==key else None

    def digipedia_detail(self,entry_id):
        world=self.world_catalog()
        if not world:return None
        row=world['by_id'].get(entry_id)
        if not row:return None
        # Observations are attached only by a unique matching enemy definition name.
        if row.get('type')=='Enemy':
            matches=[r for r in world['summaries'] if r.get('type')=='Enemy' and world_knowledge.name_key(r['name'])==world_knowledge.name_key(row['name'])]
            if len(matches)==1:
                a=self.app;current=self._cache.get('map',{});st=current.get('current_id')
                if st and not current.get('stale'):
                    area=next(iter(current.get('areas',[])),{})
                    seen=[r for r in area.get('encounters',[]) if world_knowledge.name_key(r.get('name'))==world_knowledge.name_key(row['name'])]
                    if seen:row=dict(row,locations=row.get('locations',[])+[dict(area=area.get('name',st),stage_id=st,method='Observed · method unknown',min_level=r.get('min_level'),max_level=r.get('max_level')) for r in seen])
        return row

    def map_mask_markers(self,stage):
        world=self.world_catalog()
        if not world:return []
        geo=world['maps'].get(stage,{})
        spec=geo.get('mask')
        if not spec:return []
        context=(self.extended_key,stage,spec['path'])
        if getattr(self,'map_mask_context',None)==context:return self.map_mask_cache
        self.map_mask_context=context;self.map_mask_cache=[]
        from PIL import Image
        try:
            root=Path(self.app.cfg['data_dir']).resolve();f=(root/spec['path']).resolve()
            if not f.is_relative_to(root) or f.suffix.lower()!='.png' or not f.is_file() or f.stat().st_size>32*1024**2:return []
            with Image.open(f) as im:
                if im.format!='PNG' or im.width*im.height>16_000_000:return []
                self.map_mask_cache=world_knowledge.mask_markers(im,spec,geo['width'],geo['height'])
        except (OSError,ValueError,Image.DecompressionBombError):pass
        return self.map_mask_cache

    def map_image(self,stage,size):
        world=self.world_catalog()
        if not world:return None
        geo=world['maps'].get(stage)
        if not geo:return None
        from PIL import Image,ImageTk
        root=Path(self.app.cfg['data_dir']).resolve();w,h=size
        if not (1<=w<=4096 and 1<=h<=4096 and w*h<=8_000_000):return None
        # Map art is decoded at most once per stage/path/validated installation; resize only on zoom.
        context=(self.extended_key,stage,geo.get('art_hd'),geo.get('art'))
        if getattr(self,'map_art_context',None)!=context:
            self.map_art_context=context;self.map_art_original=None;self.map_art_render=None
            for path,scale in ((geo.get('art_hd'),geo.get('hd_scale')),(geo.get('art'),1)):
                if not path or type(scale) is not int or not 1<=scale<=8:continue
                try:
                    f=(root/path).resolve()
                    if not f.is_relative_to(root) or f.suffix.lower()!='.png' or not f.is_file() or f.stat().st_size>64*1024**2:continue
                    with Image.open(f) as im:
                        if im.format!='PNG' or im.size!=(geo['width']*scale,geo['height']*scale) or im.width*im.height>48_000_000:continue
                        original=im.convert('RGB');original.thumbnail((4096,4096),Image.Resampling.LANCZOS);self.map_art_original=original
                    break
                except (OSError,ValueError,Image.DecompressionBombError):continue
        original=self.map_art_original
        if original is None:return None
        cached=self.map_art_render
        if cached and cached[0]==size:return cached[1]
        im=ImageTk.PhotoImage(original.resize(size,Image.Resampling.BILINEAR),master=self.root);self.map_art_render=(size,im);return im

    def local_catalog_image(self,kind,entry_id):
        """Only exact paths from the current validated local installation; no external portraits."""
        if self.closed or not self.extended or self.extended_key!=self.base_key:return None
        a=self.app
        if not a.cfg['configured'] or a.demo or not a.asset_fingerprint or self.extended_key!=(a.asset_fingerprint,'pt-BR' if a.cfg['language']=='pt' else a.cfg['language'],(a.cfg['game_dir'],a.cfg['data_dir'])):return None
        if a.updating and not a.cached_start:return None
        context=self.extended_key
        if context!=self.art_context:self.art_context=context;self.art_cache.clear();self.card_art_status.clear()
        cache_key=(kind,entry_id)
        if cache_key in self.art_cache:return self.art_cache[cache_key]
        if kind not in ('items','cards'):return None
        r=next((x for x in self.extended[kind] if x['id']==entry_id),None)
        if not r:return None
        from PIL import Image,ImageTk
        root=Path(a.cfg['data_dir']).resolve()
        paths=[r.get('art_hd'),r.get('art')]
        if kind=='cards':
            # Exact per-card paths, with ID-based fallback only if the corresponding metadata path is absent.
            i=r.get('source_id')
            if type(i) is int and 1<=i<=9999 and entry_id==f'card:{i}':
                paths=[paths[0] or f'datos/cartas/arte/hd/{i:03d}.png',paths[1] or f'datos/cartas/arte/{i:03d}.png']
        for path in paths:
            if not path:continue
            try:
                file=(root/path).resolve()
                if not file.is_relative_to(root) or file.suffix.lower()!='.png' or not file.is_file() or file.stat().st_size>16*1024**2:continue
                with Image.open(file) as im:
                    if im.format!='PNG' or im.width*im.height>16_000_000:continue
                    img=im.convert('RGBA');img.thumbnail((160,160) if kind=='cards' else (112,112),Image.Resampling.NEAREST)
                result=ImageTk.PhotoImage(img,master=self.root)
                if len(self.art_cache)>=48:self.art_cache.pop(next(iter(self.art_cache)))
                self.art_cache[cache_key]=result
                if kind=='cards':self.card_art_status[entry_id]='hd' if path==paths[0] else 'standard'
                return result
            except (OSError,ValueError,tk.TclError,Image.DecompressionBombError):continue
        if kind=='cards':self.card_art_status[entry_id]='unavailable'
        return None

    def revealed_quest(self,quest_id):
        # Explicit user lookup only; no automatic reveal of future steps or rewards.
        if not self.extended or self.extended_key!=self.base_key or not isinstance(quest_id,str):return None
        a=self.app
        if not a.cfg['configured'] or a.demo or not a.asset_fingerprint or self.extended_key!=(a.asset_fingerprint,'pt-BR' if a.cfg['language']=='pt' else a.cfg['language'],(a.cfg['game_dir'],a.cfg['data_dir'])):return None
        if a.updating and not a.cached_start:return None
        r=self.extended['quests_private'].get(quest_id.strip())
        if not r:return None
        result={'name':r['name'],'source':r['source']}
        requirements=r['definition'].get('requisitos')
        if isinstance(requirements,dict) and type(requirements.get('escenario_min')) is int:
            result['minimum_scenario']=requirements['escenario_min']
        reward=r['definition'].get('recompensa')
        if isinstance(reward,dict) and isinstance(reward.get('alternativas'),list) and reward['alternativas']:
            result['conditional_reward']=True
        return result

    def journal_scope(self):
        # Local notes separated by installation and nickname, not game account verification.
        import hashlib
        a=self.app
        if not a.cfg['configured'] or a.demo:return None
        return hashlib.sha256((str(Path(a.cfg['data_dir']).resolve())+'\0'+a.cfg['nickname']).encode('utf-8')).hexdigest()

    def integration_report(self):
        s=self.snapshot();a=self.app
        return {'schema':1,'integration':s.get('integration'),'mode':s.get('mode'),
                'modules':s.get('modules',{}),'catalog_projection':s.get('status',{}).get('catalog_projection'),
                'catalog_entries':len(s.get('digimon',[])),'team_count':len(s.get('team',[])),
                'battle_state':s.get('battle',{}).get('state'),'battle_enabled':a.cfg['battle_enabled'],
                'field_sprite_policy':'installation_only','field_sprite_results':{k:sum(v==k for v in self.field_sprites.results.values()) for k in ('pranex_hd','pranex_png','original_hd','original_png','unavailable')},'portrait_policy':'digipedia_only','external_links':len(a.sprites.external),
                'external_images':len({r['file'] for r in a.sprites.external.values()}),
                'live_image_count':len(self.images),'local_log_summary':{'status':s.get('reader',{}).get('local_log_status'),'team_species_candidates':sum(bool(p.get('species_id')) for p in s.get('team',[]) if s.get('mode') in ('log','log_history')),'enemy_report_kind':(s.get('battle',{}).get('enemy') or {}).get('log_kind'),'statistics':s.get('log_battle_statistics',{}),'team_status':s.get('local_log',{}).get('team_status'),'activity_match_count':s.get('local_log',{}).get('activity_match_count',0),'recent_activity_contexts':[{'stage':r.get('stage'),'context':r.get('activity_context'),'outcome':r.get('outcome'),'reward_confirmation':r.get('reward_confirmation'),'raid_boss':r.get('raid_boss'),'raid_formation':r.get('raid_formation'),'reported_result':r.get('reported_result'),'candidates':r.get('activity_candidates',[])} for r in s.get('local_log',{}).get('completed_battles',[])[-10:]]},'card_art_policy':'installation_png_only','card_art_results':{k:sum(v==k for v in self.card_art_status.values()) for k in ('hd','standard','unavailable')},'reader':s.get('reader',{}),'extended_catalog':s.get('extended_report',{}),'personal_reader':s.get('personal_reader',{}),'card_reader':s.get('card_reader',{})}

    def _catalog(self,key,base,extended=None):
        fingerprint,build,stage,lang,_,install,_=key
        try:
            index=load_json(self.app.db.index_path)
            if index.get('installation')!=installation_identity(Path(install[0]),Path(install[1])) or index.get('fingerprint')!=fingerprint:
                self.results.put((key,None,'installation_index_not_validated'));return
            result=project_catalog(self.app.db,fingerprint,build,stage,lang,base)
            if result is not None:
                try:
                    if extended is not None:result['extended']=extended
                    else:
                        sources=desk_knowledge.load_sources(self.app.db)
                        result['extended']=desk_knowledge.project(sources,lang)
                        try:result['extended']['world']=world_knowledge.project(sources,lang,result['extended']['map_names'],{r.get('source_id'):r.get('name') for r in result['extended']['items']})
                        except Exception as e:result['extended']['world_error']=type(e).__name__
                except Exception as e:result['extended']=None;result['extended_error']=type(e).__name__
                if self.app.db.info().get('fingerprint')!=fingerprint:result=None
            self.results.put((key,result,None))
        except Exception as e:self.results.put((key,None,type(e).__name__))

    def log_view(self):
        key=log_projection.session_key(self.app)
        if key!=self.log_session_key:
            if self.log_monitor:self.log_monitor.close()
            # Windows process creation is FILETIME (100 ns since 1601). Ignore
            # a previous process's log until the current process has written it.
            created=key[1] if key else None
            min_mtime=created/10_000_000-11644473600 if type(created) is int and created>=116444736000000000 else None
            self.log_monitor=LogMonitor(min_mtime=min_mtime) if key else None;self.log_session_key=key
        self.log_health={}
        if self.log_monitor:
            data=self.log_monitor.snapshot()
            self.log_health={'status':data.get('status'),'events':data.get('events',0),**data.get('monitor_health',{})}
            if data.get('error_type'):self.log_health['error_type']=data['error_type']
            return log_projection.project(data,battle_enabled=self.app.cfg['battle_enabled'])
        return None

    def refresh(self):
        a=self.app;s=a.live_state
        snap=normalize(s,process=a.process,configured=a.cfg['configured'],demo=a.demo,fresh=0<=time.monotonic()-a.live_at<2.5,battle_enabled=a.cfg['battle_enabled'])
        live_stage=snap['connection']['map_id'];stage=live_stage or (s.get('display_map_id') if a.process=='detected' and a.cfg['configured'] and not a.demo and s.get('state') in ('recovering','validating') and 0<=time.monotonic()-a.live_at<2.5 and s.get('display_map_stale') is True else None);lang='pt-BR' if a.cfg['language']=='pt' else a.cfg['language']
        log_view=self.log_view()
        if log_view:
            if not live_stage and log_view['stage'] and log_view['evidence']['fields']['map']['status']=='event_report':
                stage=log_view['stage'];snap['connection'].update(area=stage,map_id=stage)
            elif not stage and log_view['evidence']['fields']['map']['status']=='historical':
                stage=log_view['stage']
            if not snap['connection']['connected']:snap['mode']=log_view['mode']
            if not snap['team'] and log_view['evidence']['team_status'] in ('reported','historical','awaiting_report'):snap['team']=log_view['team']
            if snap['battle']['state']!='active' and log_view['battle']['state']=='active':snap['battle']=log_view['battle']
            if snap['inventory']['bits'] is None and log_view['evidence']['bits_status'] in ('reported','historical'):
                snap['inventory']['bits']=log_view['bits'];snap['inventory']['bits_status']=log_view['evidence']['bits_status']
            snap['local_log']=log_view['evidence']
            snap['inventory']['last_item_use']=log_view['evidence']['last_item_use']
            snap['inventory']['equipment_reports']=log_view['evidence']['equipment_reports']
            snap['log_battle_statistics']=log_projection.battle_statistics(log_view['evidence'].get('completed_battles',[]))
        if not snap['team'] and a.process=='detected' and a.cfg['configured'] and not a.demo and s.get('state') in ('recovering','validating') and s.get('reason') not in ('ambiguous_objects','save_binding_changed','sample_expired') and a.last_team:
            now_tick=time.monotonic()
            if not getattr(self,'team_hold_started',None):self.team_hold_started=now_tick
            if now_tick-self.team_hold_started<15:
                held=normalize(dict(state='live_candidate',validation='campo_root_crosscheck',map_id='held',party_status='candidate',party=a.last_team),process='detected',fresh=True,configured=True)
                snap['team']=[dict(t,log_team_status='stale',data_status='stale') for t in held['team']]
        else:self.team_hold_started=None
        fingerprint=a.asset_fingerprint if a.cfg['configured'] and not a.demo and (not a.updating or a.cached_start) else None
        install=(a.cfg['game_dir'],a.cfg['data_dir']);base_key=(fingerprint,lang,install) if fingerprint else None
        key=(fingerprint,s.get('build') if stage else None,stage,lang,len(a.observation_seen),install, a.last_scan if not a.updating else None) if fingerprint else None
        while True:
            try:result_key,result,error=self.results.get_nowait()
            except queue.Empty:break
            self.catalog_pending=None
            if result and (result_key[0],result_key[3],result_key[5])==base_key:
                self.base_key=base_key;self.base_catalog=result['base'];self.extended_key=base_key;self.extended=result.get('extended');self.extended_error=result.get('extended_error')
            if result_key==key:
                self.catalog_key=result_key;self.catalog=result or {};self.last_catalog_error=error
        if key!=self.catalog_key:
            self.catalog={};self.catalog_key=None
            if key and self.catalog_pending is None:
                self.catalog_pending=key;threading.Thread(target=self._catalog,args=(key,self.base_catalog if self.base_key==base_key else None,self.extended if self.extended_key==base_key else None),daemon=True).start()
        if self.catalog_key==key and self.catalog:
            snap['digimon']=self.catalog['digimon']
            if stage:
                area=self.catalog['area'] or stage;snap['connection']['area']=area
                snap['map']={'placeholder':True,'current_id':stage,'areas':[dict(id=stage,name=area,visible=True,encounters=self.catalog['encounters'],connections=[])]}
        else:
            snap['digimon']=self.base_catalog if base_key and self.base_key==base_key else []
            if stage:snap['map']={'placeholder':True,'current_id':stage,'areas':[dict(id=stage,name=stage,visible=True,encounters=[],connections=[])]}
        if log_view:
            snap['map']['report_status']=log_view['evidence']['fields']['map']['status']
            if stage:snap['map']['reported_position']=log_view['position']
        # Static definitions survive map transitions, but only for the same validated installation/fingerprint.
        ext=self.extended if base_key and self.extended_key==base_key else None
        if ext:
            snap['inventory'].update(items=ext['items'],rules=ext['inventory_rules'],catalog_ready=True,ownership_verified=False)
            snap['cards']=ext['cards'];snap['boosters']=ext['boosters'];snap['deck_rules']=dict(ext['deck_rules'] or {},client_deck_size=40,client_max_copies=4,client_collection_cap=9,client_last_collectible=314) if s.get('reader_components',{}).get('card_collection')=='experimental' else ext['deck_rules']
            snap['extended_report']=dict(ext['report'])
            snap['activities']=ext.get('activities',[])
            world=ext.get('world')
            if world:
                snap['extended_report']['world']=world['report']
                # Static summaries are cheap to compare/copy; detail records are loaded on selection.
                snap['digimon']=world['summaries']
                snap['world_knowledge']=True
                snap['world_revision']=str(base_key[:2])
                if stage:
                    snap['map']['areas'][0]['static_encounters']=world['encounters'].get(stage,[])
                    geo=world['maps'].get(stage)
                    if geo:
                        snap['map']['placeholder']=False
                        snap['map']['areas'][0]['geometry']=world_knowledge.public_geometry(geo,s,bool(live_stage))
                        snap['map']['areas'][0]['connections']=[{'id':i,'name':ext['map_names'].get(i,i)} for i in geo['connections']]
                        snap['map']['areas'][0]['unresolved_destinations']=geo.get('unresolved_destinations',[])
                        snap['map']['areas'][0]['regions']=geo.get('regions',[])
                        pos=log_view['position'] if log_view else s.get('player_position') if live_stage and s.get('player_position_status')=='candidate' else None
                        if isinstance(pos,dict) and pos.get('stage')==stage and type(pos.get('x')) in (int,float) and type(pos.get('z')) in (int,float) and 0<=pos['x']<geo['width'] and 0<=pos['z']<geo['height']:
                            snap['map']['position']=pos
                    # Preserve observed encounters independently of static map coverage.
                    for observed in self.catalog.get('digimon',[]):
                        for loc in observed.get('locations',[]):
                            # Only if this observed name has no catalog record; never merge by numeric ID.
                            if not any(world_knowledge.name_key(r['name'])==world_knowledge.name_key(observed['name']) for r in world['summaries']):
                                snap['digimon']=snap['digimon']+[observed];break
                if log_view:log_projection.enrich_team([t for t in snap['team'] if t.get('species_id') is None],world)
                world_knowledge.enrich_battle(snap['battle'].get('enemy'),world,live_stage)
            elif ext.get('world_error'):snap['extended_report']['world_error']=ext['world_error']
            if stage:
                # Catalog names have explicit stage->place linkage; use original local translation when available.
                area=ext['map_names'].get(stage,snap['connection']['area']);snap['connection']['area']=area
                for r in snap['map']['areas']:
                    r['name']=area;r['field_reference']=ext['areas'].get(stage,{})
        if log_view:
            item_names={}
            for item in snap['inventory'].get('items',[]):
                if item.get('source_id') is not None:item_names.setdefault(str(item['source_id']),[]).append(item.get('name'))
            for member in snap['team']:
                for row in member.get('equipment_reports',[]):
                    names=item_names.get(str(row['item_id']),[])
                    if len(names)==1 and names[0]:row['item_name']=names[0]
            records=snap['local_log'].get('completed_battles',[])
            for record in records:
                record['activity_candidates']=log_projection.activity_candidates(record,snap['activities'])
            snap['local_log']['activity_match_count']=sum(bool(r['activity_candidates']) for r in records)
            if records:snap['local_log']['last_activity_candidates']=records[-1]['activity_candidates']
        if stage and not live_stage and not log_view:
            snap['map']['stale']=True
            snap['connection']['area']=self.catalog.get('area') or (ext['map_names'].get(stage) if ext else None) or stage
        apply_personal(snap,s,ext,bool(live_stage))
        # Preserve only previously validated inventory, scoped to this worker/save.
        # Never turn a cached snapshot into a fresh quest or activity observation.
        now_tick=time.monotonic()
        identity=(a.live_generation,self.journal_scope(),base_key)
        cached=getattr(self,'inventory_hold',None)
        unsafe=(a.process!='detected' or not a.cfg['configured'] or a.demo or not ext or s.get('state') in ('idle','checking_build','disconnected','unavailable') or s.get('reason') in ('ambiguous_objects','save_binding_changed'))
        if cached and (cached[0]!=identity or s.get('save_binding_revision') is None or cached[1]!=s.get('save_binding_revision')):unsafe=True
        if unsafe:self.inventory_hold=None;cached=None
        if not unsafe and live_stage and snap['inventory'].get('ownership_candidate'):
            snap['inventory']['data_status']='candidate'
            self.inventory_hold=(identity,s.get('save_binding_revision'),a.live_at,deepcopy(snap['inventory']))
        elif not unsafe and cached and 0<=now_tick-cached[2]<15:
            for k in ('items','unmapped_count','bag','bits'):
                if k in cached[3] and (k!='bits' or snap['inventory'].get('bits') is None):snap['inventory'][k]=deepcopy(cached[3][k])
            snap['inventory'].update(ownership_candidate=True,data_status='stale',ownership_verified=False)

        snap['cards'],snap['card_collection']=apply_collection(snap['cards'],s,current=bool(live_stage and ext))
        snap['card_reader']=s.get('card_probe',{}) if live_stage else {}
        snap['personal_reader']={**s.get('personal_probe',{}),'live_containers':s.get('personal_report',{})} if live_stage else {}
        snap['journal_scope']=self.journal_scope()
        fresh=bool(live_stage and a.worker)
        if hasattr(self,'activity_probe'):
            session=(a.live_generation,self.journal_scope(),s.get('build'),s.get('save_binding_revision'))
            if fresh or (self.activity_probe.active and self.activity_probe.active.get('status')=='running' and session[:2]!=self.activity_probe.session[:2]):
                try:self.activity_probe.observe(s,session)
                except OSError:self.activity_probe.message='Activity test write failed; check disk permissions.'
            snap['activity_test']=self.activity_probe.public()
            snap['activity_ready']=bool(fresh and isinstance(s.get('personal_data'),dict) and any(s.get('personal_report',{}).get(k)=='stable_candidate' and isinstance(s['personal_data'].get(k),dict) for k in ('flags','vars','items')))
            snap['activity_catalog_ready']=bool(ext and 'activities' in ext)
            if hasattr(self,'activity_intelligence'):
                tracker=self.activity_intelligence
                auto_session=session
                if not fresh and tracker.session and session[:2]==tracker.session[:2]:auto_session=tracker.session
                enabled=bool(a.worker and a.cfg['battle_enabled'] and not a.demo and a.process=='detected'
                             and reader_build.permits(s,'activity_intelligence'))
                try:
                    if fresh or tracker.session!=auto_session or not enabled:
                        tracker.observe(s,auto_session,snap['activities'],enabled=enabled,sample_id=a.live_at if fresh else None)
                    if self.activity_manual_cache[0]!=session[1]:self.activity_manual_cache=(session[1],self.activity_probe.export(session[1])['reports'])
                    tracker.error=None
                except (OSError,ValueError,TypeError) as e:tracker.error=type(e).__name__
                snap['activity_intelligence']=tracker.public(snap['activities'],self.activity_manual_cache[1])

        if self.extended_error and self.extended_key==base_key:snap['extended_report']={'error':self.extended_error}
        # Never publish private quest definitions or developer test profiles.
        snap['status']=dict(application='Ready' if a.cfg['configured'] else 'Setup required',database='Checking' if a.updating else a.db_status or ('Catalog ready' if fingerprint else 'Not validated'),last_action=self.message,catalog_projection=self.last_catalog_error or ('Ready' if self.catalog else 'Waiting'))
        snap['modules']={'Team Zone':'RC10 reader','Live Battle':'Enabled' if a.cfg['battle_enabled'] else 'Disabled','Digipedia':'Local catalog + optional Digi-API portraits','World Map':'Local map geometry · experimental position' if snap.get('world_knowledge') else 'Current area only','Inventory':('Experimental live inventory' if snap['inventory'].get('ownership_candidate') else 'Waiting for confirmed item quantities') if ext else 'Not connected','Quest Journal':('Experimental live flags + manual journal' if snap.get('quest_live_candidate') else 'Local manual journal; static definitions indexed') if ext else 'Local manual journal','Deckbox':('Experimental live collection + local plans' if snap['card_collection']['status']=='stable_candidate' else 'Static cards + local plans; collection unknown') if ext else 'Not connected','Rankings':'Not connected','News':'Not connected','Activities':'Static catalog + automatic candidate history' if ext else 'Not connected'}
        snap['databases']={'Items':len(snap['inventory']['items']),'Cards':len(snap['cards']),'Quest definitions':ext['report']['quest_definitions'] if ext else 0,'Tamers Desk':'Existing local database','Digimon':len(snap['digimon']),'Encounters':'Local observations retained','Sprite database':'Local game images','Digi-API':'Digipedia only'}
        snap['reader_progress']=reader_progress(s,process=a.process,configured=a.cfg['configured'],demo=a.demo,fresh=0<=time.monotonic()-a.live_at<2.5,battle_enabled=a.cfg['battle_enabled'],discovery=a.last_process)
        snap['reader']={k:s.get(k) for k in ('state','phase','reason','build','reader_build','reader_components','assembly_sha256','metadata_sha256','battle_state','battle_reason','battle_discovery_source','battle_hint_to_candidate_seconds','recovery_scope','player_position_status') if s.get(k) is not None}
        snap['reader'].update(a.runtime_report())
        if log_view and not live_stage:
            snap['reader_progress']={'label':'Local log · last recorded' if log_view['mode']=='log_history' else 'Local log · event reports', 'percent':None,'busy':False}
            snap['modules'].update({'Team Zone':'Local log · last reported','Live Battle':'Local log · enemy event reports' if a.cfg['battle_enabled'] else 'Disabled','World Map':'Local log · last reported position','Inventory':'Local log · Bits only'})
            snap['reader']['local_log_status']='historical' if log_view['mode']=='log_history' else 'event_stream'

        snap['logs']=list(self.events[-20:]);snap['integration']='rc10_single_owner';snap['battle']['enabled']=a.cfg['battle_enabled']
        snap['reader']['local_log_monitor']=dict(self.log_health)
        snap['reader']['component_health']=reader_health.report(snap,s)
        # Only exact current slot/name image matches; no demo image fallback.
        old_images=self.images;self.images={}
        if log_view:
            # Local catalog candidate species and exact reported enemy model only.
            # Never copy legacy widget images into log mode.
            world=ext.get('world') if ext else None
            context=(a.cfg['data_dir'],fingerprint,self.extended_key) if fingerprint and world else None
            self.field_sprites.reset(context,world)
            if context:
                for p in snap['team']:
                    if p.get('species_id') is not None:
                        img=self.field_sprites.photo(p['species_id'],'Idle',6,64,0)
                        if img:self.images['digimon',p['name']]=img
            e=snap['battle']['enemy']
            enemy_key=(base_key,e.get('name'),e.get('model')) if base_key and e and e.get('model') else None
            if enemy_key!=self.log_sprite_context:
                self.log_sprite_context=enemy_key;self.log_sprite_image=None
                if enemy_key:
                    try:self.log_sprite_image=a.sprites.image(a.cfg['data_dir'],fingerprint,'enemy',e['name'],112,a.cfg['sprite_dir'],expected_model=e['model'])
                    except (OSError,ValueError,TypeError,sqlite3.Error):pass
            if enemy_key and self.log_sprite_image:self.images['enemy',e['name']]=self.log_sprite_image
        else:
            self.log_sprite_context=None;self.log_sprite_image=None
            for i,p in enumerate(snap['team']):
                if i>=len(a.team_sprites):break
                f=a.team_sprites[i];sprite_key=getattr(f,'sprite_key',None);img=getattr(f.image_label,'image',None)
                if sprite_key and sprite_key[2:4]==('digimon',p['name']) and img:self.images['digimon',p['name']]=img
            e=snap['battle']['enemy'];f=getattr(a,'enemy_sprite',None)
            if e and f is not None:
                sprite_key=getattr(f,'sprite_key',None);img=getattr(f.image_label,'image',None)
                if sprite_key and sprite_key[2:4]==('enemy',e['name']) and img:self.images['enemy',e['name']]=img
        if old_images!=self.images:self.image_revision+=1
        snap['image_revision']=self.image_revision
        portrait_context=(base_key,tuple(sorted((k,r['file']) for k,r in a.sprites.external.items())))
        if portrait_context!=self.last_portrait_context or a.digi_result is not self.last_portrait_result:
            self.last_portrait_context=portrait_context;self.last_portrait_result=a.digi_result;self.portrait_revision+=1
        snap['portrait_revision']=self.portrait_revision
        # Static catalogs are unchanged between most samples. Avoid an unnecessary large deepcopy.
        with self._lock:
            if self._cache!=snap:self._cache=deepcopy(snap)

    def _battle(self,enabled):
        a=self.app
        if enabled!=a.cfg['battle_enabled']:a.toggle_battle_reader()

    def _action(self,action,payload):
        a=self.app
        if action=='activity_confirm':
            if not self.journal_scope() or self.activity_intelligence.scope!=self.journal_scope():raise ValueError('No matching local player profile.')
            self.activity_intelligence.confirm(payload.get('id'),payload.get('activity_id'),payload.get('outcome'),payload.get('reward'),self.snapshot().get('activities',[]))
            return 'Local activity confirmation saved.'
        if action in ('activity_start','activity_finish','activity_cancel'):
            probe=self.activity_probe
            if action=='activity_cancel':probe.cancel();return probe.message
            s=a.live_state
            if a.demo or a.process!='detected' or not a.worker or not 0<=time.monotonic()-a.live_at<2.5:
                raise ValueError('Wait for fresh live reader data.')
            session=(a.live_generation,self.journal_scope(),s.get('build'),s.get('save_binding_revision'))
            if action=='activity_start':
                r=next((r for r in self.snapshot().get('activities',[]) if r['id']==payload.get('id') and r.get('active')),None)
                if r is None:raise ValueError('Select an active activity.')
                probe.start(r,s,session)
            else:
                victory=payload.get('victory');reward=payload.get('reward')
                if victory not in (True,False,None) or reward not in (True,False,None):raise ValueError('Invalid result.')
                probe.finish(s,session,victory,reward)
                self.activity_manual_cache=(None,[])
            return probe.message
        if action=='settings_changed':
            nick=payload.get('nickname','').strip();folder=payload.get('client_folder','').strip();language=LANG.get(payload.get('language'))
            if not valid_nickname(nick) or not language:raise ValueError('Valid nickname and language required.')
            if a.updating:raise ValueError('Database check is running. Try again after completion.')
            if not folder:raise ValueError('Select the PranexWorld client folder.')
            if a.cfg['configured'] and Path(folder).resolve()==Path(a.cfg['data_dir']).resolve() and valid_setup_paths(a.cfg['game_dir'],a.cfg['data_dir']):exe,client=a.cfg['game_dir'],a.cfg['data_dir']
            else:exe,client=beta_features.resolve_client(folder)
            original=payload.get('original_folder','').strip()
            if original and Path(original).resolve() not in (Path(client).resolve(),(Path(client)/'datos').resolve()):raise ValueError('Separate original-data folders are not supported by RC10. Leave this empty or use the client data folder.')
            enabled=payload.get('auto_connect',True) is True
            changed=(exe,client)!=(a.cfg['game_dir'],a.cfg['data_dir'])
            a.desk_auto_connect=enabled
            if not enabled:a.stop_reader()
            a.save_settings(dict(nickname=nick,language=language,game_dir=exe,data_dir=client,configured=True),False)
            a.render()
            if changed:self.catalog={};self.catalog_key=None;self.base_catalog=None;self.base_key=None;self.extended=None;self.extended_key=None;self.art_cache.clear()
            return 'Settings applied. Automatic connection '+('enabled.' if enabled else 'disabled.')
        if action=='open_legacy' or action=='open_legacy_settings':
            self.window.deiconify();self.window.lift()
            if action=='open_legacy_settings':a.settings()
            return 'Advanced Tamers Desk controls opened.'
        if action=='set_battle_enabled':
            if type(payload.get('enabled')) is not bool:raise ValueError('Invalid battle setting.')
            self._battle(payload['enabled']);return 'Battle reader '+('enabled.' if payload['enabled'] else 'disabled.')
        if action=='reload_battle':
            if not a.cfg['configured']:raise ValueError('Complete setup first.')
            self._battle(True)
            if self.log_monitor:return 'Local log reader enabled; waiting for new battle events.'
            if not a.worker or not a.worker.thread.is_alive():return 'Battle reader enabled; waiting for game reader.'
            a.start_battle_probe();return 'Battle reload requested; waiting for reader result.'
        if action=='update_database':
            if not a.cfg['configured']:raise ValueError('Complete setup first.')
            if a.updating:return 'Database check already running.'
            a.update();return 'Database update started; completion reported by Tamers Desk.'
        if action in ('reconnect_game','restart_readers'):
            if not a.cfg['configured']:raise ValueError('Complete setup first.')
            a.stop_reader();a.live_next=0;a.last_detect=0;a.desk_auto_connect=True;return 'Reader restart requested.'
        if action=='export_diagnostics':
            if not valid_nickname(a.cfg['nickname']):raise ValueError('Set a nickname first.')
            a.diagnostics(include_observed_default=payload.get('include_encounters',True) is True,include_system_default=payload.get('include_system',True) is True,extra_report=self.integration_report,activity_report=lambda:{**self.activity_probe.export(self.journal_scope()),'automatic_history':self.activity_intelligence.export(self.journal_scope())})
            return 'Local diagnostic preview opened. No upload.'
        raise ValueError('Unsupported action.')

    def pump(self):
        if self.closed:return
        self.job=None
        for _ in range(8):
            try:action,payload=self.actions.get_nowait()
            except queue.Empty:break
            try:self.message=self._action(action,payload);status='handled'
            except (OSError,ValueError,TypeError,AttributeError,tk.TclError) as e:
                self.message=str(e) if isinstance(e,ValueError) else 'Action failed: '+type(e).__name__;status='error'
            self.events.append(action+': '+self.message)
            self.app.log.event('desk_action',action=action,status=status)
        self.events=self.events[-20:];self.refresh();self.job=self.root.after(200,self.pump)

    def close(self):
        if self.closed:return
        self.closed=True
        if self.job:
            try:self.root.after_cancel(self.job)
            except tk.TclError:pass
        if hasattr(self,'activity_intelligence'):
            try:self.activity_intelligence._finish('interrupted','application closed')
            except OSError:pass # last durable intermediate record is recovered on next launch
        if self.log_monitor:self.log_monitor.close();self.log_monitor=None
        self.images.clear();self.field_sprites.reset(None);self.app.close()
