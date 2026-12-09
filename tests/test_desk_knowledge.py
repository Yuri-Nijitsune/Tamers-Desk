import json, tempfile, unittest, struct
from pathlib import Path
from unittest.mock import patch
from companion.core import Catalog,dump
from companion import desk_knowledge as k, personal_probe
from companion.desk_bridge import normalize
from tamers_desk.backend import booster_matches
from test_live import Memory


def sources():
    quest={'id':'demo-mission','nombre':'Known quest','objetivos':[{'flag':'pw:m_demo-mission_obj1','nombre':'PRIVATE_FUTURE'}], 'recompensa':{'secret':'PRIVATE_REWARD'}}
    modules={
      'objetos': [{'id':1,'categoria':2,'nombre':'Source name','compra':25,'venta':12,'tope':5,'icono_sprite':95},{'id':2,'categoria':2,'nombre':'Pack','compra':30}],
      'equipamiento_piezas':[{'id':1,'arma':{'ataque':14}}],
      'lugares':[{'id':1,'nombre':'Lugar','origen':'disco'}],
      'stages':[{'id':'0x200','lugar_cartel':1}],
      'misiones':[dict(quest,origen='propio')],
      'pesca':[{'stage':'0x200','puertas':[1],'capturas':[[3],[4]]}],
      'peleas_stage':[{'stage':'0x200','tipo':'guion','entrada':4,'grupo':3},{'stage':'0x200','tipo':'guion','entrada':7,'grupo':4}],
      'grupos':[{'id':3,'enemigos':[{'enemigo':8,'nivel':12}]},{'id':4,'enemigos':[{'enemigo':9,'nivel':8}]}],
      'enemigos':[{'id':8,'nombre':'Fish A'},{'id':9,'nombre':'Fish B'}],
      'constantes':[{'clave':'mochila','valor':{'base':20,'objeto':403,'por_expansor':5}}]
    }
    return {
      'datos/menu-campo/objetos.json':{'objetos':[{'id':1,'categoria':2,'compra':12,'icono_sprite':95},{'id':2,'categoria':2}]},
      'contenido/campo/objetos-custom.json':{'objetos':[{'id':403,'categoria':1,'nombre':'Expansion','precios':[1,2,3,4]}]},
      'datos/textos/GER/SITMNAM.json':{'cadenas':['','Powerladung','Paket']},
      'datos/textos/GER/SITMINF.json':{'cadenas':['','Beschreibung','']},
      'datos/textos/GER/SSTNAME.json':{'cadenas':['','Testgebiet']},
      'datos/cartas/cartas.json':{'cartas':[{'id':1,'nombre':{'GER':'Karte A'},'digimon':True,'color_nombre':'blanco','arte':'arte/001.png','arte_hd':'arte/hd/001.png'},{'id':2,'nombre':{'ENG':'Card B'},'digimon':False}]},
      'datos/cartas/reglas.json':{'sobres':[{'objeto':2,'slots':[[1]*4+[2]*12]+[[2]*16 for _ in range(5)]}],'mazo_inicial':[1]*40,'mazo_por_defecto':[2]*40,'precios':[[1,500]],'tiendas':[{'tienda':1,'servicio':'0x7A31','cartas':[1]}]},
      'contenido/misiones/demo-mission/mision.json':dict(quest,_nota='comment'),
      'contenido/estados/demo.json':{'flags':{'pw:m_demo-mission_aceptada':True,'pw:m_demo-mission_obj1':True},'partida':{'bits':123456}},
      'datos/campo.json':{'pesca':{'0x200':[{'puerta':'puerta:1'}]},'arboles':{'0x200':[{'indice':1}]},'cond_tabla':{'entradas':{'01':{'grupo':'0x10'}}}},
      'kit.json':{'version':'0.2.6','datos_version':'ff6e3b45b125c54e'},
      'datos/contenido-servidor/contenido-v15.json':{'contenido_version':15,'contenido':{'esquema':1,'modulos':dict({name:{'registros':rows} for name,rows in modules.items()},recursos={'registros':[{'datos_version':'ff6e3b45b125c54e'}]})}}
    }


class StaticKnowledge(unittest.TestCase):
    def test_priority_and_unknown_ownership(self):
        r=k.project(sources(),'de');items={x['id']:x for x in r['items']}
        self.assertEqual(items['item:1']['name'],'Powerladung');self.assertEqual(items['item:1']['buy_price'],25);self.assertEqual(items['item:1']['stack_limit'],5);self.assertEqual(items['item:1']['equipment_raw']['arma']['ataque'],14)
        self.assertTrue(all(x['quantity'] is None for x in r['items']));self.assertTrue(all(x['owned'] is None for x in r['cards']));self.assertEqual(r['inventory_rules']['mochila']['source_max_slots'],40)
        self.assertEqual(items['item:2']['subcategory'],'Booster Packs');self.assertEqual(r['cards'][0]['original_price'],500);self.assertEqual(r['cards'][0]['original_shop_references'][0]['shop'],1)
    def test_booster_model_and_unknown_stock(self):
        r=k.project(sources(),'de');self.assertEqual(r['boosters'][0]['rates']['card:1']['at_least_one_pct'],25.0)
        self.assertEqual(r['boosters'][0]['rates']['card:2']['at_least_one_pct'],100.0)
        m=booster_matches(r['cards'],r['boosters'],{'card:1':2},r['items'])[0];self.assertIsNone(m['owned']);self.assertEqual(m['matches'],[('card:1','Karte A',2)])
        self.assertFalse(r['deck_rules']['legality_verified']);self.assertEqual(r['deck_rules']['example_sizes'],[40,40])
    def test_invalid_booster_and_path_rejected(self):
        s=sources();s['datos/cartas/reglas.json']['sobres'][0]['slots'][0][0]=999
        s['datos/cartas/cartas.json']['cartas'][0]['arte']='../../evil.png'
        r=k.project(s,'de');self.assertEqual(r['report']['invalid_boosters'],1);self.assertEqual(r['boosters'],[]);self.assertIsNone(r['cards'][0]['art']);self.assertIsNone(k.local_art('datos/cartas','C:/x.png'))
    def test_map_and_fishing_triple_link(self):
        s=sources();r=k.project(s,'de');self.assertEqual(r['map_names']['0x200'],'Testgebiet');self.assertEqual([x['name'] for x in r['areas']['0x200']['fishing_candidates']],['Fish A','Fish B']);self.assertEqual(r['report']['field_conditions'],1)
        s['datos/campo.json']['pesca']['0x200'][0]['puerta']='puerta:2';r=k.project(s,'de');self.assertNotIn('fishing_candidates',r['areas']['0x200'])
    def test_quest_profile_evidence_not_player_state(self):
        s=sources();r=k.project(s,'de');q=r['quests_private']['demo-mission'];self.assertEqual(q['flag_evidence']['accepted_flag'],'pw:m_demo-mission_aceptada');self.assertIsNone(q['flag_evidence']['claimed_flag']);self.assertEqual(r['report']['quest_source_conflicts'],0)
        self.assertNotIn('PRIVATE',json.dumps(r['report']));self.assertNotIn('123456',json.dumps(r['report']));self.assertFalse(r['report']['quest_progress_verified'])
        s['contenido/misiones/demo-mission/mision.json']['nombre']='different';self.assertEqual(k.project(s,'de')['report']['quest_source_conflicts'],1)
    def test_read_existing_sqlite_without_schema_migration(self):
        with tempfile.TemporaryDirectory() as d:
            db=Catalog(Path(d));s=sources()
            with db.connect() as c:
                c.executemany('INSERT INTO files VALUES (?,?,?,?)', [('root/'+p,'hash',0,dump(o)) for p,o in s.items()]+[('root/private/credentials.json','hash',0,'{"token":"PRIVATE"}')])
            loaded=k.load_sources(db);self.assertEqual(loaded,s);self.assertEqual(k.project(loaded,'de')['report']['cards'],2)


class PersonalReader(unittest.TestCase):
    def test_bounded_validated_bits(self):
        m=Memory();m.write(m.root+0x58,struct.pack('<i',6543));root=(m.root,m.klass);binding=('0x200',m.field_root)
        bits,report=personal_probe.sample(m,root,binding,{'0x200'});self.assertEqual(bits,6543);self.assertEqual(report['bits_status'],'stable_candidate');self.assertNotIn('6543',json.dumps(report));self.assertEqual(report['history'],'unverified')
        m.set_stage('0x21b');self.assertEqual(personal_probe.sample(m,root,binding,{'0x200','0x21b'}),(None,{}))
    def test_typed_history_shape_no_contents(self):
        m=Memory();m.ptr(m.root+0x20,0x1b000);m.ptr(0x1b000,0x11600);m.ptr(0x11610,0x19a00);m.ptr(0x11618,0x19a40);m.write(0x19a00,b'EstadoHistoria\0');m.write(0x19a40,b'Dw3.Nucleo\0')
        m.ptr(0x1b018,0x1c000);m.ptr(0x1b030,0x1c000);m.ptr(0x1c000,0x11700);m.ptr(0x11710,0x19b00);m.ptr(0x11718,0x19b40);m.write(0x19b00,b'Dictionary`2\0');m.write(0x19b40,b'System.Collections.Generic\0')
        bits,report=personal_probe.sample(m,(m.root,m.klass),('0x200',m.field_root),{'0x200'});self.assertEqual(bits,0);self.assertEqual(report['history'],'typed');self.assertEqual(report['objects_container'],'Dictionary`2');self.assertEqual(report['flags_container'],'Dictionary`2');self.assertNotIn('0x',json.dumps(report))
    def test_stale_bits_not_displayed(self):
        s={'map_id':'0x200','state':'live_candidate','validation':'campo_root_crosscheck','personal_bits':777,'personal_probe':{'bits_status':'stable_candidate'}}
        args=dict(configured=True,demo=False,process='detected',battle_enabled=True)
        self.assertEqual(normalize(s,fresh=True,**args)['inventory']['bits'],777);self.assertIsNone(normalize(s,fresh=False,**args)['inventory']['bits']);s['state']='recovering';self.assertIsNone(normalize(s,fresh=True,**args)['inventory']['bits'])
