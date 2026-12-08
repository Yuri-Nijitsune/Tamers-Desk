"""Explicit numeric references and labelled raw values, never guessed mechanics."""
from collections import defaultdict, Counter
from .knowledge import model_key, number

ATTACK_FIELDS=('tecnica_basica','tecnica_a','tecnica_b')

def resolve(index,value):
    hits=index.get(value,[])
    return {'raw_id':value,'status':'unique_candidate' if len(hits)==1 else 'ambiguous' if hits else 'missing',**({'definition':hits[0]} if len(hits)==1 else {})}

def enrich_links(entities,report):
    counts=Counter();attacks=defaultdict(list);items=defaultdict(list);profiles=defaultdict(list);sprites=defaultdict(list)
    for (kind,key),entry in entities.items():
        raw=entry.get('raw',{})
        if not isinstance(raw,dict) or entry.get('superseded_by'):continue
        if kind in ('attack','item'):
            # Text indices never stand in for source definition IDs. Accept only explicit, agreeing numeric identifiers.
            fields=('id',) if kind=='attack' else ('id','indice','index')
            ids=[raw[f] for f in fields if f in raw]
            if ids and all(number(i) is not None for i in ids) and len(set(ids))==1:
                (attacks if kind=='attack' else items)[ids[0]].append(key)
        elif kind=='digimon' and number(raw.get('indice')) is not None:profiles[raw['indice']].append(key)
        elif kind=='sprite_reference' and entry.get('model_key'):sprites[entry['model_key']].append(key)
    metadata=entities.get(('source_metadata','datos/pelea/datos/digimon.json'),{}).get('raw',{})
    for (kind,key),entry in entities.items():
        raw=entry.get('raw')
        if kind not in ('digimon','enemy') or not isinstance(raw,dict):continue
        h=entry.setdefault('handbook',{})
        links={field:resolve(attacks,raw[field]) for field in ATTACK_FIELDS if number(raw.get(field)) is not None}
        if links:
            h['attack_references']=links
            for link in links.values():counts['attack_'+link['status']]+=1
        item=h.get('item_reference')
        if isinstance(item,dict) and number(item.get('raw_id')) is not None:
            item.update(resolve(items,item['raw_id']));counts['item_'+item['status']]+=1
        for field,order in (('res_elementales','orden_res_elementales'),('res_estados','orden_res_estados')):
            values=raw.get(field);labels=metadata.get(order)
            if not isinstance(values,list) or not all(type(v) is int for v in values):continue
            part={'raw_values':values,'unit':'unverified'}
            if isinstance(labels,list) and len(labels)==len(values) and all(isinstance(x,str) and x.strip() for x in labels) and len(set(labels))==len(labels):
                part['labelled_values']=[{'label':label,'value':value} for label,value in zip(labels,values)]
                part['order_status']='source_profile_order' if kind=='digimon' and key.startswith('datos/pelea/datos/digimon.json:') else 'candidate_order_not_verified'
                counts['labelled_resistance_arrays']+=1
            h.setdefault('resistance',{})[field]=part
        if 'inmunidades' in raw:h['immunities_raw']=raw['inmunidades']
        # Model-to-profile relation is a candidate, not an enemy/species identity match.
        model=model_key(raw.get('modelo') or raw.get('modelo_propio'))
        if not model and kind=='enemy' and number(raw.get('modelo_de_perfil')) is not None:
            ref=resolve(profiles,raw['modelo_de_perfil']);h['model_profile_reference']=ref
            if ref['status']=='unique_candidate':
                profile=entities['digimon',ref['definition']]['raw'];model=model_key(profile.get('modelo') or profile.get('modelo_propio'))
        if model and len(sprites.get(model,[]))==1 and 'sprite_reference' not in h:
            h['sprite_reference']=sprites[model][0];counts['additional_sprite_candidates']+=1
        if not h:entry.pop('handbook',None)
    report['knowledge_link_counts']=dict(counts)
    report['knowledge_link_limits']=['attack_and_item_references_are_candidates','no_implicit_base_profile_inheritance','resistance_units_unverified','drop_rates_unverified','live_encounter_type_unknown','sprite_manifest_only']
