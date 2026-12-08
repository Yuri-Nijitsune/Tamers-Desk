import json
import sqlite3
import tempfile
import unittest
import zipfile
from pathlib import Path
from companion.core import Catalog, Log, atomic_json, read_config, translation_report, valid_game, default_config, file_inventory, connection, valid_nickname, valid_setup_paths, diagnostic_filename, SetupError
from companion.locale import LANGUAGES, ROWS, t

class Tests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.root=Path(self.tmp.name); self.game=self.root/'game'; self.home=self.root/'app'; (self.game/'datos').mkdir(parents=True); (self.game/'PranexWorld-DW3.exe').write_bytes(b'test'); self.db=Catalog(self.home)
        self.raw=self.game/'datos'/'campo.json'; self.raw.write_text('{"stages": []}')
    def tearDown(self): self.tmp.cleanup()
    def catalog(self):
        return {'schema':1,'entities':[{'kind':'map','id':'m1','translations':{'name':{'de':'Karte','es':'Mapa','en':'Map'}}},{'kind':'enemy','id':'e1','data':{'hp':10,'resistances':{'fire':5}},'translations':{'name':{'de':'Gegner','es':'Enemigo','en':'Enemy','pt':'Inimigo'}}}],'encounters':[{'map_id':'m1','enemy_id':'e1'}]}
    def write_catalog(self,obj=None): atomic_json(self.game/'datos'/'companion_catalog_v1.json',obj if obj is not None else self.catalog())
    def test_setup_persistence(self):
        cfg=default_config(); cfg.update(configured=True,game_dir=str(self.game),data_dir=str(self.game),nickname='Tamer Ñ',language='pt',game_language='es'); atomic_json(self.home/'config.json',cfg); self.assertEqual(read_config(self.home),cfg); self.assertTrue(valid_game(self.game))
    def test_incremental(self):
        r=self.db.update(self.game,self.game); self.assertEqual(r['added'],1); self.assertFalse(self.db.update(self.game,self.game)['changed']); self.raw.write_text('{"stages":[1]}'); self.assertEqual(self.db.update(self.game,self.game)['modified'],1); self.assertTrue((self.home/'game.previous.sqlite3').exists())
    def test_new_and_removed(self):
        self.db.update(self.game,self.game); other=self.game/'datos'/'new.json'; other.write_text('{}'); self.assertEqual(self.db.update(self.game,self.game)['added'],1); self.raw.unlink(); self.assertEqual(self.db.update(self.game,self.game)['removed'],1); self.assertEqual(self.db.info()['files'],1)
    def test_invalid_json_rollback(self):
        self.db.update(self.game,self.game); old=self.db.info(); self.raw.write_text('{'); self.assertRaises(ValueError,self.db.update,self.game,self.game); self.assertEqual(self.db.info(),old)
    def test_missing_data_rollback(self):
        self.db.update(self.game,self.game); old=self.db.info(); self.raw.unlink(); self.assertRaises(ValueError,self.db.update,self.game,self.game); self.assertEqual(self.db.info(),old)
    def test_normalized_and_language(self):
        self.write_catalog(); self.db.update(self.game,self.game); self.assertEqual(self.db.enemies('m1'),['e1']); self.assertEqual(self.db.name('enemy','e1','es'),('Enemigo','es')); self.assertEqual(self.db.name('enemy','e1','fr'),('Enemy','en')); self.assertEqual(self.db.entity('enemy','e1')['hp'],10)
    def test_language_override_isolated_and_persistent(self):
        self.write_catalog(); self.db.update(self.game,self.game)
        with connection(self.db.user_path) as c:c.execute('INSERT INTO corrections VALUES(?,?,?,?,?)',('enemy','e1','name','es','Rival'))
        self.raw.write_text('{"new":true}'); self.db.update(self.game,self.game); self.assertEqual(self.db.name('enemy','e1','es'),('Rival','es')); self.assertEqual(self.db.name('enemy','e1','de'),('Gegner','de')); self.assertEqual(self.db.name('enemy','e1','pt'),('Inimigo','pt'))
    def test_invalid_link_rollback(self):
        self.write_catalog(); self.db.update(self.game,self.game); old=self.db.info(); obj=self.catalog(); obj['encounters'][0]['enemy_id']='missing'; self.write_catalog(obj); self.assertRaises(ValueError,self.db.update,self.game,self.game); self.assertEqual(self.db.info(),old)
    def test_build_change(self):
        self.db.update(self.game,self.game); a=self.db.info()['game_build']; (self.game/'PranexWorld-DW3.exe').write_bytes(b'new build'); self.assertTrue(self.db.update(self.game,self.game)['changed']); self.assertNotEqual(a,self.db.info()['game_build'])
    def test_overlapping_data(self):
        self.assertRaises(ValueError,file_inventory,self.game,self.game/'datos')
    def test_diagnostics(self):
        cfg=default_config(); cfg.update(language='es',game_language='pt-BR',game_dir=str(self.game)); log=Log(self.home,cfg); log.event('test'); rep=translation_report('enemy','e1','name','Enemy','Opponent','es','en','pt-BR','hash'); self.assertEqual(rep['correction_scope'],'en'); self.assertEqual(rep['requested_language'],'es'); self.assertEqual(rep['app_language'],'es'); package=log.package({'reader_state':'not_integrated'},'test',[rep]); path=self.root/'export.zip'; log.export(path,package)
        with zipfile.ZipFile(path) as z:
            self.assertIsNone(z.testzip()); event=json.loads(z.read('logs/events.jsonl')); self.assertEqual(event['app_language'],'es'); self.assertEqual(event['game_language'],'pt-BR'); self.assertNotIn(str(self.game),z.read('system_info.json').decode()); self.assertEqual(json.loads(z.read('translation_reports.json'))[0]['correction_scope'],'en')
    def test_parent_root_and_no_duplicates(self):
        root=self.root/'install'; root.mkdir(); game=root/'client'; self.game.rename(game)
        (root/'contenido').mkdir(); (root/'contenido'/'extra.JSON').write_text('{}')
        (game/'extra.json').write_text('{}')
        paths=file_inventory(game,root)
        self.assertEqual(len(paths),3)
        self.assertIn('root/client/datos/campo.json',paths)
        self.assertIn('root/contenido/extra.JSON',paths)
        self.assertEqual(self.db.update(game,root)['files'],3)
        self.assertFalse(self.db.update(game,root)['changed'])
    def test_required_root(self):
        self.assertFalse(valid_setup_paths(str(self.game),''))
        self.assertFalse(valid_setup_paths(str(self.game),str(self.home)))
        self.assertTrue(valid_setup_paths(str(self.game),str(self.game)))
        with self.assertRaises(SetupError) as cm:self.db.update(self.game)
        self.assertEqual(cm.exception.code,'missing_data_root')
    def test_migration(self):
        atomic_json(self.home/'config.json',dict(configured=True,game_dir=str(self.game),data_dir=str(self.game),language='es'))
        cfg=read_config(self.home); self.assertFalse(cfg['configured']); self.assertEqual(cfg['game_dir'],str(self.game)); self.assertEqual(cfg['language'],'es')
    def test_nickname_and_log_attribution(self):
        self.assertTrue(valid_nickname('  Tamer Ñ  ')); self.assertFalse(valid_nickname(' ')); self.assertFalse(valid_nickname('a\nb')); self.assertFalse(valid_nickname('x'*41))
        cfg=default_config(); log=Log(self.home,cfg); log.event('before'); cfg['nickname']='Tamer Ñ'; log.event('after'); cfg['nickname']='Second'; log.event('rename')
        package=log.package({}); events=[json.loads(line) for line in package['logs/events.jsonl'].splitlines()]
        self.assertEqual([x['nickname'] for x in events],[None,'Tamer Ñ','Second']); self.assertEqual(json.loads(package['system_info.json'])['nickname'],'Second')
        self.assertEqual(events[0]['session_id'],events[2]['session_id']); self.assertNotIn('/',diagnostic_filename('../a/b'))
        r=translation_report('enemy','id','name','A','B','es','es','es','fp',nickname='Second'); self.assertEqual(r['nickname'],'Second'); self.assertEqual(r['correction_scope'],'es')
    def test_private_paths_excluded(self):
        (self.game/'logs').mkdir(); (self.game/'logs'/'chat.json').write_text('{}'); (self.game/'config.json').write_text('{}'); self.assertEqual(len(file_inventory(self.game,self.game)),1)
    def test_missing_root_preserves_db(self):
        self.db.update(self.game,self.game); old=self.db.info()
        with self.assertRaises(SetupError):self.db.update(self.game,self.root/'missing')
        self.assertEqual(self.db.info(),old)
    def test_schema_not_truncated(self):
        with self.db.connect() as db:
            db.executemany('INSERT INTO files VALUES (?,?,?,?)',[(str(i),'sha',2,'{}') for i in range(2001)])
        self.assertEqual(len(self.db.schema_summary()),2001)
    def test_locale_keys(self):
        for k,row in ROWS.items():
            self.assertEqual(len(row),4)
            for lang in LANGUAGES:self.assertTrue(t(k,lang))
        self.assertEqual(t('team','fr'),'My team')
    def test_structure_only(self):
        self.raw.write_text('{"some_key":"sensitive value"}'); self.db.update(self.game,self.game); summary=json.dumps(self.db.schema_summary()); self.assertIn('some_key',summary); self.assertNotIn('sensitive value',summary)

if __name__=='__main__':unittest.main()
