from dataclasses import replace
import struct
import threading
import unittest

from companion import live, party, position_reader, reader_build
from companion.reader_profiles import HISTORICAL, PRANEXWORLD_027, UNKNOWN, select
from companion.reader_profiles.schema import Identity, Status
from test_live import Memory
from test_party import fixture


class ReaderProfileTests(unittest.TestCase):
    def test_production_profiles_require_exact_hashes_and_known_metadata_format(self):
        old = HISTORICAL.identity
        current = PRANEXWORLD_027.identity
        self.assertIs(select(old.build, old.assembly, old.metadata), HISTORICAL)
        self.assertIs(select(current.build, current.assembly, current.metadata, 39), PRANEXWORLD_027)
        for build, assembly, metadata, version in (
            (current.build, current.assembly, current.metadata, None),
            (current.build, current.assembly, current.metadata, 38),
            (old.build, current.assembly, current.metadata, 39),
            (current.build, current.assembly, old.metadata, 39),
        ):
            self.assertIs(select(build, assembly, metadata, version), UNKNOWN)

    def test_bad_profile_definitions_are_rejected(self):
        with self.assertRaises(ValueError):
            Identity('bad', 'bad', 'bad', 39)
        with self.assertRaises(ValueError):
            replace(HISTORICAL, capabilities=HISTORICAL.capabilities[:-1])
        with self.assertRaises(ValueError):
            replace(HISTORICAL, map_layout=None)
        with self.assertRaises(ValueError):
            replace(HISTORICAL, legacy_native=False)

    def test_offline_component_evidence_cannot_enable_reader(self):
        capabilities=tuple(replace(c,legacy_enabled=False,status=Status.OFFLINE_VALIDATED) if c.component=='current_map' else replace(c,legacy_enabled=False)
                           for c in PRANEXWORLD_027.capabilities)
        draft=replace(PRANEXWORLD_027, capabilities=capabilities, map_layout=HISTORICAL.map_layout,
                      experimental=True)
        self.assertEqual(draft.enabled,frozenset())
        self.assertEqual(draft.evidence_report()['current_map']['status'],'offline_validated')
        self.assertIs(select(draft.identity.build,draft.identity.assembly,draft.identity.metadata,39),PRANEXWORLD_027)
        self.assertEqual(PRANEXWORLD_027.evidence_report()['current_map']['status'],'unverified')

    def test_map_capability_does_not_enable_team_or_position(self):
        capabilities=tuple(replace(c,legacy_enabled=False,status=Status.RUNTIME_VALIDATED) if c.component=='current_map' else replace(c,legacy_enabled=False)
                           for c in PRANEXWORLD_027.capabilities)
        fixture_only=replace(PRANEXWORLD_027,capabilities=capabilities,map_layout=HISTORICAL.map_layout,
                             experimental=True)
        self.assertEqual(fixture_only.enabled,{'current_map'})
        self.assertEqual(fixture_only.report()['live_team_tracker'],'untested')
        self.assertEqual(fixture_only.report()['player_position'],'untested')

    def test_map_discovery_uses_selected_synthetic_layout(self):
        mem=Memory()
        layout=replace(HISTORICAL.map_layout,field_save=0x68)
        mem.ptr(mem.field_root+0x50,0)
        mem.ptr(mem.field_root+0x68,mem.root)
        mem.reader_profile=replace(reader_build.FIXTURE,map_layout=layout)
        known={'0x200','0x21b'}
        root=live.discover(mem,known,threading.Event())
        self.assertEqual(live.active_binding(mem,*root,[mem.field_root],known),('0x200',mem.field_root))
        mem.set_stage('0x21B')
        self.assertEqual(live.active_binding(mem,*root,[mem.field_root],known),('0x21b',mem.field_root))
        duplicate=0x1c000
        mem.write(duplicate,mem.read(mem.field_root,0x100))
        self.assertIsNone(live.active_binding(mem,*root,[mem.field_root,duplicate],known))

    def test_team_and_position_decode_only_their_own_fixture_layouts(self):
        mem=fixture()
        profile=replace(reader_build.FIXTURE,team_layout=replace(HISTORICAL.team_layout,save_list=0x68),
                        position_layout=replace(HISTORICAL.position_layout,actor_sample=0x50))
        mem.ptr(mem.root+0x68,live.u64(mem,mem.root+0x40))
        mem.ptr(mem.root+0x40,0)
        mem.write(mem.actor+0x50,struct.pack('<iffi',2,14.25,8.5,3))
        mem.reader_profile=profile
        self.assertEqual(party.team_sample(mem,mem.root,mem.klass)[0]['species'],42)
        known={'0x200','0x21b'}
        root=(mem.root,mem.klass)
        binding=('0x200',mem.field_root)
        self.assertEqual(position_reader.sample(mem,root,binding,known)['z'],8.5)
        mem.set_stage('0x21B')
        self.assertIsNone(position_reader.sample(mem,root,binding,known))

    def test_unknown_profile_cannot_read_synthetic_historical_memory(self):
        mem=fixture()
        mem.reader_profile=UNKNOWN
        with self.assertRaisesRegex(live.ReaderError,'unsupported_build'):
            live.discover(mem,{'0x200'},threading.Event())
        self.assertIsNone(party.team_sample(mem,mem.root,mem.klass))
        self.assertIsNone(position_reader.sample(mem,(mem.root,mem.klass),('0x200',mem.field_root),{'0x200'}))
