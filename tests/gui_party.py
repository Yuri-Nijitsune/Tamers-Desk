import tempfile,tkinter as tk,unittest
from pathlib import Path
from companion.app import App
from companion.core import default_config,atomic_json

class PartyGUI(unittest.TestCase):
    def test_live_and_stale_team_not_in_logs(self):
        with tempfile.TemporaryDirectory() as d:
            home=Path(d)/'home';game=Path(d)/'game';game.mkdir();(game/'PranexWorld-DW3.exe').write_bytes(b'test');cfg=default_config();cfg.update(configured=True,game_dir=str(game),data_dir=str(game),nickname='Test',language='de',auto_update=False);atomic_json(home/'config.json',cfg)
            root=tk.Tk()
            try:
                app=App(root,home);s={'state':'live_candidate','map_id':'0x200','party_status':'candidate','party_count':1,'party':[dict(name='PRIVATE_TEST_NAME',index=0,species=42,level=10,exp=20,hp=3,hp_max=10,mp=5,mp_max=10)]};app.apply_reader(s);root.update_idletasks();self.assertIn('PRIVATE_TEST_NAME',app.team_labels[0].cget('text'));self.assertNotIn('PRIVATE_TEST_NAME',str(app.live_history));self.assertNotIn('PRIVATE_TEST_NAME',''.join(p.read_text(encoding='utf-8') for p in home.rglob('*.jsonl')))
                app.apply_reader({'state':'recovering'});self.assertIn('nicht aktuell',app.team_status.cget('text'));self.assertIn('PRIVATE_TEST_NAME',app.team_labels[0].cget('text'));app.apply_reader({'state':'disconnected'});self.assertNotIn('PRIVATE_TEST_NAME',app.team_labels[0].cget('text'));app.close()
            finally:
                try:root.destroy()
                except tk.TclError:pass
