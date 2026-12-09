# Build and release Tamers Desk

## GitHub Actions

The **CI and Windows build** workflow runs Linux unit and GUI tests on pull
requests and pushes to `main`. A new CI run cancels an older run for the same
pull request or branch. Windows release builds run independently.

To build Windows x64, open **Actions → CI and Windows build → Run workflow** and
select the branch or tag to build. GitHub makes manual dispatch available once
the workflow is on the default branch. Pushing a version tag matching `v*`
also starts a Windows build.

The Windows runner uses Python 3.12 x64 and Pillow 12.2.0. It runs
`build_windows.py`, which runs the unit and GUI suites, packages Tamers Desk
with PyInstaller, and smoke-tests the packaged EXE. For a local Windows build,
run `Build_Windows_EXE.bat` from the source checkout and find the output in
`release/`.

## Download and verify

1. Open the successful Windows run in **Actions** and download
   **Tamers-Desk-Windows-x64** under **Artifacts**.
2. Extract the downloaded artifact. It contains the versioned Windows ZIP,
   `SHA256.txt`, `BUILD_ENVIRONMENT.txt`, and `smoke.json`.
3. Run this in PowerShell from the extracted artifact directory to check the
   inner ZIP against `SHA256.txt`.

   ```powershell
   $expected, $zip = (Get-Content -LiteralPath 'SHA256.txt' -Raw).Trim() -split '\s+', 2
   $actual = (Get-FileHash -LiteralPath $zip -Algorithm SHA256).Hash
   if ($actual -ne $expected) { throw "SHA-256 mismatch for $zip" }
   Write-Output "SHA-256 verified for $zip"
   ```

4. Extract the verified inner ZIP in full and start `TamersDesk.exe` from
   the extracted `TamersDesk` folder. Keep its `_internal` folder alongside it.

Artifacts are retained for 14 days. For a failed Windows run, check the job
log and **Tamers-Desk-Windows-x64-diagnostics** under **Artifacts** when
available. That artifact contains the build log and any available build
environment or smoke-test report.

## Publish a release

1. From the approved release commit on `main`, create and push a version tag
   matching the application version in `companion/__init__.py`. For example,
   for application version `1.0.5.4-beta`, the tag is `v1.0.5.4-beta`.

   ```sh
   git tag -a v1.0.5.4-beta -m "Tamers Desk v1.0.5.4-beta"
   git push origin refs/tags/v1.0.5.4-beta
   ```

2. Open the tag's Actions run. Download the package after the Windows job
   succeeds and verify its checksum. Complete the Windows field test with
   the game before public distribution.
3. Create a GitHub Release for that tag and attach the verified Windows ZIP
   and `SHA256.txt`. Mark beta builds as prereleases. Publishing is a manual
   step.
