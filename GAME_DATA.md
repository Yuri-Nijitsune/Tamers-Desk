# Game data

Use `../PranexWorld-GameData` as a read-only development reference. The 0.2.7 synchronization merged at `b289ee0`. The app imports the configured installation into its own index. Preserve original sources and keep unauthorized original game assets out of releases. [0.2.7 synchronization report](https://github.com/Yuri-Nijitsune/PranexWorld-GameData/blob/main/SYNC-0.2.7.md)

| Question | Inspect first |
| --- | --- |
| Installation and catalog compatibility | `kit.json`, `datos/preparacion.json`, `datos/contenido-servidor/contenido-v*.json` and `companion/catalog_source.py` |
| Enemy, group, encounter and technique relationships | V15 `contenido.modulos`, then targeted `datos/pelea/datos/` and `contenido/pelea/` tables |
| Localization and stage identity | `datos/textos/<language>/` and `datos/mapas/<stage>/mapa.json`; see `companion/native.py` |
| Leader, NPC and raid definitions | `contenido/campo/lideres-revancha.json`, V15 `lideres`, `jefes_npc`, `jefes_coop` and `logros`; see `companion/activity.py` |
| Card duel timing | V15 `constantes` entry `cartas_premios_npc`; respect the one-time reward flag |
| Image references | Matching map metadata or targeted Digimon sprite manifests under `contenido/digimons/`; see `companion/field_sprites.py` and `companion/sprite_database.py` |

The selector requires the configured installation's manifest fingerprints to agree. Each supported catalog must identify a single resource fingerprint in `contenido.modulos.recursos.registros[].datos_version`. The highest compatible version is selected as one snapshot. Missing, malformed, conflicting and incompatible evidence can leave selection unavailable. A verified fingerprint match establishes local compatibility. Cryptographic signature authenticity and server authority remain unverified.

An included table in a compatible catalog is authoritative even when empty. An absent table uses original data with defensible local replacements where supported. The original 0.2.7 smoke test had no matching catalog among 14 snapshots. The current 0.2.7 installation with fingerprint `2472567224cbf2c7` selects v18, whose source SHA-256 is `5a3f141c46e322d6723a2a67cd70515ad2e5424e4133e05355ff4bc5f4fc8b54`. The 0.2.6 fingerprint `ff6e3b45b125c54e` matches v15. v62 and v70 carry different resource fingerprints. Catalog compatibility does not grant live read access. [Catalog v18 synchronization](https://github.com/Yuri-Nijitsune/PranexWorld-GameData/pull/2)

Local 0.2.7 coverage includes northern maps and Amaterasu regions, custom enemies and profiles, shop references and a Genbu rematch linked to group 10093 at `0x26E`. The northern one-time reward rules are separate from the 24-hour leader reward estimate. The Dorumon journal lookup can show a minimum scenario and the presence of a conditional reward. Missing objective flags leave progress unknown. The map shows `dw3:0x0` and `dw3:0x26D` as unresolved references. Dialogue, sprite and arena JSON remains in the raw index and artwork uses existing installation lookups.

[RC15_SOURCE_VALIDATION.json](RC15_SOURCE_VALIDATION.json) reports a historical V15 projection of 152 profiles, 264 enemies, 407 groups and 203 maps. [SOURCE_VALIDATION.json](SOURCE_VALIDATION.json) and [RC14_SOURCE_VALIDATION.json](RC14_SOURCE_VALIDATION.json) cover catalog and asset reference checks. [SPRITE_VALIDATION.json](SPRITE_VALIDATION.json) documents indexed assets and directional metadata. [TEST_RESULTS.txt](TEST_RESULTS.txt) records 150 activity definitions, 137 enabled, with all six Leader groups resolved in the historical baseline. These figures describe the recorded inputs and runs.

## Catalog v18 fallback audit

The validator's `fallback: missing_catalog_tables` is the policy label returned for any compatible selected catalog. It allows eligible per-table fallback if a table is absent. It does not enumerate missing tables or report fallback use.

The installed v18 snapshot contains all 57 modules present in v15. All 57 have nonempty record lists, and all 35 catalog module keys referenced by the World, Desk and Activity projections are present. The isolated Windows import of 5,213 files selected v18 in both static projections. The audit found no absent-table fallback in these modules. The projections returned 217 maps, 165 profiles, 278 enemy definitions, 437 items, 316 cards, 10 quest definitions and 158 activities.

Normal local sources still participate by design. `datos/mapas/*/mapa.json` supplies map geometry, `datos/textos/<language>/` supplies localization, and `datos/cartas/` supplies card and booster definitions. `contenido/campo/lideres-revancha.json` supplies the local Leader rematch rules. These reads are independent of absent-table fallback. The policy label is expected for v18. The fingerprint verifies local compatibility, with catalog signatures and server authority still unverified.
