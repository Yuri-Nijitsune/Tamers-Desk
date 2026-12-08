import struct,threading,unittest,time
from companion.battle import ControllerProbe,combat_sample,matching_teams
from test_battle import BattleMemory

class ControllerProbeTests(unittest.TestCase):
    def test_class_first_independent_of_team_pointer(self):
        m=BattleMemory();m.ptr(m.req+32,0);p=ControllerProbe();p.begin(m,m.root,m.klass)
        for _ in range(5):p.step(m,threading.Event())
        self.assertIn(m.ctrl,p.controllers);self.assertEqual(p.rejections.get('request_team_link'),1);self.assertIsNone(p.last)
    def test_automatic_structural_candidate(self):
        m=BattleMemory();p=ControllerProbe();p.begin(m,m.root,m.klass)
        for _ in range(5):self.assertIsNone(p.step(m,threading.Event()))
        self.assertEqual(p.step(m,threading.Event())['name'],'Kunemon');self.assertEqual(p.phase,'candidate')
        m.ptr(m.ctrl+88,0);self.assertIsNone(p.step(m,threading.Event()));self.assertIsNone(p.last)
    def test_copy_team(self):
        m=BattleMemory();k=0x11b00;p=0x1a500;m.write(p,b'DigimonPartida\0');m.write(p+64,b'Dw3.Pelea\0');m.ptr(k+16,p);m.ptr(k+24,p+64)
        for container,arr,obj in [(m.team,0x1d000,0x1d100),(0x1e000,0x1e100,0x1e200)]:
            m.ptr(container,0x11a00);m.write(container+16,struct.pack('<Qii',arr,1,1));m.ptr(arr+24,1);m.ptr(arr+32,obj);m.ptr(obj,k);m.write(obj+16,struct.pack('<iiQ',0,12,m.name))
        m.ptr(m.req+32,0x1e000)
        self.assertTrue(matching_teams(m,m.team,0x1e000));self.assertIsNotNone(combat_sample(m,m.ctrl,m.root,m.klass,allow_copy=True)[0]);self.assertIsNone(combat_sample(m,m.ctrl,m.root,m.klass)[0])
        m.write(0x1e214,struct.pack('<i',13));self.assertFalse(matching_teams(m,m.team,0x1e000));self.assertIsNone(combat_sample(m,m.ctrl,m.root,m.klass,allow_copy=True)[0])
    def test_ambiguity(self):
        m=BattleMemory();m.write(0x1d000,m.read(m.ctrl,0x100));p=ControllerProbe();p.begin(m,m.root,m.klass)
        for _ in range(5):p.step(m,threading.Event())
        self.assertIsNone(p.last);self.assertEqual(p.reason,'ambiguous_controllers')
    def test_class_cache(self):
        m=BattleMemory();p=ControllerProbe();p.begin(m,m.root,m.klass)
        for _ in range(3):p.step(m,threading.Event())
        p.begin(m,m.root,m.klass);self.assertEqual(p.phase,'controller_search');self.assertEqual(len(p.classes),1)
    def test_cancel(self):
        m=BattleMemory();p=ControllerProbe();p.begin(m,m.root,m.klass);stop=threading.Event();stop.set();p.step(m,stop);self.assertEqual(p.reason,'battle_anchor_lost')
