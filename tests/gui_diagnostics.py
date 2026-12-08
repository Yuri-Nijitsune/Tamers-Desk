"""Run with a display: python -m tests.gui_diagnostics or PYTHONPATH=. python tests/gui_diagnostics.py."""
import tempfile
import unittest
import zipfile
import tkinter as tk
from tkinter import ttk
from unittest.mock import patch
from pathlib import Path
from companion.app import App
from companion.core import default_config, atomic_json

class DiagnosticGUI(unittest.TestCase):
    def test_default_optout_and_preview(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp); game=base/'game'; home=base/'home'; (game/'datos').mkdir(parents=True); home.mkdir()
            (game/'PranexWorld-DW3.exe').write_bytes(b'test'); (game/'datos'/'test.json').write_text('{"stages":[]}')
            cfg=default_config(); cfg.update(configured=True,game_dir=str(game),data_dir=str(game),nickname='Test',language='de'); atomic_json(home/'config.json',cfg)
            root=tk.Tk()
            try:
                app=App(root,home); app.db.update(game,game)
                app.diagnostics(); win=next(w for w in root.winfo_children() if isinstance(w,tk.Toplevel))
                check=next(w for w in win.winfo_children() if isinstance(w,ttk.Checkbutton))
                buttons=[w for frame in win.winfo_children() if isinstance(frame,ttk.Frame) for w in frame.winfo_children() if isinstance(w,ttk.Button)]; preview,export=buttons
                self.assertIn('selected',check.state()); preview.invoke(); self.assertNotIn('disabled',export.state())
                dest=base/'included.zip'
                with patch('companion.app.filedialog.asksaveasfilename',return_value=str(dest)),patch('companion.app.messagebox.showinfo'):
                    export.invoke()
                with zipfile.ZipFile(dest) as z:self.assertIn('data_schema.json',z.namelist()); self.assertIsNone(z.testzip())
                check.invoke(); self.assertIn('disabled',export.state()); preview.invoke(); self.assertNotIn('disabled',export.state())
                dest=base/'excluded.zip'
                with patch('companion.app.filedialog.asksaveasfilename',return_value=str(dest)),patch('companion.app.messagebox.showinfo'):
                    export.invoke()
                with zipfile.ZipFile(dest) as z:self.assertNotIn('data_schema.json',z.namelist())
                win.destroy(); app.diagnostics(); win=next(w for w in root.winfo_children() if isinstance(w,tk.Toplevel)); check=next(w for w in win.winfo_children() if isinstance(w,ttk.Checkbutton)); self.assertIn('selected',check.state())
                win.destroy()
                app.diagnostics(activity_report=lambda: {'reports':[{'id':'test'}]})
                win=next(w for w in root.winfo_children() if isinstance(w,tk.Toplevel))
                checks=[w for w in win.winfo_children() if isinstance(w,ttk.Checkbutton)]
                self.assertEqual(len(checks),4)
                self.assertTrue(all(w.cget('style')=='TamersDesk.Switch.TCheckbutton' for w in checks))
                self.assertNotIn('selected',checks[-1].state())
                footer=next(w for w in win.winfo_children() if isinstance(w,ttk.Frame))
                preview,export=[w for w in footer.winfo_children() if isinstance(w,ttk.Button)]
                w,h=win.minsize()
                win.geometry(f'{w}x{h}'); root.update()
                for button in (preview,export):
                    self.assertTrue(button.winfo_ismapped())
                    self.assertGreaterEqual(button.winfo_rooty(),win.winfo_rooty())
                    self.assertLessEqual(button.winfo_rooty()+button.winfo_height(),win.winfo_rooty()+win.winfo_height())
                    self.assertGreaterEqual(button.winfo_height(),button.winfo_reqheight())
                checks[-1].invoke()
                preview.invoke()
                dest=base/'activity.zip'
                with patch('companion.app.filedialog.asksaveasfilename',return_value=str(dest)),patch('companion.app.messagebox.showinfo'):
                    export.invoke()
                with zipfile.ZipFile(dest) as z:self.assertIn('activity_tests.json',z.namelist())
                checks[-1].invoke()
                self.assertIn('disabled',export.state())
                preview.invoke()
                dest=base/'activity_excluded.zip'
                with patch('companion.app.filedialog.asksaveasfilename',return_value=str(dest)),patch('companion.app.messagebox.showinfo'):
                    export.invoke()
                with zipfile.ZipFile(dest) as z:self.assertNotIn('activity_tests.json',z.namelist())
                app.close()
            finally:
                try:root.destroy()
                except tk.TclError:pass
if __name__=='__main__': unittest.main()
