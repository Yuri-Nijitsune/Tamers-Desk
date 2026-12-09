# Changelog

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
