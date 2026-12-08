import json,tempfile,unittest
from pathlib import Path
from PIL import Image,ImageDraw
from companion.field_sprites import FieldSprites,atlas_frames,custom_frames,profile_index


def write(root,p,d):
    p=root/p;p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(d),encoding='utf-8')

def fixture(root):
    write(root,'datos/pelea/datos/digimon.json',{'perfiles':[{'indice':4,'especie':145,'nombre':'Veemon'},{'indice':7,'especie':31,'nombre':'Patamon'}]})
    write(root,'datos/pack-inicio/pack_inicio.json',{'sprites_campo':{'por_perfil':{'4':{'carpeta':'../../sprites/veemon','animacion':1},'7':{'carpeta':'../../sprites/patamon','animacion':4}}}})
    write(root,'contenido/pelea/perfiles-custom.json',{'perfiles':[{'indice':146,'base':4,'carpeta':'Wormmon','carita':'Sprites/NPC_Remake/hd/costado_0.png'},{'indice':147,'base':4}]})
    folder=root/'datos/sprites/veemon';folder.mkdir(parents=True)
    atlas=Image.new('RGBA',(8,4));dr=ImageDraw.Draw(atlas);dr.rectangle((0,0,1,3),fill='red');dr.rectangle((4,0,5,3),fill='blue');atlas.save(folder/'atlas.png');atlas.resize((16,8),Image.Resampling.NEAREST).save(folder/'hd.png')
    a={'bucle':True,'pasos':[{'cuadro':0,'dx':-2,'dy':-4,'duracion':.2},{'cuadro':1,'dx':-2,'dy':-4,'duracion':.3}]}
    write(root,'datos/sprites/veemon/sprite.json',{'atlas':'atlas.png','atlas_x4':'hd.png','escala_x4':2,'cuadros':{'0':{'x':0,'y':0,'w':4,'h':4},'1':{'x':4,'y':0,'w':4,'h':4}},'animaciones':[{'id':i,'direcciones_0a4':[a]*5} for i in (1,4,5)]})
    folder=root/'contenido/digimons/Wormmon/Sprites/NPC_Remake/hd'
    for sub,n in [('quieto',4),('caminar',6),('correr',5)]:
        d=folder/sub;d.mkdir(parents=True)
        for prefix in ('abajo','abajo-diag','costado','arriba-diag','arriba'):
            for i in range(n):
                im=Image.new('RGBA',(12,12));ImageDraw.Draw(im).rectangle((1,2,4+i,10),fill=(i*30,40,120,255));im.save(d/f'{prefix}_{i}.png')
    return folder

class FieldSpriteTest(unittest.TestCase):
    def setUp(self):self.tmp=tempfile.TemporaryDirectory();self.root=Path(self.tmp.name).resolve();self.folder=fixture(self.root)
    def tearDown(self):self.tmp.cleanup()
    def test_species_identity_and_no_borrowed_base(self):
        m=profile_index(self.root);self.assertEqual(m[145][0][0],4);self.assertEqual(m[1146][0][0],146);self.assertEqual(m[1147][0][1],[])
        world={'summaries':[{'type':'Partner / form','profile_id':146,'species_id':700}]};m=profile_index(self.root,world);self.assertIn(700,m);self.assertNotIn(1146,m)
    def test_atlas_timing_and_flip(self):
        l,source,loop=atlas_frames(self.root,'datos/sprites/veemon',1,'Idle',2,64);r,_,_=atlas_frames(self.root,'datos/sprites/veemon',1,'Idle',6,64)
        self.assertEqual(source,'original_hd');self.assertTrue(loop);self.assertEqual([x[1] for x in l],[.2,.3]);self.assertEqual(l[0][0].getbbox()[0],64-r[0][0].getbbox()[2]);self.assertNotEqual(l[0][0].tobytes(),l[1][0].tobytes())
        (self.root/'datos/sprites/veemon/hd.png').unlink();self.assertEqual(atlas_frames(self.root,'datos/sprites/veemon',1,'Idle',2,64)[1],'original_png')
    def test_all_directions_variable_frames(self):
        s=FieldSprites();s.reset((str(self.root),'fp'))
        for action,n in [('Idle',4),('Walk',6),('Run',5)]:
            for direction in range(8):
                frames,src,_=s.sequence(1146,action,direction,64);self.assertEqual(len(frames),n);self.assertEqual(src,'pranex_hd');self.assertTrue(all(im.size==(64,64) for im,_ in frames))
        self.assertLessEqual(len(s.cache),24);self.assertIsNone(s.sequence(1147,'Idle',6,64));s.reset(None);self.assertFalse(s.cache)
    def test_flat_idle_and_order(self):
        folder=self.root/'flat';folder.mkdir()
        for n in (10,2,0):Image.new('RGBA',(5,5),(n,0,0,255)).save(folder/f'costado_{n}.png')
        frames,_,_=custom_frames(self.root,'flat','Walk',2,64);self.assertEqual([im.getpixel((32,32))[0] for im,_ in frames],[0,2,10]);self.assertEqual(len(custom_frames(self.root,'flat','Idle',2,64)[0]),1)
    def test_path_escape_and_missing(self):
        from companion.field_sprites import contained
        with self.assertRaises(ValueError):contained(self.root,'../test.png')
        s=FieldSprites();s.reset((str(self.root),'fp'));self.assertIsNone(s.sequence(999,'Idle',6,64));self.assertIsNone(s.sequence(145,'Idle',8,64))
