"""Tamers Desk Beta v1.0.4 entry point; legacy RC10 UI available explicitly."""
import argparse
import sys
from companion import APP_NAME, DISPLAY_VERSION
from companion.app_paths import MigrationError


def main():
    p=argparse.ArgumentParser(description=f'{APP_NAME} {DISPLAY_VERSION}')
    mode=p.add_mutually_exclusive_group();mode.add_argument('--legacy',action='store_true');mode.add_argument('--demo',action='store_true');mode.add_argument('--offline',action='store_true')
    p.add_argument('--state',help='Override Desk UI settings file');a=p.parse_args()
    if a.legacy:
        from companion.app import main as legacy
        legacy();return
    import tkinter as tk
    from tamers_desk.ui import Desk
    from tamers_desk.backend import DemoBackend, OfflineBackend
    from tamers_desk.state import State
    root=tk.Tk()
    if a.demo or a.offline:
        backend=DemoBackend() if a.demo else OfflineBackend()
        if a.state is None:a.state=State().path.with_name('demo_settings.json' if a.demo else 'offline_settings.json')
    else:
        from companion.core import data_home
        from companion.desk_bridge import DeskBackend
        backend=DeskBackend(root,data_home(),State(a.state).data['auto_connect'])
    desk=Desk(root,backend,a.state)
    if not (a.demo or a.offline) and not backend.app.cfg['configured']:
        root.after(250,lambda:desk.open('Settings') if not desk.closed else None)
    root.mainloop()


if __name__=='__main__':
    if len(sys.argv)==3 and sys.argv[1]=='--self-test':
        from companion.release_check import self_test
        raise SystemExit(self_test(sys.argv[2]))
    try:
        main()
    except MigrationError as exc:
        import tkinter as tk
        from tkinter import messagebox
        root=tk._default_root or tk.Tk()
        root.withdraw()
        messagebox.showerror(APP_NAME,str(exc),parent=root)
        root.destroy()
        raise SystemExit(1) from exc
