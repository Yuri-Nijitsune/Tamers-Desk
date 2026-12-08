import json, tempfile, struct, unittest
from pathlib import Path
from companion.core import Catalog
from companion.sprites import frame_spec, standalone, portrait, asset_report, asset_id, image_dimensions
from types import SimpleNamespace

class SpritePaths(unittest.TestCase):
    def test_gif_manifest_and_invalid_bounds(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);p=root/'BT030.json';sheet=root/'BT030.gif';sheet.write_bytes(b'GIF89a'+struct.pack('<HH',30,40));ref=dict(source_file='root/BT030.json',model_key='bt030',sheet='BT030.gif');p.write_text(json.dumps(dict(sheet='BT030.gif',frames=[dict(x=1,y=2,w=3,h=4)])));self.assertEqual(frame_spec(root,ref),(sheet,(1,2,3,4)))
            sheet.unlink();status={};self.assertIsNone(frame_spec(root,ref,status));self.assertEqual(status['status'],'sheet_missing')
    def test_extra_folder_exact_and_ambiguous(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);p=root/'BT030.GIF';p.touch();(root/'BT0300.png').touch();self.assertEqual(standalone(root,'bt030'),p);(root/'BT030.png').touch();self.assertIsNone(standalone(root,'bt030'));self.assertEqual(asset_id('models/My-Digimon.glb'),'my-digimon')
    def test_explicit_portrait_and_path_escape(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);p=root/'contenido/digimons/Gabumon';p.mkdir(parents=True);file=p/'face.webp';file.touch();self.assertEqual(portrait(root,'Gabumon','face.webp'),file);self.assertIsNone(portrait(root,'Gabumon','../face.webp'))
    def test_report_contains_format_counts_and_atlas_structure_only(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);path=root/'datos/sprites/P006AGUM_115';path.mkdir(parents=True);(path/'atlas.tim').touch();(path/'atlas.png').touch();(path/'logs').mkdir();(path/'logs/private.json').touch();db=Catalog(root/'home');obj={'atlas':'atlas.png','cuadros':[{'x':1,'y':2,'w':3,'h':4}]}
            with db.connect() as c:c.execute('INSERT INTO files(path,sha,size,payload) VALUES(?,?,?,?)',('root/datos/sprites/P006AGUM_115/sprite.json','x',1,json.dumps(obj)))
            report=asset_report(root,db,SimpleNamespace(counts={},reasons={}),['model_without_manifest'],'disabled',True);self.assertEqual(report['directories']['datos/sprites']['extensions'],{'.png':1,'.tim':1});self.assertEqual(report['atlas_examples'][0]['frame_fields']['w'],3);self.assertNotIn(str(root),json.dumps(report));self.assertNotIn('private.json',json.dumps(report))
    def test_ppm_dimensions_and_limits(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'img.ppm';p.write_bytes(b'P6\n# comment\n2 3\n255\n');self.assertEqual(image_dimensions(p),(2,3));p.write_bytes(b'P6\n99999 99999\n255\n');self.assertIsNone(image_dimensions(p))
