"""Isolated smoke test, including frozen runtime. No game or user data access."""
import json
import platform
import sqlite3
import struct
import sys
import tempfile
from contextlib import closing
from pathlib import Path
from . import VERSION


def self_test(output):
    report = dict(version=VERSION, frozen=bool(getattr(sys, 'frozen', False)),
                  platform=platform.system(), bits=struct.calcsize('P') * 8,
                  checks=[], ok=False)
    root = app = None
    try:
        import tkinter as tk
        from PIL import Image, ImageTk
        from .app import App
        from .core import atomic_json, default_config, read_config
        report['checks'].append('imports')
        with tempfile.TemporaryDirectory(prefix='tamers-smoke-') as tmp:
            home = Path(tmp) / 'isolated'
            cfg = default_config()
            cfg.update(auto_update=False, language='en')
            atomic_json(home / 'config.json', cfg)
            if read_config(home)['language'] != 'en':
                raise RuntimeError('config')
            root = tk.Tk()
            root.withdraw()
            app = App(root, home)
            # Never run timed process detection or setup callbacks.
            root.update_idletasks()
            if app.db.info() is None:
                raise RuntimeError('catalog')
            with closing(sqlite3.connect(':memory:')) as con:
                if con.execute('select 1').fetchone() != (1,):
                    raise RuntimeError('sqlite')
            report['checks'].append('sqlite_and_app')
            img = ImageTk.PhotoImage(Image.new('RGB', (4, 4), 'green'), master=root)
            if img.width() != 4:
                raise RuntimeError('image')
            report['checks'].append('pillow_tk')
            app.toggle_area()
            app.toggle_battle_reader()
            root.update_idletasks()
            if not app.cfg['area_expanded'] or not app.cfg['battle_enabled']:
                raise RuntimeError('panels')
            report['checks'].append('side_panels')
            del img
            app.close()
            app = root = None
            from .desk_bridge import DeskBackend
            from tamers_desk.ui import Desk
            root=tk.Tk();root.withdraw();backend=DeskBackend(root,home,start=False);desk=Desk(root,backend,Path(tmp)/'desk.json')
            root.update_idletasks();desk.open('Live Battle');desk.open('Digipedia');root.update_idletasks()
            if desk.snapshot['mode']!='offline' or len(desk.windows)!=2:raise RuntimeError('desk')
            report['checks'].append('desk_assets_and_bridge');desk.close();root=None
        report['ok'] = True
    except Exception as exc:
        report['error_type'] = type(exc).__name__
    finally:
        if root is not None:
            try:
                app.close() if app is not None else root.destroy()
            except Exception:
                pass
        Path(output).write_text(json.dumps(report, indent=2), encoding='utf-8')
    return 0 if report['ok'] else 1
