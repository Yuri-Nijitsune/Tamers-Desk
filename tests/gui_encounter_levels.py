import tempfile,unittest,tkinter as tk
from pathlib import Path
from companion.core import atomic_json,default_config,dump
from companion.app import App
from test_knowledge_expansion import snapshot
from companion.encounter_seed import SEED

class EncounterLevelsGUI(unittest.TestCase):
    def test_range_grows_and_shared_catalog(self):
        with tempfile.TemporaryDirectory() as td:
            base=Path(td);game=base/'game';game.mkdir();(game/'PranexWorld-DW3.exe').write_bytes(b'test');home=base/'home'
            cfg=default_config();cfg.update(configured=True,game_dir=str(game),data_dir=str(game),nickname='Test',language='de',auto_update=False,battle_enabled=True,area_expanded=True);atomic_json(home/'config.json',cfg)
            root=tk.Tk();app=App(root,home)
            try:
                root.after_cancel(app.after_tick);app.after_tick=None
                build=next(iter(SEED));stage='0x242';eid='source:99'
                with app.db.connect() as c:
                    c.execute('INSERT INTO meta VALUES (?,?)',('game_build',build))
                    c.execute('INSERT INTO entities VALUES (?,?,?)',('enemy',eid,dump({'raw':{'nombre':'Numemon','enemy_id':99}})))
                    c.execute('INSERT INTO entities VALUES (?,?,?)',('encounter_map',stage,dump({'candidate_enemy_definitions':[eid],'handbook':{'enemies':{eid:{'levels':[35],'groups':[]}}}})))
                def labels(w):
                    for c in w.winfo_children():
                        if isinstance(c,tk.Label):yield c.cget('text')
                        yield from labels(c)
                base_sample=snapshot(build,map_id=stage,battle_state='idle')
                app.apply_reader(base_sample);self.assertIn('Numemon · Lv. 35–40',list(labels(app.area_content)))
                widget=app.team_sprites[0];layout_count=app.ui_counts['layout_builds']
                app.apply_reader(snapshot(build,map_id=stage,battle_enemy={'name':'Numemon','species':413,'level':43,'hp':10,'hp_max':10,'mp':2,'mp_max':2,'str':1,'defense':1,'spt':1,'wis':1,'spd':1}))
                self.assertIn('Numemon · Lv. 35–43',list(labels(app.area_content)))
                self.assertIs(widget,app.team_sprites[0]);self.assertEqual(layout_count,app.ui_counts['layout_builds'])
                app.browse_catalog();root.update_idletasks()
                win=next(w for w in root.winfo_children() if isinstance(w,tk.Toplevel))
                def descendants(w):
                    for c in w.winfo_children():yield c;yield from descendants(c)
                from tkinter import ttk
                category=next(w for w in descendants(win) if isinstance(w,ttk.Combobox));category.set('observed_encounters');root.update_idletasks()
                tree=next(w for w in descendants(win) if isinstance(w,ttk.Treeview));self.assertTrue(any('Numemon · Lv. 40–43' in tree.item(i,'values')[0] for i in tree.get_children()))
            finally:app.close()
