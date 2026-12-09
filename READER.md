# Reader evidence

The Windows reader uses query and read access in `companion/live.py`. Keep access strictly read-only. Game automation, memory modification and manipulation of server communication are prohibited. Linux tests exercise fixture and offline paths.

## Build compatibility in Beta v1.0.5.1

`companion/reader_build.py` selects native read capabilities before the process is opened. The historical profile requires the exact recorded composite build, GameAssembly and IL2CPP metadata fingerprints. The reader still checks the process image path, active map and save binding, and freshness. A compatible static catalog is independent of native reader compatibility.

The observed 0.2.7 installation has composite build `124fb08a615564fe819ee91f6dd803ecc43a800e4886d3d0fd1633829365e395`, assembly SHA-256 `6cf482ac75fb4decbeb183848b8004b259d060479a99fba96ddc0f8e190605f9` and metadata SHA-256 `c842a0ed11b3db938eee15d605d8bc2a643a518461307841e96db4b72d473f8e`. The PE image is AMD64 and the metadata header declares version 39. The expected class names are present in the metadata file, but none of the five historical TypeInfo slot values matched at their recorded places in the current PE image. Class names establish neither layout nor live binding compatibility.

| Reader component | Historical supported profile | Observed 0.2.7 and remaining evidence |
| --- | --- | --- |
| Current map | Experimental, anchored map and save checks | Untested. Validate the active save and map binding. |
| Player position | Experimental, display-only position | Untested. Validate actor coordinates and the active map cross-check. |
| Live Team Tracker | Experimental, stable party samples | Untested. Validate party links, field layout and slot identity. |
| Battle detection | Experimental, passive observer | Untested. Validate battle state changes and controller binding. |
| Enemy identification | Experimental, controller and enemy cross-checks | Untested. Validate enemy slot identity and stats. |
| Tech-Scanner | Experimental, existing battle candidate only | Untested. Validate the battle candidate and distinguish it from static technique references. |
| Personal inventory | Experimental, typed containers and stable samples | Untested. Compare container layouts and stable quantities. |
| Card collection | Experimental, typed collection and deck evidence | Untested. The historical native roots are incompatible at their recorded locations. Validate new roots and collection layout. |
| Quest state | Experimental, typed flags and variables | Untested. Validate the save history binding and flag containers. |
| Activity Intelligence | Experimental, read-only battle and reward evidence | Untested. Validate its battle, personal and typed roots before recording new live evidence. |

All ten 0.2.7 components remain disabled. Windows validation used the installed files and verified refusal before process access. No running game process was available for field observations. The desk remains available for static data and local history.

Class profiles and accepted map and battle session bindings are scoped by build fingerprint. Legacy files are migration inputs whose build, process and binding checks still apply. New session files use build-specific names. Unchanged unsupported builds are not rehashed repeatedly while the same process and installation are detected. A setup change, binary change, new process or manual restart can trigger a fresh check.

- Use the active build, current binding, freshness and structural cross-checks before publishing observations. Handle unavailable, stale, unsupported and ambiguous evidence explicitly. A static map hint may prioritize candidates. Preserve unknown live opponents.
- `static_roots.py`, the personal and card readers, and `position_reader.py` expose typed or cross-checked evidence with scope limits. Metadata reports support structure and build provenance. Live values require runtime verification. [TYPEINFO_VALIDATION.json](TYPEINFO_VALIDATION.json) · [DICTIONARY_METADATA_VALIDATION.json](DICTIONARY_METADATA_VALIDATION.json)
- Activity Intelligence consumes stable, cross-checked battle candidates while the Battle Reader is enabled. Enemy sequence, map and static group names provide matching candidates. Overlap between Raid and NPC definitions stays visible. Type-checked completion and recognized strings can supply experimental outcome candidates on known builds.
- A record can settle after 30 seconds of stable idle. Map or binding changes and a new fight during settling can interrupt a record. The local scope is based on nickname and installation context. Treat it as local identity.
- Item and Bits deltas and EXP changes for comparable slots and species are net changes. Bits alone cannot establish victory or reward. Enemy HP loss cannot establish personal raid damage. Leave missing statistics, values and outcomes unknown.
- A matched activity can be manually confirmed after observation completes. Local timing requires explicit victory and activity reward confirmation and a supported rule. The baseline uses 24 hours for eligible Leader records and applicable static rules for card duels, including 20 hours where specified. Keep unknown schedules and server eligibility unknown.

See [DIAGNOSTICS.md](DIAGNOSTICS.md) for evidence retention and [KNOWN_ISSUES.md](KNOWN_ISSUES.md) for open verification.
