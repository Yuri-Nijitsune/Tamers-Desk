"""RC15: shared, source-scoped static world knowledge.
Server tables are authoritative where present, including empty relationship tables.
Original data is a fallback, never a source of player state or battle activity.
"""
from collections import defaultdict, Counter
from pathlib import PurePosixPath
import json, re, math
from . import catalog_source

ORIGINAL='Original game'; CUSTOM='PranexWorld local'; SERVER='PranexWorld catalog'
BASE='datos/pelea/datos/'; MOD='contenido/pelea/'; FIELD='contenido/campo/'
EXTRA={BASE+n+'.json' for n in ('digimon','enemigos','grupos','tecnicas','progresion','constantes')} | {MOD+n+'.json' for n in ('perfiles-custom','enemigos-custom','tecnicas-custom','linea-principal','packs-custom','arenas','mezcla-salvajes')} | {FIELD+n+'.json' for n in ('carteles','carteles-propios','npcs-remake','puertas-propias','viajes','jefes-mapa','lideres-revancha')} | {'datos/laboratorio/laboratorio.json','datos/gimnasio/gimnasio.json','datos/gimnasio/textos.json','datos/pack-inicio/pack_inicio.json'}
MAP_RE=re.compile(r'datos/mapas/(0x[0-9a-fA-F]+)/mapa\.json')
REGION_RE=re.compile(r'contenido/mapa-mundo/[a-z0-9-]+\.json')
NPC_RE=re.compile(r'contenido/npcs/[^/]+/npc\.json')
LANG={'en':'ENG','de':'GER','es':'SPN','pt':'PTB','pt-BR':'PTB','fr':'FRA','it':'ITA','zh-Hans':'CHS','zh-Hant':'CHT'}
STATS={'hp':'HP','mp':'MP','str':'STR','def':'DEF','spt':'SPT','wis':'WIS','spd':'SPD','chr':'CHR'}
EXTRA_TYPES={1:'STR',2:'DEF',3:'SPT',4:'WIS',5:'SPD',6:'CHR',7:'Partner level',8:'Fire resistance',9:'Water resistance',10:'Ice resistance',11:'Wind resistance',12:'Thunder resistance',13:'Machine resistance',14:'Dark resistance'}
RES_E=('Fire','Water','Ice','Wind','Thunder','Machine','Dark'); RES_S=('Poison','Paralysis','Confusion','Sleep','KO')

def selected(path):
    return path in EXTRA or any(pattern.fullmatch(path) for pattern in (MAP_RE,REGION_RE,NPC_RE)) or bool(re.fullmatch(r'datos/textos/[A-Z]{3}/(?:SSKLNAM|SKLNAM|SDIGNAM|SNAMEET|SNAMEDT)\.json',path))

def rows(obj,k):
    v=obj.get(k) if isinstance(obj,dict) else None
    return [x for x in v if isinstance(x,dict)] if isinstance(v,list) else []

def unique(seq,key='id'):
    ids=Counter(r.get(key) for r in seq if type(r.get(key)) in (int,str))
    return {r[key]:r for r in seq if type(r.get(key)) in (int,str) and ids[r[key]]==1}

def stage(v):
    if isinstance(v,str) and re.fullmatch(r'(?:dw3:)?0x[0-9a-fA-F]+',v):return hex(int(v.removeprefix('dw3:'),16))
    return None

def latest(sources):
    evidence, modules = catalog_source.select(sources)
    return evidence['catalog_version'], modules

def source_rows(sources,modules,module,original_path,original_key,original_id,custom_path=None,custom_key=None,custom_id=None):
    """Complete server table wins. A missing table uses explicit-ID local replacements.
    Ambiguous duplicates are withheld, not silently mapped to the original.
    """
    if module in modules:return {i:(r,SERVER) for i,r in unique(rows(modules[module],'registros')).items() if type(i) is int}
    orig=rows(sources.get(original_path),original_key); custom=rows(sources.get(custom_path),custom_key) if custom_path else []
    out={i:(r,ORIGINAL) for i,r in unique(orig,original_id).items() if type(i) is int}
    for r in custom:
        i=r.get(custom_id)
        if type(i) is int:out.pop(i,None)
    out.update({i:(r,CUSTOM) for i,r in unique(custom,custom_id).items() if type(i) is int})
    return out

def battle_tables(sources,modules):
    enemies=source_rows(sources,modules,'enemigos',BASE+'enemigos.json','enemigos','enemy_id',MOD+'enemigos-custom.json','enemigos','enemy_id')
    groups=source_rows(sources,modules,'grupos',BASE+'grupos.json','grupos','id',MOD+'enemigos-custom.json','grupos','id')
    assignments=defaultdict(list); raw=sources.get(BASE+'grupos.json',{}); custom=sources.get(MOD+'enemigos-custom.json',{})
    if 'grupos' not in modules:
        for k,r in custom.get('niveles_disco',{}).items():
            if not k.isdecimal() or not isinstance(r,dict):continue
            gid=int(k);g,src=groups.get(gid,({},None));en=rows(g,'enemigos');lv=r.get('niveles')
            if src==ORIGINAL and isinstance(lv,list) and len(lv)==len(en) and all(type(v) is int and v>0 for v in lv):
                groups[gid]=(dict(g,enemigos=[dict(e,nivel=v) for e,v in zip(en,lv)],premios=None),CUSTOM)
    if 'peleas_stage' in modules:
        for r in rows(modules['peleas_stage'],'registros'):
            st=stage(r.get('stage'))
            if st:assignments[st].append(r)
    else:
        # Original tables, slot replacement keyed by stage/zone/entry, not union of old and new.
        for s,t in raw.get('stages',{}).items():
            st=stage(s)
            if not st or not isinstance(t,dict):continue
            for zi,zone in enumerate(t.get('zonas') or [],1):
                if isinstance(zone,list):
                    for entry,r in enumerate(zone):
                        if isinstance(r,dict):assignments[st].append(dict(r,tipo='zona',zona=zi,entrada=entry))
            for entry,r in enumerate(t.get('guion') or []):
                if isinstance(r,dict):assignments[st].append(dict(r,tipo='guion',zona=0,entrada=entry))
        for s,patches in custom.get('encuentros',{}).items():
            st=stage(s)
            if not st or not isinstance(patches,list):continue
            for p in patches:
                if not isinstance(p,dict) or type(p.get('grupo')) is not int:continue
                for slot in p.get('casilleros',[]):
                    key=(p.get('zona'),slot)
                    assignments[st]=[r for r in assignments[st] if not (r.get('tipo')=='zona' and (r.get('zona'),r.get('entrada'))==key)]
                    assignments[st].append(dict(tipo='zona',zona=key[0],entrada=slot,grupo=p['grupo']))
    return enemies,groups,dict(assignments)

def group_enemy_id(r):return r.get('enemigo',r.get('enemy_id'))

def expand_stages(values):
    for v in values if isinstance(values,list) else []:
        s=stage(v)
        if s:yield s;continue
        if isinstance(v,str) and re.fullmatch(r'0x[0-9a-fA-F]+-0x[0-9a-fA-F]+',v):
            a,b=(int(x,16) for x in v.split('-'))
            if 0<=b-a<=1024:
                for i in range(a,b+1):yield hex(i)

def resistance(r,states=True):
    out={}
    for k,names in [('res_elementales',RES_E),('res_estados',RES_S)]:
        if not states and k=='res_estados':continue
        a=r.get(k)
        if isinstance(a,list) and len(a)==len(names) and all(type(x) is int for x in a):out.update(zip(names,a))
    return out

def stats(r):
    raw=r.get('stats',{})
    return {label:r.get(k,raw.get(k) if isinstance(raw,dict) else None) for k,label in STATS.items() if type(r.get(k,raw.get(k) if isinstance(raw,dict) else None)) is int}

def name_key(v):return ' '.join(v.casefold().split()) if isinstance(v,str) else ''

def png_path(prefix,v):
    if not isinstance(v,str) or '\\' in v or ':' in v:return None
    p=PurePosixPath(v)
    return prefix+'/'+p.as_posix() if not p.is_absolute() and '..' not in p.parts and p.suffix.lower()=='.png' else None

def always(r):return r.get('cuando') in (None,{'siempre':True}) and not any(r.get(k) for k in ('solo_staff','solo_vip','por_guion'))

def map_regions(sources):
    regions=defaultdict(set)
    for path,doc in sources.items():
        if not REGION_RE.fullmatch(path) or not isinstance(doc,dict):continue
        title=doc.get('titulo')
        if not isinstance(title,str):continue
        for zone in rows(doc,'zonas'):
            if not isinstance(zone.get('nombre'),str):continue
            for st in expand_stages(zone.get('stages')):
                regions[st].add((title,zone['nombre']))
    return {st:sorted(values) for st,values in regions.items()}

def geometry(sources,modules,names):
    result={}; bosses=defaultdict(list); resources={r.get('ruta') for r in rows(modules.get('recursos'),'registros') if isinstance(r.get('ruta'),str)}; npcs=defaultdict(list); doors=defaultdict(list); travel=defaultdict(list); extra=defaultdict(list)
    def add_by_stage(dest,seq,field='stage'):
        for r in seq:
            st=stage(r.get(field))
            if st:dest[st].append(r)
    add_by_stage(npcs,rows(modules.get('npcs'),'registros') if 'npcs' in modules else rows(sources.get(FIELD+'npcs-remake.json'),'npcs'))
    if 'npcs' not in modules:
        for path,r in sources.items():
            if NPC_RE.fullmatch(path) and isinstance(r,dict) and stage(r.get('stage')) and isinstance(r.get('cuando'),dict):
                # Generated quest NPCs use explicit appearance conditions.
                st=stage(r['stage'])
                if not any((n.get('nombre'),n.get('x'),n.get('z'))==(r.get('nombre'),r.get('x'),r.get('z')) for n in npcs[st]):
                    npcs[st].append(r)
    add_by_stage(doors,rows(modules.get('puertas'),'registros'))
    add_by_stage(travel,rows(modules.get('viajes'),'registros') if 'viajes' in modules else rows(sources.get(FIELD+'viajes.json'),'ciudades'))
    add_by_stage(extra,rows(sources.get(FIELD+'puertas-propias.json'),'puertas'),'mapa')
    published={(stage(r.get('stage')),r.get('jefe')) for r in rows(modules.get('jefes_mapa'),'registros')}
    add_by_stage(bosses,[r for r in rows(modules.get('jefes_npc'),'registros') if (stage(r.get('stage')),r.get('jefe')) in published])
    originals=defaultdict(list);add_by_stage(originals,rows(modules.get('npcs_disco'),'registros'))
    trees={stage(k):v for k,v in sources.get('datos/campo.json',{}).get('arboles',{}).items() if stage(k) and isinstance(v,list)}
    regions=map_regions(sources)
    map_ids={stage(m[1]) for p,d in sources.items() if (m:=MAP_RE.fullmatch(p))
             and isinstance(d,dict) and stage(d.get('id'))==stage(m[1])}
    for path,d in sources.items():
        match=MAP_RE.fullmatch(path)
        if not match or not isinstance(d,dict):continue
        st=stage(match[1]);prefix=path.rsplit('/',1)[0];f=d.get('fondo',{});w,h=f.get('ancho'),f.get('alto')
        if stage(d.get('id'))!=st or type(w) is not int or type(h) is not int or not (0<w<=10000 and 0<h<=10000):continue
        art=png_path(prefix,f.get('png'));hd=png_path(prefix,f.get('png_hd'));hd_scale=f.get('escala_hd',1)
        hd_path=prefix+'/mejorado/fondo_capa0_x4.png'
        if not hd and hd_path.removeprefix('datos/') in resources:hd=hd_path;hd_scale=4
        markers=[];gated=[];connections=set();unresolved=set();mask_targets={}
        def link(dest):
            if dest in map_ids:connections.add(dest)
            elif dest is not None:unresolved.add(f'dw3:0x{int(dest,16):X}')
        def point(kind,name,x,z):
            if type(x) in (float,int) and type(z) in (float,int) and 0<=x<w and 0<=z<h:markers.append(dict(kind=kind,name=name,x=x,z=z))
        local_npcs=originals[st] if 'npcs_disco' in modules else rows(d,'npcs')
        for r in local_npcs+npcs[st]:
            if any(r.get(k) for k in ('solo_staff','solo_vip')):continue
            actor=r.get('actor') or r.get('id');name=r.get('nombre') or actor or 'NPC'
            if actor in ('actor:0x1','actor:0x2'):continue
            variants=r.get('variantes')
            if not isinstance(variants,list):variants=[r]
            variants=[{k:v.get(k) for k in ('x','z','cuando','por_guion')} for v in variants if isinstance(v,dict)]
            if not variants:continue
            boss=next((x for x in bosses[st] if x.get('actor')==actor),None)
            if len(variants)==1 and always(variants[0]) and not boss:
                point('NPC',name,variants[0].get('x'),variants[0].get('z'))
            else:
                gated.append(dict(name=name,variants=variants,boss=dict(name=boss.get('nombre'),condition=boss.get('aparece')) if boss else None))
        for r in trees.get(st,[]):
            if isinstance(r,dict) and r.get('visible') is True:point('Tree','Tree / possible kicking spot',r.get('x'),r.get('z'))
        for r in travel[st]:
            # Progress gates are deliberately not inferred from stage alone.
            if r.get('escenario_min',0)==0 and always(r):point('Travel',r.get('nombre') or 'Travel',r.get('x'),r.get('z'))
        for r in doors[st]:
            dest=stage(r.get('destino'))
            if r.get('tipo') in (1,9,10):
                if always(r):link(dest)
                elif dest is not None and dest not in map_ids:link(dest)
        if 'puertas' not in modules:
            for r in rows(d,'puertas'):
                for a in rows(r,'hacer'):
                    dest=stage(a.get('ir_a_mapa'))
                    if always(r) or (dest is not None and dest not in map_ids):link(dest)
        for r in extra[st]:
            if not always(r):continue
            targets={stage(a.get('ir_a_mapa')) for a in rows(r,'hacer')};targets.discard(None)
            # A local transition may enrich geometry, not replace server conditions.
            if len(targets)!=1:continue
            dest=next(iter(targets))
            if 'puertas' in modules and not any(a.get('indice')==r.get('indice') and stage(a.get('destino'))==dest and always(a) for a in doors[st]):continue
            poly=r.get('zona')
            if not isinstance(poly,list) or len(poly)<3 or not all(isinstance(a,list) and len(a)==2 and all(type(v) in (int,float) for v in a) and 0<=a[0]<w and 0<=a[1]<h for a in poly):continue
            link(dest)
            if dest in connections:point('Exit',names.get(dest,dest),sum(a[0] for a in poly)/len(poly),sum(a[1] for a in poly)/len(poly))
        original_doors={int(r['id'][7:]):r for r in rows(d,'puertas') if isinstance(r.get('id'),str) and re.fullmatch(r'puerta:\d+',r['id'])}
        effective={r.get('indice'):r for r in doors[st]} if 'puertas' in modules else {}
        for i,r in original_doors.items():
            if 'valor >> 5' not in str(r.get('clase_valida')):continue
            e=effective.get(i) if 'puertas' in modules else None
            typ=r.get('tipo_original')
            if 'puertas' in modules and (not e or e.get('tipo')!=typ):continue
            if typ==7:mask_targets[i]=dict(kind='Fishing',name='Fishing spot · rod required')
            elif typ in (1,9,10):
                dest=stage(e.get('destino')) if e and always(e) else None
                if 'puertas' not in modules and always(r):
                    dest=next((stage(a.get('ir_a_mapa')) for a in rows(r,'hacer') if stage(a.get('ir_a_mapa'))),None)
                if dest and dest in connections:mask_targets[i]=dict(kind='Exit',name=names.get(dest,dest))
        attr=d.get('atributos',{}).get('7',{});counts=attr.get('valores',{});mask=None
        if isinstance(counts,dict) and counts and all(isinstance(k,str) and re.fullmatch(r'0x[0-9a-fA-F]{1,2}',k) and type(v) is int and v>0 for k,v in counts.items()):
            expected={int(k,16):v for k,v in counts.items()}
            if sum(expected.values())==w*h and {k&31 for k in expected if k}==set(original_doors) and mask_targets:
                path=png_path(prefix,attr.get('png'))
                if path:mask=dict(path=path,counts=expected,targets=mask_targets)
        result[st]=dict(width=w,height=h,art=art,art_hd=hd,hd_scale=hd_scale,markers=markers,gated=gated,mask=mask,connections=sorted(connections),unresolved_destinations=sorted(unresolved),regions=regions.get(st,[]),source='Installation map geometry',fishing_points=sum(1 for r in rows(d,'puertas') if r.get('tipo_original')==7))
    return result

def condition(expr,data,report):
    """Three-state gate; unknown/unsupported expressions never reveal NPCs."""
    if expr is None or expr=={'siempre':True}:return True
    if expr=={'siempre':False}:return False
    if not isinstance(expr,dict):return None
    if set(expr)=={'no'}:
        v=condition(expr['no'],data,report);return None if v is None else not v
    if set(expr) in ({'todas'},{'alguna'}):
        k=next(iter(expr));seq=expr[k]
        if not isinstance(seq,list):return None
        vals=[condition(v,data,report) for v in seq]
        if k=='todas':return False if False in vals else None if None in vals else True
        return True if True in vals else None if None in vals else False
    if set(expr)=={'flag'} and report.get('flags')=='stable_candidate':
        v=data.get('flags',{}).get(expr['flag']) if isinstance(expr['flag'],str) else None
        return v if type(v) is bool else None
    if set(expr)=={'escenario'} and report.get('scenario')=='stable_candidate':
        n=data.get('scenario');v=expr['escenario']
        if type(n) is not int:return None
        if type(v) is int:return n==v
        if isinstance(v,dict) and v and all(k in ('>=','<=','>','<','==') and type(a) is int for k,a in v.items()):
            return all({'>=':n>=a,'<=':n<=a,'>':n>a,'<':n<a,'==':n==a}[k] for k,a in v.items())
    return None

def public_geometry(geo,sample,current):
    result={k:v for k,v in geo.items() if k not in ('gated','mask')}; markers=list(result['markers'])
    data=sample.get('personal_data') if current else None;report=sample.get('personal_report') if current else None
    if isinstance(data,dict) and isinstance(report,dict):
        for row in geo.get('gated',[]):
            variants=row['variants'];states=[condition(v.get('cuando'),data,report) for v in variants]
            if states.count(True)!=1 or None in states:continue
            v=variants[states.index(True)];x,z=v.get('x'),v.get('z')
            if v.get('por_guion') or type(x) not in (int,float) or type(z) not in (int,float) or not (0<=x<geo['width'] and 0<=z<geo['height']):continue
            boss=row.get('boss');is_boss=boss and condition(boss.get('condition'),data,report) is True
            markers.append(dict(kind='Boss' if is_boss else 'NPC',name=(boss.get('name') or row['name']) if is_boss else row['name'],x=x,z=z))
    result['markers']=markers;result['mask_available']=bool(geo.get('mask'));return result

def mask_markers(image,spec,width,height):
    """Candidate index = low 5 bits, direction = high 3 bits. All 203 supplied
    maps have matching IDs (202 exact); accept local pixel encoding only if the
    full histogram and dimensions match the extractor definition exactly.
    """
    if image.size!=(width,height) or image.mode not in ('L','P'):return []
    histogram={i:n for i,n in enumerate(image.histogram()) if n}
    if histogram!=spec['counts']:return []
    if image.mode=='P':
        from PIL import Image
        image=Image.frombytes('L',image.size,image.tobytes())
    out=[]
    for i,r in spec['targets'].items():
        binary=image.point([255 if v and v&31==i else 0 for v in range(256)])
        if binary.mode!='L':binary=binary.convert('L')
        box=binary.getbbox()
        if not box:continue
        a,b,c,d=box;x=(a+c-1)//2;z=(b+d-1)//2
        if not binary.getpixel((x,z)):
            # Choose an actual tagged pixel rather than a midpoint in a gap.
            crop=binary.crop(box);pix=crop.load();best=None;dist=None
            for yy in range(d-b):
                for xx in range(c-a):
                    if pix[xx,yy]:
                        dd=(xx+a-x)**2+(yy+b-z)**2
                        if dist is None or dd<dist:best=(xx+a,yy+b);dist=dd
            if best is None:continue
            x,z=best
        out.append(dict(r,x=x,z=z,source='Attribute mask candidate'))
    return out


def project(sources,language,map_names,item_names=None):
    version,modules=latest(sources); enemies,groups,assign=battle_tables(sources,modules)
    profiles=source_rows(sources,modules,'perfiles',BASE+'digimon.json','perfiles','indice',MOD+'perfiles-custom.json','perfiles','indice')
    techniques=source_rows(sources,modules,'tecnicas',BASE+'tecnicas.json','tecnicas','id',MOD+'tecnicas-custom.json','tecnicas','id')
    if not profiles and not enemies and not any(MAP_RE.fullmatch(p) for p in sources):return None
    lang=LANG.get(language,'ENG'); prog=unique(rows(modules.get('progresion_nivel'),'registros')); items=unique(rows(modules.get('objetos'),'registros'))
    # Localized original names: explicit text indices only; remade names are not overwritten.
    def trans(key,idx):
        for l in dict.fromkeys((lang,'ENG')):
            a=sources.get(f'datos/textos/{l}/{key}.json',{}).get('cadenas',[])
            if type(idx) is int and isinstance(a,list) and 0<=idx<len(a) and isinstance(a[idx],str) and a[idx].strip():return a[idx]
        return None
    orig_en=unique(rows(sources.get(BASE+'enemigos.json'),'enemigos'),'enemy_id');orig_pr=unique(rows(sources.get(BASE+'digimon.json'),'perfiles'),'indice');orig_te=unique(rows(sources.get(BASE+'tecnicas.json'),'tecnicas'))
    def localized(r,orig,key):
        if r.get('origen')!='propio' and orig and r.get('nombre')==orig.get('nombre'):
            idx=orig.get('indice_nombre',orig.get('id') if key=='SSKLNAM' else None)
            base=sources.get(f'datos/textos/SPN/{key}.json',{}).get('cadenas',[])
            if type(idx) is int and 0<=idx<len(base) and name_key(base[idx])==name_key(orig.get('nombre')):
                return trans(key,idx) or r.get('nombre')
        return r.get('nombre')
    pn={i:localized(r,orig_pr.get(i),'SDIGNAM') or f'Profile {i}' for i,(r,_) in profiles.items()}
    en={i:localized(r,orig_en.get(i),'SDIGNAM') or f'Enemy {i}' for i,(r,_) in enemies.items()}
    elements={r.get('id'):r.get('clave') for r in rows(modules.get('elementos'),'registros')}
    element_labels=dict(neutro='Neutral',fuego='Fire',agua='Water',hielo='Ice',viento='Wind',trueno='Thunder',maquina='Machine',oscuridad='Dark')
    custom_te=unique(rows(sources.get(MOD+'tecnicas-custom.json'),'tecnicas'))
    def tech(i):
        if type(i) is not int or i<=0:return None
        r,src=techniques.get(i,({},None));n=localized(r,orig_te.get(i),'SSKLNAM') or f'Technique {i}'
        original=orig_te.get(i,{});custom=custom_te.get(i,{})
        desc=r.get('descripcion') or (custom.get('descripcion') if custom.get('nombre')==r.get('nombre') else None) or (original.get('descripcion') if r.get('origen')!='propio' and original.get('nombre')==r.get('nombre') else None)
        elem=elements.get(r.get('elemento'));return {k:v for k,v in dict(name=n,id=i,MP=r.get('mp'),power=r.get('potencia'),element_id=r.get('elemento'),element=element_labels.get(elem,elem),accuracy_raw=r.get('precision'),description=desc,source=src).items() if v is not None}
    levels=defaultdict(set); specific_levels=defaultdict(set)
    for r in rows(modules.get('areas_nivel'),'registros'):
        if type(r.get('piso')) is int and type(r.get('tope')) is int and 0<r['piso']<=r['tope']:
            for s in expand_stages(r.get('stages')):
                if type(r.get('enemigo')) is int:specific_levels[s,r['enemigo']].add((r['piso'],r['tope']))
                else:levels[s].add((r['piso'],r['tope']))
    locations=defaultdict(list); per_stage={}; rewards=defaultdict(dict); hints={}
    for gid,(gr,src) in groups.items():
        if isinstance(gr.get('premios'),dict):
            for e in rows(gr,'enemigos'):
                eid=group_enemy_id(e)
                if eid in en:rewards[eid][gid]=gr['premios']
    fishing=defaultdict(set)
    for r in rows(modules.get('pesca'),'registros'):
        st=stage(r.get('stage')); captures=r.get('capturas')
        if st and isinstance(captures,list) and len(captures)==2:
            for entry,gs in zip((4,7),captures):
                if isinstance(gs,list):fishing[st].update((entry,g) for g in gs if type(g) is int)
    additional={stage(r.get('id')):r.get('zonas',[]) for r in rows(modules.get('encuentros_extra'),'registros') if stage(r.get('id'))}
    for st in sorted(set(assign)|set(additional)):
        rr=assign.get(st,[]);gs=defaultdict(set); names=set()
        for a in rr:
            g=a.get('grupo');gr=groups.get(g,({},None))[0]
            for e in rows(gr,'enemigos'):
                eid=group_enemy_id(e)
                if eid in en:names.update((en[eid],enemies[eid][0].get('nombre') or en[eid]))
            if a.get('tipo')=='zona' and type(g) is int and g>0:gs['Wild'].add(g)
            elif a.get('tipo')=='guion' and (a.get('entrada'),g) in fishing[st]:gs['Fishing'].add(g)
        for g in additional.get(st,[]):
            if type(g) is not int or g in gs['Wild'] or g in gs['Fishing']:continue
            gs['Additional (method unknown)'].add(g)
            for e in rows(groups.get(g,({},None))[0],'enemigos'):
                eid=group_enemy_id(e)
                if eid in en:names.update((en[eid],enemies[eid][0].get('nombre') or en[eid]))
        hints[st]=sorted(names)
        out=[]
        for method,ids in gs.items():
            found=defaultdict(set)
            for gid in ids:
                gr,src=groups.get(gid,({},None))
                for e in rows(gr,'enemigos'):
                    eid=group_enemy_id(e);lv=e.get('nivel')
                    if eid not in en or type(lv) is not int or lv<1:continue
                    found[eid].add(lv)
                    if isinstance(gr.get('premios'),dict):rewards[eid][gid]=gr['premios']
            for eid,lvs in found.items():
                candidates=specific_levels.get((st,eid),levels[st] if method=='Wild' else set())
                bounds=next(iter(candidates)) if len(candidates)==1 else None
                loc=dict(area=map_names.get(st,st),stage_id=st,method=method+' · static candidates',min_level=min(lvs),max_level=max(lvs),area_level_rule=list(bounds) if bounds else None,source=SERVER if 'peleas_stage' in modules else 'Local encounter tables')
                locations[eid].append(loc);out.append(dict(loc,name=en[eid],enemy_definition_id=eid))
        per_stage[st]=out
    evos=defaultdict(list);lab=sources.get('datos/laboratorio/laboratorio.json',{})
    if 'evoluciones' in modules:
        for r in rows(modules['evoluciones'],'registros'):evos[r.get('companero')].append((r,SERVER))
    else:
        custom=sources.get(MOD+'linea-principal.json',{}).get('companeros',{})
        for r in rows(lab,'companeros'):
            i=r.get('companero')
            if type(i) is int and str(i) not in custom:evos[i].extend((v,ORIGINAL) for v in rows(r,'dv'))
        for k,seq in custom.items():
            if k.isdecimal() and isinstance(seq,list):evos[int(k)]=[(dict(r,extra={'tipo':7,'valor':r.get('nivel')}),CUSTOM) for r in seq if isinstance(r,dict)]
        for i,(r,src) in profiles.items():
            if src==CUSTOM and i not in evos and isinstance(r.get('evoluciones'),list):evos[i]=[(x,CUSTOM) for x in r['evoluciones'] if isinstance(x,dict)]
    learning=unique(rows(modules['tecnicas_dv'],'registros')) if 'tecnicas_dv' in modules else unique(rows(lab,'tecnicas_dv'),'perfil')
    gym=sources.get('datos/gimnasio/gimnasio.json',{});grules=gym.get('reglas',{});texts=sources.get('datos/gimnasio/textos.json',{});gt=texts.get(lang,texts.get('ENG',[]));gym_names={}
    for r in rows(gym,'entrenamientos_textos'):
        i=r.get('nombre');j=r.get('descripcion')
        if isinstance(gt,list) and type(i) is int and 0<=i<len(gt):gym_names[r.get('id')]=dict(name=gt[i],description=gt[j] if type(j) is int and 0<=j<len(gt) else None)
    gym_defs=rows(modules['gimnasio_entrenamientos'],'registros') if 'gimnasio_entrenamientos' in modules else rows(grules,'entrenamientos')
    constants={k.removeprefix('gimnasio_'):r['valor'] for r in rows(modules.get('constantes'),'registros') if isinstance((k:=r.get('clave')),str) and k.startswith('gimnasio_') and 'valor' in r}
    training_rules={k:constants.get(k,grules.get(k)) for k in ('costo_pe','exito','exito_ultra_super','tope_stat','tope_tolerancia','tope_hp_mp','bono_equipo') if k in constants or k in grules}
    training={'rules':training_rules,'types':[dict(gym_names.get(r['id'],{'name':f"Training {r['id']}"}),id=r['id'],stat_id=r.get('stat'),secondary_id=r.get('secundario')) for r in gym_defs if type(r.get('id')) is int], 'locations':[map_names.get(stage(r.get('stage')),r.get('stage')) for r in rows(modules.get('gimnasio_stages'),'registros')]}
    packs=rows(modules['packs'],'registros') if 'packs' in modules else []
    pack_names=defaultdict(list)
    for r in packs:
        for i in r.get('perfiles',[]):pack_names[i].append(r.get('letra') or str(r.get('id')))
    if 'packs' not in modules:
        for i,seq in enumerate(sources.get(BASE+'digimon.json',{}).get('packs_inicio',[])):
            if i<26 and isinstance(seq,list):
                for pid in seq:
                    if type(pid) is int:pack_names[pid].append(chr(65+i))
        for r in rows(sources.get(MOD+'packs-custom.json'),'packs'):
            for i in r.get('perfiles',[]):pack_names[i].append(r.get('letra') or r.get('id'))
    entries=[]; enemy_details={}; profile_by_name=defaultdict(list)
    def evolution(r,src):
        pid=r.get('perfil');extra=r.get('extra') or {};req=[]
        for a in rows(r,'requisitos'):req.append(dict(requirement=pn.get(a.get('perfil'),f"Profile {a.get('perfil')}"),level=a.get('nivel'),profile_id=a.get('perfil')))
        if extra.get('tipo') in EXTRA_TYPES:req.append(dict(requirement=EXTRA_TYPES[extra['tipo']],value=extra.get('valor'),kind=extra['tipo']))
        return dict(target=pn.get(pid,f'Profile {pid}'),profile_id=pid,requirements=req,source=src)
    for i,(r,src) in profiles.items():
        if not isinstance(r.get('nombre'),str):continue
        learned=[];lr=learning.get(i,r)
        for j,t in enumerate(lr.get('tecnicas',[])):
            v=tech(t)
            if not v:continue
            a=lr.get('aprende',lr.get('nivel_aprende',[]));b=lr.get('dominio',lr.get('nivel_carga',[]));learned.append(dict(v,learn_level=a[j] if j<len(a) else None,master_level=b[j] if j<len(b) else None))
        for t in (lr.get('propia',r.get('tecnica_firma')),r.get('tecnica_basica'),r.get('tecnica_dna')):
            v=tech(t)
            if v and not any(a['id']==t for a in learned):learned.append(dict(v,signature_level=lr.get('propia_nivel') if t==lr.get('propia') else None))
        e=dict(id=f'digimon:profile:{i}',profile_id=i,species_id=r.get('especie'),name=pn[i],type='Partner / form',stage=None,family_id=r.get('familia'),source=src,stats=stats(r),growth=r.get('crecimiento'),progression=prog.get(i,{}).get('exp_por_nivel'),resistances=resistance(r),locations=[],drops=[],digivolution=[evolution(a,s) for a,s in evos.get(i,[])],techniques=learned,training=dict(training,starter_packs=pack_names[i]))
        entries.append(e);profile_by_name[name_key(e['name'])].append(e)
    # Enemy definition IDs are NOT runtime species IDs. Keep records separate.
    for i,(r,src) in enemies.items():
        if not isinstance(r.get('nombre'),str):continue
        drop=r.get('objeto');dr=[]
        if type(drop) is int and drop>0:dr.append(dict(item=(item_names or {}).get(drop) or items.get(drop,{}).get('nombre') or r.get('objeto_nombre') or f'Item {drop}',item_id=drop,rate_raw=r.get('tasa_objeto'),source=src))
        e=dict(id=f'enemy:def:{i}',enemy_definition_id=i,name=en[i],type='Enemy',stage=None,family_id=r.get('familia'),source=src,stats=stats(r),resistances=resistance(r),locations=locations[i],drops=dr,rewards=[dict(group=g,**v) for g,v in sorted(rewards[i].items())],digivolution=[],techniques=[v for t in dict.fromkeys(r.get(k) for k in ('tecnica_basica','tecnica_a','tecnica_b')) if (v:=tech(t))])
        entries.append(e);enemy_details[i]=dict(name=en[i],aliases=list(dict.fromkeys([en[i],r['nombre']])),resistances=resistance(r,False),source=src)
    maps=geometry(sources,modules,map_names)
    entries.sort(key=lambda r:(r['name'].casefold(),r['id']))
    summaries=[{k:v for k,v in r.items() if k in ('id','name','type','stage','source','species_id','profile_id','enemy_definition_id')} for r in entries]
    return dict(entries=entries,by_id={r['id']:r for r in entries},summaries=summaries,maps=maps,encounters=per_stage,hints=hints,enemy_details=enemy_details,report=dict(source_version=version,profiles=len(profiles),enemies=len(enemies),groups=len(groups),techniques=len(techniques),evolutions=sum(map(len,evos.values())),maps=len(maps),assignments=sum(map(len,assign.values())),encounter_stages=len(per_stage),training_types=len(gym_defs),source_policy='authoritative_pranex_table_else_local_id_overlay',signature_verified=False))

def enrich_battle(enemy,world,stage_id):
    if not enemy or not world:return
    name=name_key(enemy.get('name'));details=world['enemy_details'];match=[i for i,r in details.items() if name in {name_key(n) for n in r['aliases']}]
    local={r['enemy_definition_id'] for r in world['encounters'].get(stage_id,[])}
    # Never disambiguate a live enemy using an incomplete static map list.
    if len(match)==1 and not enemy.get('resistances'):
        r=details[match[0]];enemy['resistances']=r['resistances'];enemy['resistance_source']=r['source']+' · static, not live';enemy['catalog_match']='unique_name';enemy['catalog_area_match']=match[0] in local


_HINT_CACHE={}
def stage_hints(db,st):
    """Small cached per-installation projection; no changes to search acceptance."""
    info=db.info();key=(str(db.path),info.get('fingerprint'),info.get('game_build'))
    if key not in _HINT_CACHE:
        with db.connect() as c:
            c.execute('BEGIN')
            paths=[p for p, in c.execute('SELECT path FROM files')
                   if catalog_source.relevant(p.removeprefix('root/'))]
            src={p.removeprefix('root/'):json.loads(c.execute('SELECT payload FROM files WHERE path=?',(p,)).fetchone()[0]) for p in paths}
        _,m=latest(src)
        hints=None
        if 'peleas_stage' in m and 'enemigos' in m and 'grupos' in m:
            e=unique(rows(m['enemigos'],'registros'));g=unique(rows(m['grupos'],'registros'));names={gid:{e[i]['nombre'] for a in rows(r,'enemigos') if (i:=group_enemy_id(a)) in e and isinstance(e[i].get('nombre'),str)} for gid,r in g.items()}
            hints=defaultdict(set)
            for a in rows(m['peleas_stage'],'registros'):
                s=stage(a.get('stage'))
                if s:hints[s].update(names.get(a.get('grupo'),()))
            for a in rows(m.get('encuentros_extra'),'registros'):
                s=stage(a.get('id'))
                if s:
                    for gid in a.get('zonas',[]):hints[s].update(names.get(gid,()))
        if len(_HINT_CACHE)>=4:_HINT_CACHE.clear()
        if db.info().get('fingerprint')!=info.get('fingerprint'):return None
        _HINT_CACHE[key]=hints
    result=_HINT_CACHE[key]
    return None if result is None else set(result.get(st,()))
