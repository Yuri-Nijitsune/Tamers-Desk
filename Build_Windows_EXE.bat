@echo off
setlocal
cd /d "%~dp0"
where py >nul 2>nul
if errorlevel 1 (
  python -m venv .buildenv || goto fail
) else (
  py -3 -m venv .buildenv || goto fail
)
.buildenv\Scripts\python.exe -m pip install "pyinstaller>=6.11,<7" "Pillow==12.2.0" || goto fail
.buildenv\Scripts\python.exe build_windows.py || goto fail
echo Build and frozen startup check passed. See release folder.
pause
exit /b 0
:fail
echo Build failed. Do not distribute an old release as a new build.
pause
exit /b 1
