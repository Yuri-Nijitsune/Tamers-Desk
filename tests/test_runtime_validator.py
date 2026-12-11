import io
import json
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from companion import reader_build, runtime_validator as validator


class RuntimeValidatorTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.base = Path(temp.name).resolve()
        self.root = self.base / 'game'
        game = self.root / 'cliente'
        game.mkdir(parents=True)
        self.exe = str(game / 'PranexWorld-DW3.exe')
        Path(self.exe).touch()
        (self.root / 'kit.json').write_text('{"datos_version":"2472567224cbf2c7","version":"0.2.7"}')
        catalogs = self.root / 'datos' / 'contenido-servidor'
        catalogs.mkdir(parents=True)
        (catalogs / 'contenido-v18.json').write_text(json.dumps({
            'contenido_version': 18, 'contenido': {'esquema': 1, 'modulos': {
                'recursos': {'registros': [{'datos_version': '2472567224cbf2c7'}]}
            }},
        }))
        self.candidate = dict(name='PranexWorld-DW3.exe', pid=50, session_id=7, path=self.exe,
                              created=134413081435329925, reason=None)
        self.discovery = dict(self.candidate, state='detected', observer_session=7,
                              candidates=[self.candidate], launchers=[])
        self.shell = dict(status='available', session_id=7, powershell_version='5.1', errors=[],
                          processes=[self.candidate, {'name': 'Unrelated.exe', 'pid': 51}])
        patches = (
            patch.object(validator.process_discovery, 'detect_game', side_effect=lambda *a, **k: self.discovery),
            patch.object(validator.live, 'inspect_build', return_value=(reader_build.UNSUPPORTED_027.identity.build, (), {
                'GameAssembly.dll': reader_build.ASSEMBLY_027,
                'global-metadata.dat': reader_build.METADATA_027,
                'metadata_version': 39,
            })),
            patch.object(validator.live, 'WindowsMemory', side_effect=AssertionError('validator must not attach')),
            patch.object(validator, 'powershell_discovery', side_effect=lambda: self.shell),
        )
        for item in patches:
            item.start()
            self.addCleanup(item.stop)

    def test_detected_static_compatible_with_experimental_reader_profile(self):
        report = validator.collect(self.root, self.shell)
        self.assertEqual(report['comparison']['result'], 'client_identity_matches')
        self.assertEqual(report['static_catalog']['catalog_version'], 18)
        self.assertEqual(report['reader_availability'], 'detected_reader_connection_not_tested')
        self.assertEqual(report['reader_connection'], 'not_tested')
        self.assertEqual(report['reader_components']['current_map'], 'experimental')
        self.assertEqual(report['reader_components']['card_collection'], 'untested')
        self.assertNotIn('Unrelated.exe', json.dumps(report))
        self.assertEqual(report['native_discovery']['selected']['creation_filetime'], str(self.candidate['created']))

    def test_launcher_is_compared_separately_and_never_selected_as_client(self):
        launcher = dict(self.candidate, name='PranexWorld DW3 Launcher.exe', pid=60)
        self.shell['processes'].append(launcher)
        report = validator.collect(self.root, self.shell)
        self.assertEqual(report['launcher_comparison']['only_powershell_pids'], [60])
        self.assertEqual(report['comparison']['result'], 'client_identity_matches')
        self.assertEqual(report['native_discovery']['selected']['pid'], 50)

    def test_same_session_can_have_different_visibility(self):
        self.discovery = dict(state='waiting', observer_session=7, candidates=[], launchers=[])
        report = validator.collect(self.root, self.shell)
        self.assertEqual(report['comparison']['result'], 'client_visibility_or_identity_differs')
        self.assertEqual(report['comparison']['only_powershell_pids'], [50])
        self.assertEqual(report['build']['compatibility'], 'supported_profile')
        self.assertEqual(report['reader_availability'], 'no_verified_client')

    def test_enumeration_unavailable_is_distinct_from_empty_result(self):
        self.discovery = dict(state='error', reason='enumeration_failed', winerror=5, candidates=[], launchers=[])
        report = validator.collect(self.root, self.shell)
        self.assertEqual(report['comparison']['result'], 'comparison_unavailable')
        self.assertEqual(report['errors'][0]['winerror'], 5)
        self.discovery.update(state='waiting', reason='no_visible_client')
        report = validator.collect(self.root, dict(self.shell, processes=[]))
        self.assertEqual(report['comparison']['result'], 'no_client_visible_to_either')

    def test_access_denied_is_a_partial_identity(self):
        self.discovery = dict(state='access_denied', reason='client_path_access_denied',
                              candidates=[dict(self.candidate, path=None, reason='access_denied')], launchers=[])
        report = validator.collect(self.root, self.shell)
        self.assertEqual(report['comparison']['result'], 'partial_identity_match')
        self.assertEqual(report['comparison']['incomplete_identity_pids'], [50])

    def test_reused_pid_differs_from_saved_baseline(self):
        before = validator.collect(self.root, self.shell)
        self.discovery['created'] += 10
        after = validator.collect(self.root, self.shell)
        delta = validator.compare_baseline(after, before)
        self.assertEqual(delta['result'], 'different_process_instance')
        self.assertFalse(delta['pid_changed'])
        self.assertTrue(delta['creation_changed'])
        self.assertFalse(delta['build_changed'])

    def test_writes_both_report_formats_without_overwrite(self):
        out = self.base / 'report'
        args = ['--game-root', str(self.root), '--output-directory', str(out)]
        with patch('sys.stdout', io.StringIO()):
            self.assertEqual(validator.main(args), 0)
        structured = out / validator.JSON_REPORT
        self.assertIn('detected_reader_connection_not_tested', structured.read_text(encoding='utf-8'))
        self.assertIn('Reader connection and live gameplay observations: not tested',
                      (out / validator.TEXT_REPORT).read_text(encoding='utf-8'))
        previous = structured.read_bytes()
        with patch('sys.stderr', io.StringIO()), self.assertRaises(SystemExit):
            validator.main(args)
        self.assertEqual(structured.read_bytes(), previous)

    def test_rejects_output_inside_game(self):
        with patch('sys.stderr', io.StringIO()), self.assertRaises(SystemExit):
            validator.main(['--game-root', str(self.root), '--output-directory', str(self.root / 'output')])
        self.assertFalse((self.root / 'output').exists())
