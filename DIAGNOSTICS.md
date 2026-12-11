# Diagnostics

## What persists

| Data | Ownership and purpose |
| --- | --- |
| `logs/events.jsonl` | Operational events with session IDs. Rotation and cleanup bound retention. |
| `activity_tests/` | Manual, opt-in measurement reports from `companion/activity.py`. |
| `activity_history/` | Per-observation JSON from `companion/activity_intelligence.py`. Atomic updates preserve partial observations. A subsequent load can mark unfinished records interrupted. |
| Diagnostic ZIP | User-generated preview and export. Contents depend on selected categories, current session evidence and available reports. |

These paths are relative to the app data directory, normally `%LOCALAPPDATA%/TamersDesk` on Windows. The Activity Calendar displays up to 20 automatic observations. When activity export is explicitly selected, `activity_tests.json` contains manual reports and up to 50 automatic observations. Preserve report and history retention independently of event-log rotation. The diagnostic summary uses selected session evidence for troubleshooting.

## Collect and interpret

Catalog diagnostics report the installation version, installed data fingerprint, candidate fingerprints, selected snapshot and fallback status. A verified compatibility state records a manifest and resource fingerprint match. Signature verification and server authority have separate fields.

Reader diagnostics distinguish process detection from a current validated connection. They record the composite build, GameAssembly and metadata fingerprints when available, the recognized profile, and a per-component compatibility assessment. A repeat check for the same unchanged unsupported build is suppressed. Historical events and activity records remain available.

The Reader tab and the local ZIP's `runtime_report.json` report the configured paths, visible client and launcher candidates, executable identity and selection result, build compatibility, connection state and last attempt and successful observation timestamps. An empty process list describes the discovery environment's visibility. See [the user-session verification command](READER.md#beta-v1053-process-discovery).

Use [the standalone runtime validator](RUNTIME_VALIDATION.md) for a normal-desktop process and build snapshot without opening Tamers Desk. It exports a text report and a separate JSON report, and can compare a later capture with a pre-restart baseline.

Open diagnostics from Tamers Desk, select the categories needed for the issue, generate the preview and review the contents before exporting a local ZIP. Activity evidence is opt-in. Reports can include local identity, activity details and system context. Keep personal data and tester logs out of commits, release bundles and shared examples. Use synthetic fixtures for reproducible regressions.

For a reader issue, record the app version, platform, game build where known, reader state and steps that reproduce it. To investigate a battle observation, use the manual field scenario in [README_DE.md](README_DE.md) and distinguish a candidate, a user-confirmed result and a user-confirmed reward. Keep interrupted records intact and explain the evidence gaps. Export is local and requires a separate user action to share.

## Reader Core Stability (v1.0.6.0)
The `reader.component_health` section contains one row per component with observation source, status, native compatibility status, reason and observation timestamp where available. `reader.local_log_monitor` reports following/waiting/error, recognized event count, duration of last changed poll and unexpected failure count. It does not expose raw log lines or exception messages. Poll duration is not end-to-end event latency.
