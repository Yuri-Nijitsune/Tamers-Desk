"""Observed 0.2.7 build and independent offline recovery requirements."""
from .historical import MAP, TEAM, POSITION
from .schema import BuildProfile, Capability, Identity, Status

IDENTITY = Identity(
    '124fb08a615564fe819ee91f6dd803ecc43a800e4886d3d0fd1633829365e395',
    '6cf482ac75fb4decbeb183848b8004b259d060479a99fba96ddc0f8e190605f9',
    'c842a0ed11b3db938eee15d605d8bc2a643a518461307841e96db4b72d473f8e',
    39,
)

PRANEXWORLD_027 = BuildProfile(
    'pranexworld-0.2.7-observed', IDENTITY,
    'Installed PE and metadata header, catalog v18, and user-confirmed desktop process discovery',
    (
        Capability('current_map', Status.UNVERIFIED, 'Active stage plus unique active-save association', 'Match catalog stage and independently visible transitions', legacy_enabled=True),
        Capability('player_position', Status.UNVERIFIED, 'Active player position in a known coordinate system', 'Validate map/session association, bounds and units', legacy_enabled=True),
        Capability('live_team_tracker', Status.UNVERIFIED, 'Stable active roster and per-slot stats', 'Validate slots and independently visible team changes', legacy_enabled=True),
        Capability('battle_detection', Status.UNVERIFIED, 'Current battle identity and phase', 'Validate entry, exit and post-battle map transition', legacy_enabled=True),
        Capability('enemy_identification', Status.UNVERIFIED, 'Enemy slots bound to current battle', 'Validate opponent and slot changes', legacy_enabled=True),
        Capability('tech_scanner', Status.UNVERIFIED, 'Validated combat stat samples', 'Compare live stats independently of static definitions', legacy_enabled=True),
        Capability('personal_inventory', Status.UNVERIFIED, 'Active-save item counts and equipment', 'Validate typed containers and visible quantities', legacy_enabled=True),
        Capability('card_collection', Status.UNVERIFIED, 'Active card collection and deck data', 'Establish replacement for incompatible historical TypeInfo slots'),
        Capability('quest_state', Status.UNVERIFIED, 'Active-save flags and quest conditions', 'Validate flag semantics against observed quest transitions', legacy_enabled=True),
        Capability('activity_intelligence', Status.UNVERIFIED, 'Validated upstream battle and personal observations', 'Validate outcomes and rewards independently', legacy_enabled=True),
    ),
    map_layout=MAP, team_layout=TEAM, position_layout=POSITION, legacy_native=True,
)
