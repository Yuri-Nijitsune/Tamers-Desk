# Game data

Use `../PranexWorld-GameData` as a read-only development reference (inspected at `ed19e9b`). The application imports from configured local sources into its own index. Preserve original sources and keep unauthorized original game assets out of releases.

| Question | Inspect first |
| --- | --- |
| Server catalog and source version | `datos/contenido-servidor/contenido-v15.json`, then `companion/world_knowledge.py::latest` |
| Enemy, group, encounter and technique relationships | V15 `contenido.modulos`, then targeted `datos/pelea/datos/` and `contenido/pelea/` tables |
| Localization and stage identity | `datos/textos/<language>/` and `datos/mapas/<stage>/mapa.json`; see `companion/native.py` |
| Leader, NPC and raid definitions | `contenido/campo/lideres-revancha.json`, V15 `lideres`, `jefes_npc`, `jefes_coop` and `logros`; see `companion/activity.py` |
| Card duel timing | V15 `constantes` entry `cartas_premios_npc`; respect the one-time reward flag |
| Image references | Matching map metadata or targeted Digimon sprite manifests under `contenido/digimons/`; see `companion/field_sprites.py` and `companion/sprite_database.py` |

For supported world tables the highest structurally recognized catalog version wins at table level. Only an absent table uses the original dataset with explicit-ID custom replacements. Preserve ambiguous IDs as unavailable and avoid reviving superseded relationships. Keep static resistances, rewards and encounter hints visibly distinct from current observations.

[RC15_SOURCE_VALIDATION.json](RC15_SOURCE_VALIDATION.json) reports a historical V15 projection of 152 profiles, 264 enemies, 407 groups and 203 maps. [SOURCE_VALIDATION.json](SOURCE_VALIDATION.json) and [RC14_SOURCE_VALIDATION.json](RC14_SOURCE_VALIDATION.json) cover catalog and asset reference checks. [SPRITE_VALIDATION.json](SPRITE_VALIDATION.json) documents indexed assets and directional metadata. [TEST_RESULTS.txt](TEST_RESULTS.txt) records 150 activity definitions, 137 enabled, with all six Leader groups resolved in the historical baseline. These figures describe the recorded inputs and runs.
