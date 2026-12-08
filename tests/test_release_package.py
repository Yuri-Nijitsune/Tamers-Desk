import tempfile
import unittest
import zipfile
from pathlib import Path
from build_windows import package

class ReleasePackage(unittest.TestCase):
    def test_only_fresh_dist(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td);d=p/'dist';(d/'_internal').mkdir(parents=True)
            (d/'TamersDesk.exe').write_bytes(b'test executable')
            (d/'_internal'/'runtime.dll').write_bytes(b'test runtime')
            (p/'user.sqlite3').write_bytes(b'private')
            package(d,p/'release.zip')
            with zipfile.ZipFile(p/'release.zip') as z:
                self.assertIsNone(z.testzip())
                self.assertEqual(set(z.namelist()),{'TamersDesk/TamersDesk.exe','TamersDesk/_internal/runtime.dll','TamersDesk/QUICKSTART.txt','TamersDesk/BETA_NOTES.md'})
    def test_incomplete_build_rejected(self):
        with tempfile.TemporaryDirectory() as td:
            p=Path(td);(p/'TamersDesk.exe').touch()
            with self.assertRaises(ValueError): package(p,p/'release.zip')
            self.assertFalse((p/'release.zip').exists())
