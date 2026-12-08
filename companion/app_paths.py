"""One Tamers Desk data directory; copy legacy data once, never delete it.

Close the previous application before starting this version. The staged directory
is published only after the complete copy succeeds. A failed migration must not
fall back to an empty data directory.
"""
import os
import shutil
import sqlite3
import tempfile
from contextlib import closing
from pathlib import Path
from . import APP_SLUG


class MigrationError(OSError):
    pass


def _copy_file(src, dst):
    # SQLite's backup API includes committed WAL data and creates a standalone DB.
    if src.suffix.casefold() == '.sqlite3':
        with closing(sqlite3.connect(src.resolve().as_uri()+'?mode=ro', uri=True, timeout=5)) as old:
            with closing(sqlite3.connect(dst, timeout=5)) as new:
                old.backup(new)
                if new.execute('PRAGMA quick_check').fetchall() != [('ok',)]:
                    raise MigrationError(f'Invalid database: {src.name}')
        return
    shutil.copy2(src, dst)


def _copy_tree(src, dst):
    if src.is_symlink() or src.resolve() != src.absolute():
        raise MigrationError('Legacy data directory is a link; manual migration required.')
    dst.mkdir(parents=True, exist_ok=True)
    for child in src.iterdir():
        target = dst / child.name
        if child.is_symlink() or child.resolve() != child.absolute():
            raise MigrationError(f'Linked legacy file: {child.name}')
        if child.is_dir():
            _copy_tree(child, target)
        elif child.is_file():
            if child.name.endswith(('.sqlite3-wal', '.sqlite3-shm', '.sqlite3-journal')):
                continue  # included by the database backup above
            if target.exists():
                raise MigrationError(f'Conflicting file: {child.name}')
            _copy_file(child, target)
        else:
            raise MigrationError(f'Unsupported legacy file: {child.name}')


def data_directory(base=None, ui_base=None):
    local = os.environ.get('LOCALAPPDATA')
    base = Path(base if base is not None else local or Path.home()/'.local'/'share').resolve()
    ui_base = Path(ui_base if ui_base is not None else local or Path.home()/'.config').resolve()
    target = base / APP_SLUG
    if target.exists() or target.is_symlink():
        if not target.is_dir() or target.is_symlink():
            raise MigrationError('Tamers Desk data path is not a normal directory.')
        return target
    core = next((base/n for n in ('TamersHandbook', 'PranexWorldCompanion') if (base/n).is_dir()), None)
    ui = ui_base/'TamersDeskUI'
    if not core and not ui.is_dir():
        return target  # no data to migrate; the caller creates it when needed
    try:
        base.mkdir(parents=True, exist_ok=True)
        with tempfile.TemporaryDirectory(prefix='TamersDesk-migration-', dir=base) as temp:
            staged = Path(temp)/APP_SLUG
            staged.mkdir()
            if core:
                _copy_tree(core, staged)
            if ui.is_dir():
                _copy_tree(ui, staged/'ui')
            # Another completed migration wins; never merge/overwrite current data.
            if not target.exists():
                try:
                    staged.rename(target)
                except OSError:
                    if not target.is_dir() or target.is_symlink():
                        raise
        return target
    except (OSError, sqlite3.Error) as exc:
        raise MigrationError('Tamers Desk could not migrate the existing data. Close the old version and retry. Original data was not deleted.') from exc


def ui_settings_path():
    return data_directory()/'ui'/'settings.json'
