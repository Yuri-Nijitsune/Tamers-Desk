import json, tempfile, unittest, sqlite3
from pathlib import Path
from companion.core import Catalog, default_config, atomic_json, read_config, connection
from companion.sprites import Sprites
from companion.sprite_database import SpriteDatabase
from unittest.mock import patch

class PersistentSpriteDatabase(unittest.TestCase):
    def setup(self,base):
        db=Catalog(base/'home');rel='root/datos/sprites/P007VMON_110/sprite.json';p=base/rel[5:];p.parent.mkdir(parents=True)
        manifest=dict(archivo='P007VMON',atlas='atlas.png',cuadros={'0':dict(x=0,y=0,w=2,h=2)})
        p.write_text(json.dumps(manifest));(p.parent/'atlas.png').write_bytes(b'\x89PNG\r\n\x1a\n'+b'\0'*4+b'IHDR'+b'\0\0\0\x02'*2)
        with db.connect() as c:
            c.execute('INSERT INTO files VALUES (?,?,?,?)',(rel,'x',1,json.dumps(manifest)))
            c.execute('INSERT INTO entities VALUES (?,?,?)',('digimon','vmon',json.dumps({'raw':{'nombre':'Veemon','modelo':'M145VMON'}})))
        return db,rel
    def test_index_reuse_no_catalog_read(self):
        with tempfile.TemporaryDirectory() as d:
            base=Path(d);db,rel=self.setup(base);s=Sprites(None,db);s.sync(base,'a');self.assertEqual(s.registry.status,'rebuilt');self.assertEqual(s.model_choices(),{'m145vmon':'veemon'});self.assertEqual(s.atlas_choices(),[rel]);self.assertTrue(s.registry.path.exists())
            s2=Sprites(None,db)
            with patch.object(db,'connect',side_effect=AssertionError('catalog reopened')):s2.sync(base,'a')
            self.assertEqual(s2.registry.status,'reused');self.assertEqual(s.index,s2.index)
            self.assertEqual(s.atlases,s2.atlases)
    def test_changed_fingerprint_and_manual_override(self):
        with tempfile.TemporaryDirectory() as d:
            base=Path(d);db,rel=self.setup(base);s=Sprites(None,db);s.sync(base,'a');s.assign(base,'m145vmon',rel)
            s2=Sprites(None,db);s2.sync(base,'b');self.assertEqual(s2.registry.status,'rebuilt');self.assertEqual(s2.manual,{'m145vmon':rel})
            with self.assertRaises(ValueError):s2.assign(base,'m145vmon','root/datos/sprites/../../other/sprite.json')
            s2.assign(base,'m145vmon',None);self.assertEqual(s2.registry.overrides(),{})
    def test_corrupt_index_rebuild_preserves_override(self):
        with tempfile.TemporaryDirectory() as d:
            base=Path(d);db,rel=self.setup(base);s=Sprites(None,db);s.sync(base,'a');s.assign(base,'m145vmon',rel);s.registry.path.write_bytes(b'not sqlite')
            s2=Sprites(None,db);s2.sync(base,'a');self.assertEqual(s2.registry.status,'rebuilt');self.assertEqual(s2.manual,{'m145vmon':rel})
    def test_index_is_separate_and_resolution_records(self):
        with tempfile.TemporaryDirectory() as d:
            base=Path(d);db,rel=self.setup(base);s=Sprites(None,db);s.sync(base,'a');s.registry.record(('digimon','veemon'),'m145vmon','loaded','manual_atlas','datos/sprites/P007VMON_110/atlas.png',(0,0,2,2))
            with connection(s.registry.path) as c:self.assertEqual(c.execute('SELECT status,source,relative_path FROM resolutions').fetchone(),('loaded','manual_atlas','datos/sprites/P007VMON_110/atlas.png'))
            with db.connect() as c:self.assertNotIn('resolutions',[r[0] for r in c.execute('SELECT name FROM sqlite_master')])
    def test_old_topmost_setting_ignored(self):
        with tempfile.TemporaryDirectory() as d:
            home=Path(d);cfg=default_config();cfg['always_on_top']=True;atomic_json(home/'config.json',cfg);self.assertNotIn('always_on_top',read_config(home))
    def test_invalid_manual_file_not_overwritten(self):
        with tempfile.TemporaryDirectory() as d:
            reg=SpriteDatabase(Path(d));reg.overrides_path.write_text('broken')
            with self.assertRaises(ValueError):reg.set_override('model','path')
            self.assertEqual(reg.overrides_path.read_text(),'broken')
    def test_suggestion_is_sort_only(self):
        with tempfile.TemporaryDirectory() as d:
            base=Path(d);db,rel=self.setup(base);s=Sprites(None,db);s.sync(base,'a');other='root/datos/sprites/A001OTHER_100/sprite.json';s.atlases['a001other']=other
            self.assertEqual(s.ordered_atlases('m145vmon'),[rel,other]);self.assertEqual(s.manual,{})

    def test_reported_enemy_model_disambiguates_only_exact_local_alias(self):
        with tempfile.TemporaryDirectory() as d:
            base=Path(d);db,rel=self.setup(base);s=Sprites(None,db);s.sync(base,'a')
            s.index[('enemy','same name')]=None
            with patch('companion.sprites.atlas_spec',return_value=(base/'atlas.png',(0,0,2,2))),patch.object(s,'render_image',return_value='sprite') as render:
                self.assertEqual(s.image(base,'a','enemy','Same name',64,expected_model='P007VMON_110'),'sprite')
                self.assertIsNone(s.image(base,'a','enemy','Same name',64,expected_model='M999OTHER'))
                self.assertIsNone(s.image(base,'a','enemy','Same name',64,expected_model='P007VMON_111'))
                render.assert_called_once()

    def test_connection_closes_after_success(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'close.sqlite3'
            with connection(path) as c:
                c.execute('CREATE TABLE sample (value INTEGER)')
                c.execute('INSERT INTO sample VALUES (1)')
            with self.assertRaises(sqlite3.ProgrammingError):
                c.execute('SELECT 1')
            with connection(path) as check:
                self.assertEqual(check.execute('SELECT value FROM sample').fetchone(),(1,))
            path.unlink()  # Windows refuses deletion of an open SQLite file.

    def test_connection_closes_and_rolls_back_after_exception(self):
        with tempfile.TemporaryDirectory() as d:
            path=Path(d)/'rollback.sqlite3'
            with connection(path) as c:
                c.execute('CREATE TABLE sample (value INTEGER)')
            with self.assertRaisesRegex(RuntimeError,'abort'):
                with connection(path) as c:
                    c.execute('INSERT INTO sample VALUES (1)')
                    raise RuntimeError('abort')
            with self.assertRaises(sqlite3.ProgrammingError):
                c.execute('SELECT 1')
            with connection(path) as check:
                self.assertEqual(check.execute('SELECT count(*) FROM sample').fetchone(),(0,))
            path.unlink()
