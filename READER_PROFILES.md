# Build-specific Reader contracts

Beta v1.0.5.5 introduces an immutable production profile registry in `companion/reader_profiles/`. It matches the composite build, assembly and metadata hashes and, where recorded, the metadata format. Unrecognized builds receive the unsupported profile. Synthetic profiles stay outside production selection.

The historical Reader remains experimental and retains its exact allowlist. Its typed map and active-save links, party list and slot layouts, position offsets, and TypeInfo slots now live with the historical profile. The first three decoders consume the selected profile. Later combat, personal, card and activity readers still use their historical implementations and remain pinned to that profile. Their remaining layout assumptions are listed below.

Each component records its capability, evidence and required validation independently. Evidence states are unsupported, unverified, offline validated and runtime validated. Stale and unavailable are separate runtime states. Offline evidence alone cannot enable a component on a new build. The historical enablement is explicitly grandfathered and keeps its existing runtime cross-checks.

## Installed 0.2.7 offline evidence

The installed assembly is an AMD64 PE image. Its metadata header has magic `0xFAB11BAF` and version **39**. The build, assembly and metadata digests match the previously observed 0.2.7 installation. Exact null-delimited names for `EstadoPartida`, `PosicionMapa`, `CampoRaiz`, `MapaCampo`, `ActorCampo`, `DigimonPartida`, `ControladorPelea`, `AlmacenCartas`, and `ReporteBugHud` are present in the metadata bytes. Their presence does not establish type identity, field layouts, object links or current values. The previous binary comparison found zero of the five historical TypeInfo values at their old locations. The historical reports retain digests and selected layout evidence. They do not establish the historical metadata header version.

| Component | Historical assumptions and checks | 0.2.7 evidence and required validation |
| --- | --- | --- |
| Current map | Managed class name, namespace and self-links. Typed saved-position object with a managed UTF-16 stage string. CampoRaiz links the same save, stage, map and player actor. The stage must exist in the static index and the binding must be unique and stable. | Relevant names occur in metadata and catalog v18 can look up stage IDs. Neither the object relationships nor their offsets are verified. Establish the active save and stage from an authorized source, then verify multiple map transitions. |
| Live Team Tracker | Active-save `List<DigimonPartida>`, bounded backing pointer array, stable list header, unique slots, managed names, signed integer identity and HP/MP/level/EXP fields. Status is unavailable in the historical decoder. | `DigimonPartida` occurs in metadata. List layout, slot semantics and stat representation are unverified. Compare a roster, one team change and visible stats. Leave unavailable fields unknown. |
| Player position | Typed actor connected to the active map, player ID, two 32-bit floats for X/Z, signed integer direction, finite bounds, and an actor and map recheck. | `ActorCampo` occurs in metadata. Coordinate offsets, units and direction are unverified. Validate the actor and map association, then compare multiple positions and a map transition. |
| Battle detection | Historical request counter and optional typed HUD controller root. Typed controller and save links, stable combat candidates and bounded polling during transitions. | `ControladorPelea` occurs in metadata. The historical static-root slots are incompatible at their recorded locations. Establish controller association and independently observe battle entry and exit. |
| Enemy identification | Typed combat containers and member objects, bounded collections, species and stable slot checks, current combat and active-save relationship. | No current runtime collection or enemy layout has been established. Validate opponent IDs, slot changes and combat identity. |
| Tech-Scanner | Current validated enemy, historical live stat layout and separate catalog technique and enemy references. Observations expire with the battle. | Catalog references are available. Runtime stat types, offsets and slot identity remain unverified. Compare visible combat stats and clear them on exit. |
| Personal inventory | Typed save and history roots, bounded dictionary metadata and entry stride, key/value types, bag and equipment links, stable repeated values. | Historical dictionary field metadata and member stride remain specific to the old binaries. Verify 0.2.7 container structure and quantities against the active inventory. |
| Card collection | Historical TypeInfo roots and typed card/client containers, array or deck layouts, supported ID bounds, initialization and repeated count checks. | `AlmacenCartas` occurs in metadata. Neither the old root locations nor a replacement collection binding is verified. Compare the active collection and a visible count change. |
| Quest state | Active-save history object, dictionary flags and variables with typed values, scenario field, repeated samples and explicit progress evidence. | Static quests are available. The runtime flag, scenario and active-save layout is unverified. Compare transitions already visible in the quest UI. |
| Activity Intelligence | Historical typed battle outcome and optional client roots, scoped battle and personal samples, and explicit reward confirmation. | No validated upstream 0.2.7 observations exist. Validate battle identity, rewards and outcomes independently. HP loss alone cannot attribute personal raid damage, and a Bits change alone cannot establish victory or rewards. |

Build-independent logic includes catalog lookups, bounds and plausibility checks, duplicate detection, freshness, scoped history, and distinguishing unknown values from observed values. Native memory addresses, type identities, pointer relationships, encodings and container layouts must come from the selected build's contract.

## Verification gate

The 0.2.7 profile records ten unverified capabilities and supplies no native field offsets. The installed files matched this profile offline. Synthetic fixtures exercise a map transition and an ambiguous binding with a relocated field, distinct team and position layouts, and stale map association. These fixtures exercise decoder behavior. They contain no 0.2.7 runtime observations.

Use the [existing Windows runtime validator](RUNTIME_VALIDATION.md) when a build changes, or to compare processes after a manual restart. The validator reports profile evidence and native availability alongside the static catalog. It does not collect gameplay observations. Your existing desktop report establishes 0.2.7 process discovery, so another process capture is unnecessary for the map milestone.

Once an authorized 0.2.7 observation source is available, start in a visible named area, move normally to a second named area, and return or reconnect. Compare each fresh candidate with the game UI and verify that the previous map clears when the active association changes. Only then consider enabling the map capability independently of the team and position capabilities.

## Local 0.2.7 declaration audit (post-v1.0.5.5 developer update)

The uploaded three-file archive was verified against the composite fingerprint and assembly/metadata hashes in the existing profile. Its metadata uses the v39 section offset/size/count encoding, with the observed 31-section header and 76-byte type / 10-byte field records. All 15,800 type records and 71,501 field records passed token, string-reference, section-bound and field ownership checks. The nonempty type field ranges form an exact partition of the field table.

`READER_027_DECLARATIONS.json` records a targeted, reproducible declaration audit. It confirms one matching namespace/type record for each of the six types used by the first three Reader components, and the selected named fields are declared by those types. This does not establish field data types, instance offsets, managed container layouts, active-save relationships, or permission to access live data. The declared field order is not a native memory layout. No production profile is changed or enabled by the audit.

Run the developer-only tool with the provided three-file archive or a local client directory:

```powershell
python devtools/audit_reader_metadata.py --client-dir 'E:\Games\PranexWorld DW3\cliente' --output reader-declarations.json
```

Format reference: [Cpp2IL metadata header](https://github.com/SamboyCoding/Cpp2IL/blob/development/LibCpp2IL/Metadata/Il2CppGlobalMetadataHeader.cs), [type definitions](https://github.com/SamboyCoding/Cpp2IL/blob/development/LibCpp2IL/Metadata/Il2CppTypeDefinition.cs). The auditor only supports the observed v39 record encoding; it is not a general-purpose IL2CPP parser. Unsupported layouts and malformed records are rejected. No raw game files or memory values are included in the report or developer update.

The remaining Current Map milestone requires an authorized live observation source and independent gameplay validation. Do not copy the historical native offsets into the 0.2.7 profile on the basis of these declarations.
