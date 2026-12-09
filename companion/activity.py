"""Static activity projection and opt-in read-only live evidence capture."""
from datetime import datetime, timezone
from pathlib import Path
import json, re, os, uuid
from copy import deepcopy

def records(d,k):
    v=d.get(k,[]) if isinstance(d,dict) else []
    return [r for r in v if isinstance(r,dict)] if isinstance(v,list) else []

def project(sources,modules,version):
    from .world_knowledge import battle_tables, group_enemy_id
    def mod(k):return records(modules.get(k,{}),'registros')
    def stage(v):return hex(int(v,16)) if isinstance(v,str) and re.fullmatch(r'0x[0-9a-fA-F]+',v) else None
    rows={}
    def add(kind,key,name,stage_id=None,**extra):
        ident=kind+':'+str(key)
        rows[ident]=dict(id=ident,name=name,type=kind,stage=stage(stage_id),source_version=version,**extra)
    bosses={r.get('id'):r for r in mod('jefes_coop')}
    for r in mod('jefes_npc'):
        if not isinstance(r.get('id'),str) or not r.get('nombre'):continue
        boss=bosses.get(r.get('jefe'),{})
        add('NPC Boss',r['id'],r['nombre'],r.get('stage'),active=r.get('activo') is not False,
            enemy_id=r.get('enemigo'),boss_id=r.get('jefe'),level=boss.get('nivel'),first_reward=r.get('objeto_primera'),
            first_flags=[f for f in r.get('flags_primera',[]) if isinstance(f,str)],reset='Unknown',source='jefes_npc / jefes_coop')
    leader_src=sources.get('contenido/campo/lideres-revancha.json',{})
    leader_rule='24 h' in str(leader_src.get('_comentario','')) and 'cuenta + stage + grupo' in str(leader_src.get('_comentario',''))
    leaders={r.get('grupo'):r for r in mod('lideres')}
    enemies,groups,_=battle_tables(sources,modules)
    def group_names(g):
        members=records(groups.get(g,({},None))[0],'enemigos')
        names=[enemies.get(group_enemy_id(e),({},None))[0].get('nombre') or e.get('nombre') for e in members]
        return sorted(set(names)) if all(isinstance(n,str) and n.strip() for n in names) else []
    for r in records(leader_src,'lideres'):
        if type(r.get('grupo')) is not int or not stage(r.get('stage')):continue
        add('Leader',str(r['grupo'])+':'+stage(r['stage']),leaders.get(r['grupo'],{}).get('nombre') or r.get('nombre','Leader'),r['stage'],
            active=r.get('activo') is not False,group=r['grupo'],enemy_names=group_names(r['grupo']),reset='24 h reward window' if leader_rule else 'Unknown',cooldown_hours=24 if leader_rule else None,source='lideres-revancha.json')
    local_rewards=sources.get('contenido/servidor/ajustes-catalogo.json',{})
    rewards=mod('fuentes') if 'fuentes' in modules else records(local_rewards,'fuentes')
    for r in rewards:
        key=r.get('fuente')
        if not isinstance(key,str) or not stage(r.get('stage')) or r.get('una_vez') is not True:continue
        group=r.get('requiere_pelea')
        if type(group) is not int or group not in groups:continue
        add('One-time reward',key,'One-time battle reward',r['stage'],active=True,
            group=group,reset='One-time reward',cooldown_hours=None,reward_eligibility=None,
            source='Catalog reward sources' if 'fuentes' in modules else 'ajustes-catalogo.json')
    # Only explicit raid achievement definitions; NPC status is not a raid schedule.
    npc={r['id']:r for r in mod('jefes_npc') if isinstance(r.get('id'),str)}
    for r in mod('logros'):
        ident=r.get('id','')
        m=re.fullmatch(r'raid_(pharaohmon|zanbamon|datamon|bk_(?:imperialdramon|kingnumemon|megagargomon|seraphimon|wargreymon|wargrowlmon))(?:_10)?',ident)
        if not m:continue
        slug=m[1].replace('_','-')
        if slug.startswith('bk-') and not ident.endswith('_10'):continue
        if not slug.startswith('bk-') and ident.endswith('_10'):continue
        n=npc.get(slug,{})
        add('Raid',slug,n.get('nombre') or slug.title(),n.get('stage'),active=r.get('activo') is True,reset='Unknown',achievement=ident,source='logros (achievement evidence)')
    for r in mod('constantes'):
        if r.get('clave')!='cartas_premios_npc' or not isinstance(r.get('valor'),list):continue
        for c in r['valor']:
            if not isinstance(c,dict) or type(c.get('rival')) is not int or not stage(c.get('stage')):continue
            hours=c.get('enfriamiento_h')
            once=c.get('una_vez') is True
            add('Card Duel',str(c['rival'])+':'+stage(c['stage']),f"NPC rival #{c['rival']}",c['stage'],active=True,
                rival=c['rival'],reward_item=c.get('objeto'),cooldown_hours=hours if type(hours) is int and hours>0 and not once else None,
                reset='One-time reward' if once else f'{hours} h reward cooldown' if type(hours) is int and hours>0 else 'Unknown',source='constantes/cartas_premios_npc')
    for r in mod('logros'):
        m=re.fullmatch(r'pvp_copa_(rookie|champion|ultimate|mega)',r.get('id',''))
        if not m:continue
        level=re.search(r'NV\s*(\d+)',r.get('descripcion',''))
        add('PvP',m[1],m[1].title()+' Cup',active=r.get('activo') is True,level_cap=int(level[1]) if level else None,
            reset='Daily; start time unknown' if 'diario' in r.get('descripcion','') else 'Unknown',source='logros')
    return sorted(rows.values(),key=lambda r:(r['type'],r['name'],r['id']))

def stamp():return datetime.now(timezone.utc).isoformat()
def capture(sample):
    """Existing validated reader data only. No raw memory or credentials."""
    if sample.get('state')!='live_candidate' or sample.get('validation')!='campo_root_crosscheck':return None
    report=sample.get('personal_report') or {}; data=sample.get('personal_data') or {}
    fields={}
    for k in ('flags','vars','items'):
        if report.get(k)!='stable_candidate' or not isinstance(data.get(k),dict):continue
        values={}
        for key,v in data[k].items():
            if not isinstance(key,str) or len(key)>128:continue
            if k=='items':
                if not re.fullmatch(r'\d{1,5}',key) or type(v) is not int:continue
            else:
                if not re.fullmatch(r'(?:dw3|pw):[A-Za-z0-9_:\-\.]+',key):continue
                if k=='flags' and type(v) is not bool or k=='vars' and type(v) is not int:continue
            values[key]=v
        fields[k]=values
    if not fields:return None
    return dict(time=stamp(),stage=sample.get('map_id'),build=sample.get('build'),fields=fields,
                battle_state=sample.get('battle_state'),bits=sample.get('personal_bits') if sample.get('personal_probe',{}).get('bits_status')=='stable_candidate' else None)

def changes(a,b):
    out={}
    for field in sorted(a['fields'].keys() & b['fields'].keys()):
        x,y=a['fields'][field],b['fields'][field]
        out[field]=[dict(key=k,before=x.get(k),after=y.get(k)) for k in sorted(x.keys()|y.keys()) if x.get(k)!=y.get(k)]
    return out

class ActivityProbe:
    def __init__(self,home):
        self.home=Path(home)/'activity_tests';self.active=None;self.message='No test running';self.rows=[];self.last_signature=None
    def save(self):
        self.home.mkdir(parents=True,exist_ok=True)
        p=self.home/(self.active['id']+'.json');tmp=p.with_suffix('.tmp')
        tmp.write_text(json.dumps(self.active,ensure_ascii=False,indent=2),encoding='utf-8')
        os.replace(tmp,p)
    def start(self,row,sample,session):
        if self.active and self.active['status']=='running':raise ValueError('Finish or cancel current test first.')
        base=capture(sample)
        if not base:raise ValueError('Wait for a stable personal reader sample.')
        if sample.get('battle_enemy') or sample.get('battle_state') in ('candidate','stabilizing'):raise ValueError('Start before entering the fight.')
        self.session=session;self.base=base;self.last=base;self.last_signature=None
        self.active=dict(schema=1,local_scope=session[1] if isinstance(session,tuple) else None,id=uuid.uuid4().hex,activity={k:row.get(k) for k in ('id','name','type','stage','group','enemy_id','boss_id','source_version')},status='running',started=base['time'],before=dict(stage=base['stage'],build=base['build'],available_fields=sorted(base['fields']),counts={k:len(v) for k,v in base['fields'].items()}),events=[],result=None)
        self.save();self.message='Baseline saved. Complete one activity, then finish the test.'
    def observe(self,sample,session):
        if not self.active or self.active['status']!='running':return
        if session!=self.session:
            self.active['status']='interrupted';self.message='Reader session changed; restart test.';self.save();return
        now=capture(sample)
        if not now:return
        diff=changes(self.last,now)
        # Keep last stable field when a transient sample omits it.
        enemy=sample.get('battle_enemy')
        signature=(now['stage'],now['battle_state'],enemy.get('name') if isinstance(enemy,dict) else None,enemy.get('level') if isinstance(enemy,dict) else None,now['bits'])
        if any(diff.values()) or signature!=self.last_signature:
            event=dict(time=now['time'],stage=now['stage'],battle_state=now['battle_state'],changes=diff)
            if now['bits'] is not None and now['bits']!=self.last['bits']:event['bits']=dict(before=self.last['bits'],after=now['bits'])
            enemy=sample.get('battle_enemy')
            if isinstance(enemy,dict):event['enemy']={k:enemy[k] for k in ('name','level','species','species_id','enemy_id') if type(enemy.get(k)) in (str,int)}
            if len(self.active['events'])<500:self.active['events'].append(event);self.save()
            else:self.active['truncated']=True
            self.last_signature=signature
        now['fields']={**self.last['fields'],**now['fields']};self.last=now
    def finish(self,sample,session,victory,reward):
        if not self.active or self.active['status']!='running':raise ValueError('No active test.')
        if session!=self.session:raise ValueError('Reader session changed.')
        end=capture(sample)
        if not end or not (end['fields'].keys() & self.base['fields'].keys()):raise ValueError('Wait for stable reader data after the fight.')
        if sample.get('battle_enemy') or sample.get('battle_state') in ('candidate','stabilizing'):raise ValueError('Wait until the battle has ended.')
        self.observe(sample,session)
        self.active.update(status='completed',finished=end['time'],result=dict(victory_user_reported=victory,reward_user_reported=reward,stage=end['stage'],available_fields=sorted(end['fields']),changes=changes(self.base,end),bits_before=self.base['bits'],bits_after=end['bits'],automatic_verification=False))
        self.save();self.message='Test saved. Export diagnostics or begin next test.'
    def cancel(self):
        if self.active and self.active['status']=='running':
            self.active['status']='cancelled';self.save()
        self.message='Test cancelled.'
    def public(self):
        a=self.active or {}
        return dict(status=a.get('status','idle'),activity=a.get('activity',{}),events=len(a.get('events',[])),message=self.message)
    def export(self,scope=None):
        # Opt-in preview: only test reports, not the underlying full dictionaries.
        reports=[]
        for p in sorted(self.home.glob('*.json'),key=lambda p:p.stat().st_mtime,reverse=True)[:30]:
            try:
                if p.stat().st_size<=5_000_000:
                    r=json.loads(p.read_text(encoding='utf-8'))
                    if r.pop('local_scope',None)==scope:reports.append(r)
            except (OSError,ValueError):continue
        return dict(schema=1,source='read-only experimental candidate deltas; user confirmations not proof',reports=reports)
