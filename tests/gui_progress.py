import tempfile, tkinter as tk, unittest
from pathlib import Path
from companion.app import App
from companion.core import default_config, atomic_json

class ProgressGUI(unittest.TestCase):
    def test_progress_validation_and_team_wait(self):
        with tempfile.TemporaryDirectory() as d:
            home=Path(d)/'home';game=Path(d)/'game';game.mkdir();(game/'PranexWorld-DW3.exe').write_bytes(b'test');cfg=default_config();cfg.update(configured=True,game_dir=str(game),data_dir=str(game),nickname='Test',language='de',auto_update=False);atomic_json(home/'config.json',cfg)
            root=tk.Tk()
            try:
                app=App(root,home)
                app.apply_reader({'state':'scanning','phase':'class_names'});self.assertEqual(str(app.reader_progress.cget('mode')),'indeterminate')
                app.apply_reader({'state':'scanning','phase':'class_names','processed_bytes':25,'total_bytes':100,'elapsed_seconds':2});self.assertEqual(float(app.reader_progress.cget('value')),25);self.assertIn('1/3',app.reader_status.cget('text'));self.assertIn('Spielstand',app.team_status.cget('text'))
                widget=app.reader_progress;app.apply_reader({'state':'scanning','phase':'class_names','processed_bytes':50,'total_bytes':100});self.assertIs(app.reader_progress,widget);self.assertEqual(float(widget.cget('value')),50)
                app.apply_reader({'state':'scanning','phase':'class_references','processed_bytes':0,'total_bytes':200});self.assertIn('2/3',app.reader_status.cget('text'));self.assertEqual(float(app.reader_progress.cget('value')),0)
                app.apply_reader({'state':'validating','samples':2});self.assertAlmostEqual(float(app.reader_progress.cget('value')),200/3)
                app.apply_reader({'state':'live_candidate','map_id':'0x200','party_status':'stabilizing'});self.assertEqual(float(app.reader_progress.cget('value')),100);self.assertIn('Konsistenz',app.team_status.cget('text'))
                app.apply_reader({'state':'live_candidate','map_id':'0x200','party_status':'sample_unavailable'});self.assertIn('ungültig',app.team_status.cget('text'))
                app.apply_reader({'state':'disconnected'});self.assertEqual(float(app.reader_progress.cget('value')),0);self.assertIn('unterbrochen',app.reader_detail.cget('text'));app.close()
            finally:
                try:root.destroy()
                except tk.TclError:pass
