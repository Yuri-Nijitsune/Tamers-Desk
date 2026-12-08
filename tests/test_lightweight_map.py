import struct,threading,tempfile,unittest
from pathlib import Path
from unittest.mock import patch
from companion import live
from test_live import Memory

class AnchoredMapTests(unittest.TestCase):
    def test_inactive_save_does_not_make_active_ambiguous(self):
        m=Memory();m.write(0x1b000,m.read(m.root,0x100))
        self.assertEqual(live.discover(m,{'0x200'},threading.Event()),(m.root,m.klass))
    def test_saved_stage_alone_insufficient(self):
        m=Memory();m.ptr(m.field_root+0x50,0x1b000)
        self.assertEqual(live.read_stage(m,m.root,m.klass,{'0x200'}),'0x200')
        with self.assertRaisesRegex(live.ReaderError,'no_valid_object'):live.discover(m,{'0x200'},threading.Event())
    def test_field_id_mismatch(self):
        m=Memory();s=0x1b000;m.ptr(s,0x11200);m.write(s+0x10,struct.pack('<i',5)+'0x21B'.encode('utf-16-le'));m.ptr(m.field_root+0x28,s)
        self.assertIsNone(live.active_binding(m,m.root,m.klass,[m.field_root],{'0x200','0x21b'}))
    def test_original_class_self_links_required(self):
        m=Memory();m.ptr(m.klass+0x48,0)
        with self.assertRaisesRegex(live.ReaderError,'class_layout_unconfirmed'):live.discover(m,{'0x200'},threading.Event())
    def test_no_coordinates_read(self):
        m=Memory();original=m.read
        def read(a,n):
            if a>=m.actor+0x2c and a<m.actor+0x50:raise AssertionError('coordinate access')
            return original(a,n)
        m.read=read
        self.assertEqual(live.active_binding(m,m.root,m.klass,[m.field_root],{'0x200'}),('0x200',m.field_root))
    def test_wrong_actor_rejected(self):
        m=Memory();m.write(m.actor+0x28,struct.pack('<i',3))
        self.assertIsNone(live.active_binding(m,m.root,m.klass,[m.field_root],{'0x200'}))
    def test_duplicate_field_root_rejected(self):
        m=Memory();m.write(0x1b000,m.read(m.field_root,0x100))
        self.assertIsNone(live.active_binding(m,m.root,m.klass,[m.field_root,0x1b000],{'0x200'}))
    def test_targeted_recovery(self):
        m=Memory();cache={};live.discover(m,{'0x200','0x21b'},threading.Event(),cache=cache)
        old=m.field_root;new=0x1b000;m.write(new,m.read(old,0x100));m.ptr(old+0x50,0);m.set_stage('0x21B')
        self.assertIsNone(live.active_binding(m,m.root,m.klass,cache['field_roots'],{'0x200','0x21b'}))
        roots=live.nearby_roots(m,m.root,old,threading.Event());self.assertEqual(roots,[new])
        self.assertEqual(live.active_binding(m,m.root,m.klass,roots,{'0x200','0x21b'}),('0x21b',new))
    def test_unknown_assembly_refused_before_open(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d);(p/'PranexWorld-DW3.exe').write_bytes(b'test');(p/'GameAssembly.dll').write_bytes(b'unknown')
            build,_=live.build_fingerprint(p);events=[]
            with patch.object(live,'WindowsMemory') as backend:
                live.LiveWorker(1,p,{'0x200'},build,events.append,backend=backend).run();backend.assert_not_called()
            self.assertEqual(events[-1]['reason'],'unsupported_assembly');self.assertIn('assembly_sha256',events[-1])

    def test_multiple_field_roots_not_hidden_by_other_save(self):
        m=Memory();m.duplicate_binding();m.write(0x1d000,m.read(m.field_root,0x100))
        with self.assertRaisesRegex(live.ReaderError,'ambiguous_objects'):
            live.discover(m,{'0x200'},threading.Event())
