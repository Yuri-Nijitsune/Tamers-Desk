import json,tempfile,tkinter as tk,unittest,time
from pathlib import Path
from companion.app import App
from companion.core import atomic_json,default_config
from test_encounters import sample

class LiveGUI(unittest.TestCase):
    def test_live_area_refresh_and_expiry(self):
        with tempfile.TemporaryDirectory() as d:
            game=Path(d)/'game';game.mkdir();(game/'PranexWorld-DW3.exe').write_bytes(b'test')
            for path,data in sample():
                p=game/path.removeprefix('root/');p.parent.mkdir(parents=True,exist_ok=True);p.write_text(json.dumps(data))
            home=Path(d)/'home';cfg=default_config();cfg.update(configured=True,game_dir=str(game),data_dir=str(game),nickname='Test',language='de',auto_update=False);atomic_json(home/'config.json',cfg)
            root=tk.Tk()
            try:
                app=App(root,home);app.db.update(game,game);app.apply_reader({'state':'live_candidate','map_id':'0x21b','profile':'test_fixture'});root.update_idletasks()
                def labels(w):
                    for c in w.winfo_children():
                        if isinstance(c,tk.Label):yield c.cget('text')
                        yield from labels(c)
                self.assertIn('0x21b',list(labels(root)));self.assertIn('Custom',list(labels(root)));self.assertIn('Base · Lv. 4',list(labels(root)));self.assertIn('Mein Team',list(labels(root)))
                from companion import knowledge
                from companion.live import area_data
                candidate=next(c for c in area_data(app.db,'0x21b','de')['candidates'] if c['name']=='Base')
                candidate['knowledge']=knowledge.map_candidate(app.db,'0x21b',candidate['id'],'de')
                app.candidate_details(candidate);root.update_idletasks()
                window=next(w for w in root.winfo_children() if isinstance(w,tk.Toplevel))
                text=next(w for w in window.winfo_children() if isinstance(w,tk.Text)).get('1.0','end')
                self.assertIn('Mögliche Level: 4',text);self.assertIn('Begegnungsgruppe (Kandidat)',text);self.assertIn('HP 100',text);window.destroy()
                app.live_at=time.monotonic()-10;app.tick();root.update_idletasks();self.assertNotIn('Custom',list(labels(root)));self.assertNotIn('0x21b',list(labels(root)));self.assertIn('Mein Team',list(labels(root)));self.assertEqual(app.live_state['reason'],'sample_expired');app.close()
            finally:
                try:root.destroy()
                except tk.TclError:pass
if __name__=='__main__':unittest.main()
