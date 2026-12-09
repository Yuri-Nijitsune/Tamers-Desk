# Local Windows runtime validation

Run the validator in regular PowerShell on the Windows desktop where PranexWorld is running. It compares PowerShell process enumeration with Tamers Desk's native, limited-query discovery. It fingerprints the installed client files, selects the compatible static catalog using the application policy and reports the native Reader profile. It does not attach the live memory Reader or issue gameplay input.

## Capture while the game is running

```powershell
Set-Location 'E:\TamersDesk-Dev\TamersDesk'
$capture = Join-Path $env:LOCALAPPDATA ("TamersDeskRuntimeValidation\" + (Get-Date -Format 'yyyyMMdd-HHmmss'))
& .\Validate_Runtime.ps1 -GameRoot 'E:\Games\PranexWorld DW3' -OutputDirectory (Join-Path $capture 'before')
```

The command prints both report paths. The expected files are `$capture\before\runtime-report.txt` and `$capture\before\runtime-report.json`. Without `-OutputDirectory`, the wrapper creates a uniquely named folder under `%LOCALAPPDATA%\TamersDeskRuntimeValidation`. An existing report is preserved.

The wrapper uses the application checkout's `.buildenv` when available, then the Windows Python launcher or `python.exe`. To select an interpreter explicitly, supply `-PythonExe`. If Windows does not permit the PowerShell wrapper under the current policy, use the Python entry point directly from the same directory:

```powershell
& "$env:LOCALAPPDATA\Python\pythoncore-3.14-64\python.exe" -B -m companion.runtime_validator --game-root 'E:\Games\PranexWorld DW3' --output-directory (Join-Path $capture 'before')
```

The example interpreter path is the Windows Python installation observed on this machine. Another Python 3 interpreter supported by Tamers Desk can run the same module. The validator uses standard-library modules and collects only PranexWorld client and launcher identities, the relevant build and catalog metadata, and diagnostic statuses. Reports stay local. Review executable paths before sharing them.

## Check startup and recovery

1. With the game still running, start or restart Tamers Desk using `Start_Tamers_Desk.bat`. In **Tools & Diagnostics**, enable **Developer Mode** and open **Reader**. Check that the selected executable matches `E:\Games\PranexWorld DW3\cliente\PranexWorld-DW3.exe`. The launcher appears separately. For the currently observed build, expect **Game detected**, an unsupported Reader, and catalog **v18** available for static views.
2. Leave Tamers Desk open and restart the game manually through its normal launcher. A process that exits should lose its live connection and observations. A new process should be detected with a new creation timestamp, even if Windows reuses the PID. For an unsupported build, live fields remain unavailable while static views stay available. There is no fresh gameplay value to compare on this build. The synthetic suites cover stale observation suppression.
3. Run the second capture in the same PowerShell window:

```powershell
& .\Validate_Runtime.ps1 -GameRoot 'E:\Games\PranexWorld DW3' -OutputDirectory (Join-Path $capture 'after') -BaselineReport (Join-Path $capture 'before\runtime-report.json')
```

The second report is written to `$capture\after\runtime-report.txt` and `$capture\after\runtime-report.json`. It compares PID, creation time and installed build fingerprint with the first capture. A different process instance establishes that a restart was observed by discovery. Reader connection and gameplay values require separate observations from the application.

For the direct Python entry point after restart, use `--output-directory (Join-Path $capture 'after') --baseline-report (Join-Path $capture 'before\runtime-report.json')`.

## Evidence and limits

The user observed the client as `PranexWorld-DW3` (PID 6652) and the separate launcher as `PranexWorld DW3 Launcher` (PID 28364), both in Windows session 7. These PIDs record one observation. The alternate historical client name was absent during that check. Codex also ran in session 7 and still could not enumerate the game processes. The evidence establishes restricted process visibility in the Codex environment. It does not identify a different Windows session as the cause.

A validator smoke run through the Python entry point in Codex generated both reports, recognized the installed build as unsupported and selected v18. Both discovery methods saw no visible client from the restricted execution environment. The PowerShell wrapper parsed successfully, and the sandbox's authorization manager blocked execution of the script file. The direct entry point used the same validator and PowerShell process query under the existing restrictions. A normal-desktop capture and application restart sequence remain to be verified.

The validator has no new source of live observations. The established native layout remains valid only for the historical profile, and the current 0.2.7 build has no validated profile. The [Reader component assessment](READER.md#build-compatibility-in-beta-v1051) records individual evidence requirements. Each of the ten components remains untested and disabled for 0.2.7.

## Confirmed normal-desktop capture

The user reported that the capture at **2026-12-09 16:57:11.995665 UTC** matched the client and launcher identities between native discovery and PowerShell, with no discovery errors. Catalog v18 was compatible and the Reader connection was `not_tested`. Reuse that JSON file as `-BaselineReport` if checking a later manual restart. The `runtime-report.txt` and `runtime-report.json` generated by the after-restart command above establish whether the two captures refer to different process instances. A game restart and actual Reader reconnection were not verified in this assessment. [Normal-desktop capture details](READER.md#confirmed-desktop-discovery-and-027-recovery-gate)
