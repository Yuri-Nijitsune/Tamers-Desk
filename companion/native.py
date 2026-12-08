"""Conservative native-file adapter. Top-level paths/keys from real v0.1.1 diagnostic.
Nested layouts are provisional; resolve explicit references conservatively, without inferring resistance units or confirmed wild links.
All imported identities are source-scoped until their semantics are verified.
"""
import re
import json
from pathlib import PurePosixPath
VERSION='native-0.5.2-1'
LANG={'GER':'de','ENG':'en','SPN':'es','PTB':'pt-BR','FRA':'fr','ITA':'it','CHS':'zh-Hans','CHT':'zh-Hant'}
TEXTS={'SSTNAME':'map','SNAMEET':'enemy','SNAMEDT':'digimon','SDIGNAM':'digimon','SSKLNAM':'attack','SITMNAM':'item'}
SOURCES={
 'datos/menu-campo/objetos.json':{'objetos':'item'},
 'datos/pelea/datos/enemigos.json':{'enemigos':'enemy'},
 'datos/pelea/datos/digimon.json':{'perfiles':'digimon'},
 'datos/pelea/datos/tecnicas.json':{'tecnicas':'attack'},
 'datos/pelea/datos/grupos.json':{'grupos':'group','stages':'stage_definition','tasas_encuentro':'encounter_rate'},
 'contenido/pelea/enemigos-custom.json':{'enemigos':'enemy','grupos':'group','encuentros':'encounter_definition','peleas':'battle_definition','niveles_disco':'level_definition'},
 'contenido/pelea/perfiles-custom.json':{'perfiles':'digimon'},
 'contenido/pelea/tecnicas-custom.json':{'tecnicas':'attack'},
 'contenido/pelea/mezcla-salvajes.json':{'grupos':'wild_group','zonas':'wild_zone','casos':'wild_case'},
 'datos/contenido-servidor/contenido-v15.json':{'contenido':'content_catalog'},
}
KINDS={'encounter_map','map','enemy','digimon','attack','item','group','stage_definition','encounter_rate','encounter_definition','battle_definition','level_definition','wild_group','wild_zone','wild_case','content_catalog'}

def identify(path):
    p=path.replace('\\','/').split('/')
    if len(p)>=4 and p[-4:-2]==['datos','mapas'] and p[-1]=='mapa.json' and re.fullmatch(r'0x[0-9a-f]{1,6}',p[-2],re.I):
        return ('map_stage',hex(int(p[-2],16)))
    if len(p)>=4 and p[-4:-2]==['datos','textos'] and p[-2] in LANG and PurePosixPath(p[-1]).stem.upper() in TEXTS:
        return ('text',p[-2],PurePosixPath(p[-1]).stem.upper())
    if any(x in path.casefold() for x in ('/sprites/','/referencia-sprites-batalla/')) and '/contenido/digimons/' in '/'+path.casefold() and re.fullmatch(r'(?:BT|MCHR)\d+\.json',p[-1],re.I):
        return ('sprite',path)
    for suffix in SOURCES:
        if path==suffix or path.endswith('/'+suffix):return ('source',suffix)
    # Subsequent signed catalog versions: index without interpreting signatures.
    if re.search(r'(?:^|/)datos/contenido-servidor/contenido-v[0-9]+\.json$',path): return ('source','datos/contenido-servidor/'+path.split('datos/contenido-servidor/')[-1])
    return None

def scalar_id(v):
    if isinstance(v,bool) or not isinstance(v,(str,int)):return None
    s=str(v).strip()
    return s if s and len(s)<=100 and not any(ord(c)<32 for c in s) else None

def explicit_id(row):
    if not isinstance(row,dict):return None
    vals=[scalar_id(row[k]) for k in ('id','indice','index') if k in row]
    return vals[0] if vals and vals[0] is not None and len(set(vals))==1 else None

def shape(value,depth=0):
    # Bounded nested structural examples; never copy leaf values into logs.
    typ=type(value).__name__
    if depth>=5:return {'type':typ}
    if isinstance(value,dict):
        return {'type':typ,'count':len(value),'fields':{str(k):shape(v,depth+1) for k,v in list(value.items())[:12]}}
    if isinstance(value,list):
        samples=[]
        for v in value[:5]:
            s=shape(v,depth+1)
            if s not in samples:samples.append(s)
        return {'type':typ,'count':len(value),'examples':samples}
    return {'type':typ}

def read_records(value):
    if isinstance(value,list):return [(explicit_id(v),v) for v in value if isinstance(v,dict)]
    if isinstance(value,dict):return [(explicit_id(v) or scalar_id(k),v) for k,v in value.items() if isinstance(v,dict) and not str(k).startswith('_')]
    return []

def text_rows(value):
    if isinstance(value,dict): seq=list(value.items())
    elif isinstance(value,list):seq=list(enumerate(value))
    else:return []
    out=[]
    for k,v in seq:
        # A plain list has positional indices, not confirmed game entity IDs.
        idx=scalar_id(k); text=None
        if isinstance(v,str):text=v
        elif isinstance(v,dict):
            idx=explicit_id(v) or (idx if isinstance(value,dict) else None)
            texts=[v[f] for f in ('texto','text','cadena','nombre','name') if isinstance(v.get(f),str)]
            if texts and len(set(texts))==1:text=texts[0]
        if idx is not None and isinstance(text,str) and text.strip():out.append((idx,text.strip()))
    return out

def adapt(files):
    """Return normalized source-local records and safe structural report.
    Explicit references are exposed as candidates; no live values or verified wild links.
    """
    files=list(files)
    entities={}; texts={}; report={'adapter':VERSION,'sources':[],'warnings':[],'languages':[],'counts':{},'encounter_links_verified':False}
    seen=set(); langs=set()
    for path,obj in sorted(files):
        spec=identify(path)
        if not spec:continue
        entry={'file':path,'layout':shape({k:obj[k] for k in ('id','textos') if k in obj}) if spec[0]=='map_stage' and isinstance(obj,dict) else shape(obj),'records':0,'status':'indexed'}; report['sources'].append(entry)
        if spec in seen:
            entry['status']='ambiguous_duplicate_source'; report['warnings'].append({'file':path,'reason':'duplicate_source'}); continue
        seen.add(spec)
        if not isinstance(obj,dict):entry['status']='unsupported_root';continue
        if spec[0]=='sprite':
            from .knowledge import model_key
            name=PurePosixPath(path).name; model=model_key(name); sheet=obj.get('sheet')
            if model and isinstance(sheet,str) and model_key(sheet)==model:
                entities[('sprite_reference',path)]={'source_file':path,'model_key':model,'sheet':sheet,'status':'manifest_only_not_image_verified'};entry['records']=1
            else:entry['status']='sprite_manifest_unconfirmed'
            continue
        if spec[0]=='map_stage':
            stage=spec[1]; raw_id=obj.get('id') if isinstance(obj,dict) else None
            declared=hex(raw_id) if type(raw_id) is int and raw_id>=0 else hex(int(raw_id,16)) if isinstance(raw_id,str) and re.fullmatch(r'0x[0-9a-f]{1,6}',raw_id,re.I) else None
            if declared!=stage:entry['status']='map_id_unconfirmed';continue
            entities[('map',stage)]={'source_id':stage,'identity':'stage_code','source_file':path};entry['records']=1;continue
        if spec[0]=='text':
            _,code,table=spec; lang=LANG[code]; langs.add(lang)
            declared=obj.get('idioma')
            if isinstance(declared,str) and declared.upper() in LANG and declared.upper()!=code:
                entry['status']='language_conflict';continue
            for idx,name in text_rows(obj.get('cadenas')):
                eid=f'text:{table}:{idx}'; key=(TEXTS[table],eid); tk=(*key,'name',lang)
                if tk in texts and texts[tk]!=name:raise ValueError('conflicting_text')
                entities.setdefault(key,{'source_table':table,'source_index':idx,'identity':'text_index_only'}); texts[tk]=name; entry['records']+=1
            if not entry['records']:entry['status']='unrecognized_text_layout'
            continue
        suffix=spec[1]; sections=SOURCES.get(suffix,{'contenido':'content_catalog'})
        for section,kind in sections.items():
            value=obj.get(section)
            if section=='contenido' and kind=='content_catalog':
                # Catalog envelope is indexed but not treated as an enemy list.
                continue
            for idx,row in read_records(value):
                # Preserve the old base indices; use explicitly named native IDs
                # for custom rows that the general identity parser could not handle.
                if suffix=='contenido/pelea/enemigos-custom.json' and section=='enemigos':
                    idx=scalar_id(row.get('enemy_id')) or idx
                if suffix=='contenido/pelea/perfiles-custom.json' and section=='perfiles':
                    idx=scalar_id(row.get('indice')) or idx
                if idx is None:continue
                eid=f'{suffix}:{section}:{idx}'; key=(kind,eid)
                if key in entities:
                    if suffix!='datos/menu-campo/objetos.json' or kind!='item':raise ValueError('duplicate_record_id')
                    # Newly supported item data may contain duplicate explicit IDs.
                    # Preserve both source rows, never silently resolve the reference.
                    ordinal=2
                    while (kind,f'{eid}:duplicate:{ordinal}') in entities:ordinal+=1
                    key=(kind,f'{eid}:duplicate:{ordinal}')
                    report['warnings'].append({'file':path,'reason':'ambiguous_item_id'})
                entities[key]={'source_file':path,'section':section,'source_id':idx,'identity':'source_local','raw':row}
                entry['records']+=1
                name=row.get('nombre',row.get('name')); code=obj.get('idioma'); lang=LANG.get(str(code).upper())
                if isinstance(name,str) and name.strip() and lang: texts[(*key,'name',lang)]=name.strip(); langs.add(lang); entities[key]['source_language']=lang
        if not entry['records']:entry['status']='schema_only'
        if suffix=='datos/pelea/datos/digimon.json':
            metadata={k:obj[k] for k in ('orden_res_elementales','orden_res_estados','version','idioma') if k in obj}
            if metadata:entities[('source_metadata',suffix)]={'source_file':path,'raw':metadata,'identity':'source_metadata'}
    from .priority import apply as apply_priority
    apply_priority(entities,report)
    enrich(entities,report,files)
    from .knowledge import enrich as enrich_knowledge
    enrich_knowledge(entities,texts,report,files)
    from .knowledge_links import enrich_links
    enrich_links(entities,report)
    for (kind,_),v in entities.items():report['counts'][kind]=report['counts'].get(kind,0)+1
    report['languages']=sorted(langs);report['translations']=len(texts);report['records']=len(entities)
    # Duplicate sources are not silently selected: exclude all affected normalized output.
    if any(w['reason']=='duplicate_source' for w in report['warnings']):raise ValueError('duplicate_native_source')
    return ([(k,i,json.dumps(v,ensure_ascii=False,sort_keys=True)) for (k,i),v in sorted(entities.items())], [(*k,v) for k,v in sorted(texts.items())], []), report


def enrich(entities, report, files):
    """Preserve source-local identity; resolve explicit references only when unique.
    Custom encounter definitions are candidates, not verified live encounter tables.
    Scripted base battles are deliberately excluded from wild candidates.
    """
    from collections import defaultdict, Counter
    enemies=defaultdict(list); groups=defaultdict(list); stages={}; metrics=Counter()
    for (kind,eid),v in entities.items():
        raw=v.get('raw',{})
        if kind=='enemy' and 'enemy_id' in raw:
            ident=scalar_id(raw['enemy_id'])
            if ident is not None:enemies[ident].append((eid,v))
        if kind=='group' and 'id' in raw:
            ident=scalar_id(raw['id'])
            if ident is not None:groups[ident].append((eid,v))
        if kind=='stage_definition':stages[str(v.get('source_id','')).lower()]=v
    metadata=entities.get(('source_metadata','datos/pelea/datos/digimon.json'),{}).get('raw',{})
    for candidates in enemies.values():
        for eid,v in candidates:
            raw=v['raw']; d={'enemy_id':raw['enemy_id'],'base_stats':raw.get('stats',{}),'source_name':raw.get('nombre'),'source_name_language':'unknown','not_live':True}
            for key,order in [('res_elementales','orden_res_elementales'),('res_estados','orden_res_estados')]:
                values=raw.get(key); labels=metadata.get(order)
                if isinstance(values,list):
                    d[key]={'raw_values':values,'unit':'unverified'}
                    if isinstance(labels,list) and len(labels)==len(values) and all(isinstance(x,str) for x in labels) and len(set(labels))==len(labels):
                        d[key]['candidate_order']=labels;d[key]['order_source']='digimon.json; applicability to enemies not yet verified'
            v['enemy_details']=d;metrics['enemy_definitions']+=1
    for candidates in groups.values():
        for eid,v in candidates:
            raw=v['raw']; members=[]
            for member in raw.get('enemigos',[]) if isinstance(raw.get('enemigos'),list) else []:
                if not isinstance(member,dict):continue
                ident=scalar_id(member.get('enemy_id')); matches=[(k,v) for k,v in enemies.get(ident,[]) if not v.get('superseded_by')]
                resolved=matches[0][0] if len(matches)==1 else None
                members.append({'enemy_id':ident,'definition':resolved,'reference_status':'unique' if resolved else 'ambiguous' if matches else 'missing','group_values':{k:member[k] for k in ('hp','mp','nivel','multiplicador','nombre') if k in member}})
                metrics['group_members_resolved' if resolved else 'group_members_unresolved']+=1
            v['group_details']={'members':members,'rewards':raw.get('premios',{}),'immunities':raw.get('inmunidades',{}),'not_live':True}
    for path,obj in files:
        if not path.endswith('contenido/pelea/enemigos-custom.json') or not isinstance(obj,dict):continue
        enc=obj.get('encuentros',{})
        if not isinstance(enc,dict):continue
        for stage,rows in enc.items():
            if not isinstance(rows,list) or not re.fullmatch(r'0x[0-9a-fA-F]+',str(stage),re.I):continue
            stage=str(stage).lower(); details=[]
            for row in rows:
                if not isinstance(row,dict):continue
                ident=scalar_id(row.get('grupo')); matches=[(k,v) for k,v in groups.get(ident,[]) if not v.get('superseded_by')]
                resolved=matches[0] if len(matches)==1 else None
                details.append({'group_id':ident,'group_definition':resolved[0] if resolved else None,'reference_status':'unique' if resolved else 'ambiguous' if matches else 'missing','zone':row.get('zona'),'slots':row.get('casilleros'),'members':resolved[1].get('group_details',{}).get('members',[]) if resolved else []})
                metrics['custom_encounter_rows']+=1
                metrics['custom_groups_resolved' if resolved else 'custom_groups_unresolved']+=1
            if not details:continue
            metrics['custom_encounter_maps']+=1
            key=('encounter_definition','contenido/pelea/enemigos-custom.json:encuentros:'+stage)
            entities[key]={'source_file':path,'source_id':stage,'identity':'source_local','status':'file_defined_candidate_not_live_verified','encounter_candidates':details}
            if stage in stages:stages[stage]['custom_encounter_candidates']=details
            for source in report['sources']:
                if source['file']==path:source['records']+=1
    # Resolve base slots and index wild mixing definitions separately.
    enrich_base(entities,report,files,groups,stages,metrics)
    report['reference_counts']=dict(metrics)
    report['encounter_status']='base and custom file candidates; wild mixture indexed, not evaluated; no live validation'
    # Deeper bounded zone schema is needed to interpret base random encounters.
    for path,obj in files:
        if path.endswith('datos/pelea/datos/grupos.json') and isinstance(obj,dict):
            patterns=[]
            for stage in obj.get('stages',{}).values() if isinstance(obj.get('stages'),dict) else []:
                if not isinstance(stage,dict):continue
                for zone in stage.get('zonas',[]) if isinstance(stage.get('zonas'),list) else []:
                    sample=shape(zone)
                    if sample not in patterns and len(patterns)<20:patterns.append(sample)
            report['base_zone_shapes']=patterns


def enrich_base(entities,report,files,groups,stages,metrics):
    """Base zones are positional arrays of encounter slots, not scripted fights.
    No probability calculation, overlay priority, or live validation is implied.
    """
    base_path='datos/pelea/datos/grupos.json'
    custom_path='contenido/pelea/enemigos-custom.json'
    mix_path='contenido/pelea/mezcla-salvajes.json'
    maps={}
    for (kind,eid),v in list(entities.items()):
        if kind!='stage_definition' or not eid.startswith(base_path+':'):continue
        stage=str(v.get('source_id','')).lower()
        if not re.fullmatch(r'0x[0-9a-f]+',stage):continue
        zones=v.get('raw',{}).get('zonas')
        if not isinstance(zones,list):continue
        details=[]
        for zi,zone in enumerate(zones):
            if not isinstance(zone,list):
                metrics['base_unsupported_zones']+=1;continue
            for si,slot in enumerate(zone):
                if not isinstance(slot,dict) or 'grupo' not in slot:
                    metrics['base_unsupported_slots']+=1;continue
                ident=scalar_id(slot['grupo']); matches=[(k,v) for k,v in groups.get(ident,[]) if not v.get('superseded_by')]
                match=matches[0] if len(matches)==1 else None
                members=match[1].get('group_details',{}).get('members',[]) if match else []
                details.append({'zone_index':zi,'slot_index':si,'group_id':ident,
                    'group_definition':match[0] if match else None,
                    'reference_status':'unique' if match else 'ambiguous' if matches else 'missing',
                    'arena':slot.get('arena'),'music':slot.get('musica'),'members':members,
                    'group_rewards':match[1].get('group_details',{}).get('rewards',{}) if match else {},
                    'group_immunities':match[1].get('group_details',{}).get('immunities',{}) if match else {}})
                metrics['base_slots']+=1
                metrics['base_slots_resolved' if match else 'base_slots_unresolved']+=1
                if match and not members:metrics['base_slots_empty_group']+=1
        v['base_encounter_candidates']=details
        if details:
            metrics['base_maps_with_slots']+=1
            maps.setdefault(stage,{})['base_slots']=details
    for (kind,eid),v in list(entities.items()):
        if kind=='encounter_definition' and eid.startswith(custom_path+':'):
            stage=v.get('source_id')
            if stage:maps.setdefault(stage,{})['custom_slots']=v.get('encounter_candidates',[])
    for stage,parts in sorted(maps.items()):
        ids=set(); unresolved=0
        for row in parts.get('base_slots',[])+parts.get('custom_slots',[]):
            if row.get('reference_status')!='unique':unresolved+=1
            for m in row.get('members',[]):
                if m.get('definition'):ids.add(m['definition'])
                else:unresolved+=1
        # Do not silently decide whether custom slots override base slots.
        entities[('encounter_map',stage)]={'source_id':stage,'identity':'stage_code',
            'status':'static_candidates_not_live_verified','base_slots':parts.get('base_slots',[]),
            'custom_slots':parts.get('custom_slots',[]),'candidate_enemy_definitions':sorted(ids),
            'unresolved_references':unresolved,'custom_priority':'unverified','wild_mixture':'not_evaluated'}
        metrics['candidate_maps']+=1
        metrics['candidate_map_enemy_pairs']+=len(ids)
    for path,obj in files:
        if not path.endswith(mix_path) or not isinstance(obj,dict):continue
        count=0
        # These arrays are stored as source rules, not applied as guaranteed spawns.
        for section,kind in [('grupos','wild_group'),('zonas','wild_zone')]:
            rows=obj.get(section,{})
            if not isinstance(rows,dict):continue
            for key,value in rows.items():
                idx=scalar_id(key)
                if idx is None or not isinstance(value,list):continue
                entities[(kind,f'{mix_path}:{section}:{idx}') ]={'source_file':path,'source_id':idx,'raw':value,'status':'rule_not_evaluated'}
                metrics['wild_'+section+'_indexed']+=1;count+=1
        rows=obj.get('casos',[])
        if isinstance(rows,list):
            for i,row in enumerate(rows):
                if not isinstance(row,dict):continue
                entities[('wild_case',f'{mix_path}:casos:{i}') ]={'source_file':path,'source_id':str(i),'raw':row,'status':'test_fixture_not_live_evidence'}
                metrics['wild_cases_indexed']+=1;count+=1
        for source in report['sources']:
            if source['file']==path and count:source['records']+=count;source['status']='indexed'
