"""Contracts for the existing Reader backed by historical fixtures and reports."""
from .schema import BuildProfile, Capability, Identity, MapLayout, PositionLayout, Status, TeamLayout

IDENTITY = Identity(
    '7e955cb53b2a10b25efa9e78da6ca8531c84ed35e00989a95150a1e088c22e01',
    '324fc5e1fdaef5b56e75a1974ee130c48e72e593e130f5f6683401cf94c15b56',
    '4a42c67413f8cc0d2cc1fa29e43658f0669656c48d1443f22e471d2fe4bca3d0',
    None,  # Historical reports identify the metadata by digest only.
)

MAP = MapLayout(
    save_type=(b'EstadoPartida', b'Dw3.Nucleo'), saved_position_type=(b'PosicionMapa', b''),
    field_type=(b'CampoRaiz', b'Dw3.Campo'), map_type=(b'MapaCampo', b'Dw3.Campo'),
    actor_type=(b'ActorCampo', b'Dw3.Campo'), class_name=0x10, class_namespace=0x18,
    class_self=(0x40, 0x48, 0x78), string_length=0x10, string_data=0x14,
    save_bits=0x58, save_position=0x10, position_stage=0x10, field_save=0x50,
    field_stage=0x28, field_map=0x78, field_actor=0xa0, actor_name=0x20, actor_id=0x28,
    player_name='jugador', player_id=2,
)
TEAM = TeamLayout(
    list_type=(b'List`1', b'System.Collections.Generic'), member_type=(b'DigimonPartida', b'Dw3.Pelea'),
    save_list=0x40, list_header=0x10, array_length=0x18, array_items=0x20,
    member_ids=0x10, member_stats=0x30,
)
POSITION = PositionLayout(actor_sample=0x28, coordinate_limit=10000)

CONTRACTS = (
    ('current_map', 'Active save, saved stage and CampoRaiz actor anchors', 'Unique repeated binding and known stage'),
    ('player_position', 'Typed actor ID, X/Z floats and direction', 'Same actor and map before and after read'),
    ('live_team_tracker', 'Typed list and DigimonPartida slots', 'Stable unique slots and repeated plausible stats'),
    ('battle_detection', 'Battle request counter and typed controller', 'Stable current battle candidate'),
    ('enemy_identification', 'Typed combat entries and slot identifiers', 'Controller, enemy and save cross-checks'),
    ('tech_scanner', 'Live combat stats and separate static technique references', 'Unambiguous current enemy'),
    ('personal_inventory', 'Typed history objects, bag and equipment', 'Bounded repeated container reads'),
    ('card_collection', 'Historical TypeInfo slots, card array and decks', 'Active typed collection and stable counts'),
    ('quest_state', 'Typed history flags, variables and scenario', 'Bounded stable active-save evidence'),
    ('activity_intelligence', 'Validated battle, personal and completion evidence', 'Fresh scope and explicit outcome/reward evidence'),
)

HISTORICAL = BuildProfile(
    'historical-validated-layout', IDENTITY,
    'Existing experimental Reader plus TYPEINFO_VALIDATION.json and DICTIONARY_METADATA_VALIDATION.json',
    tuple(Capability(key, Status.OFFLINE_VALIDATED, contract, check, legacy_enabled=True)
          for key, contract, check in CONTRACTS),
    MAP, TEAM, POSITION, legacy_native=True,
)

# Historical static roots remain unavailable to other native profiles.
STATIC_SLOTS = (
    ('ClienteOnline', 0x3a8f688, 0x2000971d, b'Dw3.Online'),
    ('ServiciosColeccionCartas', 0x3a9bcb8, 0x2000e3f3, b'Dw3.Cartas.Nucleo'),
    ('AlmacenCartas', 0x3a77578, 0x20008b4f, b'Dw3.Cartas.Nucleo'),
    ('PeleaCartasCampo', 0x3a7a9f8, 0x2000d2d9, b'Dw3.Cartas'),
    ('ReporteBugHud', 0x3a90270, 0x2000de93, b'Dw3.Hud'),
)
STATIC_FIELDS = 0xb8
