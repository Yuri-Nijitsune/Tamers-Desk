# Architecture

## Startup and presentation

- `main.py` starts the Tk Asuka Desk with `companion.desk_bridge.DeskBackend` by default. `--demo` and `--offline` use the corresponding backends in `tamers_desk/backend.py` and separate settings files. `--state` overrides Desk UI settings. `--legacy` opens `companion.app` directly. `--self-test <directory>` invokes the release smoke check.
- `tamers_desk/ui.py` owns the Desk shell and pop-outs. `tamers_desk/views.py` renders view content. `tamers_desk/backend.py` defines the UI contract, fixture backends and view helpers. `backend_example.py` and `snapshot_example.json` illustrate the integration.
- `DeskBackend` wraps the companion service, normalizes current samples, projects catalog data and handles app actions such as database refresh, reader settings and export preview. Keep view code dependent on normalized state and backend actions.

## Data flow and ownership

| Flow | Modules | Output |
| --- | --- | --- |
| Local sources into the app-owned index | `core.py`, `native.py`, `knowledge.py` under `companion/` | SQLite-backed knowledge and source evidence |
| Static projections | `catalog_source.py`, `world_knowledge.py`, `desk_knowledge.py`, `activity.py`, sprite modules | Shared catalog compatibility and Digipedia, map, inventory and calendar data |
| Windows observations | `live.py`, `static_roots.py`, battle, personal and card reader modules | Build- and session-scoped candidates and progress |
| Activity tracking | `activity.py`, `activity_live.py`, `activity_intelligence.py` | Manual captures, automatic records and local estimates |

`companion/app_paths.py` resolves the shared data directory and stages a one-time migration from supported legacy locations. SQLite backups include committed WAL data, and the staged directory is published only after the copy succeeds. Close the previous app before migration. Existing destination data takes precedence. Desk preferences are stored under `ui/settings.json`; reader configuration and SQLite knowledge belong to the companion service. See [DIAGNOSTICS.md](DIAGNOSTICS.md) for persistent records.

The static database refresh replaces derived tables and writes the catalog selection in one transaction. Cache validation checks the installation identity, input hashes and indexed stamps, including supported manifests and catalog files. The index records the selected snapshot's path and SHA-256. Settings, `user.sqlite3`, diagnostics and activity history live outside the derived tables.

Reader events carry a monotonic observation timestamp through the UI queue. The app applies the Reader's component profile before forwarding an observation to the Desk, diagnostics or persistence. Battle presentation and the Tech-Scanner can clear separately when their compatible evidence differs.

Process discovery runs independently of the Reader worker. The app tracks the selected executable's path, PID and creation time. An identity change invalidates the Reader generation, so queued events from a previous process cannot update the new selection. Runtime diagnostics retain discovery, build compatibility and connection as separate values.

The production Reader registry binds immutable layout contracts to exact build identity. The runtime worker binds a selected profile before reading gameplay objects. Map, team and position readers consume profile layouts. The remaining experimental native adapters are historical-only. [Reader profile architecture and compatibility matrix](READER_PROFILES.md)

### Local log projection (Beta v1.0.5.6)

`log_monitor.FileFollower` performs bounded historical bootstrap and reads new complete lines. `LogMonitor` owns a background file-only worker and provides a cached snapshot to `DeskBackend`. `log_projection` keeps history, event reports and native memory candidates distinct; the source is selected only for the exact unsupported 0.2.7 profile and detected client identity with automatic connection enabled. The Asuka projection never feeds log events into native `App.apply_reader`, automatic activity history or native encounter persistence. Map geometry is still a static catalog reference; the log position is a last-reported marker, and unknown fields stay unknown. See [LOCAL_LOG_READER.md](LOCAL_LOG_READER.md).

### Local log battle extension (v1.0.5.7)

`log_battle.py` decodes allowlisted structured records inside a reported own fight. `log_reader.py` maintains bounded session completion snapshots and `log_projection.py` separates them from historical bootstrap and native samples. `DeskBackend` publishes the local event projection, current catalog-name species candidates and exact model sprite resolution. The Log battles window is a current-session view, not a persistent activity journal. Native compatibility and persistent activity handling are unchanged.


### Beta v1.0.5.8

The local log projection retains a session-scoped, explicitly last-reported team through ordinary map transitions. Map/position and combat remain independently invalidated. Activity matching is a catalog projection of completed local-log records, distinct from native Activity Intelligence and its persisted history.


### Beta v1.0.5.9

The observed 0.2.7 Zanbamon raid had a group bridge header before the own combat marker, then an initial boss row and a structured raid formation. The final JSON and bridge result both reported `derrota_grupo`, while the generic field event reported `huida`. Preserve the explicit group defeat, not the generic field event. An ended fight can also finalize at a subsequent map boundary or new own fight. The formation stores only counts and a corroborated boss identity; opaque encounter IDs and player identities are discarded. Calendar matching requires a unique active Raid row with the same boss name and stage. Group slots do not establish ownership, and group damage or reward totals are not personal contribution. A result containing zero Bits and an empty reward list is not proof of reward ineligibility or receipt. Track the result and explicit credit independently. No persistent activity history or cooldown inference is enabled.

## Beta v1.0.6.0 – Reader health
`log_projection.project` selects historical or event evidence per field. `reader_health.report` describes publication state for all ten components separately from the native profile. The Desk exposes `reader.component_health` and `reader.local_log_monitor` in Tools & Diagnostics and exported diagnostics. The existing native gate and static catalog paths remain unchanged; this is not yet a unified independent runtime implementation of all ten Readers.
