# Reader evidence

The Windows reader uses query and read access in `companion/live.py`. Keep access strictly read-only. Game automation, memory modification and manipulation of server communication are prohibited. Linux tests exercise fixture and offline paths.

- Use the active build, current binding, freshness and structural cross-checks before publishing observations. Handle unavailable, stale, unsupported and ambiguous evidence explicitly. A static map hint may prioritize candidates. Preserve unknown live opponents.
- `static_roots.py`, the personal and card readers, and `position_reader.py` expose typed or cross-checked evidence with scope limits. Metadata reports support structure and build provenance. Live values require runtime verification. [TYPEINFO_VALIDATION.json](TYPEINFO_VALIDATION.json) · [DICTIONARY_METADATA_VALIDATION.json](DICTIONARY_METADATA_VALIDATION.json)
- Activity Intelligence consumes stable, cross-checked battle candidates while the Battle Reader is enabled. Enemy sequence, map and static group names provide matching candidates. Overlap between Raid and NPC definitions stays visible. Type-checked completion and recognized strings can supply experimental outcome candidates on known builds.
- A record can settle after 30 seconds of stable idle. Map or binding changes and a new fight during settling can interrupt a record. The local scope is based on nickname and installation context. Treat it as local identity.
- Item and Bits deltas and EXP changes for comparable slots and species are net changes. Bits alone cannot establish victory or reward. Enemy HP loss cannot establish personal raid damage. Leave missing statistics, values and outcomes unknown.
- A matched activity can be manually confirmed after observation completes. Local timing requires explicit victory and activity reward confirmation and a supported rule. The baseline uses 24 hours for eligible Leader records and applicable static rules for card duels, including 20 hours where specified. Keep unknown schedules and server eligibility unknown.

See [DIAGNOSTICS.md](DIAGNOSTICS.md) for evidence retention and [KNOWN_ISSUES.md](KNOWN_ISSUES.md) for open verification.
