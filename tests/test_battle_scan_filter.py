import threading, unittest
from unittest.mock import patch
from companion.battle import ControllerProbe,controller_links
from test_battle import BattleMemory

class BattleScanFilterTests(unittest.TestCase):
    def run_passes(self,p,m,n=3):
        for _ in range(n):p.step(m,threading.Event())

    def test_many_raw_references_do_not_abort(self):
        m=BattleMemory()
        for i in range(250):m.ptr(0x10000+i*8,0x11600)
        p=ControllerProbe();p.begin(m,m.root,m.klass)
        self.run_passes(p,m)
        self.assertTrue(p.scan_complete)
        self.assertGreaterEqual(p.references,251)
        self.assertGreaterEqual(p.prefilter['no_typed_links'],250)
        self.assertEqual(p.controllers,{m.ctrl})
        self.run_passes(p,m)
        self.assertEqual(p.last['name'],'Kunemon')

    def test_incomplete_candidates_are_never_observed(self):
        m=BattleMemory();m.write(0x1d000,m.read(m.ctrl,0x100))
        p=ControllerProbe();p.begin(m,m.root,m.klass)
        with patch('companion.battle.MAX_HITS',1):
            self.run_passes(p,m)
        self.assertEqual(p.reason,'battle_candidate_limit')
        self.assertFalse(p.scan_complete)
        self.assertEqual(len(p.controllers),2)
        m.ptr(0x1d000,0)
        self.run_passes(p,m,5)
        self.assertIsNone(p.last)
        self.assertEqual(p.phase,'unavailable')

    def test_class_discovery_survives_temporary_anchor_loss(self):
        m=BattleMemory();p=ControllerProbe();p.begin(m,m.root,m.klass)
        p.step(m,threading.Event());self.assertEqual(p.phase,'class_reference_search')
        m.ptr(m.root,0);p.step(m,threading.Event())
        self.assertTrue(p.anchor_wait);self.assertEqual(p.phase,'controller_search');self.assertEqual(len(p.classes),1)
        p.step(m,threading.Event());self.assertTrue(p.scan_complete)
        self.run_passes(p,m);self.assertIsNone(p.last)
        m.ptr(m.root,m.klass);self.run_passes(p,m)
        self.assertFalse(p.anchor_wait);self.assertEqual(p.last['name'],'Kunemon')

    def test_typed_partial_links_diagnosed_but_not_displayed(self):
        m=BattleMemory();m.ptr(m.ctrl+32,0);self.assertEqual(controller_links(m,m.ctrl),'state_only')
        p=ControllerProbe();p.begin(m,m.root,m.klass);self.run_passes(p,m,6)
        self.assertEqual(p.prefilter['state_only'],1);self.assertEqual(p.rejections['request_class'],1);self.assertIsNone(p.last)
        m.ptr(m.ctrl+32,m.req);m.ptr(m.ctrl+88,0);self.assertEqual(controller_links(m,m.ctrl),'request_only')
        self.run_passes(p,m);self.assertIsNone(p.last);self.assertEqual(p.rejections['state_class'],1)

    def test_anchor_loss_hides_previous_enemy_and_requires_revalidation(self):
        m=BattleMemory();p=ControllerProbe();p.begin(m,m.root,m.klass);self.run_passes(p,m,6);self.assertIsNotNone(p.last)
        m.ptr(m.root,0);self.assertIsNone(p.step(m,threading.Event()));self.assertIsNone(p.last);self.assertEqual(p.phase,'stabilizing')
        m.ptr(m.root,m.klass);self.run_passes(p,m,2);self.assertIsNone(p.last)
        p.step(m,threading.Event());self.assertIsNotNone(p.last)

    def test_complete_empty_pass(self):
        m=BattleMemory();m.ptr(m.ctrl+32,0);m.ptr(m.ctrl+88,0)
        p=ControllerProbe();p.begin(m,m.root,m.klass);self.run_passes(p,m)
        self.assertTrue(p.scan_complete);self.assertEqual(p.reason,'controller_not_found');self.assertEqual(p.done,p.total);self.assertIsNone(p.last)
