"""Compatibility policy for native game reads, separate from static data catalogs."""
from dataclasses import replace
from .reader_profiles import COMPONENTS, HISTORICAL, PRANEXWORLD_027, UNKNOWN, Status, for_memory, select

HISTORICAL_BUILD = HISTORICAL.identity.build
HISTORICAL_ASSEMBLY = HISTORICAL.identity.assembly
HISTORICAL_METADATA = HISTORICAL.identity.metadata
ASSEMBLY_027 = PRANEXWORLD_027.identity.assembly
METADATA_027 = PRANEXWORLD_027.identity.metadata
SAMPLE_MAX_AGE = 2.5
BUILD_REPORT_KEYS = ('build', 'assembly_sha256', 'metadata_sha256', 'metadata_version',
                     'reader_build', 'reader_components', 'reader_evidence')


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


UNSUPPORTED_027 = PRANEXWORLD_027
# Injected fixture backends retain the original base-reader test coverage.
FIXTURE_COMPONENTS = frozenset((
    'current_map', 'live_team_tracker', 'battle_detection', 'enemy_identification',
    'tech_scanner', 'personal_inventory',
))
FIXTURE = replace(HISTORICAL, name='fixture', identity=None, evidence='Injected synthetic memory',
                  experimental=True, capabilities=tuple(
                      replace(c, legacy_enabled=c.component in FIXTURE_COMPONENTS)
                      for c in HISTORICAL.capabilities))


def unsupported_message(sample):
    if sample.get('reason') not in ('unsupported_assembly', 'unsupported_build'):
        return None
    build = sample.get('reader_build') or 'unrecognized'
    detail = '0.2.7 reader unsupported.' if build == UNSUPPORTED_027.name else 'Game build unsupported.'
    return detail+' Static data remains available.'
