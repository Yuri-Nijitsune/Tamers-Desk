# Known issues and verification gaps

| Area | Beta v1.0.4 boundary |
| --- | --- |
| Windows | The baseline report leaves executable, Windows DPI and live gameplay verification open. Linux Xvfb covers compatible Tk tests. |
| Battle identity | Map and enemy observations may match overlapping Raid and NPC definitions. Runtime group and battle type remain unverified. |
| Battle outcome and rewards | Unknown encodings stay unknown. Idle, enemy HP loss and inventory or Bits changes alone cannot establish outcome or rewards. |
| Cooldowns | Supported countdowns are local estimates anchored to confirmed rewards. Personal server cooldowns, eligibility and schedules remain unverified. |
| Collection, stats and position | Reader evidence depends on build and session validation. Partial or stale data can be withheld. Experimental X/Z positions need field validation against actual maps. |
| Assets | Local map and sprite availability depends on the configured installation. Sprite metadata and fixtures establish structure. Real rendering through the installed asset set still needs field verification. Movement previews are preset animations. |
| Static provenance | Catalog selection is based on supported source structure and version. Signature verification is absent from the source validation reports. |

For the evidence behind these boundaries, see [READER.md](READER.md), [GAME_DATA.md](GAME_DATA.md) and [TEST_RESULTS.txt](TEST_RESULTS.txt).
