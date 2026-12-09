import json, os, shutil, tempfile, time, threading, unittest
from pathlib import Path
from unittest.mock import patch
from companion import live, core
from test_live import Memory

class StartupIndexTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup)
        self.root=Path(self.tmp.name);self.game=self.root/'game';self.game.mkdir()
        (self.game/'PranexWorld-DW3.exe').write_bytes(b'exe');self.raw=self.game/'data.json';self.raw.write_text('{"a":1}')
        self.db=core.Catalog(self.root/'home');self.db.update(self.game,self.game)
    def update(self,force=False):return self.db.update(self.game,self.game,force_full=force)
    def test_index_hit_without_payload_reads(self):
        with patch.object(Path,'read_bytes',side_effect=AssertionError('payload reread')):
            self.assertEqual(self.update()['cache_mode'],'installation_index')
        idx=core.load_json(self.db.index_path);self.assertEqual(idx['files']['root/data.json']['role'],['raw']);self.assertNotIn(str(self.game),json.dumps(idx))
    def test_changed_files_and_build(self):
        self.raw.write_text('{"a":123}');self.assertEqual(self.update()['modified'],1);self.assertEqual(self.update()['cache_mode'],'installation_index')
        (self.game/'GameAssembly.dll').write_bytes(b'new');self.assertTrue(self.update()['changed']);self.assertEqual(self.update()['cache_mode'],'installation_index')
    def test_new_and_deleted_files(self):
        p=self.game/'new.json';p.write_text('{}');self.assertEqual(self.update()['added'],1);p.unlink();self.assertEqual(self.update()['removed'],1)
    def test_manual_full_and_expiry(self):
        self.assertEqual(self.update(True)['cache_mode'],'full_check')
        idx=core.load_json(self.db.index_path);idx['full_check_epoch']=time.time()-core.FULL_CHECK_SECONDS-1;core.atomic_json(self.db.index_path,idx);self.assertEqual(self.update()['cache_mode'],'full_check')
    def test_corruption_and_fingerprint(self):
        self.db.index_path.write_text('{');self.assertEqual(self.update()['cache_mode'],'full_check')
        idx=core.load_json(self.db.index_path);idx['files']['root/data.json']['sha256']='bad';core.atomic_json(self.db.index_path,idx);self.assertEqual(self.update()['cache_mode'],'full_check')
    def test_installation_change(self):
        dst=self.root/'other';shutil.copytree(self.game,dst);self.assertEqual(self.db.update(dst,dst,force_full=False)['cache_mode'],'full_check')
    def test_migration_missing_index(self):
        self.db.index_path.unlink();self.assertFalse(self.update()['changed']);self.assertTrue(self.db.index_path.exists());self.assertEqual(self.update()['cache_mode'],'installation_index')
    def test_full_check_catches_content_change(self):
        self.raw.write_text('{"a":2}');self.assertEqual(self.update(True)['modified'],1)
    def test_cache_write_failure_keeps_database(self):
        # Change the file size so detection does not depend on timestamp resolution.
        self.raw.write_text('{"a":20}')
        with patch.object(core,'atomic_json',side_effect=PermissionError):r=self.update()
        self.assertTrue(r['changed']);self.assertFalse(r['index_saved']);self.assertEqual(self.update()['cache_mode'],'full_check')

class ReaderStartupTests(unittest.TestCase):
    def test_reuse_name_phase_after_reference_failure(self):
        m=Memory();cache={};events=[];original=live.scan;calls=[]
        def scan(*args,**kw):
            calls.append(1)
            if len(calls)==2:raise live.ReaderError('scan_gap_budget_exceeded')
            return original(*args,**kw)
        with patch.object(live,'scan',side_effect=scan):
            with self.assertRaisesRegex(live.ReaderError,'scan_gap_budget_exceeded'):live.discover(m,{'0x200'},threading.Event(),lambda **e:events.append(e),cache)
            self.assertEqual(live.discover(m,{'0x200'},threading.Event(),lambda **e:events.append(e),cache),(m.root,m.klass))
        self.assertEqual(len(calls),4);self.assertTrue(any(e.get('name_cache_reused') for e in events));self.assertEqual(sum(e.get('phase')=='class_names' and e.get('scan_progress',False) for e in events),1)
    def test_invalid_cached_names_trigger_full_name_scan(self):
        m=Memory();cache={'names':{0x19900},'field_names':{0x19908}};events=[]
        self.assertEqual(live.discover(m,{'0x200'},threading.Event(),lambda **e:events.append(e),cache),(m.root,m.klass));self.assertTrue(any(e.get('phase')=='class_names' for e in events))
    def test_legacy_profile_migration_and_reuse(self):
        with tempfile.TemporaryDirectory() as d:
            game=Path(d)/'game';game.mkdir();(game/'PranexWorld-DW3.exe').write_bytes(b'exe');build,_=live.build_fingerprint(game);p=Path(d)/'reader_class_slots.json';m=Memory();m.module_range=lambda:(0x1e000,0x1000);m.ptr(0x1e010,m.klass);m.ptr(0x1e018,m.field_klass);core.atomic_json(p,{'schema':1,'build':build,'slots':{'classes':[16],'field_classes':[24]}})
            events=[]
            def emit(s):
                events.append(s)
                if s.get('map_id'):m.active=False
            live.LiveWorker(1,game,{'0x200'},build,emit,backend=lambda *_:m,profile_path=p).run()
            self.assertTrue((Path(d)/'reader_profiles'/f'{build}.json').exists());self.assertTrue(p.exists());self.assertTrue(any(s.get('class_slots_reused') for s in events));self.assertFalse(any(s.get('phase') in ('class_names','class_references') for s in events));self.assertTrue(any(s.get('class_slots_saved') for s in events))
