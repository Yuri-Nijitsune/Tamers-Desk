import threading, unittest
from companion import live
from test_live import Memory
from test_scan_recovery import ChangingMemory

class ScanProgressTests(unittest.TestCase):
    def test_exact_total_and_completion(self):
        m=Memory();updates=[];reports=[]
        live.scan(m,[b'EstadoPartida\0'],threading.Event(),detail=lambda **k:updates.append(k),report=lambda **k:reports.append(k))
        self.assertEqual(updates[0]['processed_bytes'],0)
        self.assertEqual(updates[0]['total_bytes'],len(m.data))
        self.assertEqual(reports[-1]['processed_bytes'],len(m.data))
        self.assertTrue(reports[-1]['complete'])
    def test_skipped_bytes_count_as_processed(self):
        m=ChangingMemory();reports=[]
        live.scan(m,[b'EstadoPartida\0'],threading.Event(),report=lambda **k:reports.append(k))
        r=reports[-1];self.assertEqual(r['processed_bytes'],r['total_bytes']);self.assertEqual(r['skipped_bytes'],4096)
    def test_abort_does_not_claim_completion(self):
        m=ChangingMemory();m.protection='readable';reports=[]
        with self.assertRaises(live.ReaderError):live.scan(m,[b'EstadoPartida\0'],threading.Event(),report=lambda **k:reports.append(k))
        self.assertFalse(reports[-1]['complete']);self.assertLess(reports[-1]['processed_bytes'],reports[-1]['total_bytes'])
    def test_each_phase_reports_own_total(self):
        m=Memory();events=[];live.discover(m,{'0x200'},threading.Event(),lambda **e:events.append(e))
        progress=[e for e in events if e.get('scan_progress')]
        self.assertEqual([e['phase'] for e in progress],['class_names','class_references','object_references'])
        self.assertTrue(all(e['processed_bytes']==0 and e['total_bytes']>0 for e in progress))
