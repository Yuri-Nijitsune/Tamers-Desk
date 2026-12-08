import struct,threading,unittest
from companion.battle import Probe,combat_sample
from test_live import Memory

class BattleMemory(Memory):
    def __init__(self):
        super().__init__()
        for k,name,ns,p in [(0x11600,b'ControladorPelea',b'Dw3.PeleaVisual',0x1a000),(0x11700,b'SolicitudPelea',b'Dw3.PeleaVisual',0x1a100),(0x11800,b'EstadoPelea',b'Dw3.Pelea',0x1a200),(0x11900,b'Combatiente',b'Dw3.Pelea',0x1a300),(0x11a00,b'List`1',b'System.Collections.Generic',0x1a400)]:
            self.write(p,name+b'\0');self.write(p+64,ns+b'\0');self.ptr(k+16,p);self.ptr(k+24,p+64)
        self.ctrl=0x1b000;self.req=0x1b300;self.state=0x1b500;self.team=0x1b700;self.enemy=0x1c000;self.container=0x1c400;self.arr=0x1c600;self.name=0x1c800
        self.ptr(self.root+64,self.team);self.ptr(self.ctrl,0x11600);self.ptr(self.ctrl+32,self.req);self.ptr(self.ctrl+88,self.state);self.ptr(self.req,0x11700);self.ptr(self.req+32,self.team);self.ptr(self.state,0x11800);self.ptr(self.state+40,self.container);self.write(self.state+52,struct.pack('<i',0));self.ptr(self.container,0x11a00);self.write(self.container+16,struct.pack('<Qii',self.arr,1,1));self.ptr(self.arr+24,1);self.ptr(self.arr+32,self.enemy);self.ptr(self.enemy,0x11900);self.write(self.enemy+16,struct.pack('<iii',1,0,12));self.ptr(self.enemy+32,self.name);self.ptr(self.name,0x11200);self.write(self.name+16,struct.pack('<i',7)+'Kunemon'.encode('utf-16-le'));self.write(self.enemy+48,struct.pack('<10i',10,500,450,100,80,40,50,60,70,80))
        for k,name,ns,p,obj,off in [(0x11e00,b'Motor',b'Dw3.Pelea',0x1ae00,0x1cb00,0x40),(0x11f00,b'DirectorAcciones',b'Dw3.PeleaVisual',0x1af00,0x1cc00,0x70)]:
            self.write(p,name+b'\0');self.write(p+64,ns+b'\0');self.ptr(k+16,p);self.ptr(k+24,p+64);self.ptr(obj,k);self.ptr(self.ctrl+off,obj)
class BattleTests(unittest.TestCase):
    def test_candidate(self):
        m=BattleMemory();e,r=combat_sample(m,m.ctrl,m.root,m.klass);self.assertEqual(r,'structural_candidate');self.assertEqual((e['name'],e['hp'],e['mp']),('Kunemon',450,80))
    def test_foreign_request(self):
        m=BattleMemory();m.ptr(m.req+32,0x1e000);self.assertEqual(combat_sample(m,m.ctrl,m.root,m.klass)[1],'request_team_link')
    def test_invalid_hp(self):
        m=BattleMemory();m.write(m.enemy+56,struct.pack('<i',999));self.assertIsNone(combat_sample(m,m.ctrl,m.root,m.klass)[0])
    def test_unknown_slot(self):
        m=BattleMemory();m.write(m.state+52,struct.pack('<i',2));self.assertEqual(combat_sample(m,m.ctrl,m.root,m.klass)[1],'active_slot_ambiguous')
    def test_two_pass_and_stability(self):
        m=BattleMemory();p=Probe();stop=threading.Event();p.begin(m,m.root,m.klass)
        for i in range(4):self.assertIsNone(p.step(m,stop))
        self.assertEqual(p.step(m,stop)['name'],'Kunemon');self.assertEqual(p.phase,'candidate')
        m.ptr(m.ctrl+88,0);self.assertIsNone(p.step(m,stop));self.assertEqual(p.phase,'unavailable')
    def test_no_battle_not_positive(self):
        m=BattleMemory();m.ptr(m.req+32,0);p=Probe();p.begin(m,m.root,m.klass);self.assertIsNone(p.step(m,threading.Event()));self.assertEqual(p.phase,'unavailable');self.assertEqual(p.reason,'request_not_found')
    def test_ambiguity(self):
        m=BattleMemory();m.write(0x1d000,m.read(m.ctrl,0x100));p=Probe();p.begin(m,m.root,m.klass);stop=threading.Event()
        for _ in range(3):self.assertIsNone(p.step(m,stop))
        self.assertEqual(p.reason,'ambiguous_controllers')
    def test_reset(self):
        m=BattleMemory();p=Probe();p.begin(m,m.root,m.klass);p.reset();self.assertEqual(p.status()['battle_state'],'idle');self.assertIsNone(p.step(m,threading.Event()))
