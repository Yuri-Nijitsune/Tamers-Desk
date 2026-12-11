# Changelog

## Beta v1.1.2

- Consolidate the local Reader, Player.log, Deckbox and quest development sources for the Windows x64 prerelease.
- Use the exact PranexWorld 0.2.7 build profile and preserve historical profiles. Keep native candidates and event-based log observations distinguishable.
- Document installed integrations and unresolved card collection, history and quest behavior in [BETA_NOTES.md](BETA_NOTES.md).

## Beta v1.0.6.1 – Live Team & Battle Reader Recovery

- Apply explicit team-order reports for uniquely matched members without refreshing HP/MP/EXP timestamps.
- Capture successful equipment assignments and last reported item use; display partial slot reports, not inventory ownership.
- Display reported encounter level separately from individual enemy level, and applied battle stat modifiers separately from base stats.
- Parse observed one-decimal Spanish battle bridge coordinates, and the historical failed NPC-interaction coordinate report.
- Retain the last event position with its actual report type and observation time; distinguish historical map context. Reject ambiguous coordinate formats and transitions.
- Recover same-map manual saves after historical bootstrap. No continuous movement or native reader capability claimed.

## Beta v1.0.6.0 – Reader Core Stability

- Resolve map, position, team and Bits independently; retain explicitly historical startup values through unrelated events, without fabricating timestamps.
- Preserve last reported Bits and team through ordinary map transitions, clear conflicting state and reject previous process log timestamps.
- Report all ten components separately from native profile compatibility, with sanitized monitor health and automatic retry after unexpected polling failures.
- Keep historical map context separate from event-confirmed battle stage and exclude historical-only stage from calendar matching. No new gameplay features or native capability changes.

## Beta v1.0.5.9 – Raid Defeat Recovery

- Recognize group battle headers and explicit raid formations; discard opaque encounter IDs and other players' identities.
- Accept `derrota_grupo` as a defeat, independently of reward credit. Finalize an explicitly ended fight at the next map boundary or own battle start if the normal field-return marker is missing.
- Match a corroborated raid boss name and stage to a unique active Raid calendar entry, never to an NPC Boss of the same name.
- Keep group rewards outside personal credited totals; reward entry counts are not proof of receipt or eligibility. Add raid counts and compact result diagnostics. No persistent journal or cooldown inference.

## Beta v1.0.5.8 – Team Continuity & Activity Matching

- Retain the last reported team through normal map transitions without refreshing its observation time. Clear on conflicting arrival, malformed team data, session reset or disconnect.
- Keep a historical startup team explicitly historical until a new team report.
- Record allowlisted leader and NPC boss context and compare it with the local Activity Calendar; name/stage matches remain candidates.
- Show session matches in Log battles and Activity Calendar; export compact candidate diagnostics. No persistent activity reward or cooldown is inferred.

## Beta v1.0.5.7 – Battle Intelligence & Sprite Recovery

- Parse own structured battle JSON, explicit species identities, active slot changes, HP and KO, and reported results. Keep base team and battle forms separate.
- Enable catalog name candidates for team field sprites and exact-model matching for local enemy art. Ambiguous assets remain unknown.
- Add a bounded current-session Log battles window with credited result totals, separate from persistent Activity Intelligence.
- Keep native profile gates, no historical replay as live, no inferred personal raid contribution or cooldown.

## Beta v1.0.5.6 - Local Log Reader

- Integrate the independent local log event source into Asuka for the exact unsupported 0.2.7 build.
- Separate bounded historical startup context from newly observed events.
- Display reported map, position, team, Bits and initial single-opponent data without enabling native capabilities.
- Clear reports on session loss and file reset; expire silent battle reports.
- Preserve native profile gates and defer activity history, unknown species, inventory, cards and quest state.

## Beta v1.0.5.5 — Build-specific Reader contracts

- Select immutable native profiles by exact build identity and known metadata format.
- Separate map, team and position layouts from their decoders and export independent component evidence.
- Record the offline 0.2.7 profile and keep its live capabilities disabled pending authorized runtime evidence.

## Beta v1.0.5.4 — Local runtime validator

- Compare PowerShell and native discovery from the user's desktop and export process identities, build evidence and catalog compatibility.
- Compare captures before and after a manual restart using PID and process creation time. Keep the 0.2.7 Reader disabled until runtime compatibility is established.

## Beta v1.0.5.3 — Process discovery and runtime diagnostics

- Discover the configured client through Windows process metadata. Report the launcher separately and reject ambiguous paths or stale process identities.
- Report discovery, build compatibility, connection and live component status independently. Include runtime evidence in the local diagnostic ZIP.

## Beta v1.0.5.2 — Reader observation freshness

- Expire delayed samples using the Reader timestamp and suppress live data for unsupported components.
- Clear the Tech-Scanner when its capability becomes unavailable while preserving supported battle observations.
- Confirm catalog v18 remains available with the 0.2.7 native Reader disabled. Record the field validation blockers in [READER.md](READER.md#beta-v1052-recovery-assessment).

## Beta v1.0.5.1 — Reader build compatibility

- Require build-specific evidence before opening the read-only Windows backend. Retain the historical profile and identify the observed 0.2.7 build as unsupported.
- Distinguish process detection and reader connection, report component compatibility, and keep new session caches scoped to the build.
- Confirm catalog v18 works with the 0.2.7 static index and projections even with the native reader unavailable.

## Beta v1.0.5 — PranexWorld 0.2.7 compatibility

- Select static catalogs by the configured installation's data fingerprint and report compatibility and fallback in diagnostics.
- Use local 0.2.7 definitions for northern maps, Genbu, one-time reward sources, and the Dorumon Journal lookup. Preserve unknown quest progress and unresolved map destinations.
- Refresh derived knowledge when manifests or catalog sources change and retain personal settings, history and diagnostics.

## Unreleased documentation

Consolidated project reference, Cloud environment setup, release evidence and test instructions.

## Beta v1.0.4 — Activity Intelligence & Battle Statistics

Added automatic battle observations, independent activity history, conservative candidate matching and user-confirmed local reward timing estimates. Diagnostics can include activity evidence by explicit selection. See [BETA_NOTES.md](BETA_NOTES.md), [README_DE.md](README_DE.md) and [TEST_RESULTS.txt](TEST_RESULTS.txt).

## Earlier Beta releases

- **v1.0.3.1** made diagnostics options toggle sliders and kept preview actions accessible with two-axis scrolling. The activity test workflow used read-only before/after measurements.
- **v1.0.2** unified app branding and introduced a staged local data migration.
- **v1.0.1** added animated local field previews for team views. [Release history](README_BETA_1_0_1_HISTORY.md) · [Test record](TEST_RESULTS_BETA_1_0_1_HISTORY.txt)
- **v1.0** promoted the RC15 world knowledge foundation. [Release history](README_BETA_1_0_HISTORY.md) · [Test record](TEST_RESULTS_BETA_1_0_HISTORY.txt)

## Release candidate and UI archives

- [RC15 world knowledge](README_RC15_HISTORY.md) · [Test record](TEST_RESULTS_RC15_HISTORY.txt)
- [RC14 inventory](README_RC14_HISTORY.md) · [RC14.1 reader progress](README_RC14_1_HISTORY.md)
- [RC13 foundation and RC13.1 Deckbox](README_RC13_1_HISTORY.md) · [RC13.2 live Deckbox](README_RC13_2_HISTORY.md) · [RC13.3 typed live reader](README_RC13_3_HISTORY.md) · [RC13.4 Wishlist](README_RC13_4_HISTORY.md)
- [RC12 Digipedia portrait scope and prior reader history](README_RC12_HISTORY.md) · [Original Asuka UI design](DESK_UI_ORIGINAL_README.md)
