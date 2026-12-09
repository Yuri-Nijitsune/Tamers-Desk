"""Compatibility policy for native game reads, separate from static data catalogs."""
from dataclasses import dataclass


HISTORICAL_BUILD = '7e955cb53b2a10b25efa9e78da6ca8531c84ed35e00989a95150a1e088c22e01'
HISTORICAL_ASSEMBLY = '324fc5e1fdaef5b56e75a1974ee130c48e72e593e130f5f6683401cf94c15b56'
HISTORICAL_METADATA = '4a42c67413f8cc0d2cc1fa29e43658f0669656c48d1443f22e471d2fe4bca3d0'
ASSEMBLY_027 = '6cf482ac75fb4decbeb183848b8004b259d060479a99fba96ddc0f8e190605f9'
METADATA_027 = 'c842a0ed11b3db938eee15d605d8bc2a643a518461307841e96db4b72d473f8e'

COMPONENTS = (
    'current_map', 'player_position', 'live_team_tracker', 'battle_detection',
    'enemy_identification', 'tech_scanner', 'personal_inventory', 'card_collection',
    'quest_state', 'activity_intelligence',
)


@dataclass(frozen=True)
class BuildProfile:
    name: str
    enabled: frozenset
    status: str

    def report(self):
        return {key: ('experimental' if key in self.enabled else self.status) for key in COMPONENTS}


HISTORICAL = BuildProfile('historical-validated-layout', frozenset(COMPONENTS), 'experimental')
UNSUPPORTED_027 = BuildProfile('pranexworld-0.2.7-observed', frozenset(), 'untested')
UNKNOWN = BuildProfile('unrecognized', frozenset(), 'untested')
# Injected fixture backends retain the original base-reader test coverage.
FIXTURE = BuildProfile('fixture', frozenset((
    'current_map', 'live_team_tracker', 'battle_detection', 'enemy_identification',
    'tech_scanner', 'personal_inventory',
)), 'untested')


def select(build, assembly, metadata):
    if (build, assembly, metadata) == (HISTORICAL_BUILD, HISTORICAL_ASSEMBLY, HISTORICAL_METADATA):
        return HISTORICAL
    if (assembly, metadata) == (ASSEMBLY_027, METADATA_027):
        return UNSUPPORTED_027
    return UNKNOWN


def unsupported_message(sample):
    if sample.get('reason') not in ('unsupported_assembly', 'unsupported_build'):
        return None
    build = sample.get('reader_build') or 'unrecognized'
    detail = '0.2.7 reader unsupported.' if build == UNSUPPORTED_027.name else 'Game build unsupported.'
    return detail+' Static data remains available.'
