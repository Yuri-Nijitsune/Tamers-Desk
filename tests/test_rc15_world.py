import unittest,struct
from unittest.mock import patch,Mock
from PIL import Image
from companion import world_knowledge as w,position_reader as p

def fixture():
    m={'perfiles':{'registros':[{'id':3,'especie':12,'nombre':'Testmon','hp':100}]},'enemigos':{'registros':[{'id':999,'nombre':'Enemy','res_elementales':[1,2,3,4,5,6,7]}]},'grupos':{'registros':[{'id':5,'enemigos':[{'enemigo':999,'nivel':7}]}]},'peleas_stage':{'registros':[{'stage':'0x200','tipo':'zona','grupo':5}]},'evoluciones':{'registros':[]},'puertas':{'registros':[{'stage':'0x200','indice':0,'tipo':1,'destino':'0x201','cuando':{'siempre':True}}]},'npcs':{'registros':[{'stage':'0x200','id':'gate','nombre':'Gate NPC','x':3,'z':4,'cuando':{'flag':'test'}}]}}
    m['recursos']={'registros':[{'datos_version':'ff6e3b45b125c54e'}]}
    return {'kit.json':{'datos_version':'ff6e3b45b125c54e'},'datos/contenido-servidor/contenido-v1.json':{'contenido_version':1,'contenido':{'esquema':1,'modulos':m}},'datos/laboratorio/laboratorio.json':{'companeros':[{'companero':3,'dv':[{'perfil':8}]}]},'datos/pelea/datos/enemigos.json':{'enemigos':[{'enemy_id':7,'nombre':'Removed'}]},'datos/mapas/0x200/mapa.json':{'id':'dw3:0x200','fondo':{'ancho':8,'alto':6,'png':'fondo.png'},'puertas':[{'id':'puerta:0','tipo_original':1,'clase_valida':'valor >> 5','hacer':[{'ir_a_mapa':'dw3:0x201','x':999,'z':999}]}],'atributos':{'7':{'png':'mask.png','valores':{'0x00':46,'0x20':2}}}},'datos/mapas/0x201/mapa.json':{'id':'dw3:0x201','fondo':{'ancho':8,'alto':6}},'datos/campo.json':{'arboles':{'0x200':[{'visible':True,'x':4,'z':4}]}}}

class WorldTests(unittest.TestCase):
    def test_authoritative_empty_relationship_and_separate_ids(self):
        x=w.project(fixture(),'en',{});self.assertEqual(len(x['entries']),2);self.assertEqual(x['by_id']['digimon:profile:3']['species_id'],12);self.assertEqual(x['by_id']['digimon:profile:3']['digivolution'],[]);self.assertNotIn('enemy:def:7',x['by_id']);self.assertEqual(x['encounters']['0x200'][0]['enemy_definition_id'],999)
        enemy={'name':'Enemy','species_id':7,'level':99};w.enrich_battle(enemy,x,'0x200');self.assertEqual(enemy['level'],99);self.assertEqual(enemy['resistances']['Fire'],1);self.assertIn('static',enemy['resistance_source']);unknown={'name':'Unknown','species_id':999};w.enrich_battle(unknown,x,'0x200');self.assertNotIn('resistances',unknown)
    def test_fallback_only_for_missing_table(self):
        s=fixture();m=s['datos/contenido-servidor/contenido-v1.json']['contenido']['modulos'];del m['enemigos'];x=w.project(s,'en',{});self.assertIn('enemy:def:7',x['by_id']);self.assertNotIn('enemy:def:999',x['by_id']);self.assertEqual(x['by_id']['enemy:def:7']['source'],w.ORIGINAL)
    def test_map_mask_and_conditional_npc(self):
        g=w.project(fixture(),'en',{})['maps']['0x200'];self.assertEqual(g['connections'],['0x201']);self.assertEqual(len(g['markers']),1);self.assertEqual(g['markers'][0]['kind'],'Tree');im=Image.new('L',(8,6));im.putpixel((1,2),32);im.putpixel((6,2),32);points=w.mask_markers(im,g['mask'],8,6);self.assertEqual(len(points),1);self.assertIn(points[0]['x'],(1,6));self.assertEqual(points[0]['z'],2);im.putpixel((0,0),32);self.assertEqual(w.mask_markers(im,g['mask'],8,6),[])
        s={'personal_data':{'flags':{'test':True}},'personal_report':{'flags':'stable_candidate'}};self.assertEqual(len(w.public_geometry(g,s,False)['markers']),1);r=w.public_geometry(g,s,True);self.assertEqual(len(r['markers']),2);self.assertNotIn('gated',r);self.assertNotIn('mask',r)
    def test_positions_fail_closed(self):
        mem=Mock(reader_profile=p.live.reader_build.HISTORICAL);mem.read.return_value=struct.pack('<iffi',2,1.5,2.25,3);binding=('0x200',0x1000)
        with patch.object(p.live,'active_binding',return_value=binding),patch.object(p.live,'u64',return_value=0x2000),patch.object(p.live,'class_named',return_value=True):
            self.assertEqual(p.sample(mem,(1,2),binding,set())['x'],1.5);mem.read.return_value=struct.pack('<iffi',2,float('nan'),1,3);self.assertIsNone(p.sample(mem,(1,2),binding,set()))
        with patch.object(p.live,'active_binding',return_value=None):self.assertIsNone(p.sample(mem,(1,2),binding,set()))
