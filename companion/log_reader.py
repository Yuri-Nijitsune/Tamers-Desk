"""Read-only parser for local client log observations. No native Reader claims.
Only allowlisted local gameplay events are retained; never store raw log lines.
"""
from copy import deepcopy
from datetime import datetime, timezone
import re
from . import log_battle, log_menu

STAGE = r'0x[0-9A-Fa-f]{1,6}'
ARRIVAL = re.compile(r'^\[campo\] llegada a ('+STAGE+r'): jugador \((\d+),(\d+)\) dir ([0-7]), protagonista actor 2(?:\s|$)')
SAVE = re.compile(r'^\[campo\] guardado(?: ya)? \(([^()]{1,24})\): ('+STAGE+r') \((\d+),(\d+)\) dir ([0-7])$')
REQUEST = re.compile(r'^\[campo\] cambio de mapa pedido: ('+STAGE+r') (?:→|â†’|->) ('+STAGE+r') ')
BRIDGE_POSITION = re.compile(r'^\[puente\] campo (antes|después): jugador \((\d{1,4}),(\d),(\d{1,4}),(\d)\) dir ([0-7])$')
TALK_POSITION = re.compile(r'^\[campo\] hablar: nadie enfrente \(más cercano [^;\r\n]{1,120}; jugador \((\d{1,4}),(\d{1,4})\) dir ([0-7]), punto \(\d{1,4},\d{1,4}\)\)$')
TEAM = re.compile(r'([^,;\r\n]{1,80}) Nv (\d+) EXP (\d+) HP (\d+)/(\d+) PM (\d+)/(\d+)$')
ENEMY = re.compile(r'^\[pelea\]\s+enemigo (\d+): (.{1,80}) \(([A-Za-z0-9_|.-]{1,100})\) HP (\d+)/(\d+) PM (\d+)/(\d+)$')
FIELD_TEAM = re.compile(r'^\[campo\] partida: pack [^,]{1,20}, bits (\d+), equipo (.+)$')
POST_TEAM = re.compile(r'^\[puente\] partida: bits (\d+), EXP DV (\d+); (.+)$')
VERSION = re.compile(r'^\[online\] API .*?, versi[oó]n (\d+\.\d+\.\d+), datos [0-9a-f]+$')
RESULT = re.compile(r'^\[puente\] fin de la pelea: (victoria|derrota_grupo|derrota|huida)$')


def stage_id(value):
    return hex(int(value, 16))


def resources(hp, hm, mp, mm):
    return 0 <= hp <= hm <= 100000000 and hm > 0 and 0 <= mp <= mm <= 100000000


def parse_team(text):
    parts = text.split(', ')
    if not 1 <= len(parts) <= 3:
        return None
    result = []
    for i, part in enumerate(parts):
        match = TEAM.fullmatch(part)
        if not match:
            return None
        name, *numbers = match.groups()
        lv, exp, hp, hm, mp, mm = map(int, numbers)
        if not name.strip() or not name.isprintable() or not 1 <= lv <= 999 or not 0 <= exp <= 2**63-1 or not resources(hp, hm, mp, mm):
            return None
        result.append(dict(slot=i, name=name.strip(), level=lv, exp=exp, hp=hp, hp_max=hm, mp=mp, mp_max=mm, species=None))
    return result


class LogReader:
    def __init__(self, *, historical=False):
        self.historical = historical
        self.reset()

    def reset(self):
        self.historical_stage=None
        self.historical_team_names=[]
        self.state = dict(source='local_game_log', observation_mode='historical' if self.historical else 'event_stream', version=None, map_id=None, map_status='unknown', pending_map=None, position=None, team=None, team_status='unknown', bits=None, bits_status='unknown', battle_state='unknown', enemies=[], outcome=None, reward_confirmation=None, last_completed_battle=None, observed_at={}, completed_battles=[], **log_battle.fresh_battle(), **log_menu.fresh_menu())

    def snapshot(self):
        return deepcopy(self.state)

    def feed(self, line, *, observed_at=None):
        if len(line)>32768 or re.search(r'\d{20,}', line):
            return False
        line = line.rstrip('\r\n')
        s = self.state
        stamp = None if self.historical else (observed_at or datetime.now(timezone.utc).isoformat())
        def mark(*keys):
            for k in keys: s['observed_at'][k] = stamp
            return True
        def clear(*keys):
            for k in keys: s['observed_at'].pop(k,None)
        def finalize():
            if s['battle_state']!='ended_reported':return
            record=log_battle.completed(s)
            if record['stage'] is None and s['map_status']=='unknown' and self.historical_stage:
                record.update(stage=self.historical_stage,stage_source='historical_context')
            elif record['stage'] is not None:record['stage_source']='event_report'
            s['last_completed_battle']=dict(record,observed_at=stamp)
            s['completed_battles'].append(deepcopy(s['last_completed_battle']))
            del s['completed_battles'][:-100]
        if line == 'CodeReloadManager initialized'  or line.startswith('[titulo] pantalla de título') or line.startswith('[online] jugando con '):
            version = s['version'] if line.startswith(('[titulo]', '[online]')) else None
            self.reset(); self.state['version'] = version
            return True
        if line in ('CodeReloadManager destroyed', 'Input System module state changed to: Shutdown.'):
            self.reset(); self.state['map_status'] = 'session_ended'; return True
        m = VERSION.fullmatch(line)
        if m:
            if s['version'] not in (None,m[1]):
                self.reset();s=self.state
            s['version'] = m[1]; return mark('version')
        m = REQUEST.match(line)
        if m:
            finalize()
            self.historical_stage=None
            s.update(log_battle.fresh_battle())
            s.update(map_id=None, map_status='transition', pending_map=stage_id(m[2]), position=None, battle_state='unknown', enemies=[], outcome=None, reward_confirmation=None)
            if s['team'] is not None:s['team_status']='awaiting_report'
            if s['bits'] is not None:s['bits_status']='awaiting_report'
            clear('position','battle');return mark('map')
        m = ARRIVAL.match(line)
        if m:
            stage, x, z, direction = m.groups(); stage=stage_id(stage)
            self.historical_stage=None
            if s['pending_map'] not in (None,stage):
                s.update(log_battle.fresh_battle());s.update(map_id=None,map_status='ambiguous',position=None,team=None,team_status='invalid',bits=None,bits_status='invalid',battle_state='unknown',enemies=[],outcome=None,reward_confirmation=None);s.update(log_menu.fresh_menu());self.historical_team_names=[];clear('position','team','bits','battle','team_order','equipment','item_use');return mark('map')
            x,z,direction=map(int,(x,z,direction))
            if x>=10000 or z>=10000:return False
            finalize()
            s.update(log_battle.fresh_battle())
            s.update(map_id=stage,map_status='reported_arrival',pending_map=None,position=dict(stage=stage,x=x,z=z,direction=direction,kind='arrival'),battle_state='field_reported',enemies=[],outcome=None,reward_confirmation=None)
            if s['team'] is not None:s['team_status']='awaiting_report'
            if s['bits'] is not None:s['bits_status']='awaiting_report'
            return mark('map','position','battle')
        m = SAVE.fullmatch(line)
        if m:
            kind,stage,x,z,direction=m.groups();stage=stage_id(stage);x,z,direction=map(int,(x,z,direction))
            if x>=10000 or z>=10000 or s['pending_map'] is not None:return False
            if s['map_id'] is None and s['map_status']=='unknown' and kind in ('pelea','manual','mapa') and (s['battle_state']=='field_reported' or (self.historical_stage==stage and s['battle_state'] in ('unknown','ended_reported'))):
                s.update(map_id=stage,map_status='reported_save');self.historical_stage=None;mark('map')
            if stage!=s['map_id'] or s['map_status'] not in ('reported_arrival','reported_save'):return False
            s['position']=dict(stage=stage,x=x,z=z,direction=direction,kind='save');return mark('position')
        bridge = BRIDGE_POSITION.fullmatch(line)
        talk = TALK_POSITION.fullmatch(line)
        if bridge or talk:
            # No stage is included in these reports. Bind only to a known,
            # non-transitioning map; preserve historical context as such.
            if s['pending_map'] is not None:return False
            stage=s['map_id'] if s['map_status'] in ('reported_arrival','reported_save') else self.historical_stage if s['map_status']=='unknown' else None
            if stage is None:return False
            if bridge:
                phase,xi,xf,zi,zf,direction=bridge.groups()
                x,z=int(xi)+int(xf)/10,int(zi)+int(zf)/10
                kind='before_battle' if phase=='antes' else 'after_battle'
            else:
                if s['battle_state'] not in ('field_reported','unknown'):return False
                x,z,direction=map(int,talk.groups());kind='npc_interaction'
            s['position']=dict(stage=stage,x=x,z=z,direction=int(direction),kind=kind,stage_source='event_report' if s['map_id'] else 'historical_context')
            return mark('position')
        m = FIELD_TEAM.fullmatch(line) or POST_TEAM.fullmatch(line)
        if m:
            if line.startswith('[puente]'):
                if s['battle_state']!='ended_reported':return False
            elif not s['map_id'] and not (s['map_status']=='unknown' and self.historical_stage):return False
            team=parse_team(m.groups()[-1]);bits=int(m[1])
            if team is None or bits>2**63-1:
                s.update(team=None,team_status='invalid',bits=None,bits_status='invalid');s.update(log_menu.fresh_menu());self.historical_team_names=[];clear('team','bits','team_order','equipment','item_use');return True
            previous=log_menu.roster(s['team']) or self.historical_team_names
            if not log_menu.same_members(previous,log_menu.roster(team)):
                s.update(log_menu.fresh_menu());clear('equipment','item_use')
            s['team_order']=None;clear('team_order')
            self.historical_team_names=[]
            s.update(team=team,team_status='reported',bits=bits,bits_status='reported');return mark('team','bits')
        menu_event=log_menu.parse(line,s,stamp,self.historical_team_names)
        if menu_event:return mark(menu_event)
        group=log_battle.GROUP_CONTEXT.match(line)
        if group:
            value=dict(kind='group',group=int(group[1],16))
            if s['battle_state']=='active_reported':
                previous=s['battle_context']
                if previous is None:s['battle_context']=value
                elif previous!=value and not (previous.get('kind')=='raid' and previous.get('group')==value['group']):s['battle_context']={'conflict':True}
                return mark('battle')
            # In the actual raid trace this bridge event precedes the own terminal start.
            finalize()
            s.update(log_battle.fresh_battle())
            s.update(battle_state='active_reported',enemies=[],outcome=None,reward_confirmation=None,battle_context=value)
            return mark('battle')
        if line=='[d-terminal] estado Combate':
            if s['battle_state']=='active_reported':return False
            finalize()
            s.update(log_battle.fresh_battle())
            s.update(battle_state='active_reported',enemies=[],outcome=None,reward_confirmation=None);return mark('battle')
        m=ENEMY.fullmatch(line)
        if m and s['battle_state']=='active_reported':
            slot,name,model,hp,hm,mp,mm=m.groups();slot,hp,hm,mp,mm=map(int,(slot,hp,hm,mp,mm))
            if slot>63 or not name.isprintable() or not resources(hp,hm,mp,mm):return False
            e=dict(slot=slot,name=name,model=model,hp=hp,hp_max=hm,mp=mp,mp_max=mm,level=None,species=None,kind='initial_report')
            s['enemies']=sorted([v for v in s['enemies'] if v['slot']!=slot]+[e],key=lambda v:v['slot']);return mark('battle')
        if log_battle.parse_event(line,s):return mark('battle')
        m=RESULT.fullmatch(line)
        if m and s['battle_state']=='active_reported':
            s['battle_enemy_history']=deepcopy(s['enemies']);s.update(battle_state='ended_reported',outcome=m[1],enemies=[]);return mark('battle')
        if line=='[puente] cierre online: acreditada' and s['battle_state']=='ended_reported':
            s['reward_confirmation']='credited_reported';return mark('battle')
        if line=='[d-terminal] estado Normal':
            finalize()
            s.update(log_battle.fresh_battle())
            s.update(battle_state='field_reported',enemies=[],outcome=None,reward_confirmation=None);return mark('battle')
        return False
