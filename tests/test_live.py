import json
import struct
import tempfile
import threading
import unittest
from pathlib import Path
from unittest.mock import patch
from companion import live
from companion.core import Catalog
from test_encounters import sample

class Memory:
    def __init__(self):
        self.base=0x10000;self.data=bytearray(0x10000);self.closed=False;self.active=True
        self.root=0x12000;self.klass=0x11000;self.map=0x13000;self.string=0x14000
        self.field_root=0x15000;self.field_klass=0x11300;self.map_obj=0x16000;self.actor=0x17000;self.actor_name=0x18000
        for i,(addr,name,ns) in enumerate([(self.klass,b'EstadoPartida',b'Dw3.Nucleo'),(0x11100,b'PosicionMapa',b''),(0x11200,b'String',b'System'),(self.field_klass,b'CampoRaiz',b'Dw3.Campo'),(0x11400,b'MapaCampo',b'Dw3.Campo'),(0x11500,b'ActorCampo',b'Dw3.Campo')]):
            p=0x19000+i*0x100;q=p+0x40;self.write(p,name+b'\0');self.write(q,ns+b'\0');self.ptr(addr+0x10,p);self.ptr(addr+0x18,q)
        for off in (0x40,0x48,0x78):self.ptr(self.klass+off,self.klass)
        self.ptr(self.root,self.klass);self.ptr(self.root+0x10,self.map);self.ptr(self.map,0x11100);self.ptr(self.map+0x10,self.string);self.ptr(self.string,0x11200);self.set_stage('0x200')
        self.ptr(self.field_root,self.field_klass);self.ptr(self.field_root+0x50,self.root);self.ptr(self.field_root+0x28,self.string);self.ptr(self.field_root+0x78,self.map_obj);self.ptr(self.map_obj,0x11400);self.ptr(self.field_root+0xa0,self.actor);self.ptr(self.actor,0x11500);self.ptr(self.actor+0x20,self.actor_name);self.ptr(self.actor_name,0x11200);self.write(self.actor_name+0x10,struct.pack('<i',7)+'jugador'.encode('utf-16-le'));self.write(self.actor+0x28,struct.pack('<i',2))
    def duplicate_binding(self):
        self.write(0x1b000,self.read(self.root,0x100));self.write(0x1c000,self.read(self.field_root,0x100));self.ptr(0x1c050,0x1b000)
    def write(self,addr,data):self.data[addr-self.base:addr-self.base+len(data)]=data
    def ptr(self,addr,value):self.write(addr,struct.pack('<Q',value))
    def set_stage(self,value):self.write(self.string+0x10,struct.pack('<i',len(value))+value.encode('utf-16-le'))
    def regions(self,writable=False):yield self.base,len(self.data)
    def read(self,addr,n):
        if self.base<=addr and addr+n<=self.base+len(self.data):return bytes(self.data[addr-self.base:addr-self.base+n])
        return b''
    def alive(self):return self.active
    def close(self):self.closed=True

class ReaderTests(unittest.TestCase):
    def test_map_chain_and_switch(self):
        m=Memory();known={'0x200','0x21b'};root=live.discover(m,known,threading.Event());self.assertEqual(root,(m.root,m.klass));self.assertEqual(live.read_stage(m,*root,known),'0x200');m.set_stage('0x21B');self.assertEqual(live.read_stage(m,*root,known),'0x21b');m.set_stage('0x999');self.assertIsNone(live.read_stage(m,*root,known))
    def test_invalid_string_class(self):
        m=Memory();m.ptr(m.string,0x11100);self.assertIsNone(live.read_stage(m,m.root,m.klass,{'0x200'}))
    def test_ambiguous_never_select(self):
        m=Memory();m.duplicate_binding()
        with self.assertRaisesRegex(live.ReaderError,'ambiguous_objects'):live.discover(m,{'0x200'},threading.Event())
    def test_wrong_namespace_rejected(self):
        m=Memory();m.write(0x19040,b'Other\0')
        with self.assertRaisesRegex(live.ReaderError,'class_layout_unconfirmed'):live.discover(m,{'0x200'},threading.Event())
    def test_cancel_and_limit(self):
        m=Memory();stop=threading.Event();stop.set()
        with self.assertRaises(live.Cancelled):live.discover(m,{'0x200'},stop)
        with patch.object(live,'MAX_SCAN',100):
            with self.assertRaisesRegex(live.ReaderError,'scan_budget_exceeded'):live.scan(m,[b'x'],threading.Event())
    def test_unknown_stage_rejected(self):
        m=Memory()
        with self.assertRaisesRegex(live.ReaderError,'no_valid_object'):live.discover(m,{'0x21b'},threading.Event())
    def test_build_mismatch(self):
        with tempfile.TemporaryDirectory() as d:
            game=Path(d);(game/'PranexWorld-DW3.exe').write_bytes(b'test');received=[]
            w=live.LiveWorker(1,game,{'0x200'},'bad',received.append,backend=lambda *_:self.fail('opened mismatched build'));w.run();self.assertEqual(received[-1]['reason'],'catalog_build_mismatch')
    def test_worker_stable_and_transition(self):
        with tempfile.TemporaryDirectory() as d:
            game=Path(d);(game/'PranexWorld-DW3.exe').write_bytes(b'test');fp,_=live.build_fingerprint(game);m=Memory();received=[]
            def emit(s):
                received.append(s)
                if s.get('map_id')=='0x200':m.set_stage('0x21b')
                if s.get('map_id')=='0x21b':m.active=False
            w=live.LiveWorker(1,game,{'0x200','0x21b'},fp,emit,backend=lambda *_:m);w.run();stages=[x['map_id'] for x in received if 'map_id' in x];self.assertEqual(stages,['0x200','0x21b']);self.assertEqual(sum(x.get('reason')=='stable_samples' for x in received),4);self.assertEqual(received[-1]['state'],'disconnected');self.assertTrue(m.closed);self.assertTrue(all(x.get('battle_state') in ('class_name_search','class_reference_search','controller_search','idle','unavailable') for x in received if 'map_id' in x))
    def test_catalog_stage_and_area_candidates(self):
        with tempfile.TemporaryDirectory() as d:
            game=Path(d)/'game';game.mkdir();(game/'PranexWorld-DW3.exe').write_bytes(b'test')
            files=sample()+[('root/datos/mapas/0x2F0/mapa.json',{'id':'0x2F0','textos':[]}),('root/datos/mapas/0x2F1/mapa.json',{'id':'0x2F0'}),('root/datos/textos/GER/SSTNAME.json',{'idioma':'GER','cadenas':['Not a verified map name']})]
            for path,data in files:
                p=game/path.removeprefix('root/');p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(data))
            db=Catalog(Path(d)/'home');db.update(game,game);self.assertIn('0x2f0',live.catalog_stages(db));self.assertNotIn('0x2f1',live.catalog_stages(db));a=live.area_data(db,'0x21B','de');self.assertEqual(a['name'],'0x21b');self.assertEqual(a['language'],'unknown');self.assertEqual({x['name'] for x in a['candidates']},{'Base','Custom'});self.assertEqual(a['unresolved'],1);self.assertIsNone(live.area_data(db,'0x2F0','de')['candidates'])
if __name__=='__main__':unittest.main()
