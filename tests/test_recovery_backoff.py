import unittest,threading,tempfile
from pathlib import Path
from unittest.mock import patch
from companion import live
from test_live import Memory
class RecoveryBackoff(unittest.TestCase):
    def test_cached_root_relinks_new_save(self):
        m=Memory();cache={};live.discover(m,{'0x200'},threading.Event(),cache=cache)
        new=0x1b000;m.write(new,m.read(m.root,0x100));m.ptr(m.field_root+0x50,new)
        live.refresh_cached_rows(m,cache)
        self.assertEqual(live.select_binding(m,{'0x200'},cache),(new,m.klass))
    def test_ambiguity_still_rejected(self):
        m=Memory();cache={};live.discover(m,{'0x200'},threading.Event(),cache=cache);m.duplicate_binding();cache['field_roots'].append(0x1c000)
        live.refresh_cached_rows(m,cache)
        with self.assertRaisesRegex(live.ReaderError,'ambiguous_objects'):live.select_binding(m,{'0x200'},cache)
    def test_cooldown_bounded(self):self.assertEqual([live.recovery_delay(i) for i in range(1,7)],[10,20,40,60,60,60])
    def test_recover_without_second_full_scan(self):
        with tempfile.TemporaryDirectory() as td:
            game=Path(td);(game/'PranexWorld-DW3.exe').write_bytes(b'test');fp,_=live.build_fingerprint(game);m=Memory();m.set_stage('0x999');events=[]
            def emit(row):
                events.append(row)
                if row.get('recovery_scope')=='scan_backoff':m.set_stage('0x200')
                if row.get('map_id')=='0x200':m.active=False
            with patch.object(live,'discover',wraps=live.discover) as find:
                live.LiveWorker(1,game,{'0x200'},fp,emit,backend=lambda *_:m,battle_enabled=False).run();self.assertEqual(find.call_count,1)
            self.assertTrue(any(x.get('reason')=='cached_binding_recovered' for x in events))
