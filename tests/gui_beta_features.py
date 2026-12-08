import tempfile,unittest,time,tkinter as tk,zipfile,json
from pathlib import Path
from tkinter import ttk
from unittest.mock import patch,Mock
from companion.app import App
from companion.core import default_config,atomic_json
from companion import beta_features
from test_knowledge_expansion import snapshot

class BetaGUI(unittest.TestCase):
    def test_marker_map_label_and_summary_export(self):
        with tempfile.TemporaryDirectory() as d:
            base=Path(d);game=base/'game';game.mkdir();(game/'PranexWorld-DW3.exe').write_bytes(b'exe');home=base/'home'
            cfg=default_config();cfg.update(configured=True,game_dir=str(game),data_dir=str(game),nickname='Test',language='en',auto_update=False,battle_enabled=True,area_expanded=True);atomic_json(home/'config.json',cfg)
            root=tk.Tk();app=App(root,home)
            try:
                root.after_cancel(app.after_tick);app.after_tick=None
                build='a'*64
                with app.db.connect() as c:c.execute('INSERT INTO meta VALUES (?,?)',('game_build',build))
                app.apply_reader(snapshot(build));self.assertTrue(app.record_marker('fishing'));self.assertFalse(app.record_marker('fishing'))
                app.live_at=time.monotonic()-10;self.assertFalse(app.record_marker('kicking'));self.assertEqual(len(beta_features.annotations(app.db,build)),1)
                app.apply_reader(snapshot(build));
                with patch('companion.app.simpledialog.askstring',return_value='Test Area'):app.edit_map_name('0x21d','en')
                self.assertIn('Test Area · Local name',[w.cget('text') for w in app.area_content.winfo_children() if isinstance(w,tk.Label)])
                app.diagnostics();win=next(w for w in root.winfo_children() if isinstance(w,tk.Toplevel));checks=[w for w in win.winfo_children() if isinstance(w,ttk.Checkbutton)];self.assertTrue(all(w.cget('style')=='TamersDesk.Switch.TCheckbutton' for w in checks));self.assertTrue(all('selected' in w.state() for w in checks))
                preview,export=[w for frame in win.winfo_children() if isinstance(frame,ttk.Frame) for w in frame.winfo_children() if isinstance(w,ttk.Button)];preview.invoke();path=base/'report.zip'
                with patch('companion.app.filedialog.asksaveasfilename',return_value=str(path)),patch('companion.app.messagebox.showinfo'):export.invoke()
                with zipfile.ZipFile(path) as z:
                    self.assertIn('encounter_source_report.json',z.namelist());self.assertEqual(json.loads(z.read('diagnostic_summary.json'))['test_markers'],{'fishing':2,'kicking':1});self.assertEqual(len(json.loads(z.read('encounter_annotations.json'))['rows']),1)
            finally:app.close()
    def test_reader_can_start_during_compatible_index_check_only(self):
        with tempfile.TemporaryDirectory() as d:
            base=Path(d);game=base/'game';game.mkdir();(game/'PranexWorld-DW3.exe').write_bytes(b'exe');home=base/'home'
            cfg=default_config();cfg.update(configured=True,game_dir=str(game),data_dir=str(game),nickname='Test',language='en',auto_update=False);atomic_json(home/'config.json',cfg)
            root=tk.Tk();app=App(root,home)
            try:
                root.after_cancel(app.after_tick);app.after_tick=None;app.process='detected';app.last_process={'pid':1,'state':'detected'};app.updating=True
                with app.db.connect() as c:c.execute('INSERT INTO meta VALUES (?,?)',('game_build','a'*64))
                with patch('companion.app.live.catalog_stages',return_value={'0x200'}),patch('companion.app.live.LiveWorker') as worker:
                    app.ensure_reader(time.monotonic());worker.assert_not_called();app.cached_start=True;app.ensure_reader(time.monotonic());worker.assert_called_once();worker.return_value.start.assert_called_once()
                app.worker=None
            finally:app.close()
