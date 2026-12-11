"""Desk projection for local log reports, never a native Reader candidate."""
from copy import deepcopy
from datetime import datetime, timezone
from . import reader_build, log_menu
from .log_battle import slot_row, DEFEATS


def session_key(app):
    info=app.last_process or {};s=app.live_state
    if not (app.cfg.get('configured') and app.desk_auto_connect and not app.demo and app.process=='detected'
            and info.get('pid') and info.get('created')
            and s.get('state') not in ('idle','disconnected')
            and s.get('reader_build')==reader_build.PRANEXWORLD_027.name
            and s.get('build')==reader_build.PRANEXWORLD_027.identity.build):return None
    return (info['pid'],info['created'],app.cfg['game_dir'],app.cfg['data_dir'],app.live_generation)


def project(data, *, battle_enabled=True, now=None):
    """Only a current stream or explicitly historical bootstrap is projected.
    No history is persisted or promoted to runtime validation."""
    if not data or data.get('status')!='following':return None
    live=data.get('current') or {};baseline=data.get('baseline') or {}
    if live.get('version') not in (None,'0.2.7'):return None
    historical=not data.get('events') and baseline.get('observation_mode')=='historical'
    s=baseline if historical else live
    if s.get('map_status')=='session_ended':return None
    if historical and s.get('version')!='0.2.7':return None
    # Resolve each field independently. A new battle event cannot invalidate an
    # unrelated historical map or pretend its old coordinates were just measured.
    baseline_valid=(baseline.get('version')=='0.2.7' and baseline.get('map_status') in ('reported_arrival','reported_save'))
    map_status=s.get('map_status','unknown')
    stage=s.get('map_id') if map_status in ('reported_arrival','reported_save') else None
    position=deepcopy(s.get('position')) if stage else None
    map_source='historical' if historical and stage else 'event_report' if stage else 'unknown'
    if not historical and map_status=='unknown' and baseline_valid:
        stage=baseline.get('map_id');position=deepcopy(live.get('position') or baseline.get('position'));map_source='historical'
    if position and position.get('stage')!=stage:position=None
    position_source=map_source if position else 'unknown'
    if not historical and position and live.get('position') == position and position.get('stage_source')=='historical_context':
        position_source='event_report_historical_context'
    team=[]
    team_data=s.get('team');team_status=s.get('team_status','unknown')
    if not historical and team_data is None and team_status in ('unknown','awaiting_report') and baseline_valid:
        team_data=baseline.get('team');team_status='historical' if team_data else team_status
    if historical and team_data:team_status='historical'
    bits=s.get('bits');bits_status=s.get('bits_status','reported' if bits is not None else 'unknown')
    if historical and bits is not None:bits_status='historical'
    if not historical and bits is None and bits_status in ('unknown','awaiting_report') and team_status!='invalid' and map_status!='ambiguous' and baseline_valid:
        bits=baseline.get('bits');bits_status='historical' if bits is not None else bits_status
    stamps=deepcopy(s.get('observed_at',{}))
    fields={
        'map':{'status':map_source if stage else map_status,'observed_at':stamps.get('map') if map_source=='event_report' else None},
        'position':{'status':position_source,'observed_at':stamps.get('position') if position_source in ('event_report','event_report_historical_context') else None},
        'team':{'status':team_status,'observed_at':stamps.get('team') if team_status in ('reported','awaiting_report') else None},
        'bits':{'status':bits_status,'observed_at':stamps.get('bits') if bits_status in ('reported','awaiting_report') else None},
    }
    team_data=log_menu.ordered(team_data,s.get('team_order'))
    equipment=deepcopy(s.get('equipment_reports',[])) if team_data else []
    equipment=[r for r in equipment if log_menu.roster(team_data).count(r['name'])==1]
    item_use=deepcopy(s.get('last_item_use'))
    if item_use and log_menu.roster(team_data).count(item_use['target'])!=1:item_use=None
    fields['team_order']={'status':'reported' if not historical and s.get('team_order') else 'historical' if historical and team_data else 'unknown','observed_at':stamps.get('team_order')}
    for p in team_data or []:
        team.append(dict(id='party:'+str(p['slot']),species_id=None,name=p['name'],level=p['level'],hp=p['hp'],max_hp=p['hp_max'],mp=p['mp'],max_mp=p['mp_max'],exp=p['exp'],exp_pct=None,type=None,stage=None,status=None,stats={},equipment=[],log_team_status=team_status))
        team[-1]['equipment_reports']=[r for r in equipment if r['name']==p['name']]
    # Multiple initial enemies are retained by the parser, but do not guess the active slot.
    enemies=s.get('enemies') or [];enemy=None
    active=not historical and battle_enabled and s.get('battle_state')=='active_reported'
    # Silence is not a battle heartbeat. Long fights may become unknown rather
    # than showing an initial enemy indefinitely if an end record was missed.
    if active:
        try:age=((now or datetime.now(timezone.utc))-datetime.fromisoformat(s['observed_at']['battle'])).total_seconds()
        except (KeyError,ValueError,TypeError):age=float('inf')
        active=0<=age<=120

    if active:
        for p in team if (s.get('battle_context') or {}).get('kind') not in ('group','raid') else []:
            form=slot_row(s.get('battle_party',[]),int(p['id'].split(':')[-1]))
            if form:p['battle_form']=deepcopy(form)
        slot=s.get('active_enemy_slot')
        e=slot_row(enemies,slot) if slot is not None else enemies[0] if len(enemies)==1 else None
        if e:
            enemy=dict(id='log-enemy:'+str(e['slot']),name=e['name'],model=e.get('model'),species_id=str(e['species']) if e.get('species') is not None else None,level=None,hp=e.get('hp'),max_hp=e.get('hp_max'),mp=e.get('mp'),max_mp=e.get('mp_max'),type=None,stage=None,status='KO' if e.get('knocked_out') else None,stats={},resistances={},log_kind=e.get('kind'),encounter_level=s.get('encounter_level'),stat_modifiers=deepcopy(e.get('stat_modifiers',{})))
    return dict(mode='log_history' if historical else 'log',stage=stage,team=team,bits=bits,position=position,
                battle=dict(state='active' if active else 'idle' if not historical and s.get('battle_state') in ('field_reported','ended_reported') else 'offline',enemy=enemy,evidence='local_log_event_report' if active and enemy and enemy.get('log_kind')=='event_report' else 'local_log_initial_report' if active else None),
                evidence=dict(equipment_reports=equipment,last_item_use=item_use,source='local_game_log',historical=historical,team_status=team_status,bits_status=bits_status,version=s.get('version'),map_status=map_status,fields=fields,observed_at=stamps,battle_state=('stale_report' if s.get('battle_state')=='active_reported' and not active and battle_enabled else s.get('battle_state')) if not historical else 'unknown',last_completed_battle=deepcopy(s.get('last_completed_battle')) if not historical and battle_enabled else None, completed_battles=deepcopy(s.get('completed_battles',[])) if not historical and battle_enabled else [],battle_party=deepcopy(s.get('battle_party',[])) if active else []))


def enrich_team(team,world):
    """Unique catalog name candidates only; never confuse a battle form or slot with species."""
    for member in team:
        name=member.get('name','').strip().casefold()
        rows=[r for r in world.get('summaries',[]) if r.get('type')=='Partner / form' and r.get('name','').strip().casefold()==name]
        if len(rows)==1 and type(rows[0].get('species_id')) is int and rows[0]['species_id']>=0:
            member['species_id']=str(rows[0]['species_id']);member['species_source']='unique_catalog_name_candidate'


def battle_statistics(records):
    """Session only: totals explicitly reported by credited client results."""
    raids=[r for r in records if (r.get('activity_context') or {}).get('kind')=='raid']
    # Group totals are not independently attributable to the local player.
    credited=[r for r in records if r.get('reward_confirmation')=='credited_reported' and isinstance(r.get('reported_result'),dict) and (r.get('activity_context') or {}).get('kind') not in ('group','raid')]
    bits=[r['reported_result']['bits'] for r in credited if 'bits' in r['reported_result']]
    exp=[sum(e['exp'] for e in r['reported_result']['exp']) for r in credited if 'exp' in r['reported_result']]
    return dict(completed=len(records),victories=sum(r.get('outcome')=='victoria' for r in records),defeats=sum(r.get('outcome') in DEFEATS for r in records),raids=len(raids),raid_defeats=sum(r.get('outcome') in DEFEATS for r in raids),raid_credit_unknown=sum(r.get('reward_confirmation') is None for r in raids),credited=sum(r.get('reward_confirmation')=='credited_reported' for r in records),bits=sum(bits),bits_samples=len(bits),exp=sum(exp),exp_samples=len(exp))


def activity_candidates(record, rows):
    """Explicit context and catalog stage; no cooldown or eligibility inference."""
    stage=record.get('stage');context=record.get('activity_context') or {}
    if not stage or context.get('conflict') or record.get('stage_source')=='historical_context':return []
    matches=[]
    for r in rows:
        if not r.get('active') or r.get('stage')!=stage:continue
        kind=context.get('kind');slug=context.get('slug');group=context.get('group')
        if kind=='lider' and r.get('type')=='Leader' and r.get('group')==group:
            matches.append(dict(id=r['id'],name=r['name'],type=r['type'],evidence='reported_leader_group_and_stage'))
        elif kind=='jefe' and r.get('type')=='NPC Boss' and r.get('id')=='NPC Boss:'+str(slug):
            matches.append(dict(id=r['id'],name=r['name'],type=r['type'],evidence='reported_npc_boss_and_stage'))
    if context.get('kind')=='raid':
        boss=record.get('raid_boss') or {}
        name=boss.get('name')
        candidates=[r for r in rows if r.get('active') and r.get('type')=='Raid' and r.get('stage')==stage and isinstance(name,str) and r.get('name','').strip().casefold()==name.strip().casefold()]
        if len(candidates)==1:
            r=candidates[0];return [dict(id=r['id'],name=r['name'],type=r['type'],evidence='reported_raid_formation_boss_and_stage')]
        return []
    if context:return matches
    # Name overlap alone is a candidate, not an activity classification.
    from .activity_intelligence import classify
    return [dict(id=r['id'],name=r['name'],type=r['type'],evidence='catalog_name_and_stage_candidate') for r in classify(rows,stage,record.get('enemies',[]))]
