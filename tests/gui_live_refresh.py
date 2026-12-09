"""Regression: diagnostic changes must not destroy live widgets."""
import tempfile, time, tkinter as tk, unittest
from pathlib import Path
from unittest.mock import patch
from companion.app import App
from companion.core import atomic_json, default_config


class LiveRefreshGUI(unittest.TestCase):
    def make_app(self, base):
        game=base/'game';game.mkdir();(game/'PranexWorld-DW3.exe').write_bytes(b'test')
        home=base/'home';cfg=default_config();cfg.update(configured=True,game_dir=str(game),data_dir=str(game),nickname='Test',language='en',auto_update=False,battle_enabled=True,area_expanded=True)
        atomic_json(home/'config.json',cfg)
        root=tk.Tk();app=App(root,home);root.after_cancel(app.after_tick);app.after_tick=None
        root.update_idletasks();root.update()
        return root,app

    def test_diagnostics_battle_and_map_transitions_preserve_widgets(self):
        with tempfile.TemporaryDirectory() as d:
            root,app=self.make_app(Path(d))
            try:
                team=dict(name='Agumon',level=10,exp=20,hp=10,hp_max=20,mp=4,mp_max=10,index=0,species=42)
                enemy=dict(name='Kunemon',level=5,hp=10,hp_max=10,mp=4,mp_max=5,str=1,defense=2,spt=3,wis=4,spd=5)
                base=dict(state='live_candidate',map_id='0x200',party=[team],party_status='candidate',party_count=1,battle_state='idle')
                app.apply_reader(base);root.update_idletasks()
                widgets=(app.left_panel,app.team_labels[0],app.team_sprites[0],app.reader_progress,app.battle_details,app.enemy_sprite,app.scroll_canvas,app.area_content)
                geometry=root.winfo_geometry();layout_count=app.ui_counts['layout_builds'];area_count=app.ui_counts['area_builds']
                with patch.object(app,'render',wraps=app.render) as render:
                    for i in range(12):
                        app.apply_reader(dict(base,battle_validation_seconds=i/10,battle_evidence=[{'time':str(i)}]))
                    self.assertEqual(app.ui_counts['area_builds'],area_count)
                    app.apply_reader(dict(base,battle_state='candidate',battle_enemy=enemy))
                    self.assertIn('Kunemon',app.battle_details.cget('text'))
                    app.apply_reader(dict(base,battle_state='candidate',battle_enemy=dict(enemy,hp=3),party=[dict(team,hp=8)]))
                    self.assertEqual(float(app.battle_gauges[0][1].cget('value')),30)
                    self.assertEqual(float(app.team_gauges[0][0][1].cget('value')),40)
                    app.apply_reader(dict(state='recovering',reason='map_chain_wait'))
                    self.assertNotIn('Kunemon',app.battle_details.cget('text'))
                    self.assertIn('Agumon',app.team_labels[0].cget('text'))
                    self.assertEqual(str(app.team_gauges[0][0][1].cget('style')),'HP.Horizontal.TProgressbar')
                    self.assertEqual(app.tr('party_stale'),app.team_status.cget('text'))
                    self.assertEqual(float(app.team_gauges[0][0][1].cget('value')),40)
                    app.apply_reader(dict(base,map_id='0x201'))
                    self.assertIn('0x201',[w.cget('text') for w in app.area_content.winfo_children() if isinstance(w,tk.Label)])
                    app.live_at=time.monotonic()-10;app.tick()
                    self.assertNotIn('0x201',[w.cget('text') for w in app.area_content.winfo_children() if isinstance(w,tk.Label)])
                    render.assert_not_called()
                root.update_idletasks()
                self.assertEqual(widgets,(app.left_panel,app.team_labels[0],app.team_sprites[0],app.reader_progress,app.battle_details,app.enemy_sprite,app.scroll_canvas,app.area_content))
                self.assertEqual(app.ui_counts['layout_builds'],layout_count)
                self.assertEqual(root.winfo_geometry(),geometry)
            finally:app.close()

    def test_indeterminate_progress_not_restarted_per_sample(self):
        with tempfile.TemporaryDirectory() as d:
            root,app=self.make_app(Path(d))
            try:
                bar=app.reader_progress
                with patch.object(bar,'start',wraps=bar.start) as start,patch.object(bar,'stop',wraps=bar.stop) as stop:
                    app.apply_reader({'state':'connecting'})
                    for _ in range(5):app.apply_reader({'state':'connecting'})
                    start.assert_called_once();stop.assert_called_once()
                    app.apply_reader({'state':'live_candidate','map_id':'0x200'})
                    self.assertEqual(float(bar.cget('value')),100)
                    self.assertEqual(stop.call_count,2)
                    with patch.object(bar,'configure',wraps=bar.configure) as configure:
                        app.apply_reader({'state':'live_candidate','map_id':'0x200'})
                        configure.assert_not_called()
            finally:app.close()

    def test_process_and_database_events_do_not_rebuild_layout(self):
        with tempfile.TemporaryDirectory() as d:
            root,app=self.make_app(Path(d))
            try:
                widget=app.team_sprites[0]; count=app.ui_counts['layout_builds']
                app.last_detect=time.monotonic();app.events.put(('process',(app.cfg['game_dir'],{'state':'waiting'})));app.events.put(('updated',{'changed':False,'cache_mode':'installation_index'}))
                app.tick()
                self.assertIs(app.team_sprites[0],widget);self.assertEqual(app.ui_counts['layout_builds'],count)
                app.events.put(('updated',{'changed':True,'cache_mode':'full_check'}));app.tick()
                self.assertIs(app.team_sprites[0],widget);self.assertEqual(app.ui_counts['layout_builds'],count)
            finally:app.close()
