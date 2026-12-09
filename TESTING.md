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

For manual UI inspection use `python main.py --demo` or `python main.py --offline` with a graphical display. Pass `--state` with a temporary path to isolate Desk preferences. Review [UI_GUIDELINES.md](UI_GUIDELINES.md) for layout coverage and [README_DE.md](README_DE.md) for the existing Windows field workflow.
