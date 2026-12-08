import json, tempfile, struct, unittest
from pathlib import Path
from companion.sprites import atlas_aliases, atlas_spec, atlas_reference

class AtlasPreview(unittest.TestCase):
    def test_exact_codes_and_frame(self):
        with tempfile.TemporaryDirectory() as d:
            root=Path(d);rel='root/datos/sprites/P006AGUM_115/sprite.json';p=root/rel[5:];p.parent.mkdir(parents=True)
            row=dict(archivo='P006AGUM',atlas='atlas.png',cuadros={'0':dict(x=1,y=2,w=3,h=4,clut=[])})
            p.write_text(json.dumps(row));sheet=p.parent/'atlas.png';sheet.write_bytes(b'\x89PNG\r\n\x1a\n'+b'\x00'*4+b'IHDR'+struct.pack('>II',32,32))
            self.assertEqual(atlas_aliases(rel,row),{'p006agum','p006agum_115'})
            self.assertEqual(atlas_reference('datos/sprites/P006AGUM_115/sprite.json'),'p006agum_115')
            self.assertEqual(atlas_spec(root,rel),(sheet,(1,2,3,4)))
            row['cuadros']['0']['x']=31;p.write_text(json.dumps(row));detail={};self.assertIsNone(atlas_spec(root,rel,detail));self.assertEqual(detail['status'],'invalid_atlas_bounds')
            row['atlas']='../atlas.png';p.write_text(json.dumps(row));self.assertIsNone(atlas_spec(root,rel))
