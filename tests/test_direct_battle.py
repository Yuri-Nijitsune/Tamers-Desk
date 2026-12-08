import threading
import unittest
from companion.battle import ControllerProbe,combat_sample
from companion.direct_battle import DirectEvidence,CONTROLLER
from test_battle import BattleMemory

class DirectEvidenceTests(unittest.TestCase):
    def setUp(self):
        self.m=BattleMemory();self.base=(self.m.root,self.m.klass);self.klass=0x11600
        self.d=DirectEvidence();self.value=combat_sample(self.m,self.m.ctrl,*self.base,allow_copy=True)[0]
    def poll(self):
        self.d.poll(self.m,self.base,self.m.field_root,{self.klass},force=True)
        return self.d.latest
    def test_typed_root_and_no_exported_addresses(self):
        self.m.ptr(self.m.field_root+0x188,self.m.ctrl)
        self.d.new_hint(0);shape=self.poll()
        self.assertEqual(shape['root_links']['_resultadoPelea'],CONTROLLER)
        self.assertEqual(shape['validated_controller_count'],1)
        self.d.confirm(self.m,self.base,self.m.ctrl,self.value);shape=self.poll()
        self.assertTrue(shape['comparison']['direct_validated_before_reference'])
        self.assertTrue(shape['reference_controller_matches'])
        self.assertNotIn(str(self.m.ctrl),str(self.d.status()))
        self.assertNotIn(hex(self.m.ctrl),str(self.d.status()))
        self.assertNotIn('Kunemon',str(self.d.status()))
    def test_learn_reference_and_find_new_object(self):
        storage=0x1e000;self.m.ptr(self.klass+0xb0,storage);self.m.ptr(storage,self.m.ctrl)
        self.d.confirm(self.m,self.base,self.m.ctrl,self.value);shape=self.poll()
        self.assertIn({'class_offset':'0xb0','indirect':True,'expected':CONTROLLER,'type':CONTROLLER},shape['class_reference_hypotheses'])
        new=0x1d000;self.m.write(new,self.m.read(self.m.ctrl,0x100));self.m.ptr(storage,new)
        self.m.ptr(self.m.ctrl+0xe0,self.m.name)
        self.d.new_hint(0);shape=self.poll()
        self.assertEqual(shape['validated_controller_count'],1)
        self.assertFalse(shape['reference_controller_matches'])
        self.d.confirm(self.m,self.base,new,self.value);shape=self.poll()
        self.assertTrue(shape['comparison']['direct_validated_before_reference'])
        self.m.ptr(storage,0);self.assertEqual(self.poll()['validated_controller_count'],0)
    def test_completed_and_foreign_not_validated(self):
        self.m.ptr(self.m.field_root+0x188,self.m.ctrl);self.m.ptr(self.m.ctrl+0xe0,self.m.name)
        self.assertEqual(self.poll()['validated_controller_count'],0)
        self.m.ptr(self.m.ctrl+0xe0,0);self.m.ptr(self.m.req+32,0x1e000)
        self.assertEqual(self.poll()['validated_controller_count'],0)
    def test_director_actor_link(self):
        k=0x11d00;p=0x1ad00;actor=0x1d800
        self.m.write(p,b'DirectorActor\0');self.m.write(p+64,b'Dw3.PeleaVisual\0');self.m.ptr(k+16,p);self.m.ptr(k+24,p+64)
        self.m.ptr(actor,k);self.m.ptr(actor+16,self.m.enemy);self.m.ptr(0x1cc00+0x40,actor)
        self.d.confirm(self.m,self.base,self.m.ctrl,self.value)
        self.assertTrue(self.poll()['comparison']['luchador_matches_active_slot'])
        self.m.ptr(actor+16,0);self.d.confirm(self.m,self.base,self.m.ctrl,self.value)
        self.assertFalse(self.poll()['comparison']['luchador_matches_active_slot'])
    def test_invalid_root_not_followed(self):
        self.m.ptr(self.m.field_root+0x188,self.m.ctrl);self.m.ptr(self.m.field_root+0x50,0)
        self.assertEqual(self.poll()['root_links'],{})
        self.assertEqual(self.d.latest['validated_controller_count'],0)
    def test_observer_does_not_publish_candidate(self):
        p=ControllerProbe(passive=True);p.prepare(self.m,*self.base);p.map_root=self.m.field_root
        self.m.ptr(self.m.field_root+0x188,self.m.ctrl)
        self.assertIsNone(p.step(self.m,threading.Event()))
        self.assertEqual(p.status()['battle_direct_evidence']['validated_controller_count'],1)
        self.assertIsNone(p.last);self.assertEqual(p.phase,'idle');self.assertEqual(p.scan_starts,0)
    def test_bounded_history_and_poll(self):
        self.poll();first=self.d.samples;self.d.poll(self.m,self.base,self.m.field_root,{self.klass})
        self.assertEqual(self.d.samples,first)
        for i in range(30):
            self.m.ptr(self.m.field_root+0x188,self.m.ctrl if i%2 else 0);self.poll()
        self.assertLessEqual(len(self.d.history),24)
