# Known issues and verification gaps

| Area | Beta v1.0.5.4 boundary |
| --- | --- |
| Windows | The baseline report leaves executable, Windows DPI and live gameplay verification open. Linux Xvfb covers compatible Tk tests. |
| Battle identity | Map and enemy observations may match overlapping Raid and NPC definitions. Runtime group and battle type remain unverified. |
| Battle outcome and rewards | Unknown encodings stay unknown. Idle, enemy HP loss and inventory or Bits changes alone cannot establish outcome or rewards. |
| Cooldowns | Supported countdowns are local estimates anchored to confirmed rewards. Personal server cooldowns, eligibility and schedules remain unverified. |
| Collection, stats and position | Reader evidence depends on build and session validation. Partial or stale data can be withheld. Experimental X/Z positions need field validation against actual maps. |
| Assets | Local map and sprite availability depends on the configured installation. Sprite metadata and fixtures establish structure. Real rendering through the installed asset set still needs field verification. Movement previews are preset animations. |
| Static provenance | The current 0.2.7 installation selects fingerprint-compatible catalog v18. Cryptographic signatures and server authority remain unverified. |
| 0.2.7 Live Reader | The observed assembly and metadata lack a validated native profile. The Desk detects the process separately and leaves all live components disabled for this build. |
| Process visibility | Codex's restricted shell omitted the client and launcher despite sharing the session ID observed in the user's normal PowerShell. Use [the standalone runtime validator](RUNTIME_VALIDATION.md) to capture discovery and compare a manual restart from the game desktop. |
| Map connections | Original door metadata points to `dw3:0x0` and `dw3:0x26D`, which lack map definitions in the tested installation. |
| Dorumon | The mission definition omits objective flags. Automated objective progress remains unknown. |

For the evidence behind these boundaries, see [READER.md](READER.md), [GAME_DATA.md](GAME_DATA.md) and [TEST_RESULTS.txt](TEST_RESULTS.txt).
