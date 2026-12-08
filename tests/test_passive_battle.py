import struct,threading,tempfile,unittest,time
from pathlib import Path
from unittest.mock import patch
from companion.battle import ControllerProbe
from companion.battle_cache import BattleCache
from companion.battle_observer import BattleObserver,COUNTER_OFFSET
from companion import live
from test_battle import BattleMemory
from test_live import Memory

class ObserverTests(unittest.TestCase):
    def setUp(self):
        self.m=Memory();self.base=(self.m.root,self.m.klass);self.o=BattleObserver()
    def set_counter(self,n,root=None):
        self.m.write((root or self.m.field_root)+COUNTER_OFFSET,struct.pack('<i',n))
    def sample(self):return self.o.sample(self.m,self.base,self.m.field_root)
    def test_baseline_and_increment(self):
        self.set_counter(12);self.assertFalse(self.sample());self.assertEqual(self.o.state,'baseline')
        self.assertFalse(self.sample());self.set_counter(13);self.assertTrue(self.sample());self.assertFalse(self.sample());self.assertEqual(self.o.hints,1)
    def test_reset_and_large_jump(self):
        self.set_counter(12);self.sample();self.set_counter(0);self.assertFalse(self.sample());self.set_counter(9999);self.assertFalse(self.sample());self.assertEqual(self.o.resets,2)
    def test_unreadable_or_wrong_save(self):
        self.sample();self.m.ptr(self.m.field_root+0x50,0);self.set_counter(1);self.assertFalse(self.sample());self.assertEqual(self.o.state,'unknown');self.m.ptr(self.m.field_root+0x50,self.m.root);self.assertFalse(self.sample());self.assertEqual(self.o.state,'baseline')
    def test_unstable_read(self):
        self.sample();with_read=live.i32
        def read(m,a):
            if a==self.m.field_root+COUNTER_OFFSET:return next(values)
            return with_read(m,a)
        values=iter([1,2])
        with patch.object(live,'i32',side_effect=read):self.assertFalse(self.sample())
        self.assertEqual(self.o.state,'unknown')
    def test_diagnostics_no_pointer_or_counter(self):
        self.set_counter(987654);self.sample();self.assertNotIn('987654',str(self.o.status()));self.assertFalse(self.o.status()['battle_observer_verified'])

class PassiveTests(unittest.TestCase):
    def setUp(self):
        self.m=BattleMemory();self.base=(self.m.root,self.m.klass);self.stop=threading.Event()
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.m.process_token=lambda:1234;self.m.module_range=lambda:(0x1e000,0x1000);self.m.ptr(0x1e010,0x11600)
        self.cache=BattleCache(self.tmp.name,'build',17)
    def step(self,p,n=1):
        for _ in range(n):p.step(self.m,self.stop)
    def test_cold_start_no_scan(self):
        p=ControllerProbe(self.cache,passive=True)
        with patch.object(self.m,'regions',side_effect=AssertionError('unexpected global scan')):
            p.prepare(self.m,*self.base);self.step(p,5)
        self.assertEqual(p.phase,'idle');self.assertEqual(p.scan_starts,0);self.assertIsNone(p.last);self.assertGreater(p.retry_at,time.monotonic())
    def test_hint_wakes_without_claiming_battle(self):
        p=ControllerProbe(self.cache,passive=True);p.prepare(self.m,*self.base);p.request_hint();self.assertIsNone(p.last);self.step(p)
        self.assertEqual(p.search_trigger,'observer_hint');self.assertEqual(p.scan_starts,1);self.assertIsNone(p.last)
        self.step(p,7);self.assertEqual(p.last['name'],'Kunemon')
    def test_fallback_delayed_then_starts(self):
        p=ControllerProbe(self.cache,passive=True);p.prepare(self.m,*self.base);p.retry_at=0;self.step(p);self.assertEqual(p.search_trigger,'safety_fallback');self.assertEqual(p.scan_starts,1)
    def test_session_no_scan_after_restart(self):
        self.cache.save(self.m,self.base,{0x11600},{self.m.ctrl});p=ControllerProbe(self.cache,passive=True);p.prepare(self.m,*self.base);self.step(p,3)
        self.assertEqual(p.last['name'],'Kunemon');self.assertEqual(p.scan_starts,0);self.assertTrue(p.session_reused)
    def test_hint_with_known_controller_avoids_scan(self):
        self.cache.save(self.m,self.base,{0x11600},{self.m.ctrl});p=ControllerProbe(self.cache,passive=True);p.prepare(self.m,*self.base);p.request_hint();self.step(p,3)
        self.assertEqual(p.scan_starts,0);self.assertIsNone(p.hint_due);self.assertEqual(p.last['name'],'Kunemon')
    def test_hint_with_ended_controller_escalates(self):
        self.cache.save(self.m,self.base,{0x11600},{self.m.ctrl});p=ControllerProbe(self.cache,passive=True);p.prepare(self.m,*self.base);self.m.ptr(self.m.ctrl+88,0);p.request_hint();self.step(p);self.assertEqual(p.scan_starts,0);p.hint_due=0;self.step(p);self.assertEqual(p.search_trigger,'observer_hint');self.assertEqual(p.scan_starts,1);self.assertIsNone(p.last)
    def test_hint_finds_new_controller_outside_small_window(self):
        self.cache.save(self.m,self.base,{0x11600},{self.m.ctrl})
        p=ControllerProbe(self.cache,passive=True);p.prepare(self.m,*self.base)
        self.m.data.extend(bytes(2*1024**2));new=self.m.ctrl+1024**2
        self.m.write(new,self.m.read(self.m.ctrl,0x100));self.m.ptr(self.m.ctrl+88,0)
        p.retry_at=0;p.request_hint();self.step(p,3)
        self.assertEqual(p.last['name'],'Kunemon');self.assertEqual(p.scan_starts,0)
        self.assertEqual(p.target_scope,'expanded');self.assertEqual(p.target_wide_runs,1)
        self.assertIn(new,p.controllers);self.assertLessEqual(p.target_wide_bytes,64*1024**2)
        self.assertIsNotNone(p.hint_to_candidate_seconds)
    def test_expanded_partial_result_not_published(self):
        self.cache.save(self.m,self.base,{0x11600},{self.m.ctrl})
        p=ControllerProbe(self.cache,passive=True);p.prepare(self.m,*self.base)
        self.m.ptr(self.m.ctrl+88,0);p.request_hint();p.retry_at=0
        with patch('companion.battle_cache.nearby',return_value=({0x1d000},1024,False)) as search:
            self.step(p);self.assertEqual(search.call_args.kwargs['radius'],8*1024**2)
        self.assertFalse(p.target_complete);self.assertIsNone(p.last);self.assertEqual(p.scan_starts,0)
        self.assertNotIn(0x1d000,p.controllers)
        p.hint_due=0;self.step(p);self.assertEqual(p.scan_starts,1)
    def test_idle_uses_small_window_only(self):
        self.cache.save(self.m,self.base,{0x11600},{self.m.ctrl})
        p=ControllerProbe(self.cache,passive=True);p.prepare(self.m,*self.base)
        self.m.ptr(self.m.ctrl+88,0)
        with patch('companion.battle_cache.nearby',return_value=(set(),1024,True)) as search:
            self.step(p);self.assertEqual(search.call_args.kwargs,{})
        self.assertEqual(p.target_scope,'nearby');self.assertEqual(p.target_wide_runs,0)
    def test_manual_immediate_even_with_cache(self):
        self.cache.save(self.m,self.base,{0x11600},{self.m.ctrl});p=ControllerProbe(self.cache,passive=True);p.begin(self.m,*self.base,trigger='manual');self.assertEqual(p.phase,'controller_search');self.assertEqual(p.search_trigger,'manual');self.assertEqual(p.scan_starts,1)
    def test_profile_only_no_scan(self):
        from companion.core import atomic_json
        atomic_json(self.cache.profile,dict(schema=1,build='build',slots=[16]));p=ControllerProbe(self.cache,passive=True);p.prepare(self.m,*self.base);self.assertTrue(p.profile_reused);self.assertEqual(p.phase,'idle');p.request_hint();self.step(p);self.assertEqual(p.full_passes,1);self.assertEqual(p.scan_starts,1)
    def test_no_hint_after_anchor_loss(self):
        p=ControllerProbe(self.cache,passive=True);p.prepare(self.m,*self.base);p.request_hint();self.m.ptr(self.m.root,0);self.step(p);self.assertEqual(p.scan_starts,0);self.assertIsNone(p.last)
    def test_worker_actual_passive_start_and_hint(self):
        with tempfile.TemporaryDirectory() as d:
            game=Path(d);(game/'PranexWorld-DW3.exe').write_bytes(b'test');fp,_=live.build_fingerprint(game);m=Memory();received=[]
            def emit(s):
                if s.get('state')=='live_candidate':
                    received.append(s)
                    if len(received)==1:m.write(m.field_root+COUNTER_OFFSET,struct.pack('<i',1))
                    if len(received)==2:m.active=False
            live.LiveWorker(1,game,{'0x200'},fp,emit,backend=lambda *_:m).run()
            self.assertEqual(len(received),2);self.assertEqual(received[0]['battle_scan_starts'],0);self.assertEqual(received[0]['battle_state'],'idle');self.assertEqual(received[1]['battle_search_trigger'],'observer_hint');self.assertEqual(received[1]['battle_observer_hints'],1);self.assertFalse(received[1].get('battle_enemy'))
