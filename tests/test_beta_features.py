import json,tempfile,time,unittest
from pathlib import Path
from companion.core import Catalog,SetupError,atomic_json,load_json,dump
from companion import beta_features as b

class BetaFeaturesTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.base=Path(self.tmp.name)
        self.root=self.base/'game';self.client=self.root/'cliente';self.client.mkdir(parents=True)
        (self.client/'PranexWorld-DW3.exe').write_bytes(b'exe');(self.root/'datos').mkdir()
        (self.root/'datos'/'companion_catalog_v1.json').write_text(json.dumps({'schema':1,'entities':[{'kind':'map','id':'0x200','translations':{'name':{'en':'Map'}}}],'encounters':[]}))
        self.db=Catalog(self.base/'home');self.db.update(self.client,self.root);self.build=self.db.info()['game_build']
    def test_select_parent_and_cliente(self):
        expected=(str(self.client.resolve()),str(self.root.resolve()))
        self.assertEqual(b.resolve_client(str(self.root)),expected)
        self.assertEqual(b.resolve_client(str(self.client)),expected)
    def test_missing_and_ambiguous(self):
        with self.assertRaises(SetupError):b.resolve_client('')
        with self.assertRaises(SetupError):b.resolve_client(str(self.base))
        (self.root/'PranexWorld-DW3.exe').write_bytes(b'other')
        with self.assertRaisesRegex(SetupError,'client_folder_ambiguous'):b.resolve_client(str(self.root))
    def test_flat_client(self):
        (self.client/'PranexWorld-DW3.exe').unlink();(self.root/'PranexWorld-DW3.exe').write_bytes(b'exe')
        self.assertEqual(b.resolve_client(str(self.root)),(str(self.root.resolve()),str(self.root.resolve())))
    def test_cached_start_checks_build_and_index(self):
        self.assertTrue(b.cached_start_allowed(self.db,self.client,self.root))
        index=load_json(self.db.index_path);broken=dict(index,files={});atomic_json(self.db.index_path,broken)
        self.assertFalse(b.cached_start_allowed(self.db,self.client,self.root))
        atomic_json(self.db.index_path,index);self.assertFalse(b.cached_start_allowed(self.db,self.client,self.client))
        (self.client/'PranexWorld-DW3.exe').write_bytes(b'new build')
        self.assertFalse(b.cached_start_allowed(self.db,self.client,self.root))
    def test_expired_index_and_manual_annotations(self):
        index=load_json(self.db.index_path);index['full_check_epoch']=time.time()-86401;atomic_json(self.db.index_path,index)
        self.assertFalse(b.cached_start_allowed(self.db,self.client,self.root))
        key=(self.build,'0x200',9,'Test enemy',5)
        self.assertTrue(b.annotate(self.db,key,'fishing'));self.assertFalse(b.annotate(self.db,key,'fishing'));self.assertTrue(b.annotate(self.db,key,'kicking'))
        self.assertFalse(b.annotate(self.db,key,'underwater'));self.assertFalse(b.annotate(self.db,None,'wild'))
        self.assertEqual({r['encounter_type'] for r in b.annotations(self.db,self.build,'0x200')},{'fishing','kicking'})
        self.assertEqual(b.annotations(self.db,'wrong'),[]);self.assertEqual(self.db.observed(self.build),[])
    def test_map_names_build_language_and_removal(self):
        self.assertTrue(b.set_map_name(self.db,self.build,'0x200','de','Testgebiet'))
        self.assertFalse(b.set_map_name(self.db,'wrong','0x200','de','Wrong'))
        self.assertFalse(b.set_map_name(self.db,self.build,'0x200','de','x\ny'))
        self.assertEqual(b.map_names(self.db,self.build)[0]['name'],'Testgebiet');self.assertEqual(b.map_names(self.db,'wrong'),[])
        self.assertTrue(b.set_map_name(self.db,self.build,'0x200','de',''));self.assertEqual(b.map_names(self.db,self.build),[])
    def test_summary_current_session_only(self):
        def line(session,event,**kwargs):return json.dumps(dict(session_id=session,event=event,**kwargs))
        data={'logs/events.jsonl':'\n'.join([line('old','reader_state',reason='old'),line('new','reader_state',reason='wait',battle_hint_to_candidate_seconds=3.0),line('new','encounter_test_marker',encounter_type='fishing'),'{bad'])}
        r=b.summary(data,'new',{'first_team_s':2});self.assertEqual(r['event_count'],2);self.assertEqual(r['reader_reasons'],{'reason:wait':1});self.assertEqual(r['test_markers'],{'fishing':1});self.assertEqual(r['startup']['first_team_s'],2);self.assertEqual(r['malformed_lines'],1)
    def test_source_evidence_selected_tables_and_no_arbitrary_strings(self):
        with self.db.connect() as c:
            c.executemany('INSERT INTO files VALUES (?,?,?,?)',[(path,'hash',0,dump(value)) for path,value in [('root/datos/campo.json',{'pesca':[{'group':1,'secret':'do not copy'}],'arboles':[]}),('root/datos/mapas/0x200/mapa.json',{'id':'wstag200','textos':'C:/Users/secret'}),('root/user.json',{'secret':'never'})]])
        r=b.source_evidence(self.db);self.assertEqual(r['map_identifiers'][0]['declared_id'],'wstag200');self.assertIsNone(r['map_identifiers'][0]['text_reference']);self.assertNotIn('do not copy',str(r));self.assertNotIn('never',str(r));self.assertEqual(len(r['tables']),1)
