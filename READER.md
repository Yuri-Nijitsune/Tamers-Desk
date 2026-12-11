# Reader evidence

The Windows reader uses query and read access in `companion/live.py`. Keep access strictly read-only. Game automation, memory modification and manipulation of server communication are prohibited. Linux tests exercise fixture and offline paths.

For Beta v1.0.5.5, see the [production profile definitions and 0.2.7 compatibility matrix](READER_PROFILES.md).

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

## Beta v1.0.5.2 recovery assessment

The configured Windows installation still has the same 0.2.7 native build and compatible static catalog v18. The installation guide describes online play through the launcher. The public game and support pages do not document a local telemetry or companion interface. The available Windows query and read interface is already used by the historical Reader. It does not establish a native layout for a different build. [PranexWorld game overview](https://pranexworld.com/en/juego/) · [PranexWorld support FAQ](https://pranexworld.com/en/apoyar/)

Codex's shell did not list a PranexWorld client. Beta v1.0.5.3 verification found that this view could omit the running client, as documented below. The disk-only startup check identified 0.2.7 and refused live reads before opening a process. None of the ten components in the table above gained new live evidence. The historical layout remains an experimental reader profile, and the five incompatible historical TypeInfo slots documented above remain the blocker for reusing those roots. Catalog v18 can supply stage names and static definitions. Current map, roster, coordinates, combat and personal state still require fresh observations from a validated source.

The Desk now expires queued observations from their original timestamp. Its publication path removes data for unsupported components before showing or recording them. In particular, a held map cannot appear on an unsupported build, and the Tech-Scanner clears independently of the battle view.

Field comparisons remain open. With an authorized observation source and an operator already playing normally, compare the map and roster at startup and after reconnect. Compare map and position through a manual transition, team changes through the normal menu, and battle and enemy state at entry and exit. Check that the corresponding fields become unknown when observations stop. Use the component-specific checks above for inventory, cards, quests and activity.

## Beta v1.0.5.3 process discovery

The desktop window inventory confirmed both `E:\Games\PranexWorld DW3\cliente\PranexWorld-DW3.exe` and `E:\Games\PranexWorld DW3\PranexWorld DW3 Launcher.exe` were open. PowerShell and the Win32 Tool Help snapshot in the Codex execution environment each saw five processes in the restricted view, with the shell in session 7. Both omitted the game processes. The previous `tasklist` command failed there with a credential error, and the CIM query could not access a CIM resource. These are execution-environment limitations. The desktop window inventory did not supply the game PID or Windows session ID.

Tamers Desk uses Tool Help for process listing and opens only a limited-query handle to candidate clients for image path, session ID and creation time. A launcher is reported separately. A same-named executable outside the configured client folder or a recycled PID cannot be selected as the Reader target. Enumeration failure and access denied remain distinct from an empty visible result. Build validation is a subsequent check and leaves a detected process visible even when the Reader cannot connect. The Reader's existing query/read rights and build allowlist still apply. [Microsoft Tool Help reference](https://learn.microsoft.com/en-us/windows/desktop/api/tlhelp32/nf-tlhelp32-createtoolhelp32snapshot) · [Microsoft process access rights](https://learn.microsoft.com/en-us/windows/desktop/ProcThread/process-security-and-access-rights)

To confirm the user-session IDs and paths, run this from a regular PowerShell window on the same desktop as the game:

```powershell
Get-Process -Name 'PranexWorld-DW3','PranexWorld DW3','PranexWorld DW3 Launcher' |
    Select-Object ProcessName, Id, Path, SessionId
```

The installed files still identify the unsupported 0.2.7 native build, and the isolated static index still selects v18. A normal-session Tamers Desk restart with the game open and reconnection after a manual game restart remain field checks. Every 0.2.7 live component still has its untested, disabled status listed above.

## Beta v1.0.5.4 local validator

Use the [local runtime validation workflow](RUNTIME_VALIDATION.md) to compare native discovery and PowerShell before and after a manual game restart. The user's normal PowerShell saw both game processes in session 7, the same session ID reported inside Codex. The source of the visibility restriction beyond that execution environment remains unestablished. The validator separates process visibility, static compatibility and expected Reader availability without starting a Reader connection.

## Confirmed desktop discovery and 0.2.7 recovery gate

The user supplied the results of a normal-desktop Beta v1.0.5.4 capture from **2026-12-09 16:57:11.995665 UTC**. Native discovery and PowerShell agreed on the client and launcher identities in session 7. The observed client PID was 6652 and the launcher PID was 28364. The capture reported no discovery errors, selected compatible catalog v18, and classified the installed native build above as unsupported. Its Reader connection field was `not_tested`. Desktop process discovery is established for this observation.

### Source assessment

The installation guide and public materials reviewed did not document a companion API, supported telemetry export, or permission to apply the historical native layouts to 0.2.7. The installed client directory exposed no documented runtime feed. The visible Unity `Player.log` was empty at inspection and `Player-prev.log` was historical. Neither supplied a documented, fresh observation contract. Static catalog and map files can resolve names and identifiers once a live source supplies them. A process handle alone supplies no gameplay values. [PranexWorld game overview](https://pranexworld.com/en/juego/) · [PranexWorld support FAQ](https://pranexworld.com/en/apoyar/)

The historical metadata reports bind typed roots and dictionary metadata to the old assembly and metadata hashes. The 0.2.7 fingerprints differ, and the previous read-only comparison found zero of five old TypeInfo slot values at their recorded locations. Keep the old profile pinned. Reuse typed-evidence validation, active-save binding checks, sample consistency and expiry, and static name resolution with a new supported data source. [Historical TypeInfo evidence](TYPEINFO_VALIDATION.json) · [Historical dictionary evidence](DICTIONARY_METADATA_VALIDATION.json)

| Component | 0.2.7 state | Evidence still needed |
| --- | --- | --- |
| Current map | Untested, disabled | Authorized active stage with current save or session identity. Compare two distinct stages and a return transition against the visible game. |
| Live Team Tracker | Untested, disabled | Active roster and stable slot identity across a team change. |
| Player position | Untested, disabled | Current player coordinates bound to the same map and session, with known units and axes. |
| Battle detection | Untested, disabled | Active battle identity and consistent entry and exit observations. |
| Enemy identification | Untested, disabled | Confirmed enemy slots tied to that active battle. |
| Tech-Scanner | Untested, disabled | Validated combat fields and their distinction from static technique references. |
| Personal inventory | Untested, disabled | Active-save item counts and container semantics. |
| Card collection | Untested, disabled | Typed collection and deck evidence. The old TypeInfo locations cannot establish it on this build. |
| Quest state | Untested, disabled | Active-save quest flags and conditions with known semantics. |
| Activity Intelligence | Untested, disabled | Independently validated battle and personal observations, with reward and outcome evidence. |

No live component was restored in this assessment. The runtime control remains closed for 0.2.7 until a developer-supported feed or explicitly authorized build-specific Reader contract is available and the first map observations can be checked in normal gameplay.

- Use the active build, current binding, freshness and structural cross-checks before publishing observations. Handle unavailable, stale, unsupported and ambiguous evidence explicitly. A static map hint may prioritize candidates. Preserve unknown live opponents.
- `static_roots.py`, the personal and card readers, and `position_reader.py` expose typed or cross-checked evidence with scope limits. Metadata reports support structure and build provenance. Live values require runtime verification. [TYPEINFO_VALIDATION.json](TYPEINFO_VALIDATION.json) · [DICTIONARY_METADATA_VALIDATION.json](DICTIONARY_METADATA_VALIDATION.json)
- Activity Intelligence consumes stable, cross-checked battle candidates while the Battle Reader is enabled. Enemy sequence, map and static group names provide matching candidates. Overlap between Raid and NPC definitions stays visible. Type-checked completion and recognized strings can supply experimental outcome candidates on known builds.
- A record can settle after 30 seconds of stable idle. Map or binding changes and a new fight during settling can interrupt a record. The local scope is based on nickname and installation context. Treat it as local identity.
- Item and Bits deltas and EXP changes for comparable slots and species are net changes. Bits alone cannot establish victory or reward. Enemy HP loss cannot establish personal raid damage. Leave missing statistics, values and outcomes unknown.
- A matched activity can be manually confirmed after observation completes. Local timing requires explicit victory and activity reward confirmation and a supported rule. The baseline uses 24 hours for eligible Leader records and applicable static rules for card duels, including 20 hours where specified. Keep unknown schedules and server eligibility unknown.

See [DIAGNOSTICS.md](DIAGNOSTICS.md) for evidence retention and [KNOWN_ISSUES.md](KNOWN_ISSUES.md) for open verification.

### Independent local log source (Beta v1.0.5.6)

The 0.2.7 native profile remains disabled. The user validated an independent local Player.log event stream in normal Windows gameplay. Asuka now uses the separately labeled log projection for last reported map, team, Bits and single initial opponent data; see [LOCAL_LOG_READER.md](LOCAL_LOG_READER.md). This neither validates native offsets nor provides continuous movement or battle stats. The Windows integrated UI still requires field testing.

## Beta v1.0.5.7 – Local log battle extension

The separate log projection accepts structured client battle events with explicit slot and species IDs, last reported resource changes, and result/credit observations. This does not enable native Reader capabilities. Base team species obtained from unique catalog-name matches are candidates only. Session-only battle statistics do not activate the historical activity tracker or infer personal raid contributions, item ownership or cooldowns. See [LOCAL_LOG_READER.md](LOCAL_LOG_READER.md#beta-v1057--structured-battle-observations-and-local-sprites).


### Beta v1.0.5.8 local log observations

The local log roster is retained across ordinary map changes with unchanged observation time and an awaiting-update marker. Completed battle context may support local calendar candidates; no native permission or validation state changes. See [LOCAL_LOG_READER.md](LOCAL_LOG_READER.md).


### Beta v1.0.5.9 local raid observations

The observed 0.2.7 Zanbamon raid had a group bridge header before the own combat marker, then an initial boss row and a structured raid formation. The final JSON and bridge result both reported `derrota_grupo`, while the generic field event reported `huida`. Preserve the explicit group defeat, not the generic field event. An ended fight can also finalize at a subsequent map boundary or new own fight. The formation stores only counts and a corroborated boss identity; opaque encounter IDs and player identities are discarded. Calendar matching requires a unique active Raid row with the same boss name and stage. Group slots do not establish ownership, and group damage or reward totals are not personal contribution. A result containing zero Bits and an empty reward list is not proof of reward ineligibility or receipt. Track the result and explicit credit independently. No persistent activity history or cooldown inference is enabled.

## Beta v1.0.6.0 – stability baseline
All ten components now have separate observation statuses. Local log map/team/battle reports are usable within their limited contracts; coordinates are event-based, Bits do not establish inventory ownership, and scanner stats are incomplete. Card collection and quest state lack validated dynamic sources. Session battle records are not a persistent activity history. Native 0.2.7 compatibility remains unsupported; no offsets or capabilities were enabled.

### v1.0.6.1 partial menu and battle observations
Use the local log to project explicit order changes, successful equipment slot assignments, last item use, encounter-level reports and applied battle stat modifiers. No item quantity or ownership is reconstructed from deltas. A menu event does not refresh the original resource snapshot. Do not equate encounter level with species-specific level, or modifiers with base stats. See LOCAL_LOG_READER.md. Native profile remains disabled for 0.2.7.
