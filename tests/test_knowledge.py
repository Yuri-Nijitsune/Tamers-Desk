import json,tempfile,unittest
from pathlib import Path
from companion.core import Catalog
from companion.knowledge import map_candidate,render_candidate
from companion.locale import t
from companion.native import adapt
from test_encounters import sample,BASE,CUSTOM

class KnowledgeTests(unittest.TestCase):
    def fixture(self):
        f=sample()
        for path,obj in f:
            if path==BASE+'enemigos.json':
                obj['idioma']='GER';obj['enemigos'][0].update(indice_nombre=1,modelo='BT030',objeto=19)
            if path==BASE+'grupos.json':
                obj['stages']['0x200']['zonas']=[[{'grupo':3},{'grupo':3}]]
                obj['stages']['0x200']['guion']=[{'grupo':5}]
                obj['grupos'][0].update(premios={'exp':10,'bits':4,'exp_dv':2},inmunidades={'ko':1})
                obj['grupos'].append({'id':5,'enemigos':[{'enemy_id':7,'nivel':99}]})
            if path==CUSTOM+'enemigos-custom.json':
                obj['grupos'][0]['enemigos'][1]['nivel']=6
                obj['grupos'][0]['premios']={'exp':22,'bits':11}
                obj['encuentros']['0x200']=[{'grupo':1000,'zona':1,'casilleros':[1,2]}]
        f.extend([('root/datos/textos/GER/SNAMEET.json',{'idioma':'GER','cadenas':['Other','Base']}),('root/datos/textos/PTB/SNAMEET.json',{'idioma':'PTB','cadenas':['Outro','Base PT']}),('root/contenido/digimons/Export_Gabumon/Sprites/Batalla_Hibrido/BT030.json',{'sheet':'BT030.png','frames':[]})])
        return f
    def data(self,f=None):
        (rows,tx,links),report=adapt(f if f is not None else self.fixture());return {(k,i):json.loads(v) for k,i,v in rows},{(k,i,field,l):v for k,i,field,l,v in tx},links,report
    def test_group_variants_levels_and_rewards(self):
        d,_,links,r=self.data();k=d['encounter_map','0x200']['handbook'];eid=BASE.removeprefix('root/')+'enemigos.json:enemigos:2';v=k['enemies'][eid]
        self.assertEqual(v['levels'],[4,6]);self.assertEqual(len(v['groups']),2)
        self.assertEqual({k['groups'][g]['rewards']['exp'] for g in v['groups']},{10,22})
        self.assertEqual({len(k['groups'][g]['locations']) for g in v['groups']},{1,2});self.assertEqual(links,[])
        self.assertFalse(r['encounter_links_verified']);self.assertEqual(k['fishing'],'unverified')
        self.assertEqual(d['stage_definition',BASE.removeprefix('root/')+'grupos.json:stages:0x200']['scripted_candidates'][0]['group_id'],5)
        self.assertNotIn(99,v['levels'])
    def test_crosschecked_translation_and_item(self):
        d,tx,_,r=self.data();eid='datos/pelea/datos/enemigos.json:enemigos:2';h=d['enemy',eid]['handbook'];self.assertEqual(tx['enemy',eid,'name','pt-BR'],'Base PT');self.assertEqual(h['item_reference']['raw_id'],19);self.assertIn('not_confirmed_drop',h['item_reference']['meaning']);self.assertEqual(r['handbook_counts']['crosschecked_enemy_names'],1)
    def test_no_translation_without_source_match(self):
        f=self.fixture()
        for path,obj in f:
            if '/GER/SNAMEET' in path:obj['cadenas'][1]='Wrong'
        d,tx,_,_=self.data(f);self.assertNotIn(('enemy','datos/pelea/datos/enemigos.json:enemigos:2','name','pt-BR'),tx)
    def test_sprite_link_and_ambiguity(self):
        f=self.fixture();d,_,_,_=self.data(f);eid='datos/pelea/datos/enemigos.json:enemigos:2';h=d['enemy',eid]['handbook'];self.assertIn('BT030.json',h['sprite_reference']);self.assertEqual(d['sprite_reference',h['sprite_reference']]['status'],'manifest_only_not_image_verified')
        f.append(('root/contenido/digimons/Other/Sprites/Batalla_Hibrido/BT030.json',{'sheet':'BT030.png'}));d,_,_,r=self.data(f);self.assertNotIn('sprite_reference',d['enemy',eid]['handbook']);self.assertEqual(r['handbook_counts']['sprite_model_ambiguous'],1)
    def test_sprite_sheet_must_match(self):
        f=self.fixture()
        for path,obj in f:
            if path.endswith('BT030.json'):obj['sheet']='BT999.png'
        d,_,_,_=self.data(f);self.assertNotIn('sprite_reference',d['enemy','datos/pelea/datos/enemigos.json:enemigos:2']['handbook'])
    def test_real_catalog_migration_and_display(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d)/'game';root.mkdir();(root/'PranexWorld-DW3.exe').write_bytes(b'test')
            for path,obj in self.fixture():
                p=root/path.removeprefix('root/');p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(obj))
            db=Catalog(Path(d)/'home');db.update(root,root);eid='datos/pelea/datos/enemigos.json:enemigos:2';entry=db.entity('enemy',eid);data=map_candidate(db,'0x200',eid,'pt-BR');self.assertEqual(data['levels'],[4,6]);self.assertTrue(any(m.get('display_name')=='Base PT' for g in data['groups'] for m in g['members']))
            for lang in ('de','en','es','pt'):
                text=render_candidate({'name':'Base','details':entry['enemy_details'],'handbook':entry['handbook'],'knowledge':data},lambda k:t(k,lang));self.assertIn('4, 6',text);self.assertIn('EXP 10',text);self.assertIn('BIT 4',text);self.assertIn('19',text);self.assertNotIn('knowledge_',text)
            self.assertFalse(db.update(root,root,force_full=False)['changed'])
            with db.connect() as c:c.execute("UPDATE meta SET value='old' WHERE key='adapter_version'")
            self.assertTrue(db.update(root,root,force_full=False)['changed']);self.assertEqual(map_candidate(db,'0x200',eid)['levels'],[4,6])
    def test_custom_groups_preferred_missing_groups_not_promoted(self):
        f=sample(extra_group=True);d,_,_,_=self.data(f);k=d['encounter_map','0x21b']['handbook'];self.assertIn('3',[v['group_id'] for v in k['groups'].values()]);self.assertFalse(any(g['group_id']=='999' for g in k['groups'].values()))
