"""Experimental read-only battle probe. Layout candidates from field_offsets.json.
No writes to game, no raw blocks or user names in diagnostics. A missing map alone
is not battle evidence. Candidate detection remains distinct from activity evidence.
"""
import struct
import time
import re
from itertools import permutations
from datetime import datetime, timezone
from . import live
from .map_battle import MapAnchors
from .direct_battle import DirectEvidence

MAX_BYTES=6*1024**3
STEP_BYTES=64*1024**2
MAX_SECONDS=90
MAX_CANDIDATE_SECONDS=180
MAX_HITS=128


def named(mem,obj,name,ns=b'Dw3.Pelea'):
    return live.valid_pointer(obj) and live.class_named(mem,live.u64(mem,obj),name,ns)


def exact(mem,a,n):
    b=mem.read(a,n)
    if len(b)!=n:raise ValueError('short_read')
    return b


def list_members(mem,obj):
    if not named(mem,obj,b'List`1',b'System.Collections.Generic'):raise ValueError('enemy_container_layout')
    header=exact(mem,obj+16,16);arr,n,version=struct.unpack('<Qii',header)
    if not live.valid_pointer(arr) or not 1<=n<=32 or not n<=live.u64(mem,arr+24)<=4096:raise ValueError('enemy_container_bounds')
    raw=exact(mem,arr+32,n*8);members=struct.unpack('<'+'Q'*n,raw)
    if len(set(members))!=n or not all(live.valid_pointer(x) for x in members):raise ValueError('enemy_container_members')
    return members,(obj,header,arr,raw)


def stable_list(mem,check):
    obj,h,arr,raw=check
    return exact(mem,obj+16,16)==h and exact(mem,arr+32,len(raw))==raw


def party_container(mem,container):
    # A typed DigimonPartida array is a separate, bounded layout candidate.
    if named(mem,container,b'DigimonPartida[]'):
        header=exact(mem,container,32)
        n=struct.unpack_from('<Q',header,24)[0]
        if not 1<=n<=3:raise ValueError('team_array_bounds')
        raw=exact(mem,container+32,n*8)
        members=struct.unpack('<'+'Q'*n,raw)
        if len(set(members))!=n or not all(live.valid_pointer(x) for x in members):raise ValueError('team_array_members')
        return members,lambda: exact(mem,container,32)==header and exact(mem,container+32,n*8)==raw
    members,check=list_members(mem,container)
    return members,lambda:stable_list(mem,check)


def team_identities(mem,container):
    members,stable=party_container(mem,container)
    if not 1<=len(members)<=3:return None
    result=[]
    for obj in members:
        if not named(mem,obj,b'DigimonPartida'):return None
        raw=exact(mem,obj+16,16);idx,species,p=struct.unpack('<iiQ',raw)
        name=live.managed_string(mem,p,80)
        if idx<0 or species<0 or not name or not name.isprintable():return None
        result.append((idx,species,name))
        if exact(mem,obj+16,16)!=raw:return None
    if len({x[0] for x in result})!=len(result) or not stable():return None
    return tuple(sorted(result))


def matching_teams(mem,a,b):
    try:
        first=team_identities(mem,a);second=team_identities(mem,b)
        return bool(first and first==second and team_identities(mem,a)==first and team_identities(mem,b)==second)
    except (ValueError,OSError,OverflowError,struct.error):return False


def combat_team(mem,container,combat=False):
    """Compare only typed, stable identity fields, not slot/index equality.
    Combat slots and saved digimon indices have different semantics.
    """
    members,check=list_members(mem,container)
    if not 1<=len(members)<=3:return None
    rows=[];seen=set();sides=set();checks=[]
    for obj in members:
        kind=b'Combatiente' if combat else b'DigimonPartida'
        if not named(mem,obj,kind):return None
        raw=exact(mem,obj+16,36)
        idx,species=(struct.unpack_from('<ii',raw,4) if combat else struct.unpack_from('<ii',raw))
        side=struct.unpack_from('<i',raw)[0] if combat else None
        nameptr=struct.unpack_from('<Q',raw,16 if combat else 8)[0]
        level=struct.unpack_from('<i',raw,32)[0]
        name=live.managed_string(mem,nameptr,80)
        if idx<0 or idx in seen or species<0 or not 1<=level<=999 or not name or not name.isprintable():return None
        seen.add(idx);sides.add(side);rows.append((species,level,name));checks.append((obj,raw,nameptr,name))
    if len(sides)!=1 or not stable_list(mem,check):return None
    if any(not named(mem,obj,b'Combatiente' if combat else b'DigimonPartida') or exact(mem,obj+16,36)!=raw or live.managed_string(mem,p,80)!=name for obj,raw,p,name in checks):return None
    return tuple(sorted(rows)),next(iter(sides))


def base_form_team(mem,save,combat):
    """Strict alternative identity candidate: same name and level, species OR
    positive FormaBase matching saved species. Require one unique bijection.
    FormaBase is a metadata candidate, not an independently verified field.
    """
    a=combat_team(mem,save);b=combat_team(mem,combat,True)
    if not a or not b or len(a[0])!=len(b[0]):return None
    members,check=list_members(mem,combat);rows=[];samples=[]
    for obj in members:
        if not named(mem,obj,b'Combatiente'):return None
        raw=exact(mem,obj+16,36);species=struct.unpack_from('<i',raw,8)[0]
        level=struct.unpack_from('<i',raw,32)[0];name=live.managed_string(mem,struct.unpack_from('<Q',raw,16)[0],80)
        base=live.i32(mem,obj+0x9c)
        if base is None or not name or not name.isprintable():return None
        rows.append((species,level,name,base));samples.append((obj,raw,base))
    if sorted(x[:3] for x in rows)!=list(b[0]):return None
    fits=[]
    for order in permutations(rows):
        if all((r[0]==v[0] or (r[3]>0 and r[3]==v[0])) and r[1:3]==v[1:3] for r,v in zip(order,a[0])):
            fits.append(order)
    if len(fits)!=1 or not any(r[0]!=v[0] for r,v in zip(fits[0],a[0])):return None
    if not stable_list(mem,check) or any(exact(mem,obj+16,36)!=raw or live.i32(mem,obj+0x9c)!=base for obj,raw,base in samples):return None
    if combat_team(mem,save)!=a or combat_team(mem,combat,True)!=b:return None
    return a[0],b[1]


def identity_aliases(mem, obj, offsets):
    """Only typed, nonempty printable managed strings; compare exactly."""
    return frozenset(value for off in offsets
                     if (value:=live.managed_string(mem,live.u64(mem,obj+off),80)) and value.isprintable())


def base_data_snapshot(mem,save,combat):
    """Typed alternate identities, with immutable observations for rereading.
    No name normalization or level-only match; no individual values exported.
    """
    saved,sc=list_members(mem,save);fighters,fc=list_members(mem,combat)
    if not 1<=len(saved)==len(fighters)<=3:return None
    a=combat_team(mem,save);b=combat_team(mem,combat,True)
    if not a or not b:return None
    saved_rows=[];fighter_rows=[]
    for p in saved:
        raw=exact(mem,p+0x10,0x24)
        idx,species=struct.unpack_from('<ii',raw)
        level=struct.unpack_from('<i',raw,0x20)[0]
        aliases=identity_aliases(mem,p,(0x18,0x20,0x28))
        saved_rows.append((idx,species,level,aliases,raw))
    for p in fighters:
        raw=exact(mem,p+0x10,0x24)
        side,slot,species=struct.unpack_from('<iii',raw)
        level=struct.unpack_from('<i',raw,0x20)[0]
        base=live.u64(mem,p+0x120)
        if not named(mem,base,b'DatosFormaBase'):return None
        br=exact(mem,base+0x10,16);bs=struct.unpack_from('<i',br)[0]
        aliases=identity_aliases(mem,p,(0x20,0x28))|identity_aliases(mem,base,(0x18,))
        if bs<0 or not aliases:return None
        fighter_rows.append((slot,species,level,aliases,bs,side,base,raw,br))
    if not stable_list(mem,sc) or not stable_list(mem,fc):return None
    if combat_team(mem,save)!=a or combat_team(mem,combat,True)!=b:return None
    return a,b,tuple(saved_rows),tuple(fighter_rows),sc,fc


def base_data_comparison(mem,save,combat):
    """Compare separate signals, then require a unique full bijection.
    Do not equate unrelated names and IDs across different team members.
    """
    try:
        first=base_data_snapshot(mem,save,combat)
        if not first or base_data_snapshot(mem,save,combat)!=first:return {'readable':False},None
    except (ValueError,OSError,OverflowError,struct.error):return {'readable':False},None
    a,b,saved,fighters,_,_=first
    fits=[];base_fits=0;alias_fits=0;level_alias_fits=0
    for order in permutations(fighters):
        pairs=list(zip(saved,order))
        base_ok=all(x[1]==y[4] for x,y in pairs)
        alias_ok=all(bool(x[3]&y[3]) for x,y in pairs)
        level_ok=all(x[2]==y[2] for x,y in pairs)
        base_fits+=base_ok;alias_fits+=alias_ok;level_alias_fits+=alias_ok and level_ok
        if base_ok and alias_ok and level_ok:fits.append(order)
    result={'readable':True,'base_species_match':bool(base_fits),'alias_match':bool(alias_fits),
            'alias_level_match':bool(level_alias_fits),'full_match_count':len(fits)}
    return result,(a[0],b[1]) if len(fits)==1 else None


def base_data_team(mem,save,combat):
    try:return base_data_comparison(mem,save,combat)[1]
    except (ValueError,OSError,OverflowError,struct.error):return None


def linked_base_count(mem,save,combat):
    """Count exact typed saved-object links at metadata DatosBase offset.
    Export no addresses. This is diagnostic only; layout not field verified.
    """
    saved,sc=list_members(mem,save);fighters,fc=list_members(mem,combat)
    if not all(named(mem,p,b'DigimonPartida') for p in saved) or not all(named(mem,p,b'Combatiente') for p in fighters):return None
    links=[live.u64(mem,p+0x120) for p in fighters]
    result={'typed_saved_links':sum(p in saved and named(mem,p,b'DigimonPartida') for p in links),
            'distinct_saved_links':len(set(links)&set(saved)),
            'base_data_types':{}}
    for p in links:
        label=type_label(mem,p);result['base_data_types'][label]=result['base_data_types'].get(label,0)+1
    if not stable_list(mem,sc) or not stable_list(mem,fc) or links!=[live.u64(mem,p+0x120) for p in fighters]:return None
    return result


def cross_team(mem,save,combat):
    try:
        a=combat_team(mem,save);b=combat_team(mem,combat,True)
        if a and b and a[0]==b[0] and combat_team(mem,save)==a and combat_team(mem,combat,True)==b:return b
        candidate=base_form_team(mem,save,combat)
        if candidate and base_form_team(mem,save,combat)==candidate:return candidate
        return base_data_team(mem,save,combat)
    except (ValueError,OSError,OverflowError,struct.error):pass
    return None


def team_comparison(mem,save,combat):
    """Diagnostic booleans only; no names, species IDs or individual values."""
    try:
        a=combat_team(mem,save);b=combat_team(mem,combat,True)
        if not a or not b:return {'readable':False}
        return {'readable':True,'count_match':len(a[0])==len(b[0]),
                'species_match':sorted(x[0] for x in a[0])==sorted(x[0] for x in b[0]),
                'species_level_match':sorted(x[:2] for x in a[0])==sorted(x[:2] for x in b[0]),
                'identity_match':a[0]==b[0],
                'level_match':sorted(x[1] for x in a[0])==sorted(x[1] for x in b[0]),
                'name_match':sorted(x[2] for x in a[0])==sorted(x[2] for x in b[0]),
                'name_level_match':sorted(x[1:] for x in a[0])==sorted(x[1:] for x in b[0]),
                'base_form_match':bool(base_form_team(mem,save,combat)),
                'base_data':linked_base_count(mem,save,combat),
                'base_data_comparison':base_data_comparison(mem,save,combat)[0]}
    except (ValueError,OSError,OverflowError,struct.error):return {'readable':False}


def combat_sample(mem,controller,base,klass,allow_copy=False):
    """Only a structurally consistent candidate, not proof of battle activity."""
    try:
        if not live.persistent_valid(mem,base,klass):return None,'save_invalid'
        team=live.u64(mem,base+0x40)
        if not live.valid_pointer(team):return None,'team_invalid'
        if not named(mem,controller,b'ControladorPelea',b'Dw3.PeleaVisual'):return None,'controller_class'
        req=struct.unpack('<Q',exact(mem,controller+0x20,8))[0];state=live.u64(mem,controller+0x58)
        has_request=named(mem,req,b'SolicitudPelea',b'Dw3.PeleaVisual')
        request_team=live.u64(mem,req+0x20) if has_request else None
        mode='legacy';players=None;player_match=None;request_match=None
        if has_request and (request_team==team or (allow_copy and matching_teams(mem,team,request_team))):
            pass
        elif allow_copy and (has_request or req==0) and named(mem,state,b'EstadoPelea'):
            # Both real battle lists use Combatiente, not DigimonPartida.
            players=live.u64(mem,state+0x20);player_match=cross_team(mem,team,players)
            if not player_match:return None,'request_team_link' if has_request else 'request_class'
            if has_request:
                request_match=cross_team(mem,team,request_team)
                if request_match!=player_match:return None,'request_team_link'
                mode='combat_team_crosscheck'
            else:mode='state_team_crosscheck'
            if base_form_team(mem,team,players) or (has_request and base_form_team(mem,team,request_team)):
                mode='base_form_crosscheck' if has_request else 'state_base_form_crosscheck'
            elif base_data_team(mem,team,players) or (has_request and base_data_team(mem,team,request_team)):
                mode='base_data_crosscheck' if has_request else 'state_base_data_crosscheck'
        else:return None,'request_team_link' if has_request else 'request_class'
        if not named(mem,state,b'EstadoPelea'):return None,'state_class'
        container=live.u64(mem,state+0x28);active=live.i32(mem,state+0x34)
        members,check=list_members(mem,container); matches=[]; slots=set(); sides=set()
        for obj in members:
            if not named(mem,obj,b'Combatiente'):return None,'combatant_class'
            raw=exact(mem,obj+0x10,0x48)
            side,slot,species=struct.unpack_from('<iii',raw)
            level,hmax,hp,mmax,mp,strength,defense,spt,wis,spd=struct.unpack_from('<10i',raw,0x20)
            nameptr=struct.unpack_from('<Q',raw,0x10)[0]
            name=live.managed_string(mem,nameptr,80)
            if slot<0 or slot>63 or slot in slots or species<0 or not name or not name.isprintable() or not (1<=level<=999 and 0<=hp<=hmax<=10000000 and hmax>0 and 0<=mp<=mmax<=10000000) or any(not 0<=v<=10000000 for v in (strength,defense,spt,wis,spd)):return None,'combatant_values'
            sides.add(side);slots.add(slot)
            if slot==active:
                matches.append((obj,raw,dict(name=name,species=species,slot=slot,level=level,hp=hp,hp_max=hmax,mp=mp,mp_max=mmax,str=strength,defense=defense,spt=spt,wis=wis,spd=spd)))
        if len(sides)!=1 or len(matches)!=1:return None,'active_slot_ambiguous'
        if player_match and player_match[1] in sides:return None,'combatant_side_overlap'
        obj,raw,enemy=matches[0]
        if not stable_list(mem,check) or exact(mem,obj+0x10,0x48)!=raw or live.managed_string(mem,struct.unpack_from('<Q',raw,0x10)[0],80)!=enemy['name'] or live.u64(mem,state+0x28)!=container or live.i32(mem,state+0x34)!=active or live.u64(mem,controller+0x58)!=state or struct.unpack('<Q',exact(mem,controller+0x20,8))[0]!=req or live.u64(mem,base+0x40)!=team or not live.persistent_valid(mem,base,klass):return None,'binding_changed'
        if has_request and live.u64(mem,req+0x20)!=request_team:return None,'binding_changed'
        if mode=='legacy' and request_team!=team and not matching_teams(mem,team,request_team):return None,'binding_changed'
        if player_match and (live.u64(mem,state+0x20)!=players or cross_team(mem,team,players)!=player_match or (has_request and cross_team(mem,team,request_team)!=request_match)):return None,'binding_changed'
        if not named(mem,obj,b'Combatiente') or not named(mem,state,b'EstadoPelea') or not named(mem,controller,b'ControladorPelea',b'Dw3.PeleaVisual'):return None,'binding_changed'
        enemy['ownership_evidence']=mode
        # Do not assume Resultado/Fase/_fin encodings, array element types or
        # that Combatiente.Especie is FichaEnemigo.EnemyId.
        return enemy,'structural_candidate'
    except (ValueError,OSError,OverflowError,struct.error) as e:
        return None,str(e) if str(e) in ('short_read','enemy_container_layout','enemy_container_bounds','enemy_container_members') else 'read_failed'


class Probe:
    """One bounded two-pass search per trigger. No concurrent scan worker."""
    def __init__(self):self.reset()
    def reset(self):
        self.phase='idle';self.reason='';self.base=None;self.team=None;self.regions=[];self.index=0;self.offset=0;self.done=0;self.total=0;self.gaps=0;self.requests=set();self.controllers=set();self.pending=None;self.count=0;self.started=0;self.attempted=False;self.last=None
    def begin(self,mem,base,klass):
        self.reset();self.attempted=True;self.base=(base,klass);self.team=live.u64(mem,base+0x40);self.started=time.monotonic()
        if not live.persistent_valid(mem,base,klass) or not live.valid_pointer(self.team):self.phase='unavailable';self.reason='team_invalid';return
        self.init_pass(mem,'request_search')
    def init_pass(self,mem,phase):
        self.phase=phase;self.index=self.offset=self.done=0
        self.regions=list(mem.regions(True));self.total=sum(n for a,n in self.regions)
        if self.total>MAX_BYTES:self.phase='unavailable';self.reason='battle_scan_budget'
    def status(self):
        return dict(battle_state=self.phase,battle_reason=self.reason,battle_scanned=self.done,battle_total=self.total,battle_requests=len(self.requests),battle_controllers=len(self.controllers),battle_read_gaps=self.gaps)
    def step(self,mem,stop):
        if not self.base or self.phase in ('idle','unavailable'):return None
        if stop.is_set() or not mem.alive() or not live.persistent_valid(mem,*self.base) or live.u64(mem,self.base[0]+0x40)!=self.team:
            self.phase='unavailable';self.reason='battle_anchor_lost';return None
        if self.phase in ('candidate','stabilizing'):
            if time.monotonic()-self.started>MAX_CANDIDATE_SECONDS:
                self.phase='unavailable';self.reason='battle_observation_timeout';self.last=None;return None
            samples=[];reasons=[]
            for ctrl in self.controllers:
                value,reason=combat_sample(mem,ctrl,*self.base);reasons.append(reason)
                if value:samples.append((ctrl,value))
            if len(samples)!=1:
                self.pending=None;self.count=0;self.last=None;self.phase='unavailable';self.reason='ambiguous_controllers' if len(samples)>1 else (reasons[0] if reasons else 'no_controller');return None
            ctrl,value=samples[0];key=(ctrl,value['slot'],value['species'],value['name'])
            self.count=self.count+1 if key==self.pending else 1;self.pending=key
            self.phase='candidate' if self.count>=3 else 'stabilizing';self.reason='structural_candidate';self.last=value if self.count>=3 else None
            return self.last
        if time.monotonic()-self.started>MAX_SECONDS:self.phase='unavailable';self.reason='battle_scan_timeout';return None
        budget=STEP_BYTES
        targets=[self.team] if self.phase=='request_search' else sorted(self.requests)
        patterns=[struct.pack('<Q',p) for p in targets]
        while self.index<len(self.regions) and budget>0 and not stop.is_set():
            a,n=self.regions[self.index];size=min(live.CHUNK,n-self.offset,budget);addr=a+self.offset
            data=mem.read(addr,size);self.done+=size;budget-=size;self.offset+=size
            if self.offset==n:self.index+=1;self.offset=0
            if len(data)!=size:self.gaps+=1;continue
            for pattern in patterns:
                pos=data.find(pattern)
                while pos!=-1:
                    hit=addr+pos
                    if hit%8==0:
                        if self.phase=='request_search':
                            candidate=hit-0x20
                            if named(mem,candidate,b'SolicitudPelea',b'Dw3.PeleaVisual') and live.u64(mem,candidate+0x20)==self.team:self.requests.add(candidate)
                        else:
                            candidate=hit-0x20
                            if named(mem,candidate,b'ControladorPelea',b'Dw3.PeleaVisual') and live.u64(mem,candidate+0x20) in self.requests:self.controllers.add(candidate)
                        if len(self.requests)>MAX_HITS or len(self.controllers)>MAX_HITS:self.phase='unavailable';self.reason='battle_candidate_limit';return None
                    pos=data.find(pattern,pos+1)
        if self.index>=len(self.regions):
            if self.phase=='request_search' and self.requests:self.init_pass(mem,'controller_search')
            elif self.phase=='controller_search' and self.controllers:self.phase='stabilizing'
            else:
                self.reason='request_not_found' if self.phase=='request_search' else 'controller_not_found';self.phase='unavailable'
        return None


def catalog_match(db,enemy,lang):
    """Name-only matches are explicitly candidates. Never equate species/enemy IDs."""
    import json
    name=enemy['name'].strip().casefold();matches=[]
    with db.connect() as conn:
        rows=conn.execute("SELECT id,payload FROM entities WHERE kind='enemy'").fetchall()
    for key,payload in rows:
        row=json.loads(payload);details=row.get('enemy_details')
        if row.get('superseded_by'):continue
        if not isinstance(details,dict):continue
        names=[details.get('source_name')]
        translated,resolved=db.name('enemy',key,lang)
        if resolved!='unknown':names.append(translated)
        if any(isinstance(x,str) and x.strip().casefold()==name for x in names):
            match=dict(details);raw=row.get('raw',{});match['handbook_resistance']=row.get('handbook',{}).get('resistance',{});
            if isinstance(raw.get('inmunidades'),(list,dict,int,str)):match['inmunidades']=raw['inmunidades']
            matches.append(match)
    return matches[0] if len(matches)==1 else None


def controller_links(mem, obj):
    """Class-pointer occurrences are not objects. Check typed linked fields first.

    Retain request-only and state-only candidates for diagnostics and later sampling;
    neither can be displayed without the full combat_sample validation.
    """
    try:
        req=live.u64(mem,obj+0x20); state=live.u64(mem,obj+0x58)
        has_request=named(mem,req,b'SolicitudPelea',b'Dw3.PeleaVisual')
        has_state=named(mem,state,b'EstadoPelea')
        if has_request and has_state:return 'both'
        if has_request:return 'request_only'
        if has_state:return 'state_only'
        return 'no_typed_links'
    except (OSError,ValueError,OverflowError,struct.error):return 'link_read_failed'



def type_label(mem,obj):
    """Only bounded class labels from known namespaces, never managed text or addresses."""
    if not obj:return 'null'
    if not live.valid_pointer(obj):return 'invalid'
    try:
        k=live.u64(mem,obj)
        if not live.valid_pointer(k):return 'unreadable'
        def part(addr):
            if not 0x10000<=addr<2**47:return None
            out=bytearray()
            for i in range(120):
                b=mem.read(addr+i,1)
                if len(b)!=1:return None
                if b==b'\0':return out.decode('ascii')
                out.extend(b)
            return None
        ns=part(live.u64(mem,k+24));name=part(live.u64(mem,k+16))
        if ns is None or name is None or (ns and not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_.]{0,119}',ns)) or not re.fullmatch(r'[A-Za-z_][A-Za-z0-9_`+\[\].,<>]{0,119}',name):return 'unknown_type'
        if ns and not (ns=='System' or ns.startswith(('System.','Dw3.','UnityEngine.')) or ns=='Dw3' or ns=='UnityEngine'):return 'other_type'
        return (ns+'.' if ns else '')+name
    except (OSError,ValueError,OverflowError):return 'unreadable'


def container_shape(mem,obj):
    kind=type_label(mem,obj);out={'type':kind}
    try:
        if named(mem,obj,b'List`1',b'System.Collections.Generic'):
            arr,n,version=struct.unpack('<Qii',exact(mem,obj+16,16));out['count']=n if 0<=n<=64 else 'out_of_bounds'
            if not live.valid_pointer(arr) or not 0<=n<=32 or not n<=live.u64(mem,arr+24)<=4096:return out
        elif kind.endswith('[]'):
            arr=obj;n=live.u64(mem,obj+24);out['count']=n if 0<=n<=64 else 'out_of_bounds'
            if not 0<=n<=32:return out
        else:return out
        raw=exact(mem,arr+32,n*8) if n else b'';counts={}
        for (p,) in struct.iter_unpack('<Q',raw):
            k=type_label(mem,p);counts[k]=counts.get(k,0)+1
        out['member_types']=counts
    except (ValueError,OSError,OverflowError,struct.error):out['read_failed']=True
    return out


def string_shape(mem,p):
    if p==0:return 'null'
    if not named(mem,p,b'String',b'System'):return 'not_string'
    n=live.i32(mem,p+0x10)
    if n==0:return 'empty'
    return 'nonempty' if live.managed_string(mem,p,120) is not None else 'unreadable'


def activity_snapshot(mem,ctrl):
    """Conservative field-test hypothesis from observed controller lifecycle.

    Return a classification and session-local token. No pointer or text contents
    are exported. Missing/incorrect types are unknown, not active.
    """
    try:
        if not named(mem,ctrl,b'ControladorPelea',b'Dw3.PeleaVisual'):
            return 'activity_unknown',None
        def ptr(obj,off):return struct.unpack('<Q',exact(mem,obj+off,8))[0]
        state=ptr(ctrl,0x58)
        if not named(mem,state,b'EstadoPelea'):return 'activity_unknown',None
        motor,director,result,finish=(ptr(ctrl,off) for off in (0x40,0x70,0xe0,0xe8))
        sr=ptr(state,0x80)
        cr_shape,sr_shape=string_shape(mem,result),string_shape(mem,sr)
        token=(state,motor,director,result,finish,sr,cr_shape,sr_shape)
        if named(mem,finish,b'SucesoFin') or cr_shape=='nonempty' or sr_shape=='nonempty':
            return 'completion_evidence',token
        if (finish or cr_shape not in ('null','empty') or sr_shape not in ('null','empty')
                or not named(mem,motor,b'Motor')
                or not named(mem,director,b'DirectorAcciones',b'Dw3.PeleaVisual')):
            return 'activity_unknown',token
        return 'active_candidate',token
    except (OSError,ValueError,OverflowError,struct.error):return 'activity_unknown',None


def controller_evidence(mem,ctrl,base,klass):
    """Capture shape even if ownership fails, without disclosing individual values."""
    out={}
    try:
        if not named(mem,ctrl,b'ControladorPelea',b'Dw3.PeleaVisual'):return {'controller_status':'invalid'}
        req=live.u64(mem,ctrl+0x20);state=live.u64(mem,ctrl+0x58)
        out.update(request=type_label(mem,req),state=type_label(mem,state))
        out['controller_links']={key:type_label(mem,live.u64(mem,ctrl+off)) for key,off in [('motor',0x40),('director',0x70),('result',0xe0),('finish',0xe8)]}
        out['controller_result_string']=string_shape(mem,live.u64(mem,ctrl+0xe0))
        out['activity_evidence']=activity_snapshot(mem,ctrl)[0]
        if named(mem,req,b'SolicitudPelea',b'Dw3.PeleaVisual'):
            rt=live.u64(mem,req+0x20);out['request_team']=container_shape(mem,rt)
            if live.persistent_valid(mem,base,klass):
                team=live.u64(mem,base+0x40);out['save_team']=container_shape(mem,team)
                out['same_team_pointer']=bool(team and rt==team)
                out['same_team_identities']=matching_teams(mem,team,rt)
                out['request_combat_comparison']=team_comparison(mem,team,rt)
        if named(mem,state,b'EstadoPelea'):
            out['state_players']=container_shape(mem,live.u64(mem,state+0x20))
            out['state_enemies']=container_shape(mem,live.u64(mem,state+0x28))
            if live.persistent_valid(mem,base,klass):out['state_combat_comparison']=team_comparison(mem,live.u64(mem,base+0x40),live.u64(mem,state+0x20))
            out['state_phase_string']=string_shape(mem,live.u64(mem,state+0x70))
            out['state_result_string']=string_shape(mem,live.u64(mem,state+0x80))
            if named(mem,req,b'SolicitudPelea',b'Dw3.PeleaVisual'):
                out['request_state_same_team_pointer']=bool(rt and rt==live.u64(mem,state+0x20))
            # Unverified enum candidates, not an activity decision; no raw pointers.
            for key,addr in [('phase_candidate',state+0x70),('result_candidate',state+0x80)]:
                v=live.i32(mem,addr);out[key]=v if v is not None and -1<=v<=64 else 'unknown'
        enemy,reason=combat_sample(mem,ctrl,base,klass,allow_copy=True);out['validation']=reason
        if enemy:out['ownership_evidence']=enemy['ownership_evidence']
    except (OSError,ValueError,OverflowError,struct.error):out['read_failed']=True
    return out

class ControllerProbe:
    """Independent, bounded class-first discovery; diagnostics only until field validation.

    Search progress is sliced between map/party samples. Controller candidates are
    session-local; a structurally valid but inactive controller is not proof of battle.
    """
    SEARCH=('class_name_search','class_reference_search','controller_search')
    FIRST_FALLBACK=120
    FALLBACK_NO_ANCHORS=180
    FALLBACK_WITH_ANCHORS=300
    HINT_GRACE=5
    HINT_RADIUS=8*1024**2
    def __init__(self,cache=None,passive=False):
        self.cache=cache;self.passive=passive;self.reset()
    def reset(self):
        self.base=None;self.names=set();self.classes=set();self.controllers=set();self.rejections={}
        self.phase='idle';self.reason='';self.done=self.total=self.gaps=0;self.index=self.offset=0
        self.regions=[];self.pending=None;self.count=0;self.last=None;self.attempted=False
        self.started=0.;self.retry_at=0.;self.carry=b'';self.end=None;self.candidate_since=None
        self.references=0;self.prefilter={};self.request_controllers=set();self.scan_complete=False;self.anchor_wait=False;self.read_bytes=0;self.skipped_bytes=0
        self.evidence=[];self.evidence_last={};self.evidence_poll=0.;self.activity={}
        self.cache_loaded=False;self.profile_reused=False;self.session_reused=False;self.profile_saved=False;self.session_saved=False
        self.target_at=0.;self.target_bytes=0;self.target_runs=0;self.target_hits=0;self.target_complete=False
        self.source='full_scan';self.first_observed=None;self.validation_seconds=None;self.full_passes=0
        self.known_controllers=set();self.target_anchors=set()
        self.hint_due=None;self.hint_started=None;self.hint_to_candidate_seconds=None;self.search_trigger='none';self.hint_count=0;self.scan_starts=0
        self.target_wide_runs=0;self.target_wide_bytes=0;self.target_scope='none'
        self.map_profile=None;self.map_root=None;self.map_anchors=MapAnchors();self.map_match='unknown_map';self.map_search_runs=0;self.map_search_hits=0;self.hint_trigger='observer_hint';self.map_attempt=0;self.map_remembered=None;self.map_direct_evidence={}
        self.direct=DirectEvidence();self.direct_confirmed=None
    def set_map_profile(self,profile,field_root=None):
        if profile!=self.map_profile:self.map_match='unknown_map';self.map_direct_evidence={};self.map_remembered=None
        self.map_profile=profile;self.map_root=field_root
    def preferred_anchors(self):
        return self.map_anchors.preferred(self.map_profile,self.map_root,self.base,self.target_anchors,self.map_attempt)
    def remember_map_candidate(self,mem,enemy):
        # Called only after the worker rechecks the map binding and ownership.
        if self.phase!='candidate' or not self.pending or not enemy:return
        if self.pending!=self.direct_confirmed or self.direct.hint is not None:
            try:
                if self.direct.confirm(mem,self.base,self.pending[0],enemy):self.direct_confirmed=self.pending
            except (OSError,ValueError,TypeError,OverflowError,struct.error):pass
        if not self.map_profile:return
        key=(self.map_profile.stage,self.pending)
        if key==self.map_remembered:return
        ctrl=self.pending[0];req=live.u64(mem,ctrl+0x20);state=live.u64(mem,ctrl+0x58)
        links=[]
        if named(mem,state,b'EstadoPelea'):links.append(state)
        if named(mem,req,b'SolicitudPelea',b'Dw3.PeleaVisual'):links.append(req)
        self.map_anchors.remember(self.map_profile.stage,enemy,ctrl,links)
        self.map_remembered=key
        # Metadata-only direct-link candidates. Read typed links, export only
        # boolean/type evidence and never interpret their absence as inactivity.
        try:
            ev={}
            if named(mem,req,b'SolicitudPelea',b'Dw3.PeleaVisual'):
                zone=live.i32(mem,req+0x60)
                ev['request_stage_numeric_match']=zone==int(self.map_profile.stage,16) if zone is not None else None
            director=live.u64(mem,ctrl+0x70)
            if named(mem,director,b'DirectorAcciones',b'Dw3.PeleaVisual') and named(mem,state,b'EstadoPelea'):
                direct=live.u64(mem,director+0x40)
                ev['director_enemy_type']=type_label(mem,direct)
                members,_=list_members(mem,live.u64(mem,state+0x28))
                ev['director_enemy_in_list']=direct in members
            self.map_direct_evidence=ev
        except (OSError,ValueError,TypeError,OverflowError,struct.error):self.map_direct_evidence={'read_failed':True}
    def reload(self,mem,base,klass):
        if self.phase in self.SEARCH:return
        if self.base!=(base,klass) or not self.attempted:self.prepare(mem,base,klass)
        # Revalidate cached objects first; an explicit reload can escalate if needed.
        self.pending=None;self.count=0;self.last=None;self.first_observed=None;self.candidate_since=None
        self.hint_trigger='reload';self.search_trigger='reload';self.hint_started=time.monotonic()
        self.map_attempt=0;self.hint_to_candidate_seconds=None;self.hint_due=self.hint_started+(self.HINT_GRACE if self.classes and (self.target_anchors or self.preferred_anchors()) else 0)
        self.target_at=0.
    def retry_delay(self):
        if not self.passive:return 90
        return self.FALLBACK_WITH_ANCHORS if self.target_anchors else self.FALLBACK_NO_ANCHORS
    def request_hint(self):
        if not self.passive:return
        self.hint_count+=1
        if self.phase in self.SEARCH or self.phase=='candidate':return
        if self.hint_due is None:
            self.hint_started=time.monotonic();self.hint_to_candidate_seconds=None
            self.hint_trigger='observer_hint';self.map_attempt=0
            self.hint_due=self.hint_started+(self.HINT_GRACE if self.target_anchors or (self.classes and self.preferred_anchors()) else 0)
            self.target_at=0.
    def prepare(self,mem,base,klass):
        self.begin(mem,base,klass,defer=self.passive,trigger='startup')
    def begin(self,mem,base,klass,*,defer=False,trigger="manual"):
        if self.base!=(base,klass):self.reset()
        if trigger not in ('observer_hint','reload'):self.hint_started=None
        self.base=(base,klass);self.hint_due=None;self.attempted=True;self.started=time.monotonic();self.pending=None;self.count=0;self.last=None
        self.rejections={};self.gaps=0;self.controllers=set();self.candidate_since=None;self.first_observed=None;self.activity={}
        self.references=0;self.prefilter={};self.request_controllers=set();self.scan_complete=False;self.anchor_wait=False
        self.classes={k for k in self.classes if live.class_named(mem,k,b'ControladorPelea',b'Dw3.PeleaVisual')}
        if not self.classes:self.names.clear()
        if self.cache and not self.cache_loaded:
            self.cache_loaded=True
            try:
                classes,objects,self.profile_reused,self.session_reused=self.cache.load(mem,self.base)
                self.classes.update(classes);self.known_controllers.update(objects);self.target_anchors.update(objects)
                if objects and not (self.passive and trigger=='manual'):
                    self.controllers=set(objects);self.scan_complete=True;self.source='session_cache'
                    self.phase='stabilizing';self.retry_at=time.monotonic()+(self.FALLBACK_WITH_ANCHORS if defer else self.retry_delay());return
            except (OSError,ValueError,TypeError,OverflowError,struct.error):pass
        if defer:
            self.phase='idle';self.reason='passive_wait';self.source='passive';self.retry_at=time.monotonic()+self.FIRST_FALLBACK
            self.done=self.total=0;return
        self.search_trigger=trigger;self.scan_starts+=1
        self.source='full_scan'
        self.init_pass(mem,'controller_search' if self.classes else 'class_name_search')
    def init_pass(self,mem,phase):
        self.phase=phase;self.index=self.offset=self.done=0;self.carry=b'';self.end=None;self.reason=''
        self.read_bytes=0;self.skipped_bytes=0;self.scan_complete=False
        self.regions=list(mem.regions(phase=='controller_search'));self.total=sum(n for a,n in self.regions)
        if self.total>live.MAX_SCAN:self.fail('battle_scan_budget')
    def fail(self,reason):
        self.phase='unavailable';self.reason=reason;self.last=None;self.pending=None;self.count=0;self.retry_at=time.monotonic()+self.retry_delay()
        self.scan_complete=False;self.activity={}
    def status(self):
        return dict(**self.direct.status(),battle_map_profile=self.map_profile.stage if self.map_profile else None,battle_map_known_names=len(self.map_profile.names) if self.map_profile else 0,battle_map_known_species=len(self.map_profile.observed) if self.map_profile else 0,battle_map_match=self.map_match,battle_map_search_runs=self.map_search_runs,battle_map_search_hits=self.map_search_hits,battle_map_direct_evidence=dict(self.map_direct_evidence),battle_state=self.phase,battle_reason=self.reason,battle_scanned=self.done,battle_total=self.total,battle_requests=len(self.request_controllers),battle_controllers=len(self.controllers),battle_read_gaps=self.gaps,battle_classes=len(self.classes),battle_class_names=len(self.names),battle_rejections=dict(self.rejections),battle_reference_hits=self.references,battle_prefilter=dict(self.prefilter),battle_scan_complete=self.scan_complete,battle_anchor_wait=self.anchor_wait,battle_read_bytes=self.read_bytes,battle_skipped_bytes=self.skipped_bytes,battle_evidence=list(self.evidence),battle_activity_counts=dict(self.activity),battle_profile_reused=self.profile_reused,battle_session_reused=self.session_reused,battle_profile_saved=self.profile_saved,battle_session_saved=self.session_saved,battle_discovery_source=self.source,battle_target_runs=self.target_runs,battle_target_bytes=self.target_bytes,battle_target_hits=self.target_hits,battle_target_complete=self.target_complete,battle_target_scope=self.target_scope,battle_target_wide_runs=self.target_wide_runs,battle_target_wide_bytes=self.target_wide_bytes,battle_hint_to_candidate_seconds=self.hint_to_candidate_seconds,battle_validation_seconds=self.validation_seconds,battle_full_passes=self.full_passes,battle_full_scan_complete=self.scan_complete and self.source=='full_scan',battle_passive=self.passive,battle_hint_count=self.hint_count,battle_hint_pending=self.hint_due is not None,battle_search_trigger=self.search_trigger,battle_scan_starts=self.scan_starts,battle_fallback_seconds=max(0,int(self.retry_at-time.monotonic())) if self.passive and self.phase not in self.SEARCH else None)
    def capture_evidence(self,mem,ctrl):
        # Session-local pseudonym, not a memory address. Retain transitions across retries.
        if ctrl not in self.evidence_last and len(self.evidence_last)>=256:return
        previous=self.evidence_last.get(ctrl)
        value=controller_evidence(mem,ctrl,*self.base)
        if previous is not None and previous[1]==value:return
        label=previous[0] if previous else len(self.evidence_last)+1
        self.evidence_last[ctrl]=(label,value)
        self.evidence=(self.evidence+[dict(controller=label,time=datetime.now(timezone.utc).isoformat(),**value)])[-32:]
    def poll_evidence(self,mem):
        now=time.monotonic()
        if now-self.evidence_poll<.5:return
        self.evidence_poll=now
        # Observe recently discovered typed controllers during scans, too.
        for ctrl in list(self.evidence_last)[-8:]:self.capture_evidence(mem,ctrl)
    def observe(self,mem):
        samples=[];reject={};activity={}
        for ctrl in sorted(self.controllers):
            # Keep the existing ownership/stat checks intact. Activity is an
            # independent gate; completed objects cannot compete with live ones.
            phase,token=activity_snapshot(mem,ctrl)
            if phase=='completion_evidence':
                # Already rejected by the independent activity gate. Do not
                # repeatedly parse the team and stats of a completed battle.
                activity[phase]=activity.get(phase,0)+1
                reject[phase]=reject.get(phase,0)+1
                continue
            enemy,reason=combat_sample(mem,ctrl,*self.base,allow_copy=True)
            if enemy:
                final,final_token=activity_snapshot(mem,ctrl)
                if (phase,token)!=(final,final_token):reason='activity_changed'
                elif phase!='active_candidate':reason=phase
                else:
                    samples.append((ctrl,token[0],enemy));reason=None
                key=reason or 'active_candidate'
                activity[key]=activity.get(key,0)+1
            if reason:reject[reason]=reject.get(reason,0)+1
        self.rejections=reject;self.activity=activity;self.map_match='unknown_map' if not self.map_profile else 'no_unique_enemy'
        if len(samples)!=1:
            self.direct_confirmed=None
            self.pending=None;self.count=0;self.last=None
            self.candidate_since=None;self.first_observed=None;self.phase='idle'
            if len(samples)>1:self.reason='ambiguous_controllers'
            elif activity.get('activity_unknown') or activity.get('activity_changed'):self.reason='activity_unknown'
            elif activity.get('completion_evidence'):self.reason='completion_evidence'
            else:self.reason='no_linked_controller'
            return None
        ctrl,state,value=samples[0];self.map_match=self.map_profile.match(value) if self.map_profile else 'unknown_map';key=(ctrl,state,value['slot'],value['species'],value['name'])
        if key!=self.pending:
            self.candidate_since=self.first_observed=time.monotonic();self.validation_seconds=None
        if self.candidate_since is None:self.candidate_since=time.monotonic()
        self.count=self.count+1 if key==self.pending else 1;self.pending=key
        self.phase='candidate' if self.count>=3 else 'stabilizing';self.reason='structural_candidate';self.last=value if self.count>=3 else None
        if self.last is not None and self.validation_seconds is None and self.first_observed is not None:
            self.validation_seconds=round(time.monotonic()-self.first_observed,3)
        if self.last is not None and self.passive:
            if self.hint_started is not None:
                self.hint_to_candidate_seconds=round(time.monotonic()-self.hint_started,3);self.hint_started=None
            self.hint_due=None;self.retry_at=time.monotonic()+self.retry_delay()
        return self.last
    def cache_step(self,mem):
        if not self.cache or not self.classes:return
        try:
            self.profile_saved=self.cache.learn_step(mem,self.classes) or self.profile_saved
            if self.scan_complete and not self.anchor_wait:
                self.target_anchors=set(sorted(self.target_anchors|self.controllers)[-8:])
                self.known_controllers.update(self.controllers)
                self.known_controllers={a for a in self.known_controllers if live.u64(mem,a) in self.classes}
                if len(self.known_controllers)<=MAX_HITS:
                    self.session_saved=self.cache.save(mem,self.base,self.classes,self.known_controllers)
        except (OSError,ValueError,TypeError,OverflowError,struct.error):pass
    def target_step(self,mem,stop):
        wide=self.passive and self.hint_due is not None
        preferred=self.preferred_anchors() if wide else ()
        if not self.cache or not self.classes or not (self.target_anchors or preferred) or time.monotonic()<self.target_at:return
        self.target_at=time.monotonic()+2
        from .battle_cache import nearby
        self.target_scope='map_priority' if preferred else 'expanded' if wide else 'nearby'
        try:
            if preferred:hits,n,complete=nearby(mem,self.classes,self.target_anchors,stop,radius=self.HINT_RADIUS,preferred=preferred)
            elif wide:hits,n,complete=nearby(mem,self.classes,self.target_anchors,stop,radius=self.HINT_RADIUS)
            else:hits,n,complete=nearby(mem,self.classes,self.target_anchors,stop)
        except (OSError,ValueError,TypeError,OverflowError,struct.error):return
        self.target_runs+=1;self.target_bytes+=n;self.target_complete=complete
        if wide:self.target_wide_runs+=1;self.target_wide_bytes+=n
        if preferred:self.map_search_runs+=1;self.map_attempt+=1
        if not complete:return
        # Never publish partial results, and keep known controllers for ambiguity checks.
        retained={a for a in self.known_controllers|self.controllers if live.u64(mem,a) in self.classes}
        if len(retained|hits)>MAX_HITS:return
        new=hits-retained;self.target_hits+=len(new)
        if preferred:self.map_search_hits+=len(new)
        self.controllers=retained|hits;self.known_controllers.update(self.controllers)
        self.target_anchors=set(sorted(self.target_anchors|hits)[-8:])
        if new:
            self.source='map_targeted' if preferred else 'targeted';self.scan_complete=True;self.retry_at=time.monotonic()+self.retry_delay()
            for ctrl in new:self.capture_evidence(mem,ctrl)
    def watch_during_scan(self,mem):
        # Only previously accepted discovery hints can interrupt a fallback.
        # Newly found partial-scan objects are never published. If any new typed
        # object is present in the partial results, finish the pass normally.
        if not self.cache or self.anchor_wait or self.phase!='controller_search' or not self.known_controllers:return False
        if self.controllers-self.known_controllers:return False
        if not any(activity_snapshot(mem,a)[0]=='active_candidate' for a in self.known_controllers):return False
        partial=self.controllers;self.controllers=set(self.known_controllers)
        self.observe(mem)
        if self.phase=='idle':
            self.controllers=partial;self.phase='controller_search';self.reason='';return False
        self.source='known_monitor';self.scan_complete=True;self.retry_at=time.monotonic()+self.retry_delay()
        return True
    def offer_direct(self,mem,ctrl):
        """Use a typed singleton hint only after existing activity and ownership checks.
        The normal observe() still requires three stable samples; no guessed enemy.
        """
        if not self.base or not ctrl or not live.persistent_valid(mem,*self.base):return False
        if not named(mem,ctrl,b'ControladorPelea',b'Dw3.PeleaVisual'):return False
        phase,token=activity_snapshot(mem,ctrl)
        if phase!='active_candidate':return False
        if self.phase not in self.SEARCH and ctrl in self.controllers and self.scan_complete:return True
        enemy,_=combat_sample(mem,ctrl,*self.base,allow_copy=True)
        if not enemy or activity_snapshot(mem,ctrl)!=(phase,token):return False
        # Keep other active known candidates so observe() rejects ambiguity.
        self.controllers={ctrl}|{p for p in self.known_controllers|self.controllers if activity_snapshot(mem,p)[0]=='active_candidate'}
        self.classes.add(live.u64(mem,ctrl));self.known_controllers.add(ctrl);self.target_anchors.add(ctrl)
        self.source='typed_hud_reference';self.scan_complete=True;self.phase='stabilizing';self.retry_at=time.monotonic()+self.retry_delay()
        return True
    def step(self,mem,stop):
        if not self.base:return None
        if stop.is_set() or not mem.alive():self.fail('battle_anchor_lost');return None
        self.anchor_wait=not live.persistent_valid(mem,*self.base)
        self.poll_evidence(mem)
        self.cache_step(mem)
        if not self.anchor_wait:
            try:
                if self.hint_started is not None:self.direct.new_hint(self.hint_started)
                self.direct.poll(mem,self.base,self.map_root,self.classes)
            except (OSError,ValueError,TypeError,OverflowError,struct.error):pass
        if self.anchor_wait:
            # Class/object discovery is independent of the save. Do not lose scan
            # progress, but never display or validate an enemy during an anchor gap.
            self.pending=None;self.count=0;self.last=None;self.candidate_since=None;self.first_observed=None;self.activity={}
            if self.phase not in self.SEARCH:
                if self.phase=='candidate':self.phase='stabilizing'
                return None
        if self.phase not in self.SEARCH:
            if self.scan_complete and self.controllers:
                value=self.observe(mem)
                if self.phase!='idle':return value
            if self.cache and not self.anchor_wait and (self.scan_complete or (self.hint_due is not None and self.preferred_anchors())):
                self.target_step(mem,stop)
                if self.scan_complete and self.controllers:
                    value=self.observe(mem)
                    if self.phase!='idle':return value
            if self.passive and self.hint_due is not None and time.monotonic()>=self.hint_due:
                self.begin(mem,*self.base,trigger=self.hint_trigger)
            elif self.hint_due is None and time.monotonic()>=self.retry_at:
                # Retain delayed safety fallback until the independent hint is verified.
                self.begin(mem,*self.base,trigger='safety_fallback' if self.passive else 'retry')
            else:return None
        if self.watch_during_scan(mem):return self.last
        if time.monotonic()-self.started>600:self.fail('battle_scan_timeout');return None
        budget=64*1024**2;deadline=time.monotonic()+.12
        patterns=([b'ControladorPelea\0'] if self.phase=='class_name_search' else
                  [struct.pack('<Q',x) for x in sorted(self.names if self.phase=='class_reference_search' else self.classes)])
        overlap=max(map(len,patterns),default=1)-1
        while self.index<len(self.regions) and budget>0 and time.monotonic()<deadline and not stop.is_set():
            a,n=self.regions[self.index];size=min(live.CHUNK,n-self.offset,budget);addr=a+self.offset
            try:data=mem.read(addr,size)
            except OSError:data=b''
            self.done+=size;budget-=size;self.offset+=size
            if self.offset==n:self.index+=1;self.offset=0
            if len(data)!=size:self.gaps+=1;self.skipped_bytes+=size;self.carry=b'';self.end=None;continue
            self.read_bytes+=size
            prefix=self.carry if self.end==addr else b'';joined=prefix+data;start=addr-len(prefix)
            for pat in patterns:
                pos=joined.find(pat)
                while pos!=-1:
                    hit=start+pos
                    if self.phase=='class_name_search':self.names.add(hit)
                    elif hit%8==0:
                        if self.phase=='class_reference_search':
                            k=hit-0x10
                            if live.class_named(mem,k,b'ControladorPelea',b'Dw3.PeleaVisual'):self.classes.add(k)
                        else:
                            self.references+=1
                            # Many occurrences are type-table/array references, not
                            # instances. Only typed links count toward the object cap.
                            kind=controller_links(mem,hit)
                            self.prefilter[kind]=self.prefilter.get(kind,0)+1
                            if kind in ('both','request_only','state_only') and named(mem,hit,b'ControladorPelea',b'Dw3.PeleaVisual'):
                                self.controllers.add(hit)
                                self.capture_evidence(mem,hit)
                                if kind in ('both','request_only'):self.request_controllers.add(hit)
                    if len(self.names)>MAX_HITS or len(self.classes)>live.MAX_CLASSES or len(self.controllers)>MAX_HITS:self.fail('battle_candidate_limit');return None
                    pos=joined.find(pat,pos+1)
            self.carry=joined[-overlap:] if overlap else b'';self.end=addr+size
        if stop.is_set() or not mem.alive():self.fail('battle_anchor_lost');return None
        if self.index>=len(self.regions):
            if self.phase=='class_name_search' and self.names:self.init_pass(mem,'class_reference_search')
            elif self.phase=='class_reference_search' and self.classes:self.init_pass(mem,'controller_search')
            elif self.phase=='controller_search' and self.controllers:
                self.full_passes+=1;self.scan_complete=True;self.phase='stabilizing';self.retry_at=time.monotonic()+self.retry_delay()
                self.known_controllers.update(self.controllers)
            else:
                completed_controller_pass=self.phase=='controller_search'
                self.fail({'class_name_search':'controller_name_not_found','class_reference_search':'controller_class_not_found','controller_search':'controller_not_found'}[self.phase])
                self.scan_complete=completed_controller_pass
                if completed_controller_pass:
                    self.full_passes+=1
                    if self.cache:self.retry_at=time.monotonic()+self.retry_delay()
        return None
