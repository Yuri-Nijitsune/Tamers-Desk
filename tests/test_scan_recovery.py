import threading
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from companion import live
from test_live import Memory

class ChangingMemory(Memory):
    def __init__(self):
        super().__init__();self.hole=0x1a000;self.hole_size=4096;self.protection='gone';self.transient=0
    def read(self,addr,n):
        if self.transient:
            self.transient-=1;return b''
        if addr<self.hole+self.hole_size and self.hole<addr+n:return b''
        return super().read(addr,n)
    def query_region(self,addr,writable=False):
        if self.hole<=addr<self.hole+self.hole_size:
            if self.protection=='unknown':return None
            return self.hole,self.hole_size,self.protection=='readable'
        return self.base,len(self.data),True

class RecoveryTests(unittest.TestCase):
    def test_transient_read_retry(self):
        m=ChangingMemory();m.hole=0x30000;m.transient=1;summary=[]
        found=live.scan(m,[b'EstadoPartida\0'],threading.Event(),report=lambda **k:summary.append(k))
        self.assertIn(0x19000,found);self.assertEqual(summary[-1]['retries'],1);self.assertTrue(summary[-1]['complete'])
    def test_confirmed_hole_does_not_restart_search(self):
        m=ChangingMemory();events=[];root=live.discover(m,{'0x200'},threading.Event(),lambda **k:events.append(k))
        self.assertEqual(root,(m.root,m.klass));summaries=[x for x in events if x.get('scan_summary')];self.assertEqual(len(summaries),3)
        self.assertTrue(all(x['complete'] and x['skipped_bytes']==4096 and x['split_reads']>0 for x in summaries))
    def test_readable_page_failure_is_not_ignored(self):
        m=ChangingMemory();m.protection='readable';summary=[]
        with self.assertRaisesRegex(live.ReaderError,'scan_readable_page_failed'):
            live.scan(m,[b'EstadoPartida\0'],threading.Event(),report=lambda **k:summary.append(k))
        self.assertFalse(summary[-1]['complete']);self.assertEqual(summary[-1]['skipped_bytes'],0)
    def test_unknown_region_not_silently_skipped(self):
        m=ChangingMemory();m.protection='unknown'
        with self.assertRaisesRegex(live.ReaderError,'scan_region_unconfirmed'):
            live.scan(m,[b'EstadoPartida\0'],threading.Event())
    def test_no_match_across_missing_page(self):
        m=ChangingMemory();m.write(m.hole-2,b'AB');m.write(m.hole+m.hole_size,b'CD')
        self.assertNotIn(m.hole-2,live.scan(m,[b'ABCD'],threading.Event()))
    def test_real_cross_chunk_match(self):
        m=Memory();m.write(m.base+4094,b'ABCD')
        with patch.object(live,'CHUNK',4096):
            self.assertIn(m.base+4094,live.scan(m,[b'ABCD'],threading.Event()))
    def test_class_cache_reused_after_object_scan_failure(self):
        m=Memory();cache={};events=[];original=live.scan;calls=[]
        def scan(*args,**kwargs):
            calls.append(1)
            if len(calls)==3:raise live.ReaderError('scan_readable_page_failed')
            return original(*args,**kwargs)
        with patch.object(live,'scan',side_effect=scan):
            with self.assertRaises(live.ReaderError):live.discover(m,{'0x200'},threading.Event(),lambda **k:events.append(k),cache)
            self.assertEqual(live.discover(m,{'0x200'},threading.Event(),lambda **k:events.append(k),cache),(m.root,m.klass))
        self.assertEqual(len(calls),4);self.assertTrue(any(x.get('class_cache_reused') for x in events))
    def test_ambiguity_after_gap_still_rejected(self):
        m=ChangingMemory();m.duplicate_binding()
        with self.assertRaisesRegex(live.ReaderError,'ambiguous_objects'):live.discover(m,{'0x200'},threading.Event())
    def test_short_invalid_map_does_not_rescan(self):
        with tempfile.TemporaryDirectory() as d:
            game=Path(d);(game/'PranexWorld-DW3.exe').write_bytes(b'test');fp,_=live.build_fingerprint(game);m=Memory();events=[]
            def emit(s):
                events.append(s)
                if s.get('map_id')=='0x200':m.set_stage('0x999')
                if s.get('reason')=='map_chain_wait':m.set_stage('0x21b')
                if s.get('map_id')=='0x21b':m.active=False
            w=live.LiveWorker(1,game,{'0x200','0x21b'},fp,emit,backend=lambda *_:m);w.run()
            self.assertEqual([x['map_id'] for x in events if 'map_id' in x],['0x200','0x21b']);self.assertEqual(sum(x.get('phase')=='class_names' and not x.get('scan_summary') and not x.get('scan_progress') for x in events),1)
            self.assertTrue(any(x.get('reason')=='map_chain_wait' for x in events))
    def test_process_exit_cancels_scan(self):
        m=Memory();m.active=False
        with self.assertRaisesRegex(live.ReaderError,'game_exited'):live.scan(m,[b'anything'],threading.Event())
    def test_gap_budget(self):
        m=ChangingMemory()
        with patch.object(live,'MAX_SKIPPED',1024):
            with self.assertRaisesRegex(live.ReaderError,'scan_gap_budget_exceeded'):live.scan(m,[b'anything'],threading.Event())
