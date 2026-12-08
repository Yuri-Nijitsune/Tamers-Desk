import json,tempfile,unittest
from pathlib import Path
from companion.core import Catalog,connection
from companion import observations
from companion.knowledge import named_links,render_candidate
from companion.locale import t
from companion.native import adapt
from test_encounters import sample,BASE,CUSTOM

class ExpandedKnowledge(unittest.TestCase):
    def fixture(self,duplicate=False):
        rows=sample()
        for path,obj in rows:
            if path==BASE+'enemigos.json':obj['enemigos'][0].update(tecnica_basica=11,tecnica_a=12,tecnica_b=99,objeto=8,inmunidades={'raw':1})
            if path==CUSTOM+'enemigos-custom.json':obj['enemigos'][0]['modelo_de_perfil']=900
            if path==CUSTOM+'perfiles-custom.json':obj['perfiles'][0].update(modelo_propio='BT020',tecnica_basica=11)
        rows.extend([(BASE+'tecnicas.json',{'idioma':'GER','tecnicas':[{'id':11,'nombre':'Biss'},{'id':12,'nombre':'Kralle'}]}),(CUSTOM+'tecnicas-custom.json',{'tecnicas':[{'id':12 if duplicate else 13,'nombre':'Custom Attack'}]}),('root/datos/menu-campo/objetos.json',{'idioma':'GER','objetos':[{'id':8,'nombre':'Heilung'}]}),('root/datos/textos/GER/SSKLNAM.json',{'cadenas':{'99':'Text only'}}),('root/contenido/digimons/Export_Profile/Sprites/BT020.json',{'sheet':'BT020.png'})])
        return rows
    def data(self,duplicate=False):
        (rows,_,links),r=adapt(self.fixture(duplicate));self.assertEqual(links,[]);return {(k,i):json.loads(v) for k,i,v in rows},r
    def test_explicit_references_and_text_not_ids(self):
        d,r=self.data();h=d['enemy','datos/pelea/datos/enemigos.json:enemigos:2']['handbook'];a=h['attack_references'];self.assertEqual(a['tecnica_basica']['status'],'unique_candidate');self.assertEqual(a['tecnica_b']['status'],'missing');self.assertNotIn('definition',a['tecnica_b']);self.assertEqual(h['item_reference']['definition'],'datos/menu-campo/objetos.json:objetos:8');self.assertIn('not_confirmed_drop',h['item_reference']['meaning']);self.assertGreater(r['knowledge_link_counts']['attack_unique_candidate'],0)
    def test_custom_attack_id_takes_precedence(self):
        d,_=self.data(True);a=d['enemy','datos/pelea/datos/enemigos.json:enemigos:2']['handbook']['attack_references']['tecnica_a'];self.assertEqual(a['status'],'unique_candidate');self.assertEqual(a['definition'],'contenido/pelea/tecnicas-custom.json:tecnicas:12')
    def test_duplicate_item_ids_do_not_break_catalog(self):
        fixture=self.fixture()
        for path,obj in fixture:
            if path.endswith('menu-campo/objetos.json'):obj['objetos'].append({'id':8,'nombre':'Duplicate'})
        (rows,_,_),report=adapt(fixture);d={(k,i):json.loads(v) for k,i,v in rows};link=d['enemy','datos/pelea/datos/enemigos.json:enemigos:2']['handbook']['item_reference'];self.assertEqual(link['status'],'ambiguous');self.assertNotIn('definition',link);self.assertTrue(any(w['reason']=='ambiguous_item_id' for w in report['warnings']))
    def test_resistance_no_percent_or_immunity_inference(self):
        d,_=self.data();h=d['enemy','datos/pelea/datos/enemigos.json:enemigos:2']['handbook'];r=h['resistance']['res_elementales'];self.assertEqual(r['labelled_values'],[{'label':'a','value':1},{'label':'b','value':2}]);self.assertEqual(r['order_status'],'candidate_order_not_verified');self.assertEqual(r['unit'],'unverified');self.assertEqual(h['immunities_raw'],{'raw':1})
    def test_profile_sprite_reference_and_attack(self):
        d,_=self.data();h=d['enemy','contenido/pelea/enemigos-custom.json:enemigos:100']['handbook'];self.assertIn('BT020.json',h['sprite_reference']);self.assertEqual(h['model_profile_reference']['status'],'unique_candidate');p=d['digimon','contenido/pelea/perfiles-custom.json:perfiles:900']['handbook'];self.assertIn('BT020.json',p['sprite_reference']);self.assertEqual(p['attack_references']['tecnica_basica']['status'],'unique_candidate')
    def test_render_resolved_candidate(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)/'game';root.mkdir();(root/'PranexWorld-DW3.exe').write_bytes(b'test')
            for path,obj in self.fixture():
                file=root/path.removeprefix('root/');file.parent.mkdir(parents=True,exist_ok=True);file.write_text(json.dumps(obj))
            db=Catalog(Path(td)/'home');db.update(root,root);row=db.entity('enemy','datos/pelea/datos/enemigos.json:enemigos:2');cand=named_links(db,{'name':'Base','handbook':row['handbook'],'details':row['enemy_details']},'de')
            for lang in ('de','en','es','pt'):
                text=render_candidate(cand,lambda k:t(k,lang));self.assertIn('Biss',text);self.assertIn('Heilung',text);self.assertNotIn('knowledge_',text)


def snapshot(build='a'*64,**kwargs):
    s=dict(state='live_candidate',validation='campo_root_crosscheck',map_id='0x21d',build=build,battle_state='candidate',battle_reason='structural_candidate',battle_enemy=dict(name='Kunemon',species=5,level=5,hp=100,hp_max=100,mp=20,mp_max=20,str=20,defense=10,spt=5,wis=5,spd=10));s.update(kwargs);return s

class ObservationTests(unittest.TestCase):
    def test_only_simultaneous_valid_candidates(self):
        s=snapshot();self.assertEqual(observations.sample_key(s),('a'*64,'0x21d',5,'Kunemon',5))
        for changes in (dict(state='recovering'),dict(validation='unknown'),dict(battle_state='idle'),dict(battle_reason='completion_evidence'),dict(map_id='invalid'),dict(build='wrong'),dict(battle_enemy={'name':'x','level':5,'species':True}),dict(battle_enemy={'name':'x\n','level':5,'species':0}),dict(battle_enemy={'name':'x','level':0,'species':0})):
            self.assertIsNone(observations.sample_key(snapshot(**changes)))
    def test_persistence_dedup_build_isolation(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d);db=Catalog(path)
            with db.connect() as c:c.execute('INSERT INTO meta VALUES (?,?)',('game_build','a'*64))
            key=observations.sample_key(snapshot());self.assertTrue(db.record_observation(key));self.assertFalse(db.record_observation(key));self.assertFalse(db.record_observation(observations.sample_key(snapshot('b'*64))))
            db=Catalog(path);rows=db.observed('a'*64,'0x21d');self.assertEqual(len(rows),1);self.assertEqual(rows[0]['encounter_type'],'unknown');self.assertNotIn('hp',rows[0]);self.assertNotIn('first_seen',rows[0]);self.assertEqual(db.observed('b'*64),[])
            export=db.observation_export();self.assertEqual(export['count'],1);self.assertFalse(export['truncated']);self.assertEqual(export['rows'],rows)
            with db.connect() as c:c.execute('UPDATE meta SET value=? WHERE key=?',('b'*64,'game_build'))
            self.assertEqual(db.observation_export()['rows'],[]);self.assertTrue(db.record_observation(observations.sample_key(snapshot('b'*64))));self.assertEqual(len(db.observed('a'*64)),1)
