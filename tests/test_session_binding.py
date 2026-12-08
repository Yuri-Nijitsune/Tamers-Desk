import json, tempfile, threading, unittest
from pathlib import Path
from unittest.mock import patch
from companion import live,core
from test_live import Memory

class BindingTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.p=Path(self.tmp.name)/'binding.json';self.m=Memory();self.m.process_token=lambda:1234
        self.known={'0x200','0x21b'};self.cache={};self.root=live.discover(self.m,self.known,threading.Event(),cache=self.cache)
    def save(self):return live.save_session_binding(self.m,self.p,17,'build',self.cache,self.root)
    def load(self,pid=17,build='build'):return live.load_session_binding(self.m,self.p,pid,build,self.known)
    def test_same_process_cache(self):
        self.assertTrue(self.save());self.m.set_stage('0x21b');self.assertEqual(live.select_binding(self.m,self.known,self.load()),self.root)
        self.assertNotIn('party',json.loads(self.p.read_text()))
    def test_pid_creation_build(self):
        self.save();self.assertEqual(self.load(18),{});self.assertEqual(self.load(build='other'),{});self.m.process_token=lambda:1235;self.assertEqual(self.load(),{})
    def test_invalid_cached_binding(self):
        self.save();self.m.ptr(self.m.field_root+0x50,0);self.assertEqual(self.load(),{})
    def test_ambiguous_cached_roots(self):
        self.cache['field_roots'].append(0x1c000);self.save();self.m.duplicate_binding();self.assertEqual(self.load(),{})
    def test_corruption_and_no_token(self):
        self.p.write_text('{');self.assertEqual(self.load(),{});self.m.process_token=lambda:None;self.assertFalse(self.save())
    def test_partial_root_profile(self):
        cache={'field_classes':{self.m.field_klass}};events=[]
        self.assertEqual(live.discover(self.m,self.known,threading.Event(),lambda **e:events.append(e),cache),self.root)
        self.assertTrue(any(e.get('partial_profile') for e in events));self.assertFalse(any(e.get('phase')=='class_names' for e in events))
    def test_relative_offsets_preserved(self):
        m=self.m;m.module_range=lambda:(0x1e000,0x1000);m.ptr(0x1e010,m.klass);m.ptr(0x1e018,m.field_klass)
        core.atomic_json(self.p,{'schema':1,'build':'build','slots':{'classes':[32],'field_classes':[40]}})
        self.assertTrue(live.learn_class_slots(m,self.p,'build',m.klass,m.field_klass,threading.Event()));self.assertEqual(json.loads(self.p.read_text())['slots'],{'classes':[16,32],'field_classes':[24,40]})
    def test_worker_reuses_session_without_scan(self):
        game=Path(self.tmp.name)/'game';game.mkdir();(game/'PranexWorld-DW3.exe').write_bytes(b'exe');build,_=live.build_fingerprint(game)
        profile=Path(self.tmp.name)/'reader_class_slots.json';session=profile.with_name('reader_session_binding.json');live.save_session_binding(self.m,session,17,build,self.cache,self.root)
        events=[]
        def emit(s):
            events.append(s)
            if s.get('map_id'):self.m.active=False
        with patch.object(live,'discover',side_effect=AssertionError('unexpected full scan')):
            live.LiveWorker(17,game,self.known,build,emit,backend=lambda *_:self.m,profile_path=profile).run()
        self.assertTrue(any(s.get('session_binding_reused') for s in events));self.assertTrue(any(s.get('map_id')=='0x200' for s in events));self.assertEqual(sum(s.get('reason')=='stable_samples' for s in events),2)
