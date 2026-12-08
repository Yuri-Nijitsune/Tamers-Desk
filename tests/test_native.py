import json,tempfile,unittest,sqlite3
from pathlib import Path
from companion.core import Catalog, SetupError, connection
from companion.native import LANG, adapt, identify

class NativeTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name);self.game=self.root/'game';self.game.mkdir();(self.game/'PranexWorld-DW3.exe').write_bytes(b'test');self.db=Catalog(self.root/'home')
    def tearDown(self):self.tmp.cleanup()
    def write(self,path,obj):
        p=self.game/path;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(obj,ensure_ascii=False),encoding='utf-8');return p
    def text(self,code,table='SNAMEET',name='Test'):
        return self.write(f'datos/textos/{code}/{table}.json',{'cadenas':[name,{'id':2,'texto':name+'2'}],'clave':table,'idioma':code})
    def update(self):return self.db.update(self.game,self.game)
    def test_languages_all_eight(self):
        for code in LANG:self.text(code,name=code)
        self.update();self.assertEqual(self.db.languages(),sorted(LANG.values()))
        for code,lang in LANG.items():self.assertEqual(self.db.name('enemy','text:SNAMEET:0',lang),(code,lang))
        self.assertEqual(self.db.name('enemy','text:SNAMEET:0','pt'),('PTB','pt-BR'))
    def test_source_local_ids_no_unsafe_join(self):
        self.text('ENG');self.write('datos/pelea/datos/enemigos.json',{'enemigos':[{'id':0,'hp':50,'resistencias':[1,2]}]});self.write('contenido/pelea/enemigos-custom.json',{'enemigos':[{'id':0,'hp':99}]});self.write('datos/pelea/datos/grupos.json',{'grupos':[{'id':1,'enemigos':[0]}],'stages':{'0x200':{'grupos':[1]}}})
        self.update(); ids=self.db.entries('enemy');self.assertEqual(len(ids),4);self.assertEqual(self.db.enemies('0x200'),[])
        native=[self.db.entity('enemy',i) for i in ids if not i.startswith('text:')];self.assertEqual(sorted(r['raw']['hp'] for r in native),[50,99]);self.assertEqual(self.db.info()['catalog_mode'],'native_partial')
    def test_migration_without_changed_files(self):
        self.text('ENG');self.update()
        with self.db.connect() as c:c.execute("DELETE FROM meta WHERE key='adapter_version'");c.execute('DELETE FROM entities');c.execute('DELETE FROM translations')
        r=self.update();self.assertTrue(r['changed']);self.assertEqual(r['added'],0);self.assertEqual(r['modified'],0);self.assertEqual(self.db.name('enemy','text:SNAMEET:0','en'),('Test','en'));self.assertFalse(self.update()['changed'])
    def test_update_keeps_language_correction(self):
        self.text('ENG',name='English');self.text('SPN',name='Spanish');self.update()
        with connection(self.db.user_path) as c:c.execute('INSERT INTO corrections VALUES(?,?,?,?,?)',('enemy','text:SNAMEET:0','name','es','Corrected'))
        self.text('SPN',name='Changed');self.text('PTB',name='Portuguese');r=self.update();self.assertEqual(r['added'],1);self.assertEqual(r['modified'],1);self.assertEqual(self.db.name('enemy','text:SNAMEET:0','es'),('Corrected','es'));self.assertEqual(self.db.name('enemy','text:SNAMEET:0','en'),('English','en'));self.assertEqual(self.db.name('enemy','text:SNAMEET:0','pt-BR'),('Portuguese','pt-BR'))
    def test_regression_rollback(self):
        p=self.text('ENG');self.update();old=self.db.info();p.write_text('{"cadenas":123}')
        with self.assertRaises(SetupError) as cm:self.update()
        self.assertEqual(cm.exception.code,'native_schema_regression');self.assertEqual(old,self.db.info())
    def test_report_contains_shapes_not_values(self):
        self.text('ENG',name='secret_example_value');self.write('datos/pelea/datos/digimon.json',{'perfiles':[{'id':3,'resistencias':[5,8]}],'orden_res_elementales':['fuego','agua']});self.update();report=self.db.native_report();text=json.dumps(report);self.assertIn('resistencias',text);self.assertNotIn('secret_example_value',text);self.assertFalse(report['encounter_links_verified']);self.assertEqual(self.db.entity('source_metadata','datos/pelea/datos/digimon.json')['raw']['orden_res_elementales'],['fuego','agua'])
    def test_conflicting_language_no_cross_assignment(self):
        self.write('datos/textos/SPN/SNAMEET.json',{'cadenas':['English'],'idioma':'ENG'});self.update();self.assertEqual(self.db.languages(),[]);self.assertEqual(self.db.native_report()['sources'][0]['status'],'language_conflict')
    def test_duplicate_source_rollback(self):
        self.text('ENG');self.update();old=self.db.info();self.write('extra/datos/textos/ENG/SNAMEET.json',{'cadenas':['Other']})
        with self.assertRaises(SetupError):self.update()
        self.assertEqual(old,self.db.info())
    def test_new_content_version_detected(self):
        self.assertEqual(identify('root/datos/contenido-servidor/contenido-v16.json'),('source','datos/contenido-servidor/contenido-v16.json'))
    def test_unknown_text_layout(self):
        self.write('datos/textos/ENG/SNAMEET.json',{'cadenas':[{'unknown':'value'}]});self.update();self.assertEqual(self.db.entries('enemy'),[]);self.assertEqual(self.db.native_report()['sources'][0]['status'],'unrecognized_text_layout')
