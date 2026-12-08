import tempfile,unittest,tkinter as tk,json,zipfile
from tkinter import ttk
from unittest.mock import patch
from pathlib import Path
from companion.app import App
from companion.core import default_config,atomic_json
from test_knowledge_expansion import snapshot

class ExpandedGUI(unittest.TestCase):
    def test_language_change_preserves_live_and_observation_export_default_on(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp);game=base/'game';game.mkdir();(game/'PranexWorld-DW3.exe').write_bytes(b'test');(game/'datos').mkdir();(game/'datos'/'test.json').write_text('{}');home=base/'home';cfg=default_config();cfg.update(configured=True,game_dir=str(game),data_dir=str(game),nickname='Test',language='de',auto_update=False,battle_enabled=True);atomic_json(home/'config.json',cfg)
            root=tk.Tk()
            try:
                app=App(root,home);app.db.update(game,game);app.cfg['auto_update']=True;build=app.db.info()['game_build'];s=snapshot(build);app.apply_reader(s);app.apply_reader(s)
                self.assertEqual(len(app.db.observed(build)),1);gen=app.live_generation;last_scan=app.last_scan
                with patch.object(app,'stop_reader') as stop,patch.object(app,'update') as update:
                    app.save_settings({'language':'en','game_language':'en'},False);app.render();stop.assert_not_called();update.assert_not_called()
                self.assertEqual(app.live_generation,gen);self.assertEqual(app.last_scan,last_scan);self.assertEqual(app.live_state,s)
                def labels(w):
                    for c in w.winfo_children():
                        if isinstance(c,tk.Label):yield c.cget('text')
                        yield from labels(c)
                self.assertIn('Locally observed opponents',list(labels(root)));self.assertIn('Kunemon · Lv. 5',list(labels(root)))
                app.diagnostics();win=next(w for w in root.winfo_children() if isinstance(w,tk.Toplevel));checks=[w for w in win.winfo_children() if isinstance(w,ttk.Checkbutton)];self.assertIn('selected',checks[0].state());self.assertIn('selected',checks[1].state());preview,export=[w for frame in win.winfo_children() if isinstance(frame,ttk.Frame) for w in frame.winfo_children() if isinstance(w,ttk.Button)];text=[w for w in win.winfo_children() if isinstance(w,tk.Text)][1]
                preview.invoke();self.assertIn('--- observed_encounters.json ---',text.get('1.0','end'));self.assertIn('Kunemon',text.get('1.0','end'))
                included=base/'included.zip'
                with patch('companion.app.filedialog.asksaveasfilename',return_value=str(included)),patch('companion.app.messagebox.showinfo'):
                    export.invoke()
                with zipfile.ZipFile(included) as z:
                    data=json.loads(z.read('observed_encounters.json'));self.assertEqual(data['count'],1);self.assertEqual(data['rows'][0]['name'],'Kunemon')
                checks[1].invoke();self.assertIn('disabled',export.state());preview.invoke();self.assertNotIn('--- observed_encounters.json ---',text.get('1.0','end'))
                excluded=base/'excluded.zip'
                with patch('companion.app.filedialog.asksaveasfilename',return_value=str(excluded)),patch('companion.app.messagebox.showinfo'):
                    export.invoke()
                with zipfile.ZipFile(excluded) as z:self.assertNotIn('observed_encounters.json',z.namelist())
                checks[1].invoke();self.assertIn('disabled',export.state());preview.invoke();self.assertIn('--- observed_encounters.json ---',text.get('1.0','end'))
                win.destroy()
                with patch.object(app,'stop_reader') as stop,patch.object(app,'update') as update:
                    app.save_settings({'game_dir':str(base/'other'),'auto_update':True},False);stop.assert_called_once();update.assert_called_once()
                app.close()
            finally:
                try:root.destroy()
                except tk.TclError:pass
