"""RC13: source-scoped read-only catalog projection. Never supplies ownership or story progress.
The existing fingerprinted SQLite files table is the source of truth. No bundled game data.
"""
from collections import Counter, defaultdict
from pathlib import PurePosixPath
import json, re
from .item_state import payment_definition
from . import world_knowledge, activity, catalog_source

LANG={'de':'GER','en':'ENG','es':'SPN','pt':'PTB','pt-BR':'PTB','fr':'FRA','it':'ITA','zh-Hans':'CHS','zh-Hant':'CHT'}
EXACT={'datos/pelea/datos/grupos.json','contenido/campo/lideres-revancha.json','contenido/campo/jefes-mapa.json','datos/menu-campo/objetos.json','contenido/campo/objetos-custom.json','contenido/servidor/ajustes-catalogo.json','datos/cartas/cartas.json','datos/cartas/reglas.json','datos/cartas/rivales.json','datos/campo.json'}

def selected_path(path):
    p=path.removeprefix('root/')
    return p in EXACT or catalog_source.relevant(p) or world_knowledge.selected(p) or bool(re.fullmatch(r'datos/textos/[A-Z]{3}/(?:SITMNAM|SITMINF|SSTNAME)\.json|contenido/misiones/[^/]+/mision\.json|contenido/estados/[^/]+\.json',p))

def load_sources(db):
    with db.connect() as c:
        c.execute('BEGIN')
        paths=[p for p, in c.execute('SELECT path FROM files') if selected_path(p)]
        result={}
        for p in paths:
            raw=c.execute('SELECT payload FROM files WHERE path=?',(p,)).fetchone()
            if raw:result[p.removeprefix('root/')]=json.loads(raw[0])
    return result

def records(obj,key):
    value=obj.get(key,[]) if isinstance(obj,dict) else []
    return [r for r in value if isinstance(r,dict)] if isinstance(value,list) else []

def index(rows):
    counts=Counter(r.get('id') for r in rows if type(r.get('id')) in (int,str))
    return {r['id']:r for r in rows if type(r.get('id')) in (int,str) and counts[r['id']]==1}

def integer(v):return v if type(v) is int else None

def map_id(v):
    if isinstance(v,str) and re.fullmatch(r'0x[0-9a-fA-F]+',v):return hex(int(v,16))
    return None

def local_art(prefix, value):
    if not isinstance(value,str) or '\\' in value or ':' in value:return None
    p=PurePosixPath(value)
    if p.is_absolute() or '..' in p.parts or p.suffix.lower()!='.png':return None
    return prefix+'/'+p.as_posix()

def semantic(value):
    # Ignore extractor comments/provenance; compare actual definitions recursively.
    if isinstance(value,dict):return {k:semantic(v) for k,v in value.items() if not k.startswith('_') and k!='origen'}
    if isinstance(value,list):return [semantic(v) for v in value]
    return value


def quest_flag_evidence(quest,profiles):
    # Source evidence only, never apply developer profiles to the player's state.
    qid=quest['id'];definition=quest['definition'];prefix=definition.get('flag_prefijo') or 'pw:m_'+qid
    flags={k for p in profiles for k,v in (p.get('flags',{}) if isinstance(p.get('flags'),dict) else {}).items() if isinstance(k,str) and k.startswith(prefix+'_') and v is True}
    objectives=[o.get('flag') for o in records(definition,'objetivos')]
    # Some missions omit objective flag names. Accept a complete sequential
    # flag set only if a developer turn-in profile corroborates every flag
    # AND every explicit payment item. Test profiles never become player data.
    payment=quest.get('payment_items',[])
    derived=[]
    if payment and objectives and all(not f for f in objectives):
        expected=[prefix+'_obj'+str(i+1) for i in range(len(objectives))]
        for p in profiles:
            fl=p.get('flags',{});ob=p.get('objetos',{})
            if not isinstance(fl,dict) or not isinstance(ob,dict) or fl.get(prefix+'_aceptada') is not True:continue
            if not all(fl.get(f) is True for f in expected):continue
            if not all(type(ob.get('dw3:obj:0x'+format(int(r['id'].split(':')[1]),'X'))) is int and ob['dw3:obj:0x'+format(int(r['id'].split(':')[1]),'X')]>=r['required'] for r in payment):continue
            derived=expected;break
    return {'flag_prefix':prefix,'accepted_flag':prefix+'_aceptada' if prefix+'_aceptada' in flags else None,'claimed_flag':prefix+'_cobrada' if prefix+'_cobrada' in flags else None,'explicit_objective_flags':objectives,'profile_payment_gate_flags':derived,'profile_flags':sorted(flags)}


def project(sources,language):
    lang=LANG.get(language,'ENG'); warnings=[]
    def obj(p):
        r=sources.get(p,{});return r if isinstance(r,dict) else {}
    def text(key,i):
        for code in dict.fromkeys((lang,'ENG')):
            a=obj(f'datos/textos/{code}/{key}.json').get('cadenas',[])
            if isinstance(a,list) and type(i) is int and 0<=i<len(a) and isinstance(a[i],str) and a[i].strip():return a[i],code
        return None,None
    evidence,modules=catalog_source.select(sources)
    version=evidence['catalog_version']
    def module(k):return records(modules.get(k,{}),'registros')
    original=index(records(obj('datos/menu-campo/objetos.json'),'objetos'))
    custom=index(records(obj('contenido/campo/objetos-custom.json'),'objetos'))
    server=index(module('objetos')); equip=index(module('equipamiento_piezas'))
    sets=defaultdict(list)
    for r in module('equipamiento_sets'):
        for i in r.get('piezas',[]):
            if type(i) is int:sets[i].append({'pieces':r['piezas'],'bonus_raw':r.get('bono'),'companion_raw':r.get('companero')})
    rules=obj('datos/cartas/reglas.json');packs=records(rules,'sobres');pack_ids={p.get('objeto') for p in packs if type(p.get('objeto')) is int}
    categories={1:('Special Items',''),2:('Items','Consumables'),3:('Equip','Weapons'),4:('Equip','Armor'),5:('Equip','Accessories')}
    items=[]
    item_ids=server.keys() if 'objetos' in modules else original.keys()|custom.keys()
    shop_ids=defaultdict(set)
    if 'tiendas' in modules:
        for shop in module('tiendas'):
            if type(shop.get('id')) is not int or not isinstance(shop.get('objetos'),list):continue
            for item in shop['objetos']:
                if type(item) is int:shop_ids[item].add(shop['id'])
    for i in sorted(k for k in item_ids if type(k) is int and k>0):
        r=server.get(i) or custom.get(i) or original[i]; source='PranexWorld catalog' if i in server else 'PranexWorld custom' if i in custom else 'Original game'
        # Original text is presentation only, never overrides server numeric rules. Preserve source description too.
        name,code=text('SITMNAM',i) if i in original and i not in custom else (None,None)
        desc,desc_code=text('SITMINF',i) if i in original and i not in custom else (None,None)
        cat,sub=categories.get(r.get('categoria'),('Items','Other'))
        if i in pack_ids:cat,sub='Items','Booster Packs'
        icon=r.get('icono_sprite'); art=f'datos/menu-campo/sprites_cmfont/id{icon:03d}.png' if type(icon) is int and 0<=icon<10000 else None
        row=dict(id=f'item:{i}',name=name or r.get('nombre') or f'Item {i}',category=cat,subcategory=sub,quantity=None,description=desc or r.get('descripcion'),source_description=r.get('descripcion'),text_language=code or ('SPN' if r.get('nombre') else None),source=source,source_id=i,buy_price=r.get('compra'),sell_price=r.get('venta'),stack_limit=r.get('tope'),effect_raw=r.get('efecto'),art=art)
        if i in equip:row['equipment_raw']={k:v for k,v in equip[i].items() if k not in ('id','origen')}
        elif 'equipamiento_piezas' not in modules and isinstance(r.get('equipamiento'),dict):row['equipment_raw']=r['equipamiento']
        if i in sets:row['sets_raw']=sets[i]
        local_shops=custom.get(i,{}).get('tiendas')
        if 'tiendas' in modules:row['shop_ids']=sorted(shop_ids[i])
        elif isinstance(local_shops,list) and all(type(x) is int for x in local_shops):row['shop_ids']=sorted(set(local_shops))
        items.append(row)
    item_names={r['source_id']:r['name'] for r in items}
    cards=[]
    for i,r in sorted(index(records(obj('datos/cartas/cartas.json'),'cartas')).items(),key=lambda x:str(x[0]).zfill(8)):
        if type(i) is not int or i<=0:continue
        names=r.get('nombre') or {};effects=r.get('efecto') or {}
        if not isinstance(names,dict):names={}
        if not isinstance(effects,dict):effects={}
        cards.append(dict(id=f'card:{i}',source_id=i,name=names.get(lang) or names.get('ENG') or f'Card {i}',type='Digimon' if r.get('digimon') is True else 'Other',owned=None,color=r.get('color_nombre'),ap=r.get('ap'),hp=r.get('hp'),points=r.get('puntos'),level=r.get('nivel'),rank_raw=r.get('rango'),combo_raw=r.get('combo'),effect=effects.get(lang) or effects.get('ENG'),art=local_art('datos/cartas',r.get('arte')),art_hd=local_art('datos/cartas',r.get('arte_hd')),source='Original game; current server rules not verified'))
    # Card price and store references are from the same Original-game rules source.
    card_prices={r[0]:r[1] for r in rules.get('precios',[]) if isinstance(r,list) and len(r)==2 and all(type(x) is int for x in r)}
    card_shops=defaultdict(list)
    for r in records(rules,'tiendas'):
        for i in r.get('cartas',[]):
            if type(i) is int and r.get('tienda') is not None:card_shops[i].append({'shop':r['tienda'],'service':r.get('servicio')})
    for r in cards:
        if r['source_id'] in card_prices:r['original_price']=card_prices[r['source_id']]
        if r['source_id'] in card_shops:r['original_shop_references']=card_shops[r['source_id']]
    card_ids={r['source_id'] for r in cards}; boosters=[]; invalid=0
    for p in packs:
        i=p.get('objeto'); slots=p.get('slots')
        if type(i) is not int or i not in item_names or not isinstance(slots,list) or len(slots)!=6 or any(not isinstance(s,list) or len(s)!=16 or any(type(c) is not int or c not in card_ids for c in s) for s in slots):invalid+=1;continue
        ids=sorted({c for s in slots for c in s}); rates={}
        for c in ids:
            counts=[s.count(c) for s in slots]; miss=1.
            for n in counts:miss*=1-n/16
            rates[f'card:{c}']={'slot_counts':counts,'expected_copies':sum(counts)/16,'at_least_one_pct':round(100*(1-miss),2)}
        boosters.append({'id':f'item:{i}','name':item_names[i],'card_ids':[f'card:{c}' for c in ids],'rates':rates,'source':'Original game; uniform independent slot assumption, not live verified'})
    # No assumption of max copies or legality from example decks.
    deck_sizes=[len(rules[k]) for k in ('mazo_inicial','mazo_por_defecto') if isinstance(rules.get(k),list)]
    deck_rules={'example_sizes':deck_sizes,'source':'Original game examples only','legality_verified':False} if deck_sizes else None
    local_q=index([r for p,r in sources.items() if re.fullmatch(r'contenido/misiones/[^/]+/mision\.json',p) and isinstance(r,dict)])
    server_q=index(module('misiones')); conflicts=[]; quests={}
    for i in (server_q if 'misiones' in modules else local_q):
        if not isinstance(i,str):continue
        a=local_q.get(i); b=server_q.get(i)
        if a and b and semantic(a)!=semantic(b):conflicts.append(i)
        r=b or a
        # Private lookup, never included in the live snapshot. Only exact explicit user lookup may reveal a name.
        payment=payment_definition(r)
        if a and b and payment_definition(a)!=payment_definition(b):payment=[]
        quests[i]={'id':i,'name':r.get('nombre') or i,'source':'PranexWorld catalog' if b else 'Local mission file','definition':r,'payment_items':payment}
    profiles=[r for p,r in sources.items() if p.startswith('contenido/estados/') and isinstance(r,dict)]
    for q in quests.values():q['flag_evidence']=quest_flag_evidence(q,profiles)
    # Link only explicit stage IDs via the catalog's own lugar_cartel -> lugares.id -> SSTNAME index.
    places=index(module('lugares')); stages=index(module('stages')); map_names={}
    for i,r in stages.items():
        stage=map_id(i); place=places.get(r.get('lugar_cartel'))
        if not stage or not place:continue
        n,_=text('SSTNAME',place['id']) if place.get('origen')=='disco' else (None,None)
        name=n or place.get('nombre')
        if isinstance(name,str) and name:map_names[stage]=name
    for r in module('stages_especiales'):
        stage=map_id(r.get('id'))
        if stage and isinstance(r.get('nombre'),str):map_names[stage]=r['nombre']
    for path in ('contenido/campo/carteles-propios.json','contenido/campo/carteles.json'):
        for st,pair in obj(path).get('stages',{}).items():
            st=map_id(st)
            if st and st not in map_names and isinstance(pair,list) and len(pair)==2:
                n=pair[1] if isinstance(pair[1],str) else text('SSTNAME',pair[1])[0]
                if n:map_names[st]=n
    campo=obj('datos/campo.json'); areas=defaultdict(dict); field_counts={}
    for key,label in [('escaleras','ladder_endpoints'),('saltos','jumps'),('arboles','tree_objects'),('pesca','fishing_points')]:
        section=campo.get(key,{})
        n=0
        if isinstance(section,dict):
            for k,v in section.items():
                stage=map_id(k)
                if stage and isinstance(v,list):areas[stage][label]=len(v);n+=len(v)
        field_counts[label]=n
    groups=index(module('grupos')); enemies=index(module('enemigos')); scripted=defaultdict(set)
    for r in module('peleas_stage'):
        if r.get('tipo')=='guion' and r.get('entrada') in (4,7) and type(r.get('grupo')) is int:scripted[(map_id(r.get('stage')),r['entrada'])].add(r['grupo'])
    fishing_linked=0
    for r in module('pesca'):
        stage=map_id(r.get('stage')); captures=r.get('capturas')
        if not stage or not isinstance(captures,list) or len(captures)!=2:continue
        # Original field definition must agree with the catalog's fishing door indices.
        field=campo.get('pesca',{});points=next((v for k,v in field.items() if map_id(k)==stage),[]) if isinstance(field,dict) else []
        doors={int(x['puerta'].split(':')[1]) for x in points if isinstance(x,dict) and isinstance(x.get('puerta'),str) and re.fullmatch(r'puerta:\d+',x['puerta'])}
        if not doors or doors!=set(r.get('puertas',[])):continue
        found=[]
        for entry,gs in zip((4,7),captures):
            if not isinstance(gs,list) or any(type(g) is not int for g in gs) or set(gs)!=scripted.get((stage,entry),set()):continue
            for g in gs:
                for e in records(groups.get(g,{}),'enemigos'):
                    definition=enemies.get(e.get('enemigo'),{});n=definition.get('nombre')
                    if isinstance(n,str):found.append({'name':n,'level':e.get('nivel'),'group':g,'enemy_definition_id':e.get('enemigo'),'source':'Catalog/script match; not live verified'})
        if found:areas[stage]['fishing_candidates']=found;fishing_linked+=1
    cond=campo.get('cond_tabla',{}); constants={r.get('clave'):r.get('valor') for r in module('constantes') if isinstance(r.get('clave'),str)}
    inventory_rules={k:constants[k] for k in ('mochila','banco','tope_inventario') if k in constants}
    bag=inventory_rules.get('mochila'); prices=custom.get(403,{}).get('precios')
    if isinstance(bag,dict) and isinstance(prices,list) and prices and all(type(v) is int and v>=0 for v in prices) and type(bag.get('base')) is int and type(bag.get('por_expansor')) is int and bag.get('objeto')==403:
        inventory_rules['mochila']=dict(bag,expander_prices=prices,source_max_slots=bag['base']+len(prices)*bag['por_expansor'])
    # Only public counts; no quest flags/test save values/hidden objectives in report.
    report={'source_version':version,'signature_verified':False,'items':len(items),'equipment':len(equip),'equipment_sets':len(module('equipamiento_sets')),'item_shops':len(module('tiendas')),'item_sources':len(module('fuentes')),'cards':len(cards),'boosters':len(boosters),'invalid_boosters':invalid,'card_rival_variants':len(records(obj('datos/cartas/rivales.json'),'rivales')),'card_effects':len(records(rules,'efectos')),'card_shop_entries':len(records(rules,'tiendas')),'quest_definitions':len(quests),'quest_source_conflicts':len(conflicts),'quest_acceptance_flags_evidenced':sum(bool(q['flag_evidence']['accepted_flag']) for q in quests.values()),'quest_claim_flags_evidenced':sum(bool(q['flag_evidence']['claimed_flag']) for q in quests.values()),'quest_explicit_objective_flags':sum(sum(isinstance(f,str) for f in q['flag_evidence']['explicit_objective_flags']) for q in quests.values()),'test_profiles':sum(p.startswith('contenido/estados/') for p in sources),'map_names':len(map_names),'fishing_catalog_stages':len(module('pesca')),'fishing_script_linked_stages':fishing_linked,'field_conditions':len(cond.get('entradas',{})) if isinstance(cond,dict) else 0,'campo_present':bool(campo),'field_counts':field_counts,'source_files':len(sources),'ownership_verified':False,'quest_progress_verified':False}
    activities=activity.project(sources,modules,version)
    report['activity_definitions']=len(activities)
    report['catalog_selection']=evidence
    return {'activities':activities,'items':items,'cards':cards,'boosters':boosters,'deck_rules':deck_rules,'quests_private':quests,'map_names':map_names,'areas':dict(areas),'inventory_rules':inventory_rules,'report':report}
