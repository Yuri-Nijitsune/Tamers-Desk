"""Immutable Reader layout and evidence definitions."""
from dataclasses import dataclass
from enum import Enum
import re
from typing import Optional, Tuple


COMPONENTS = (
    'current_map', 'player_position', 'live_team_tracker', 'battle_detection',
    'enemy_identification', 'tech_scanner', 'personal_inventory', 'card_collection',
    'quest_state', 'activity_intelligence',
)


class Status(str, Enum):
    UNSUPPORTED = 'unsupported'
    UNVERIFIED = 'unverified'
    OFFLINE_VALIDATED = 'offline_validated'
    RUNTIME_VALIDATED = 'runtime_validated'
    UNAVAILABLE = 'unavailable'
    STALE = 'stale'


@dataclass(frozen=True)
class Identity:
    build: str
    assembly: str
    metadata: str
    metadata_version: Optional[int]

    def __post_init__(self):
        if any(not isinstance(value, str) or not re.fullmatch(r'[0-9a-f]{64}', value)
               for value in (self.build, self.assembly, self.metadata)):
            raise ValueError('invalid build fingerprint')
        if self.metadata_version is not None and (type(self.metadata_version) is not int or self.metadata_version <= 0):
            raise ValueError('invalid metadata version')


@dataclass(frozen=True)
class MapLayout:
    save_type: Tuple[bytes, bytes]
    saved_position_type: Tuple[bytes, bytes]
    field_type: Tuple[bytes, bytes]
    map_type: Tuple[bytes, bytes]
    actor_type: Tuple[bytes, bytes]
    class_name: int
    class_namespace: int
    class_self: Tuple[int, ...]
    string_length: int
    string_data: int
    save_bits: int
    save_position: int
    position_stage: int
    field_save: int
    field_stage: int
    field_map: int
    field_actor: int
    actor_name: int
    actor_id: int
    player_name: str
    player_id: int


@dataclass(frozen=True)
class TeamLayout:
    list_type: Tuple[bytes, bytes]
    member_type: Tuple[bytes, bytes]
    save_list: int
    list_header: int
    array_length: int
    array_items: int
    member_ids: int
    member_stats: int


@dataclass(frozen=True)
class PositionLayout:
    actor_sample: int
    coordinate_limit: int


@dataclass(frozen=True)
class Capability:
    component: str
    status: Status
    contract: str
    validation: str
    legacy_enabled: bool = False

    def __post_init__(self):
        if self.component not in COMPONENTS or not isinstance(self.status, Status):
            raise ValueError('invalid Reader component')
        if not self.contract or not self.validation:
            raise ValueError('missing Reader contract evidence')


@dataclass(frozen=True)
class BuildProfile:
    name: str
    identity: Optional[Identity]
    evidence: str
    capabilities: Tuple[Capability, ...]
    map_layout: Optional[MapLayout] = None
    team_layout: Optional[TeamLayout] = None
    position_layout: Optional[PositionLayout] = None
    legacy_native: bool = False
    experimental: bool = False

    def __post_init__(self):
        if not self.name or not self.evidence or not isinstance(self.capabilities, tuple):
            raise ValueError('invalid Reader profile')
        if not all(isinstance(capability, Capability) for capability in self.capabilities):
            raise ValueError('invalid Reader capabilities')
        if sorted(c.component for c in self.capabilities) != sorted(COMPONENTS):
            raise ValueError('incomplete or duplicate Reader components')
        if any(c.legacy_enabled for c in self.capabilities) and not self.legacy_native:
            raise ValueError('legacy capability requires legacy implementation')
        if self.enabled and not self.experimental and self.identity is None:
            raise ValueError('enabled production profile requires a build identity')
        for component, layout in (('current_map', self.map_layout), ('live_team_tracker', self.team_layout),
                                  ('player_position', self.position_layout)):
            if component in self.enabled and layout is None:
                raise ValueError('enabled component has no layout')
        if self.enabled and 'current_map' not in self.enabled:
            raise ValueError('dependent native components require the map anchor')
        if self.enabled - {'current_map', 'live_team_tracker', 'player_position'} and not self.legacy_native:
            raise ValueError('no native implementation for enabled component')

    @property
    def enabled(self):
        return frozenset(c.component for c in self.capabilities
                         if c.status is Status.RUNTIME_VALIDATED or (c.legacy_enabled and self.legacy_native))

    def report(self):
        """Retain the existing UI and export compatibility labels."""
        return {c.component: ('experimental' if c.legacy_enabled and self.legacy_native else
                              'verified' if c.component in self.enabled else 'untested')
                for c in self.capabilities}

    def evidence_report(self):
        return {c.component: dict(status=c.status.value, enabled=c.component in self.enabled,
                                  contract=c.contract, validation=c.validation)
                for c in self.capabilities}
