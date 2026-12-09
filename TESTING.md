# Development and testing

Windows x64 is the product platform. Use Linux for source development and compatible automated testing. The existing suites use standard-library `unittest`. Windows packaging has its own dependencies in [Build_Windows_EXE.bat](Build_Windows_EXE.bat) and runs on Windows.

## Cloud installation configuration

The workspace needs `/workspace/Tamers-Desk` and the read-only reference checkout `/workspace/PranexWorld-GameData`. Use a Python 3 installation with `venv`, SQLite and Tkinter available. The verified interpreter was Python 3.12.14. Bootstrap once per Cloud instance and reuse its isolated environment. The existing installation stores Xvfb under `.tamers-desk-cloud/xvfb/usr/bin`.

Use this complete Bash installation script for the saved environment. A fresh base image needs either system Xvfb and xauth or configured Debian package indexes for the user-level Xvfb fallback. Provision missing system libraries, Tk support or xauth in the base environment before running the script. The script reuses the existing Xvfb layout and does not install pytest.

```bash
#!/usr/bin/env bash
set -euo pipefail

cloud_root=/workspace/.tamers-desk-cloud
mkdir -p "$cloud_root"

if [[ ! -x "$cloud_root/venv/bin/python" ]]; then
    python -m venv "$cloud_root/venv"
fi
"$cloud_root/venv/bin/python" -m pip --disable-pip-version-check --no-cache-dir install 'Pillow==12.2.0'

export PATH="$cloud_root/venv/bin:$cloud_root/xvfb/usr/bin:$PATH"
if ! command -v Xvfb >/dev/null || ! command -v xvfb-run >/dev/null; then
    xvfb_download="$(mktemp -d)"
    trap 'rm -rf -- "$xvfb_download"' EXIT
    (cd "$xvfb_download" && apt-get download xvfb)
    dpkg-deb -x "$xvfb_download"/xvfb_*.deb "$cloud_root/xvfb"
fi

command -v Xvfb xvfb-run xauth
xvfb-run -a python -B - <<'PY'
import sqlite3
import tkinter
import unittest
from PIL import Image, ImageTk, __version__

assert __version__ == "12.2.0"
with sqlite3.connect(":memory:") as db:
    assert db.execute("SELECT json_valid(?)", ("{}",)).fetchone() == (1,)
root = tkinter.Tk()
try:
    photo = ImageTk.PhotoImage(Image.new("RGB", (4, 4)), master=root)
    assert photo.width() == 4
    print("SQLite", sqlite3.sqlite_version, "Tk", root.tk.call("package", "present", "Tk"))
finally:
    root.destroy()
PY
```

## Cloud start skill configuration

For a saved start skill, use the following as its complete `SKILL.md`. The PATH export applies to each new command shell. Run the installation script first if its checks fail.

```markdown
---
name: tamers-desk-cloud-start
description: Use the isolated Tamers Desk Cloud development and test environment.
---

Run commands from `/workspace/Tamers-Desk`. Prefix each new shell command with:

    cd /workspace/Tamers-Desk || exit
    cloud_root=/workspace/.tamers-desk-cloud
    export PATH="$cloud_root/venv/bin:$cloud_root/xvfb/usr/bin:$PATH"
    export PYTHONDONTWRITEBYTECODE=1
    test "$(command -v python)" = "$cloud_root/venv/bin/python" || exit 1
    python -c 'from PIL import __version__; assert __version__ == "12.2.0"' || exit 1
    command -v Xvfb xvfb-run xauth >/dev/null || exit 1

Use the suite commands and installation script in TESTING.md. Treat
PranexWorld-GameData as a read-only reference. Run Windows packaging on Windows.
```

## Existing suites

With the start configuration applied, run from the application checkout.

```bash
python -m unittest discover -s tests -p 'test_*.py'
xvfb-run -a python -m unittest discover -s tests -p 'gui_*.py'
```

| Suite | Expected Beta v1.0.4 | Actual for application commit `a624d2c` |
| --- | ---: | --- |
| Unit | 342 | 342 passed |
| GUI under Xvfb | 45 | 45 passed |

This Cloud run verified SQLite 3.53.1 and JSON support, Tcl/Tk 9.0.4, and creation of a Pillow 12.2.0-backed Tk image under Xvfb. The results match the historical counts in [TEST_RESULTS.txt](TEST_RESULTS.txt). The run covered Linux tests. Windows packaging, Windows DPI and live gameplay verification remain open.

## Beta v1.0.5 validation

| Suite | Tests passed |
| --- | ---: |
| Complete unit suite | 353 |
| Complete Tk GUI suite | 45 |

These runs used Windows Python 3.14 with Pillow 12.2.0. The unit regressions cover fingerprint selection, table authority, changed manifests, persistence, the local 0.2.7 projections, Genbu, one-time rewards, Dorumon and unresolved doors. The GUI suite exercises source mode with fixtures. Windows packaging, packaged DPI checks and live gameplay remain open.

A separate read-only smoke test imported 5,211 JSON files from the installed PranexWorld 0.2.7 into an isolated SQLite database. It projected 165 profiles, 278 enemy definitions, 440 groups, 705 techniques and 217 maps. All 14 catalog snapshots were incompatible with the installed fingerprint. The historical 0.2.6 manifest selected v15. The smoke test verified the Genbu group, four northern one-time sources, Dorumon lookup data, unresolved doors and sampled dialogue, NPC, sprite and arena records.

For manual UI inspection use `python main.py --demo` or `python main.py --offline` with a graphical display. Pass `--state` with a temporary path to isolate Desk preferences. Review [UI_GUIDELINES.md](UI_GUIDELINES.md) for layout coverage and [README_DE.md](README_DE.md) for the existing Windows field workflow.

## Beta v1.0.5.1 validation

The complete suites passed with **359 unit tests and 46 Tk GUI tests** on Windows Python 3.14 and Pillow 12.2.0. New regressions cover exact build matching, rejecting unverified builds before process access, retaining legacy support, suppressing repeated retries, selecting v18, and distinguishing game detection from reader connection in the Desk.

The Windows read-only smoke test imported **5,213 JSON files**, selected catalog **v18** in the SQLite index and both static projections, and confirmed the expected catalog hash. The unsupported 0.2.7 reader startup reported the build hashes and stopped before process access. Runtime behavior, packaged Windows DPI and the Windows release build remain unverified. [Component assessment](READER.md#build-compatibility-in-beta-v1051)

## Beta v1.0.5.2 validation

Windows Python 3.14 passed the complete suites with **361 unit tests and 47 Tk GUI tests**. Synthetic cases exercised a delayed map event, component-specific publication, a live-to-unsupported transition and a Tech-Scanner-only compatibility change.

The installed 0.2.7 client files reproduced the startup gate before process access, and an isolated static import indexed **5,213 JSON files** and selected **v18**. No live client was available to validate startup, reconnect or gameplay observations. The tests used fixtures and did not update existing user settings, activity or diagnostic files.

## Beta v1.0.5.3 validation

The complete Windows suites passed with **370 unit tests and 47 Tk GUI tests**. Process fixtures covered an unsupported running build, a launcher without a client, a missing installation, an incorrect executable path, multiple candidates, enumeration failure, access denied, PID reuse and stale attachment. The GUI verified that process detection and an unsupported Reader can appear together without publishing stale live data.

The desktop inventory verified the running launcher and client paths. PowerShell and Tool Help inside Codex could not enumerate either process, although the limited-query probe could read the shell-side Python process identity. The disk-only build check recognized the installed unsupported build. A fresh isolated index imported **5,213 JSON files** and selected **v18**. Application restart and game restart/reconnection in the user's desktop session remain unverified. [Discovery evidence and local command](READER.md#beta-v1053-process-discovery)

## Beta v1.0.5.4 validation

The complete Windows suites passed with **378 unit tests and 47 Tk GUI tests**. Validator tests cover same-session visibility differences, denied identities, enumeration errors, separate launcher comparison, reused PIDs, report formats and output protection.

A Windows smoke run of the direct Python entry point generated both reports against the installed 0.2.7 files. It selected catalog v18, classified the native build as unsupported and reported that neither enumerator could see a client from Codex's session 7 execution environment. The PowerShell wrapper parsed without errors. Codex's authorization manager blocked running the script file. Normal-desktop capture and real-client reconnect remain unverified. [Local instructions and expected reports](RUNTIME_VALIDATION.md)

The subsequent user-run desktop capture confirmed native and PowerShell process discovery agreed in session 7. A new complete Windows suite run passed **378 unit tests and 47 GUI tests**. A separate static audit imported **5,213 JSON files**, selected v18 in both projections, and found no absent catalog table among the 35 referenced module keys. No live gameplay observations or reconnect tests were performed. [Reader assessment](READER.md#confirmed-desktop-discovery-and-027-recovery-gate) · [Catalog audit](GAME_DATA.md#catalog-v18-fallback-audit)
