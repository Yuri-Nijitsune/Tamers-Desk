import tempfile, tkinter as tk, unittest, time
from pathlib import Path
from companion.app import App
from companion.core import atomic_json, default_config

class VisualResourcesGUI(unittest.TestCase):
    def settle(self,root,predicate):
        deadline=time.monotonic()+3
        while True:
            root.update_idletasks();root.update()
            if predicate():return
            if time.monotonic()>=deadline:
                self.fail('Window did not reach expected layout: '+root.winfo_geometry())
            time.sleep(.01)

    def test_gauges_refresh_stale_reset_and_battle_end(self):
        with tempfile.TemporaryDirectory() as d:
            base=Path(d); game=base/'game'; game.mkdir(); (game/'PranexWorld-DW3.exe').write_bytes(b'test'); home=base/'home'
            cfg=default_config(); cfg.update(configured=True,game_dir=str(game),data_dir=str(game),nickname='Test',language='de',auto_update=False,battle_enabled=True,area_expanded=True); atomic_json(home/'config.json',cfg)
            root=tk.Tk(); app=App(root,home)
            root.after_cancel(app.after_tick);app.after_tick=None
            self.settle(root,lambda:root.winfo_ismapped() and app.scroll_canvas.winfo_height()>100)
            try:
                team=dict(name='Agumon',index=0,species=42,level=10,exp=20,hp=3,hp_max=10,mp=5,mp_max=10)
                snap=dict(state='live_candidate',map_id='0x200',party_status='candidate',party_count=1,party=[team])
                app.apply_reader(snap); root.update_idletasks()
                hp,mp=app.team_gauges[0]; self.assertEqual(float(hp[1]['value']),30); self.assertEqual(float(mp[1]['value']),50); self.assertEqual(hp[0]['text'],'HP 3/10')
                self.assertEqual(app.team_gauges[1][0][0]['text'],'HP —')
                app.apply_reader(dict(snap,party=[dict(team,hp=7)])); self.assertIs(app.team_gauges[0][0][1],hp[1]); self.assertEqual(float(hp[1]['value']),70)
                app.apply_reader(dict(state='recovering')); self.assertEqual(app.team_gauges[0][0][1]['style'],'HP.Horizontal.TProgressbar')
                app.apply_reader(dict(state='disconnected')); self.assertEqual(float(app.team_gauges[0][0][1]['value']),0); self.assertEqual(app.team_gauges[0][0][0]['text'],'HP —')
                enemy=dict(name='Kunemon',level=5,hp=30,hp_max=100,mp=0,mp_max=0,str=1,defense=2,spt=3,wis=4,spd=5)
                app.apply_reader(dict(snap,battle_state='candidate',battle_enemy=enemy)); root.update_idletasks(); self.assertTrue(app.battle_gauge_frame.winfo_ismapped()); self.assertEqual(float(app.battle_gauges[0][1]['value']),30); self.assertEqual(app.battle_gauges[1][0]['text'],'MP 0/0')
                app.apply_reader(dict(snap,battle_state='candidate',battle_enemy=dict(enemy,hp=0))); self.assertEqual(float(app.battle_gauges[0][1]['value']),0)
                app.apply_reader(dict(snap,battle_state='idle',battle_reason='completion_evidence')); root.update_idletasks(); self.assertFalse(app.battle_gauge_frame.winfo_ismapped()); self.assertNotIn('Kunemon',app.battle_details['text'])
                # Both side panels are enabled: 350px is not a legal width.
                width,min_height=root.minsize()
                height=max(min_height,min(690,root.winfo_screenheight()-70))
                root.geometry(f'{width}x{height}')
                self.settle(root,lambda:root.winfo_width()==width and root.winfo_height()==height and all(c.winfo_ismapped() and c.winfo_width()>100 and c.winfo_height()>100 for c in (app.scroll_canvas,app.battle_scroll_canvas)))
                self.assertGreater(app.scroll_canvas.winfo_height(),100)
                self.assertGreater(app.scroll_canvas.winfo_width(),100)
                self.assertGreater(app.battle_scroll_canvas.winfo_height(),100)
                self.assertGreater(app.battle_scroll_canvas.winfo_width(),100)
                self.assertTrue(all(g[0][1].winfo_ismapped() for g in app.team_gauges))
                app.toggle_demo();root.update_idletasks();self.assertEqual(float(app.team_gauges[0][0][1]['value']),85)
                app.toggle_battle();root.update_idletasks();self.assertTrue(app.battle)
            finally: app.close()

    def test_both_side_panels_keep_space_at_minimum_width_high_dpi(self):
        with tempfile.TemporaryDirectory() as d:
            base=Path(d);game=base/'game';game.mkdir();(game/'PranexWorld-DW3.exe').write_bytes(b'test');home=base/'home'
            cfg=default_config();cfg.update(configured=True,game_dir=str(game),data_dir=str(game),nickname='Test',language='de',auto_update=False,battle_enabled=True,area_expanded=True);atomic_json(home/'config.json',cfg)
            root=tk.Tk();root.tk.call('tk','scaling',2.5);app=App(root,home)
            try:
                root.after_cancel(app.after_tick);app.after_tick=None
                width,height=root.minsize()
                layout_count=app.ui_counts['layout_builds']
                panels=(app.battle_scroll_canvas,app.scroll_canvas)
                root.geometry(f'{width}x{height}')
                self.settle(root,lambda:root.winfo_width()==width and root.winfo_height()==height and all(c.winfo_ismapped() and c.winfo_width()>100 and c.winfo_height()>100 for c in panels))
                self.assertLessEqual(abs(panels[0].winfo_width()-panels[1].winfo_width()),1)
                self.assertGreater(panels[1].winfo_rootx(),panels[0].winfo_rootx())
                self.assertTrue(all(f.winfo_ismapped() for f in app.team_sprites))
                for state in ('recovering','live_candidate','disconnected'):
                    app.apply_reader(dict(state=state,map_id='0x200'))
                root.update_idletasks();root.update()
                self.assertEqual(panels,(app.battle_scroll_canvas,app.scroll_canvas))
                self.assertEqual(app.ui_counts['layout_builds'],layout_count)
                self.assertTrue(all(c.winfo_ismapped() and c.winfo_width()>100 and c.winfo_height()>100 for c in panels))
            finally:app.close()
