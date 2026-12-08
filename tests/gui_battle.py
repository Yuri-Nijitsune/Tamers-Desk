import tempfile, tkinter as tk, unittest,time
from pathlib import Path
from companion.app import App
from companion.core import atomic_json,default_config
class BattleGUI(unittest.TestCase):
    def test_candidate_and_expiry(self):
        with tempfile.TemporaryDirectory() as d:
            game=Path(d)/'game';game.mkdir();(game/'PranexWorld-DW3.exe').write_bytes(b'test');home=Path(d)/'home';cfg=default_config();cfg.update(configured=True,game_dir=str(game),data_dir=str(game),nickname='Test',language='de',auto_update=False,battle_enabled=True);atomic_json(home/'config.json',cfg)
            root=tk.Tk()
            try:
                app=App(root,home);e=dict(name='Kunemon',level=12,hp=30,hp_max=100,mp=20,mp_max=50,str=1,defense=2,spt=3,wis=4,spd=5)
                app.apply_reader(dict(state='recovering',reason='battle_probe',battle_state='idle',battle_passive=True,battle_fallback_seconds=120));root.update_idletasks()
                self.assertIn('Passiver Beobachter',app.battle_details.cget('text'));self.assertIn('120 s',app.battle_details.cget('text'))
                app.apply_reader(dict(state='recovering',reason='battle_probe',battle_state='idle',battle_passive=True,battle_hint_pending=True,battle_fallback_seconds=120));root.update_idletasks()
                self.assertIn('Kampfhinweis erkannt',app.battle_details.cget('text'))
                app.apply_reader(dict(state='recovering',reason='battle_probe',battle_state='candidate',battle_enemy=e));root.update_idletasks()
                self.assertIn('Kunemon',app.battle_details.cget('text'));self.assertIn('unbestätigt',app.battle_label.cget('text'));self.assertNotIn('Kunemon',str(app.live_history));self.assertNotIn('battle_enemy',str(app.live_history))
                app.apply_reader(dict(state='recovering',reason='battle_probe',battle_state='idle',battle_reason='completion_evidence'));root.update_idletasks()
                self.assertNotIn('Kunemon',app.battle_details.cget('text'));self.assertIn('Abschlusshinweise',app.battle_details.cget('text'))
                app.apply_reader(dict(state='recovering',reason='battle_probe',battle_state='candidate',battle_enemy=e));root.update_idletasks()
                app.live_at=time.monotonic()-10;app.tick();root.update_idletasks();self.assertNotIn('Kunemon',app.battle_details.cget('text'));app.close()
            finally:
                try:root.destroy()
                except tk.TclError:pass
    def test_reload_button_is_public_action(self):
        from types import SimpleNamespace
        from threading import Event
        from tkinter import ttk
        with tempfile.TemporaryDirectory() as d:
            game=Path(d)/'game';game.mkdir();(game/'PranexWorld-DW3.exe').write_bytes(b'test');home=Path(d)/'home';cfg=default_config();cfg.update(configured=True,game_dir=str(game),data_dir=str(game),nickname='Test',language='en',auto_update=False,battle_enabled=True);atomic_json(home/'config.json',cfg)
            root=tk.Tk();app=App(root,home)
            try:
                root.update_idletasks()
                def descendants(w):
                    for child in w.winfo_children():
                        yield child;yield from descendants(child)
                buttons=[w for w in descendants(root) if isinstance(w,ttk.Button)]
                reloads=[w for w in buttons if w.cget('text')=='Reload Battle']
                self.assertEqual(len(reloads),1)
                self.assertFalse(any(w.cget('text')=='Start battle probe' for w in buttons))
                signal=Event();app.worker=SimpleNamespace(thread=SimpleNamespace(is_alive=lambda:True),battle_request=signal)
                reloads[0].invoke();self.assertTrue(signal.is_set())
            finally:
                app.worker=None;app.close()
