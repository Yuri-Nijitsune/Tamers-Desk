"""Per-component publication diagnostics, independent of native compatibility."""
from .reader_build import COMPONENTS, permits


def report(snap, sample):
    native=snap.get('reader',{}); log=snap.get('local_log',{}); fields=log.get('fields',{})
    out={key:{'source':None,'status':'unavailable','native_status':native.get('reader_components',{}).get(key,'untested'),'observed_at':None,'reason':'no published game observation'} for key in COMPONENTS}
    def setrow(key,source,status,reason,stamp=None):
        out[key].update(source=source,status=status,reason=reason,observed_at=stamp)
    if snap.get('mode') in ('log','log_history'):
        for key,field,reason in [('current_map','map','last reported map'),('player_position','position','last event coordinates only; not continuous movement'),('live_team_tracker','team','last reported team'),('personal_inventory','bits','Bits and reported item/equipment changes; full stock unknown')]:
            v=fields.get(field,{})
            setrow(key,'local_game_log',v.get('status','unknown'),reason,v.get('observed_at'))
        battle=snap.get('battle',{}); enemy=battle.get('enemy');state=log.get('battle_state','unknown');stamp=log.get('observed_at',{}).get('battle')
        if battle.get('enabled') is False:state='disabled';stamp=None
        setrow('battle_detection','local_game_log',state,'own battle event reports',stamp)
        for key,reason in [('enemy_identification','active opponent only; model/species when reported'),('tech_scanner','reported HP/MP, encounter level and modifiers; complete stats unavailable')]:
            status='disabled' if state=='disabled' else 'partial_report' if enemy else 'stale_report' if state=='stale_report' else 'waiting_for_enemy' if state=='active_reported' else 'unavailable'
            setrow(key,'local_game_log',status,reason,stamp if enemy else None)
        setrow('activity_intelligence','local_game_log','disabled' if state=='disabled' else 'partial_report' if log.get('completed_battles') else 'waiting_for_event','session battle records only; no persistent history')
        for key in ('card_collection','quest_state'):setrow(key,None,'unavailable','no validated dynamic data source')
    elif snap.get('mode')=='live':
        battle=snap.get('battle',{}); inv=snap.get('inventory',{}); enemy=battle.get('enemy')
        available={'current_map':bool(snap.get('connection',{}).get('map_id')),'player_position':bool(snap.get('map',{}).get('position')),'live_team_tracker':bool(snap.get('team')),'battle_detection':battle.get('state') in ('active','idle'),'enemy_identification':bool(enemy),'tech_scanner':bool(enemy),'personal_inventory':inv.get('bits') is not None or bool(inv.get('ownership_candidate')),'card_collection':snap.get('card_collection',{}).get('status')=='stable_candidate','quest_state':bool(snap.get('quest_live_candidate')),'activity_intelligence':bool(snap.get('activity_ready'))}
        for key,present in available.items():
            if permits(sample,key):setrow(key,'native_reader','candidate' if present else 'waiting_for_sample','native observation, not independent runtime validation')
    return out
