import json, tempfile, threading, unittest
from pathlib import Path
from unittest.mock import patch
from companion.battle import ControllerProbe
from companion.battle_cache import BattleCache,nearby
from test_battle import BattleMemory

class FastBattleTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.m=BattleMemory();self.m.process_token=lambda:1234
        self.m.module_range=lambda:(0x1e000,0x1000)
        self.m.ptr(0x1e010,0x11600)
        self.c=BattleCache(self.tmp.name,'build',17);self.base=(self.m.root,self.m.klass)
        self.stop=threading.Event()
    def step(self,p,n=1):
        for _ in range(n):p.step(self.m,self.stop)
    def start(self):
        p=ControllerProbe(self.c);p.begin(self.m,*self.base);self.step(p,8);return p
    def test_learn_relative_and_restart(self):
        p=self.start();self.assertIsNotNone(p.last);self.assertTrue(p.profile_saved);self.assertTrue(p.session_saved)
        self.assertEqual(json.loads(self.c.profile.read_text())['slots'],[16])
        p=ControllerProbe(BattleCache(self.tmp.name,'build',17));p.begin(self.m,*self.base)
        self.assertTrue(p.session_reused);self.assertTrue(p.profile_reused);self.assertEqual(p.phase,'stabilizing')
        self.step(p,2);self.assertIsNone(p.last);self.step(p);self.assertEqual(p.last['name'],'Kunemon');self.assertEqual(p.full_passes,0)
        self.assertIsNotNone(p.validation_seconds);self.assertNotIn(str(self.m.ctrl),json.dumps(p.status()))
    def test_new_process_profile_only_and_relocation(self):
        self.start();self.m.process_token=lambda:1235;self.m.module_range=lambda:(0x1f000,0x1000);self.m.ptr(0x1f010,0x11600)
        p=ControllerProbe(BattleCache(self.tmp.name,'build',17));p.begin(self.m,*self.base)
        self.assertTrue(p.profile_reused);self.assertFalse(p.session_reused);self.assertEqual(p.phase,'controller_search')
        p=ControllerProbe(BattleCache(self.tmp.name,'other',17));p.begin(self.m,*self.base);self.assertEqual(p.phase,'class_name_search')
    def test_pid_and_save_anchor_validation(self):
        self.start()
        for pid,base in [(18,self.base),(17,(0x1d000,self.m.klass))]:
            _,objs,_,session=BattleCache(self.tmp.name,'build',pid).load(self.m,base)
            self.assertFalse(session);self.assertFalse(objs)
    def test_corrupt_invalid_and_untyped(self):
        self.start();self.m.ptr(self.m.ctrl,0)
        self.assertFalse(self.c.load(self.m,self.base)[1])
        self.c.profile.write_text('[]');self.c.session.write_text('{');self.assertEqual(self.c.load(self.m,self.base),(set(),set(),False,False))
    def test_nearby_new_controller(self):
        p=self.start();old=self.m.ctrl;new=0x1d000
        self.m.write(new,self.m.read(old,0x100));self.m.ptr(old+0x58,0);p.target_at=0
        self.step(p,3);self.assertEqual(p.last['name'],'Kunemon');self.assertEqual(p.source,'targeted');self.assertIn(new,p.controllers);self.assertEqual(p.full_passes,1)
        self.assertGreater(p.target_hits,0);self.assertLessEqual(p.target_bytes,4*1024**2)
    def test_target_failure_never_publishes(self):
        p=self.start();self.m.ptr(self.m.ctrl+88,0);p.target_at=0
        with patch('companion.battle_cache.nearby',return_value=({0x1d000},1024,False)):
            self.step(p)
        self.assertFalse(p.target_complete);self.assertNotIn(0x1d000,p.controllers);self.assertIsNone(p.last)
    def test_long_battle_no_timeout(self):
        p=self.start();p.candidate_since-=600;p.first_observed-=600
        self.step(p);self.assertIsNotNone(p.last);self.assertEqual(p.phase,'candidate')
    def test_known_controller_during_fallback(self):
        p=self.start();self.m.ptr(self.m.ctrl+88,0);self.step(p);self.assertIsNone(p.last)
        p.begin(self.m,*self.base);self.m.ptr(self.m.ctrl+88,self.m.state)
        self.step(p,3);self.assertEqual(p.source,'known_monitor');self.assertEqual(p.last['name'],'Kunemon')
    def test_ambiguity_known_cache(self):
        self.start();self.m.write(0x1d000,self.m.read(self.m.ctrl,0x100));self.c.save(self.m,self.base,{0x11600},{self.m.ctrl,0x1d000})
        p=ControllerProbe(BattleCache(self.tmp.name,'build',17));p.begin(self.m,*self.base);self.step(p,5)
        self.assertIsNone(p.last);self.assertEqual(p.reason,'ambiguous_controllers')
    def test_partial_new_objects_do_not_interrupt_scan(self):
        p=self.start();p.begin(self.m,*self.base)
        p.controllers.add(0x1d000)
        self.assertFalse(p.watch_during_scan(self.m));self.assertIsNone(p.last);self.assertFalse(p.scan_complete)
    def test_session_requires_three_samples_after_anchor_gap(self):
        self.start();p=ControllerProbe(BattleCache(self.tmp.name,'build',17));p.begin(self.m,*self.base)
        self.step(p,3);self.assertIsNotNone(p.last)
        self.m.ptr(self.m.root,0);self.step(p);self.assertIsNone(p.last)
        self.m.ptr(self.m.root,self.m.klass);self.step(p,2);self.assertIsNone(p.last);self.step(p);self.assertIsNotNone(p.last)
    def test_target_cancel(self):
        self.stop.set();hits,_,ok=nearby(self.m,{0x11600},{self.m.ctrl},self.stop);self.assertFalse(ok);self.assertFalse(hits)
