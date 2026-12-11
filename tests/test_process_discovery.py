import tempfile
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import Mock, patch

from companion import live, process_discovery, reader_build
from companion.app import App
from companion.desk_bridge import reader_progress


class ProcessDiscoveryTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.game = Path(temp.name) / 'cliente'
        self.game.mkdir()
        self.client = self.game / 'PranexWorld-DW3.exe'
        self.client.touch()

    def candidate(self, created=105, path=None):
        return dict(path=str(path or self.client), created=created, session_id=3, reason=None)

    def discover(self, rows, inspect=None):
        return process_discovery.detect_game(self.game, enumerate_processes=lambda: rows,
                                             inspect=inspect or (lambda pid: self.candidate()))

    def test_running_game_and_launcher_are_distinct(self):
        inspect = Mock(return_value=self.candidate())
        result = self.discover([(1, 'PRANEXWORLD DW3 LAUNCHER.EXE'), (2, 'PRANEXWORLD-DW3.EXE')], inspect)
        self.assertEqual((result['state'], result['pid'], result['session_id']), ('detected', 2, 3))
        self.assertEqual(result['path'], str(self.client))
        self.assertEqual(result['launchers'][0]['pid'], 1)
        inspect.assert_called_once_with(2)

    def test_missing_installation_and_missing_client(self):
        self.assertEqual(self.discover([(1, 'PranexWorld DW3 Launcher.exe')])['reason'], 'no_visible_client')
        self.client.unlink()
        self.assertEqual(self.discover([])['state'], 'installation_missing')

    def test_foreign_installation_is_not_selected(self):
        foreign = self.game.parent / self.client.name
        result = self.discover([(2, self.client.name)], lambda _: self.candidate(path=foreign))
        self.assertEqual(result['reason'], 'path_mismatch')
        self.assertIsNone(result['pid'])

    def test_multiple_candidates_are_not_selected(self):
        result = self.discover([(2, self.client.name), (3, self.client.name)])
        self.assertEqual(result['state'], 'multiple')
        self.assertIsNone(result['pid'])
        self.assertEqual([c['pid'] for c in result['candidates']], [2, 3])

    def test_enumeration_error_has_its_own_state(self):
        result = process_discovery.detect_game(self.game, enumerate_processes=Mock(side_effect=OSError()))
        self.assertEqual((result['state'],result['reason']), ('error','enumeration_failed'))

    def test_access_denied_preserves_candidate_without_attaching(self):
        result = self.discover([(2, self.client.name)], lambda _: dict(reason='access_denied', winerror=5))
        self.assertEqual(result['state'], 'access_denied')
        self.assertIsNone(result['pid'])
        self.assertEqual(result['candidates'][0]['pid'], 2)

    def test_changed_process_identity_invalidates_app_reader(self):
        before = self.discover([(2, self.client.name)])
        app = SimpleNamespace(last_process=before, process='detected', stop_reader=Mock(),
                              status=Mock(), tr=str, demo=False, log=Mock(), refresh_live=Mock())
        App.apply_process(app, dict(before, visible_processes=99))
        app.stop_reader.assert_not_called()
        App.apply_process(app, self.discover([(2, self.client.name)],lambda _:self.candidate(created=106)))
        app.stop_reader.assert_called_once()
        self.assertEqual(app.last_process['created'],106)

    def test_stale_pid_rejected_before_hashing(self):
        events = []
        with patch.object(process_discovery,'inspect_image',return_value=self.candidate(created=106)), \
                patch.object(live,'inspect_build') as read_build:
            live.LiveWorker(2,self.game,{'0x200'},'prior',events.append,expected_creation=105).run()
        read_build.assert_not_called()
        self.assertEqual(events[-1]['reason'],'stale_pid')

    def test_detected_unsupported_build_is_separate_from_reader_availability(self):
        hashes={'GameAssembly.dll':reader_build.ASSEMBLY_027,'global-metadata.dat':reader_build.METADATA_027,'metadata_version':38}
        events=[]
        build=reader_build.UNSUPPORTED_027.identity.build
        with patch.object(live,'inspect_build',return_value=(build,(),hashes)), \
                patch.object(process_discovery,'inspect_image',return_value=self.candidate()), \
                patch.object(live,'WindowsMemory') as backend:
            live.LiveWorker(2,self.game,set(),None,events.append,backend=backend,expected_creation=105).run()
        backend.assert_not_called()
        app=SimpleNamespace(last_process=self.discover([(2,self.client.name)]),process='detected',
                            cfg={'configured':True,'data_dir':str(self.game.parent),'game_dir':str(self.game)},
                            live_state=events[-1],live_at=0,demo=False,last_connection_attempt='attempt',
                            last_successful_observation=None)
        diag=App.runtime_report(app)
        self.assertTrue(diag['process_detected'])
        self.assertFalse(diag['connection_validated'])
        self.assertEqual(diag['reader_connection'],'unavailable')
        self.assertEqual(diag['build_fingerprint'],build)
        self.assertEqual(diag['build_compatibility'],'unsupported')
        self.assertEqual(diag['reader_components'],dict.fromkeys(reader_build.COMPONENTS,'untested'))
        self.assertIn('Game build unsupported', reader_progress(events[-1],process='detected',
                                                                 fresh=True,configured=True)['label'])
