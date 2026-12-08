"""Build a Windows x64 release from source; never bundle local game/user data."""
import hashlib
import json
import os
import platform
import shutil
import struct
import subprocess
import sys
import tempfile
import zipfile
from pathlib import Path
from companion import VERSION, APP_NAME, APP_SLUG, FILE_PREFIX, DISPLAY_VERSION

ROOT = Path(__file__).resolve().parent


def run(*args, **kw):
    subprocess.run([str(x) for x in args], cwd=ROOT, check=True, **kw)


def package(dist, output):
    """Only the fresh PyInstaller output and public instructions go into the ZIP."""
    dist, output = Path(dist), Path(output)
    if not (dist / f'{APP_SLUG}.exe').is_file() or not (dist / '_internal').is_dir():
        raise ValueError('Incomplete one-folder build')
    with zipfile.ZipFile(output, 'w', compression=zipfile.ZIP_DEFLATED) as z:
        for p in sorted(dist.rglob('*')):
            if p.is_file():
                z.write(p, APP_SLUG+'/' + p.relative_to(dist).as_posix())
        z.write(ROOT / 'QUICKSTART.txt', APP_SLUG+'/QUICKSTART.txt')
        z.write(ROOT / 'BETA_NOTES.md', APP_SLUG+'/BETA_NOTES.md')
    with zipfile.ZipFile(output) as z:
        if z.testzip() is not None:
            raise RuntimeError('Archive CRC check failed')


def version_resource():
    parts = tuple(int(x) for x in VERSION.split('-')[0].split('.'))
    version = (parts + (0, 0, 0, 0))[:4]
    strings = {'FileDescription': APP_NAME, 'FileVersion': VERSION,
               'InternalName': APP_SLUG, 'OriginalFilename': APP_SLUG+'.exe',
               'ProductName': APP_NAME, 'ProductVersion': DISPLAY_VERSION}
    entries = ', '.join(f'StringStruct({k!r}, {v!r})' for k,v in strings.items())
    return (f'VSVersionInfo(ffi=FixedFileInfo(filevers={version!r}, prodvers={version!r}, '
            'mask=0x3f, flags=0x2, OS=0x40004, fileType=0x1, subtype=0, date=(0, 0)), '
            "kids=[StringFileInfo([StringTable('040904b0', ["+entries+"])]), "
            "VarFileInfo([VarStruct('Translation', [1033, 1200])])])")


def main():
    if os.name != 'nt' or struct.calcsize('P') != 8 or platform.machine().lower() not in ('amd64','x86_64'):
        raise SystemExit('Build requires native Windows x64 and 64-bit x86 Python.')
    if sys.version_info < (3, 10):
        raise SystemExit('Python 3.10+ required on the build PC.')
    run(sys.executable, '-m', 'unittest', 'discover', '-s', 'tests', '-p', 'test_*.py')
    run(sys.executable, '-m', 'unittest', 'discover', '-s', 'tests', '-p', 'gui_*.py')
    target = ROOT / 'release'
    target.mkdir(exist_ok=True)
    filename = f'{FILE_PREFIX}_v{VERSION}_Windows_x64.zip'
    with tempfile.TemporaryDirectory(prefix='tamers-build-', dir=target) as td:
        tmp = Path(td)
        version_file = tmp/'version_info.txt'
        version_file.write_text(version_resource(), encoding='utf-8')
        run(sys.executable, '-m', 'PyInstaller', '--noconfirm', '--clean', '--windowed', '--onedir', '--noupx',
            '--name', APP_SLUG, '--version-file', version_file, '--distpath', tmp/'dist', '--workpath', tmp/'work', '--specpath', tmp,
            '--hidden-import', 'PIL.ImageTk', '--hidden-import', 'PIL._tkinter_finder', '--add-data', str(ROOT/'assets')+os.pathsep+'assets', ROOT/'main.py')
        dist = tmp/'dist'/APP_SLUG
        report = tmp/'smoke.json'
        run(dist/f'{APP_SLUG}.exe', '--self-test', report, timeout=90)
        result = json.loads(report.read_text(encoding='utf-8'))
        if not (result.get('ok') and result.get('frozen') and result.get('platform') == 'Windows'
                and result.get('bits') == 64 and result.get('version') == VERSION):
            raise RuntimeError('Frozen runtime smoke test did not pass')
        package(dist, tmp/filename)
        digest = hashlib.sha256((tmp/filename).read_bytes()).hexdigest()
        (tmp/'SHA256.txt').write_text(f'{digest}  {filename}\n', encoding='ascii')
        with (tmp/'BUILD_ENVIRONMENT.txt').open('w', encoding='utf-8') as f:
            f.write(f'Python {sys.version}\n'); f.flush()
            run(sys.executable, '-m', 'pip', 'freeze', stdout=f)
        for name in (filename,'SHA256.txt','BUILD_ENVIRONMENT.txt','smoke.json'):
            os.replace(tmp/name,target/name)
    print('Beta release:', target/filename)
    print('Live Windows field test still required before public distribution.')

if __name__ == '__main__':
    main()
