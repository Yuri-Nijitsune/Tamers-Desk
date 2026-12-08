import io,json,tempfile,threading,unittest
from pathlib import Path
from PIL import Image
from companion import digi_api as d
from companion.core import Catalog, connection
from companion.sprites import Sprites
URL='https://digi-api.com/images/digimon/w/Agumon.png'
ROW={'id':1,'name':'Agumon','image':URL}
ENTRY=(None,'m001agum','','','')
INDEX={('digimon','agumon'):ENTRY,('digimon','agumón'):ENTRY,('digimon','agumon (black)'):ENTRY}
ALIASES={('digimon','1'):('agumon','agumón'),('digimon','2'):('agumon (black)',)}
def img_bytes():
    b=io.BytesIO();Image.new('RGBA',(60,90),(240,40,30,255)).save(b,format='PNG');return b.getvalue()
def response(rows,total=1):return json.dumps({'content':rows,'pageable':{'totalPages':total}}).encode()
class DigiAPI(unittest.TestCase):
    def test_exact_and_alias_no_variant_guess(self):
        api=d.catalogue(threading.Event(),lambda *_:response([ROW]));matches=d.match(INDEX,ALIASES,api)
        self.assertEqual(set(matches),{('digimon','agumon'),('digimon','agumón')})
    def test_conflicting_alias_and_duplicate_name_rejected(self):
        api=d.catalogue(threading.Event(),lambda *_:response([ROW,{**ROW,'id':2}]))
        self.assertEqual(d.match(INDEX,ALIASES,api),{})
        api=d.catalogue(threading.Event(),lambda *_:response([ROW,{'id':2,'name':'Agumón','image':URL}]))
        self.assertEqual(d.match(INDEX,ALIASES,api),{})
    def test_unmatched_report_distinguishes_causes(self):
        index={**INDEX,('digimon','ambiguous'):None,('digimon','orphan'):ENTRY,('digimon','no url'):ENTRY,('digimon','conflict'):ENTRY}
        aliases={**ALIASES,('digimon','3'):('ambiguous',),('digimon','4'):('no url',),('digimon','5'):('conflict',)}
        api=d.catalogue(threading.Event(),lambda *_:response([ROW,{'id':3,'name':'no url','image':None},{'id':4,'name':'conflict','image':URL},{'id':5,'name':'conflict','image':URL}]))
        matches,counts,examples=d.match_report(index,aliases,api)
        self.assertEqual(len(matches),2);self.assertEqual(sum(counts.values()),5)
        self.assertEqual(counts,{'no_catalogue_name_match':1,'local_identity_ambiguous':1,'local_alias_missing':1,'image_url_missing_or_unapproved':1,'conflicting_or_ambiguous_match':1})
        self.assertEqual(examples['local_identity_ambiguous'],[{'kind':'digimon','name':'ambiguous'}])
    def test_canonical_unicode_not_variant_guess(self):
        self.assertEqual(d.name_key('  Agumo\u0301n  '),d.name_key('Agumón'))
        self.assertNotEqual(d.name_key('Agumon (Black)'),d.name_key('Agumon'))
    def test_import_report_survives_restart(self):
        with tempfile.TemporaryDirectory() as td:
            home=Path(td);stats=d.import_portraits(home,INDEX,ALIASES,get=lambda url,_:response([ROW]) if url.startswith(d.API) else img_bytes())
            doc=json.loads((home/'digi_api_import_report.json').read_text(encoding='utf-8'))
            self.assertEqual(doc['unmatched_reasons'],{'no_catalogue_name_match':1});self.assertEqual(doc['matched'],stats['matched'])
    def test_pagination_and_duplicate_id(self):
        calls=[]
        def get(url,_):
            calls.append(url);return response([ROW if len(calls)==1 else {**ROW,'id':2,'name':'Veemon'}],2)
        self.assertEqual(len(d.catalogue(threading.Event(),get)),2);self.assertEqual(len(calls),2)
        with self.assertRaisesRegex(ValueError,'duplicate'):d.catalogue(threading.Event(),lambda *_:response([ROW],2))
    def test_download_cache_and_mirror(self):
        with tempfile.TemporaryDirectory() as td:
            home=Path(td);calls=[]
            def get(url,_):
                calls.append(url);return response([ROW]) if url.startswith(d.API) else img_bytes()
            stats=d.import_portraits(home,INDEX,ALIASES,get=get);self.assertEqual(stats['downloaded'],1);self.assertEqual(stats['matched'],2)
            rows=d.manifest(home);path=d.portrait_path(home,rows['digimon','agumon']);self.assertTrue(d.valid_png(path));self.assertEqual(len(rows),2)
            stats=d.import_portraits(home,INDEX,ALIASES,get=get);self.assertEqual(stats['reused'],1);self.assertEqual(calls.count(URL),1)
            db=Catalog(home)
            with db.connect() as c:c.execute('INSERT INTO entities VALUES (?,?,?)',('digimon','1',json.dumps({'raw':{'nombre':'Agumon','modelo':'m001agum'}})))
            s=Sprites(None,db);s.sync(home,'build')
            with connection(s.registry.path) as c:self.assertEqual(c.execute('SELECT api_id FROM external_portraits ORDER BY name').fetchall(),[(1,),(1,)])
            s.invalidate(rebuild=True);s.sync(home,'new_build');self.assertEqual(len(s.external),2)
    def test_corrupt_image_and_cancel(self):
        with tempfile.TemporaryDirectory() as td:
            home=Path(td);stats=d.import_portraits(home,INDEX,ALIASES,get=lambda url,_:response([ROW]) if url.startswith(d.API) else b'not png');self.assertEqual(stats['failed'],1);self.assertEqual(d.manifest(home),{})
            stop=threading.Event();stop.set();self.assertTrue(d.import_portraits(home,INDEX,ALIASES,stop,get=lambda *_:self.fail('network'))['cancelled'])
    def test_url_validation(self):
        for url in ('http://digi-api.com/foo','https://digi-api.com.evil/foo','https://evil@digi-api.com/foo','https://digi-api.com:8443/foo'):
            self.assertFalse(d.allowed(url))
        api=d.catalogue(threading.Event(),lambda *_:response([{**ROW,'image':'https://example.com/image.png'}]));self.assertEqual(d.match(INDEX,ALIASES,api),{})
    def test_malformed_manifest_not_replaced(self):
        with tempfile.TemporaryDirectory() as td:
            home=Path(td);p=home/'digi_api_manifest.json';p.write_text('broken')
            with self.assertRaises(ValueError):d.import_portraits(home,INDEX,ALIASES,get=lambda *_:response([ROW]))
            self.assertEqual(p.read_text(),'broken')
