import json,struct,tempfile,threading,unittest
from pathlib import Path
from companion import live,party
from test_live import Memory


def fixture():
    m=Memory();p=0x1b000;arr=0x1b100;obj=0x1b200;name=0x1b300
    for k,n,ns,a in [(0x11600,b'List`1',b'System.Collections.Generic',0x1b400),(0x11700,b'DigimonPartida',b'Dw3.Pelea',0x1b500)]:
        m.write(a,n+b'\0');m.write(a+64,ns+b'\0');m.ptr(k+16,a);m.ptr(k+24,a+64)
    m.ptr(m.root+64,p);m.ptr(p,0x11600);m.write(p+16,struct.pack('<Qii',arr,1,1));m.ptr(arr+24,3);m.ptr(arr+32,obj);m.ptr(obj,0x11700);m.write(obj+16,struct.pack('<iiQ',0,42,name));m.ptr(name,0x11200);m.write(name+16,struct.pack('<i',6)+'Agumon'.encode('utf-16-le'));m.write(obj+48,struct.pack('<6i',10,500,90,100,20,30));return m

class PartyTests(unittest.TestCase):
    def test_reads_team(self):
        m=fixture();s=party.team_sample(m,m.root,m.klass);self.assertEqual(s,[dict(index=0,species=42,name='Agumon',level=10,exp=500,hp=90,hp_max=100,mp=20,mp_max=30)])
    def test_rejects_bad_stats(self):
        m=fixture();m.write(0x1b200+56,struct.pack('<i',101));self.assertIsNone(party.team_sample(m,m.root,m.klass))
    def test_rejects_list_change(self):
        m=fixture();read=m.read;count=0
        def changed(a,n):
            nonlocal count
            if a==0x1b010 and n==16:
                count+=1
                if count==2:m.write(0x1b01c,struct.pack('<i',2))
            return read(a,n)
        m.read=changed;self.assertIsNone(party.team_sample(m,m.root,m.klass))
    def test_rejects_duplicate_slots(self):
        m=fixture();m.write(0x1b018,struct.pack('<i',2));m.ptr(0x1b128,0x1b200);self.assertIsNone(party.team_sample(m,m.root,m.klass))
    def test_two_samples_and_reset(self):
        m=fixture();s=party.team_sample(m,m.root,m.klass);state=party.PartyState();self.assertIsNone(state.observe(s));self.assertEqual(state.observe(s),s);self.assertIsNone(state.observe(None));self.assertIsNone(state.observe(s))
    def test_module_slots_build_bound(self):
        m=fixture();m.module_range=lambda:(0x1e000,0x1000);m.ptr(0x1e010,m.klass);m.ptr(0x1e018,m.field_klass)
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'profile.json';self.assertTrue(live.learn_class_slots(m,p,'build',m.klass,m.field_klass,threading.Event()));self.assertEqual(json.loads(p.read_text())['slots'],{'classes':[16],'field_classes':[24]});self.assertEqual(live.load_class_slots(m,p,'build'),{'classes':{m.klass},'field_classes':{m.field_klass}});self.assertEqual(live.load_class_slots(m,p,'other'),{});m.ptr(0x1e018,0);self.assertEqual(live.load_class_slots(m,p,'build'),{})
    def test_cached_classes_skip_class_search(self):
        m=fixture();events=[];cache={'classes':{m.klass},'field_classes':{m.field_klass}};self.assertEqual(live.discover(m,{'0x200'},threading.Event(),lambda **e:events.append(e),cache),(m.root,m.klass));self.assertFalse(any(x.get('phase')=='class_names' for x in events))
