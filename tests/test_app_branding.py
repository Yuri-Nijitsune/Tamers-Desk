import json
import os
import sqlite3
import tempfile
import unittest
from contextlib import closing
from pathlib import Path
from unittest.mock import patch
from companion import APP_NAME, APP_SLUG, window_title, VERSION
from companion.app_paths import data_directory, MigrationError
from companion.core import data_home, diagnostic_filename, Log, default_config
from tamers_desk.state import State
from build_windows import version_resource


class BrandingMigration(unittest.TestCase):
    def test_existing_core_and_ui_are_migrated(self):
        with tempfile.TemporaryDirectory() as td, patch.dict(os.environ, {'LOCALAPPDATA': td}):
            base=Path(td);core=base/'TamersHandbook';core.mkdir();ui=base/'TamersDeskUI';ui.mkdir()
            (core/'config.json').write_text('{"nickname":"Tester"}')
            (core/'reader_profiles').mkdir();(core/'reader_profiles'/'build.json').write_text('{}')
            (core/'digi_api_images').mkdir();(core/'digi_api_images'/'portrait.png').write_bytes(b'fake')
            (ui/'settings.json').write_text(json.dumps({'wishlist':{'7':3},'decks':{'A':{'7':2}},'manual_journals':{'quest':{'done':True}}}))
            # Keep committed data in WAL at migration time.
            with closing(sqlite3.connect(core/'user.sqlite3')) as db:
                db.execute('pragma journal_mode=wal');db.execute('create table obs (n int)');db.execute('insert into obs values (42)');db.commit()
                target=data_home();self.assertEqual(target,base/'TamersDesk')
                with closing(sqlite3.connect(target/'user.sqlite3')) as migrated:
                    self.assertEqual(migrated.execute('select * from obs').fetchone(),(42,))
            self.assertEqual((target/'config.json').read_text(),(core/'config.json').read_text())
            self.assertTrue((target/'reader_profiles'/'build.json').exists())
            self.assertEqual((target/'digi_api_images'/'portrait.png').read_bytes(),b'fake')
            state=State();self.assertEqual(state.path,target/'ui'/'settings.json');self.assertEqual(state.data['wishlist'],{'7':3});self.assertEqual(state.data['decks'],{'A':{'7':2}});self.assertEqual(state.data['manual_journals'],{'quest':{'done':True}})
            self.assertTrue(core.exists() and ui.exists());state.data['wishlist']['7']=5;self.assertTrue(state.save())
            self.assertEqual(State().data['wishlist'],{'7':5});self.assertEqual(json.loads((ui/'settings.json').read_text())['wishlist'],{'7':3})

    def test_legacy_core_priority_and_existing_target(self):
        with tempfile.TemporaryDirectory() as td:
            base=Path(td);old=base/'PranexWorldCompanion';old.mkdir();(old/'config.json').write_text('legacy')
            target=data_directory(base,base);self.assertEqual((target/'config.json').read_text(),'legacy')
            newer=base/'TamersHandbook';newer.mkdir();(newer/'config.json').write_text('newer')
            self.assertEqual((data_directory(base,base)/'config.json').read_text(),'legacy')
        with tempfile.TemporaryDirectory() as td:
            base=Path(td)
            for name in ('PranexWorldCompanion','TamersHandbook'):
                p=base/name;p.mkdir();(p/'config.json').write_text(name)
            self.assertEqual((data_directory(base,base)/'config.json').read_text(),'TamersHandbook')

    def test_failure_leaves_old_data_and_no_partial_target(self):
        with tempfile.TemporaryDirectory() as td:
            base=Path(td);old=base/'TamersHandbook';old.mkdir();(old/'user.sqlite3').write_bytes(b'invalid SQLite')
            with self.assertRaises(MigrationError):data_directory(base,base)
            self.assertEqual((old/'user.sqlite3').read_bytes(),b'invalid SQLite');self.assertFalse((base/'TamersDesk').exists())
            self.assertEqual(list(base.iterdir()),[old])

    def test_new_install_and_explicit_state_path(self):
        with tempfile.TemporaryDirectory() as td, patch.dict(os.environ, {'LOCALAPPDATA':td}):
            base=Path(td);self.assertEqual(data_home(),base/'TamersDesk');self.assertFalse(data_home().exists())
            state=State(base/'other.json');self.assertEqual(state.path,base/'other.json');self.assertTrue(state.save());self.assertFalse(data_home().exists())

    def test_brand(self):
        self.assertEqual(APP_NAME,'Tamers Desk');self.assertEqual(APP_SLUG,'TamersDesk');self.assertEqual(window_title('Inventory'),'Tamers Desk – Inventory')
        self.assertTrue(diagnostic_filename('test').startswith('Tamers_Desk_test_'))
        self.assertIn("'ProductName', 'Tamers Desk'",version_resource());self.assertIn("'OriginalFilename', 'TamersDesk.exe'",version_resource())
        with tempfile.TemporaryDirectory() as td:
            log=Log(Path(td),default_config());log.event('test')
            self.assertEqual(json.loads(log.file.read_text())['app_name'],APP_NAME)
            self.assertEqual(json.loads(log.package({})['system_info.json'])['app_name'],APP_NAME)
