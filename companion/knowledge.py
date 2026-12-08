"""Static handbook relationships. Source candidates are never live encounter evidence."""
from collections import defaultdict, Counter
from pathlib import PurePosixPath
import re


def model_key(value):
    if not isinstance(value,str):return None
    # Only explicit model codes, never fuzzy species/name matches.
    stem=PurePosixPath(value.replace('\\','/')).stem
    return stem.casefold() if re.fullmatch(r'(?:BT|MCHR)\d+',stem,re.I) else None


def number(value):
    return value if type(value) is int and value>=0 else None


def enrich(entities,texts,report,files):
    counts=Counter(); sprites=defaultdict(list); definitions=defaultdict(list)
    for (kind,key),entry in entities.items():
        if kind=='sprite_reference':
            model=entry.get('model_key')
            if model:sprites[model].append(key)
        elif kind=='group' and not entry.get('superseded_by'):
            ident=entry.get('raw',{}).get('id')
            if type(ident) is int:definitions[str(ident)].append(key)
    # Cross-check explicit name indices in the source language before transferring
    # translations. A positional text index alone is not a species/enemy ID.
    for (kind,key),entry in list(entities.items()):
        if kind not in ('enemy','digimon') or not isinstance(entry.get('raw'),dict):continue
        raw=entry['raw']; detail=entry.get('enemy_details',{}); data={}
        if kind=='enemy':
            source_lang=entry.get('source_language'); idx=number(raw.get('indice_nombre'))
            text_id=f'text:SNAMEET:{idx}'
            existing=texts.get((kind,text_id,'name',source_lang)); name=raw.get('nombre')
            if idx is not None and isinstance(existing,str) and isinstance(name,str) and existing.strip().casefold()==name.strip().casefold():
                for lang in ('de','en','es','pt-BR','fr','it','zh-Hans','zh-Hant'):
                    translation=texts.get((kind,text_id,'name',lang))
                    if translation is not None:texts.setdefault((kind,key,'name',lang),translation)
                data['name_reference']=text_id;counts['crosschecked_enemy_names']+=1
            obj=number(raw.get('objeto'))
            if obj is not None:
                data['item_reference']={'raw_id':obj,'meaning':'unverified_item_reference_not_confirmed_drop'};counts['item_references']+=1
            for field in ('res_elementales','res_estados'):
                if field in detail:counts['resistance_arrays']+=1
        model=model_key(raw.get('modelo'))
        matches=sprites.get(model,[]) if model else []
        if len(matches)==1:data['sprite_reference']=matches[0];counts['sprite_model_matches']+=1
        elif len(matches)>1:counts['sprite_model_ambiguous']+=1
        if data:entry['handbook']=data
    for (kind,stage),entry in list(entities.items()):
        if kind!='encounter_map':continue
        variants={}; members_by_enemy=defaultdict(set)
        for origin,slots in (('base',entry.get('base_slots',[])),('custom',entry.get('custom_slots',[]))):
            for slot in slots:
                g=slot.get('group_definition')
                if slot.get('reference_status')!='unique' or not g:continue
                group=entities.get(('group',g),{}); details=group.get('group_details',{})
                # Each group has separate variants, never merge group rewards by enemy ID.
                variant=variants.setdefault(g,{'group_id':slot.get('group_id'),'source_file':group.get('source_file'),'members':details.get('members',[]),'rewards':details.get('rewards',{}),'immunities':details.get('immunities',{}),'locations':[]})
                location={'origin':origin}
                for field in ('zone_index','slot_index','zone','slots','arena','music'):
                    if field in slot:location[field]=slot[field]
                if location not in variant['locations']:variant['locations'].append(location)
                for member in variant['members']:
                    enemy=member.get('definition')
                    if enemy and member.get('reference_status')=='unique':members_by_enemy[enemy].add(g)
        summary={}
        for enemy,groups in sorted(members_by_enemy.items()):
            levels=sorted({n for g in groups for m in variants[g]['members'] if m.get('definition')==enemy for n in [number(m.get('group_values',{}).get('nivel'))] if n is not None and n>0})
            summary[enemy]={'levels':levels,'groups':sorted(groups)}
        entry['handbook']={'status':'static_candidates_not_live_verified','enemies':summary,'groups':variants,'fishing':'unverified','custom_priority':'unverified','wild_mixture':'not_evaluated'}
        counts['maps_enriched']+=1;counts['map_enemy_summaries']+=len(summary);counts['map_group_variants']+=len(variants)
    # Scripted encounters stay separate, even when the same group is also wild.
    for (kind,key),entry in list(entities.items()):
        if kind!='stage_definition':continue
        stage=str(entry.get('source_id','')).lower();raw=entry.get('raw',{}); scripts=raw.get('guion')
        if not isinstance(scripts,list):continue
        rows=[]
        for index,row in enumerate(scripts):
            if not isinstance(row,dict) or 'grupo' not in row:continue
            g=number(row['grupo']);matches=definitions.get(str(g),[]) if g is not None else []
            if len(matches)!=1:continue
            group=entities['group',matches[0]].get('group_details',{})
            if not group.get('members'):continue
            rows.append({'slot':index,'group_id':g,'group_definition':matches[0],'members':group['members'],'rewards':group.get('rewards',{}),'immunities':group.get('immunities',{})})
        if rows:
            entry['scripted_candidates']=rows;counts['scripted_slots']+=len(rows)
    report['handbook_counts']=dict(counts)
    report['handbook_limitations']=['static_candidates','custom_priority_unverified','fishing_unverified','drop_semantics_unverified','resistance_units_unverified','sprite_metadata_only']


def map_candidate(db,stage,enemy_id,lang=None,*,row=None):
    row=(db.entity('encounter_map',stage) or {}) if row is None else row
    handbook=row.get('handbook',{}); summary=handbook.get('enemies',{}).get(enemy_id,{})
    groups=[]
    for key in summary.get('groups',[]):
        if key not in handbook.get('groups',{}):continue
        group=handbook['groups'][key]
        if lang is not None:
            members=[]
            for member in group.get('members',[]):
                item=dict(member); definition=member.get('definition')
                if definition and member.get('reference_status')=='unique':
                    name,resolved=db.name('enemy',definition,lang)
                    if resolved!='unknown':item.update(display_name=name,display_language=resolved)
                members.append(item)
            group=dict(group,members=members)
        groups.append(group)
    return {'levels':summary.get('levels',[]),'groups':groups}


def named_links(db,candidate,lang):
    """Resolve display names only for explicit definition candidates."""
    from copy import deepcopy
    candidate=deepcopy(candidate);h=candidate.get('handbook',{})
    for kind,links in (('attack',list(h.get('attack_references',{}).values())),('item',[h.get('item_reference',{})])):
        for link in links:
            if not link.get('definition'):continue
            row=db.entity(kind,link['definition']) or {};name,resolved=db.name(kind,link['definition'],lang)
            if resolved=='unknown':name=row.get('raw',{}).get('nombre') or link['definition']
            link['display_name']=name;link['display_language']=resolved
    return candidate


def render_candidate(candidate,tr):
    """Localized human-readable details, with raw codes marked as such."""
    import json
    raw=lambda v:json.dumps(v,ensure_ascii=False,sort_keys=True)
    d=candidate.get('details',{}); k=candidate.get('knowledge',{}); out=[candidate['name'],tr('candidate_note')]
    if k.get('levels'):
        if 'level_span' in k:
            out.append(tr('knowledge_levels')+': '+k['level_span'])
            if k['static_levels']:out.append(tr('level_static')+': '+', '.join(map(str,k['static_levels'])))
            if k['observed_levels']:out.append(tr('level_name_match')+': '+', '.join(map(str,k['observed_levels'])))
            out.append(tr('level_range_note'))
        else:out.append(tr('knowledge_levels')+': '+', '.join(map(str,k['levels'])))
    if isinstance(d.get('base_stats'),dict) and d['base_stats']:
        out.extend(['',tr('knowledge_base_stats'), ' · '.join(f'{key.upper()} {value}' for key,value in d['base_stats'].items())])
    for field,label in (('res_elementales','knowledge_elements'),('res_estados','knowledge_status')):
        part=d.get(field,{})
        if 'raw_values' in part:
            out.extend(['',tr(label)+' · '+tr('knowledge_raw'),raw(part['raw_values'])])
            if part.get('candidate_order'):out.append(tr('knowledge_order')+': '+raw(part['candidate_order']))
    for group in k.get('groups',[]):
        out.extend(['',tr('knowledge_group')+' '+str(group.get('group_id','?'))])
        for member in group.get('members',[]):
            v=member.get('group_values',{}); name=member.get('display_name') or v.get('nombre') or member.get('enemy_id') or '?'
            out.append(str(name)+' · '+ ' · '.join(f'{label} {v[field]}' for field,label in (('nivel','Lv.'),('hp','HP'),('mp','MP')) if field in v))
        rewards=group.get('rewards',{})
        if isinstance(rewards,dict) and rewards:
            labels={'bits':'BIT','exp':'EXP','exp_dv':'EXP DV'}
            out.append(tr('knowledge_group_rewards')+': '+ ' · '.join(f'{labels.get(key,key)} {value}' for key,value in rewards.items()))
        elif rewards:out.append(tr('knowledge_group_rewards')+': '+raw(rewards))
        if group.get('immunities'):out.append(tr('knowledge_group_immunities')+': '+raw(group['immunities']))
        out.append(tr('knowledge_slots')+': '+raw(group.get('locations',[])))
    h=candidate.get('handbook',{})
    def link_text(link):
        return str(link['raw_id'])+(' · '+str(link['display_name']) if link.get('display_name') else '')+(' · '+tr('knowledge_link_'+link['status']) if link.get('status') else '')
    if h.get('item_reference'):out.extend(['',tr('knowledge_item')+': '+link_text(h['item_reference'])])
    if h.get('attack_references'):
        out.extend(['',tr('knowledge_attacks')])
        for field,link in h['attack_references'].items():out.append(field+': '+link_text(link))
    for field,label in (('res_elementales','knowledge_elements'),('res_estados','knowledge_status')):
        part=h.get('resistance',{}).get(field,{})
        if part.get('labelled_values'):
            out.extend(['',tr(label)+' · '+tr('knowledge_order_unverified')])
            out.extend(str(row['label'])+': '+str(row['value']) for row in part['labelled_values'])
    if 'immunities_raw' in h:out.extend(['',tr('knowledge_direct_immunities')+': '+raw(h['immunities_raw'])])
    if candidate.get('handbook',{}).get('sprite_reference'):out.extend(['',tr('knowledge_sprite')+': '+candidate['handbook']['sprite_reference']])
    out.extend(['',tr('knowledge_fishing')]);return '\n'.join(out)


def level_span(levels):
    levels=sorted({n for n in levels if type(n) is int and 1<=n<=999})
    if not levels:return ''
    return str(levels[0]) if len(levels)==1 else f'{levels[0]}–{levels[-1]}'


def merge_area_levels(db, stage, build, candidates):
    """Attach observed levels to uniquely named static candidates on this map.

    Source enemy IDs are not necessarily runtime species IDs. A name match is
    only a candidate linkage, never evidence of identical stats or spawn type.
    Ambiguous names stay as independent observed rows.
    """
    from .observations import level_groups
    import unicodedata
    def norm(n):return unicodedata.normalize('NFC',n).strip().casefold()
    groups=level_groups(db.combined_observed(build,stage))
    aliases=db.enemy_aliases(c['id'] for c in candidates) if candidates else {}
    names={i:{norm(n) for n in ns if n.strip()} for i,ns in aliases.items()}
    matches=defaultdict(list)
    for pos,g in enumerate(groups):
        observed_names={norm(n) for n in g['names']}
        keys=[i for i,ns in names.items() if observed_names & ns]
        if len(keys)==1:matches[keys[0]].append(pos)
    matched=set(); result=[]
    for c in candidates:
        k=dict(c.get('knowledge',{})); static=sorted({n for n in k.get('levels',[]) if type(n) is int and 1<=n<=999})
        positions=matches[c['id']]
        g=groups[positions[0]] if len(positions)==1 else None
        seen=g['levels'] if g else []
        if g:matched.add(positions[0])
        levels=sorted(set(static)|set(seen))
        k.update(static_levels=static,observed_levels=seen,levels=levels,level_span=level_span(levels),
                 observed_species_id=g['species_id'] if g else None,
                 observation_link='unique_name_on_map_unverified' if g else None,
                 observation_sources=g['sources'] if g else [])
        result.append(dict(c,knowledge=k))
    return result,[g for pos,g in enumerate(groups) if pos not in matched],groups


def enemy_map_ranges(db, enemy_id, build):
    """Catalog detail for a source enemy: retain each map and its evidence."""
    import json
    out=[]
    with db.connect() as conn:
        maps=conn.execute("SELECT id,payload FROM entities WHERE kind='encounter_map' ORDER BY id").fetchall()
    for stage,payload in maps:
        row=json.loads(payload); ids=row.get('candidate_enemy_definitions',[])
        if enemy_id not in ids:continue
        candidates=[{'id':i,'knowledge':map_candidate(db,stage,i,row=row)} for i in dict.fromkeys(ids)]
        merged,_,_=merge_area_levels(db,stage,build,candidates)
        k=next(c['knowledge'] for c in merged if c['id']==enemy_id)
        out.append(dict(stage=stage,**{key:value for key,value in k.items() if key!='groups'}))
    return out
