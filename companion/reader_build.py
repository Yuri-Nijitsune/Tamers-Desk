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
SAMPLE_MAX_AGE = 2.5
BUILD_REPORT_KEYS = ('build', 'assembly_sha256', 'metadata_sha256', 'reader_build', 'reader_components')


def permits(sample, component):
    if 'reader_components' not in sample:
        return True  # Legacy in-process fixtures use the pre-profile sample format.
    report = sample['reader_components']
    return isinstance(report, dict) and report.get(component) in ('experimental', 'verified')


def filter_observations(sample):
    """Keep disabled components out of the UI, history and observation database."""
    if 'reader_components' not in sample:
        return sample
    result = dict(sample)
    map_enabled = permits(sample, 'current_map')

    def remove_unless(component, keys):
        if not (map_enabled and permits(sample, component)):
            for key in keys:
                result.pop(key, None)

    remove_unless('current_map', ('map_id', 'display_map_id', 'display_map_stale', 'observation_map_valid'))
    remove_unless('live_team_tracker', ('party', 'party_status', 'party_count'))
    remove_unless('player_position', ('player_position', 'player_position_status'))
    remove_unless('battle_detection', tuple(k for k in sample if k.startswith('battle_') and k != 'battle_revision'))
    remove_unless('enemy_identification', ('battle_enemy', 'observation_map_valid'))
    remove_unless('personal_inventory', ('personal_bits', 'personal_probe'))
    remove_unless('card_collection', ('card_collection', 'card_probe'))
    remove_unless('activity_intelligence', ('activity_evidence_live', 'activity_online'))

    inventory = map_enabled and permits(sample, 'personal_inventory')
    quests = map_enabled and permits(sample, 'quest_state')
    if not inventory or not quests:
        keys = ({'items', 'bag', 'equipment'} if inventory else set()) | ({'flags', 'vars', 'scenario'} if quests else set())
        for field in ('personal_data', 'personal_report'):
            value = sample.get(field)
            if isinstance(value, dict):
                result[field] = {k: v for k, v in value.items() if k in keys}
            else:
                result.pop(field, None)
    if not map_enabled and result.get('state') in ('live_candidate', 'recovering'):
        result.update(state='unavailable', reason='unsupported_build')
    return result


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
