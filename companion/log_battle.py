"""Allowlisted observations from the client's own structured battle log.
No raw payloads, opponent-player identities, session tokens or inferred rewards.
"""
import json
import re
from copy import deepcopy

OUTCOMES=('victoria','derrota','derrota_grupo','huida')
DEFEATS=('derrota','derrota_grupo')
# The opaque group identifier is matched but never captured or retained.
GROUP_CONTEXT=re.compile(r'^\[puente\] Pelea grupo:[A-Za-z0-9_-]{1,128}: grupo (0x[0-9A-Fa-f]{1,6}), arena 0x[0-9A-Fa-f]{1,6}, música 0x[0-9A-Fa-f]{1,8}; equipo ')
EVENT=re.compile(r'^\[pelea\]\s+([0-9]{1,12})\s+(\{.*\})$')
CONTEXT=re.compile(r'^\[puente\] Pelea (lider|jefe):([a-z0-9_-]{1,80}): grupo (0x[0-9A-Fa-f]{1,6}), arena 0x[0-9A-Fa-f]{1,6}, música 0x[0-9A-Fa-f]{1,8}; equipo ')
ZONE_LEVEL=re.compile(r'^\[pelea\] salvajes a la zona \(NZ\): nivel ([0-9]{1,3}), premios [0-9]{1,12} EXP / [0-9]{1,12} bits$')
PLAYER=re.compile(r'^\[pelea\]\s+jugador (\d+): (.{1,80}) \(([A-Za-z0-9_|.-]{1,100})\) HP (\d+)/(\d+) PM (\d+)/(\d+)$')


def uint(v,cap=100_000_000):
    return type(v) is int and 0<=v<=cap


def name_ok(v):
    return isinstance(v,str) and 0<len(v)<=80 and v.isprintable() and bool(v.strip())


def fresh_battle():
    return dict(active_enemy_slot=None,battle_party=[],structured_result=None,hit_count=0,reported_damage_to_enemies=0,reported_damage_to_players=0,last_action=None,battle_context=None,battle_enemy_history=[],raid_boss=None,raid_formation=None,encounter_level=None)


def slot_row(rows,slot):
    return next((r for r in rows if r['slot']==slot),None)


def put(rows,row):
    rows[:]=sorted([r for r in rows if r['slot']!=row['slot']]+[row],key=lambda r:r['slot'])


def parse_event(line,s):
    """Apply a single event to the current own battle. Return whether recognized.
    Raw damage is an event total, not effective HP loss or personal raid contribution.
    """
    if s['battle_state']!='active_reported':return False
    level=ZONE_LEVEL.fullmatch(line)
    if level and 1<=int(level[1])<=999:
        s['encounter_level']=int(level[1]);return True
    context=CONTEXT.match(line)
    if context:
        kind,slug,group=context.groups()
        value=dict(kind=kind,slug=slug,group=int(group,16))
        if s['battle_context'] not in (None,value):
            s['battle_context']={'conflict':True};return True
        s['battle_context']=value;return True
    p=PLAYER.fullmatch(line)
    if p:
        slot,name,model,hp,hm,mp,mm=p.groups();slot,hp,hm,mp,mm=map(int,(slot,hp,hm,mp,mm))
        if slot>63 or not name_ok(name) or not 0<=hp<=hm<=100_000_000 or hm==0 or not 0<=mp<=mm<=100_000_000:return False
        put(s['battle_party'],dict(slot=slot,name=name,model=model,hp=hp,hp_max=hm,mp=mp,mp_max=mm,species=None,kind='initial_report'))
        return True
    m=EVENT.fullmatch(line)
    if not m:return False
    try:e=json.loads(m[2])
    except (ValueError,RecursionError):return False
    if not isinstance(e,dict):return False
    kind=e.get('tipo');side=e.get('lado');slot=e.get('slot')
    if kind=='formacion' and e.get('encuentro')=='raid':
        members=e.get('combatientes')
        if not isinstance(members,list) or not 1<=len(members)<=128:return False
        roster=[]
        for item in members:
            if not isinstance(item,dict) or type(item.get('lado')) is not int or item['lado'] not in (0,1) or not uint(item.get('slot'),63) or not uint(item.get('especie'),1_000_000) or not name_ok(item.get('nombre')) or type(item.get('posicion')) is not int or not -1<=item['posicion']<=63:return False
            # Do not retain player names, or guess personal ownership from slot order.
            roster.append({k:item[k] for k in ('lado','slot','especie','nombre','posicion')})
        if len({(r['lado'],r['slot']) for r in roster})!=len(roster):return False
        context=s.get('battle_context') or {}
        if context.get('conflict') or context.get('kind') not in (None,'group','raid'):
            s['battle_context']={'conflict':True};return True
        s['battle_context']={**context,'kind':'raid'}
        s['raid_formation']=dict(allied_slots=sum(r['lado']==0 for r in roster),enemy_slots=sum(r['lado']==1 for r in roster))
        # Only a single initially placed enemy corroborated by an initial enemy row
        # is a boss candidate; reserve slots are not active enemies.
        placed=[r for r in roster if r['lado']==1 and r['posicion']>=0]
        s["raid_boss"]=None
        if len(placed)==1:
            r=placed[0];initial=slot_row(s['enemies'],r['slot'])
            if initial and initial['name']==r['nombre']:
                s['raid_boss']=dict(slot=r['slot'],name=r['nombre'],species=r['especie'],model=initial.get('model'))
        return True
    rows=s['enemies'] if type(side) is int and side==1 else s['battle_party'] if type(side) is int and side==0 else None
    row=slot_row(rows,slot) if rows is not None and uint(slot,63) else None
    if kind=='entra' and rows is not None and uint(slot,63) and uint(e.get('especie'),1_000_000) and name_ok(e.get('nombre')):
        # A new form has no confirmed HP/MP or model until reported again.
        if row is None or row['name']!=e['nombre'] or row.get('species') not in (None,e['especie']):
            row=dict(slot=slot,name=e['nombre'],model=None,hp=None,hp_max=None,mp=None,mp_max=None,level=None,species=e['especie'],kind='identity_report')
        else:row=dict(row,species=e['especie'])
        row.pop('knocked_out',None);put(rows,row)
        if side==1:s['active_enemy_slot']=slot
        return True
    if kind=='cambio' and rows is not None and uint(e.get('sale'),63) and uint(e.get('entra'),63):
        if side==1:s['active_enemy_slot']=e['entra']
        return True
    if kind=='golpe' and row is not None and uint(e.get('hp')) and uint(e.get('danio')):
        hp=e['hp']
        if row.get('hp_max') is not None and hp>row['hp_max']:return False
        row.update(hp=hp,kind='event_report');s['hit_count']+=1
        key='reported_damage_to_enemies' if side==1 else 'reported_damage_to_players'
        s[key]+=e['danio']
        return True
    if kind=='cura' and row is not None:
        hp=e.get('hp_actual');mp=e.get('mp_actual');updated=False
        for key,value in (('hp',hp),('mp',mp)):
            if uint(value) and (row.get(key+'_max') is None or value<=row[key+'_max']):
                row[key]=value;updated=True
        if updated:row['kind']='event_report'
        return updated
    if kind=='stat' and row is not None and e.get('aplicado') is True:
        stat=e.get('stat');mod=e.get('mod')
        if stat not in ('str','def','spt','wis','spd','atk','agi','int','spirit','speed') or type(mod) is not int or not -100_000_000<=mod<=100_000_000:return False
        row.setdefault('stat_modifiers',{})[stat]=mod
        return True
    if kind=='ko' and row is not None:
        row.update(hp=0,kind='event_report',knocked_out=True)
        return True
    if kind=='accion' and rows is not None and uint(slot,63) and uint(e.get('tecnica'),1_000_000):
        s['last_action']=dict(side=side,slot=slot,technique_id=e['tecnica'])
        # MP cost is not an authoritative current MP value. No subtraction.
        return True
    if kind=='fin' and e.get('resultado') in OUTCOMES:
        result={'outcome':e['resultado']}
        for k in ('bits','exp_dv','objeto'):
            if uint(e.get(k)):result[k]=e[k]
        entries=e.get('exp')
        if isinstance(entries,list) and len(entries)<=64:
            valid=[dict(slot=r['slot'],exp=r['exp']) for r in entries if isinstance(r,dict) and uint(r.get('slot'),63) and uint(r.get('exp'))]
            if len(valid)==len(entries) and len({r['slot'] for r in valid})==len(valid):result['exp']=valid
        if isinstance(e.get('premios'),list) and len(e['premios'])<=128:
            result['reported_reward_entries']=len(e['premios'])
        s['structured_result']=result
        return True
    # Heartbeats only for recognized own fight phases, not arbitrary JSON.
    if kind=='inicio':return True
    if kind=='turno' and rows is not None and uint(slot,63):return True
    if kind=='espera_comando' and uint(slot,63):return True
    return False


def completed(s):
    result=deepcopy(s['structured_result'])
    if result and result['outcome']!=s['outcome']:result=None
    return dict(outcome=s['outcome'],reward_confirmation=s['reward_confirmation'],stage=s['map_id'],
                reported_result=result,raid_boss=deepcopy(s['raid_boss']),raid_formation=deepcopy(s['raid_formation']),activity_context=deepcopy(s['battle_context']),enemies=[{k:e.get(k) for k in ('slot','name','species','model')} for e in s['battle_enemy_history']],hit_count=s['hit_count'],reported_damage_to_enemies=s['reported_damage_to_enemies'],
                reported_damage_to_players=s['reported_damage_to_players'])
