"""Explicit source precedence, without guessing partial-patch or slot semantics."""
from collections import defaultdict, Counter

PAIRS={
 'enemy':('datos/pelea/datos/enemigos.json','contenido/pelea/enemigos-custom.json','enemy_id'),
 'group':('datos/pelea/datos/grupos.json','contenido/pelea/enemigos-custom.json','id'),
 'digimon':('datos/pelea/datos/digimon.json','contenido/pelea/perfiles-custom.json','indice'),
 'attack':('datos/pelea/datos/tecnicas.json','contenido/pelea/tecnicas-custom.json','id'),
}

def apply(entities,report):
    from .native import scalar_id
    counts=Counter()
    for kind,(base,custom,field) in PAIRS.items():
        indices=defaultdict(lambda: [[],[]])
        for (k,key),entry in entities.items():
            if k!=kind:continue
            source=0 if key.startswith(base+':') else 1 if key.startswith(custom+':') else None
            ident=scalar_id(entry.get('raw',{}).get(field))
            if source is not None and ident is not None:indices[ident][source].append(key)
        for original,overrides in indices.values():
            if len(original)==len(overrides)==1:
                old,new=original[0],overrides[0]
                entities[kind,old]['superseded_by']=new
                entities[kind,new]['overrides']=old
                counts[kind]+=1
            elif original and overrides:counts['ambiguous_'+kind]+=1
    report['override_counts']=dict(counts)
    report['override_policy']='unique_explicit_id_custom_record_first; no implicit field merge; slot precedence unverified'
