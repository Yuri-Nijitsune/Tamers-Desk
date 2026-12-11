import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from companion import live, reader_build
from companion.app import App
from companion.desk_bridge import normalize, reader_progress


class ReaderBuildTests(unittest.TestCase):
    def test_components_drop_only_their_unsupported_observations(self):
        sample = dict(state='live_candidate', map_id='0x200', display_map_id='0x201',
                      party=[{'name': 'Fixture'}], player_position={'x': 2},
                      battle_state='candidate', battle_enemy={'name': 'Fixture enemy'},
                      personal_bits=100, personal_data={'items': {'1': 2}, 'flags': {'f': True}},
                      personal_report={'items': 'stable_candidate', 'flags': 'stable_candidate'},
                      card_collection={1: 2}, activity_evidence_live={'token': 1})
        cases = {
            'live_team_tracker': 'party', 'player_position': 'player_position',
            'battle_detection': 'battle_state', 'enemy_identification': 'battle_enemy',
            'personal_inventory': 'personal_bits', 'card_collection': 'card_collection',
            'activity_intelligence': 'activity_evidence_live',
        }
        for component, field in cases.items():
            with self.subTest(component=component):
                report=reader_build.HISTORICAL.report() | {component: 'untested'}
                output=reader_build.filter_observations(dict(sample,reader_components=report))
                self.assertNotIn(field,output)
                self.assertEqual(output['map_id'],'0x200')
        report=reader_build.HISTORICAL.report() | {'quest_state': 'untested'}
        output=reader_build.filter_observations(dict(sample,reader_components=report))
        self.assertEqual(output['personal_data'],{'items': {'1': 2}})
        self.assertNotIn('flags',output['personal_report'])
        blocked=reader_build.filter_observations(dict(sample,reader_components=reader_build.UNKNOWN.report()))
        self.assertEqual(blocked['state'],'unavailable')
        for field in ('map_id','display_map_id',*cases.values()):
            self.assertNotIn(field,blocked)
        self.assertEqual(blocked['personal_data'],{})

    def test_delayed_sample_uses_original_observation_time(self):
        from types import SimpleNamespace
        from unittest.mock import Mock

        app=SimpleNamespace(cfg={'battle_enabled': True}, battle_revision=0, demo=True, updating=False,
                            live_state={'state': 'unavailable'}, live_at=0, last_team=[],
                            startup_metrics={}, started_at=90, live_signature=None, live_history=[],
                            log=Mock(), refresh_live=Mock())
        with patch('companion.app.time.monotonic',return_value=100):
            App.apply_reader(app,{'state':'recovering','display_map_id':'0x201'},observed_at=97)
            self.assertEqual(app.live_state['state'],'unavailable')
            App.apply_reader(app,{'state':'live_candidate','map_id':'0x200'},observed_at=98)
        self.assertEqual(app.live_state['map_id'],'0x200')
        self.assertEqual(app.live_at,98)

    def test_historical_profile_requires_all_three_fingerprints(self):
        fingerprints = (reader_build.HISTORICAL_BUILD, reader_build.HISTORICAL_ASSEMBLY,
                        reader_build.HISTORICAL_METADATA)
        self.assertEqual(reader_build.select(*fingerprints).enabled, set(reader_build.COMPONENTS))
        for index in range(len(fingerprints)):
            changed = list(fingerprints)
            changed[index] = 'different'
            with self.subTest(index=index):
                self.assertFalse(reader_build.select(*changed).enabled)

    def test_wrong_027_metadata_format_refuses_process_and_cache(self):
        fingerprints = {'GameAssembly.dll': reader_build.ASSEMBLY_027,
                        'global-metadata.dat': reader_build.METADATA_027, 'metadata_version':38}
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp)
            profile = root / 'reader_class_slots.json'
            profile.write_text('old cached profile', encoding='utf-8')
            events = []
            build=reader_build.UNSUPPORTED_027.identity.build
            with patch.object(live, 'inspect_build', return_value=(build, (), fingerprints)), \
                    patch.object(live, 'WindowsMemory') as backend, \
                    patch.object(live, 'load_class_slots') as cache:
                worker = live.LiveWorker(1, root, {'0x200'}, build, events.append,
                                         backend=backend, profile_path=profile)
                worker.run()
            backend.assert_not_called()
            cache.assert_not_called()
            self.assertEqual(profile.read_text(encoding='utf-8'), 'old cached profile')
        sample = events[-1]
        self.assertEqual(sample['reason'], 'unsupported_assembly')
        self.assertEqual(sample['build'], build)
        self.assertEqual(sample['reader_build'], reader_build.UNKNOWN.name)
        self.assertEqual(sample['reader_components'], dict.fromkeys(reader_build.COMPONENTS, 'untested'))
        args = dict(process='detected', fresh=True, configured=True)
        self.assertIn('Static data remains available', reader_progress(sample, **args)['label'])
        self.assertIsNone(normalize(sample, **args)['connection']['map_id'])

    def test_matching_assembly_with_different_metadata_is_rejected(self):
        with patch.object(live, 'inspect_build', return_value=('current', (), {
                'GameAssembly.dll': reader_build.HISTORICAL_ASSEMBLY, 'global-metadata.dat': 'other'})), \
                patch.object(live, 'WindowsMemory') as backend:
            events = []
            live.LiveWorker(1, Path('.'), {'0x200'}, 'current', events.append, backend=backend).run()
        backend.assert_not_called()
        self.assertEqual(events[-1]['reason'], 'unsupported_build')

    def test_historical_profile_reaches_the_existing_backend(self):
        build = reader_build.HISTORICAL_BUILD
        hashes = {'GameAssembly.dll': reader_build.HISTORICAL_ASSEMBLY,
                  'global-metadata.dat': reader_build.HISTORICAL_METADATA}
        with patch.object(live, 'inspect_build', return_value=(build, (), hashes)), \
                patch.object(live, 'stamps', return_value=()), \
                patch.object(live, 'WindowsMemory', side_effect=live.ReaderError('read_access_denied')) as backend:
            events = []
            live.LiveWorker(1, Path('.'), {'0x200'}, build, events.append, backend=backend).run()
        backend.assert_called_once_with(1, Path('.'))
        self.assertEqual(events[-1]['reason'], 'read_access_denied')
        self.assertEqual(events[-1]['reader_components']['current_map'], 'experimental')

    def test_unchanged_rejected_install_does_not_repeat_worker(self):
        from types import SimpleNamespace
        root = Path('.')
        worker = SimpleNamespace(thread=SimpleNamespace(is_alive=lambda: False),
                                 rejected_stamp=(), pid=1, game=root)
        app = SimpleNamespace(demo=False, cfg={'configured': True, 'game_dir': str(root)},
                              process='detected', last_process={'pid': 1}, updating=False,
                              retired_workers=[], worker=worker, live_next=0)
        with patch.object(live, 'stamps', return_value=()), patch.object(live, 'LiveWorker') as start:
            App.ensure_reader(app, 20)
        start.assert_not_called()
        self.assertEqual(app.live_next, 35)
