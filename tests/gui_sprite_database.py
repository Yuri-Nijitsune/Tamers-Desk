import json, tempfile, unittest, tkinter as tk
from tkinter import ttk
from pathlib import Path
from companion.core import Catalog, default_config, atomic_json, read_config
from companion.app import App
from companion.sprites import Sprites

class SpriteDatabaseGUI(unittest.TestCase):
    def test_manual_assignment_preview_and_restart(self):
        with tempfile.TemporaryDirectory() as d:
            base=Path(d);db=Catalog(base/'home');root=tk.Tk()
            try:
                rel='root/datos/sprites/P007VMON_110/sprite.json';p=base/rel[5:];p.parent.mkdir(parents=True);row=dict(archivo='P007VMON',atlas='atlas.png',cuadros={'0':dict(x=1,y=1,w=2,h=2)})
                p.write_text(json.dumps(row));im=tk.PhotoImage(master=root,width=4,height=4);im.put('#ff0000',to=(0,0,4,4));im.put('#00ff00',to=(1,1,3,3));im.write(str(p.parent/'atlas.png'),format='png')
                with db.connect() as c:
                    c.execute('INSERT INTO files VALUES (?,?,?,?)',(rel,'x',1,json.dumps(row)));c.execute('INSERT INTO entities VALUES (?,?,?)',('digimon','vmon',json.dumps({'raw':{'nombre':'Veemon','modelo':'M145VMON'}})))
                s=Sprites(root,db);self.assertIsNone(s.image(base,'a','digimon','Veemon',42));self.assertEqual(s.last_status,'model_without_manifest');self.assertEqual(s.preview(base,rel).get(0,0),(0,255,0));s.assign(base,'m145vmon',rel)
                self.assertEqual(s.image(base,'a','digimon','Veemon',42).get(0,0),(0,255,0));s2=Sprites(root,db);self.assertEqual(s2.image(base,'a','digimon','Veemon',42).get(0,0),(0,255,0));self.assertEqual(s2.registry.status,'reused');s2.assign(base,'m145vmon',None);self.assertIsNone(s2.image(base,'a','digimon','Veemon',42))
            finally:root.destroy()
    def test_topmost_removed_and_dialog(self):
        with tempfile.TemporaryDirectory() as d:
            base=Path(d);home=base/'home';game=base/'game';game.mkdir();(game/'PranexWorld-DW3.exe').write_bytes(b'test');cfg=default_config();cfg.update(always_on_top=True,configured=True,game_dir=str(game),data_dir=str(game),nickname='Test',auto_update=False,language='de');atomic_json(home/'config.json',cfg)
            root=tk.Tk();app=App(root,home)
            try:
                root.after_cancel(app.after_tick);app.after_tick=None;root.update_idletasks();self.assertFalse(root.attributes('-topmost'));app.toggle_area();app.toggle_battle_reader();self.assertFalse(root.attributes('-topmost'));app.settings();win=next(w for w in root.winfo_children() if isinstance(w,tk.Toplevel));labels=[w.cget('text') for w in win.winfo_children() if isinstance(w,(ttk.Button,ttk.Checkbutton))];self.assertNotIn('Immer im Vordergrund',labels);self.assertIn('Sprite-Datenbank',labels);app.save_settings({'language':'en','always_on_top':True});self.assertNotIn('always_on_top',read_config(home))
            finally:app.close()
    def test_assignment_through_real_dialog(self):
        with tempfile.TemporaryDirectory() as d:
            base=Path(d);home=base/'home';game=base/'game';game.mkdir();(game/'PranexWorld-DW3.exe').write_bytes(b'test');cfg=default_config();cfg.update(configured=True,game_dir=str(game),data_dir=str(game),nickname='Test',auto_update=False,language='de');atomic_json(home/'config.json',cfg)
            root=tk.Tk();app=App(root,home)
            try:
                root.after_cancel(app.after_tick);app.after_tick=None
                rel='root/datos/sprites/P007VMON_110/sprite.json';p=game/rel[5:];p.parent.mkdir(parents=True);row=dict(archivo='P007VMON',atlas='atlas.png',cuadros={'0':dict(x=0,y=0,w=2,h=2)})
                p.write_text(json.dumps(row));im=tk.PhotoImage(master=root,width=2,height=2);im.put('#00ff00',to=(0,0,2,2));im.write(str(p.parent/'atlas.png'),format='png')
                with app.db.connect() as c:
                    c.execute('INSERT INTO meta VALUES (?,?)',('fingerprint','a'));c.execute('INSERT INTO files VALUES (?,?,?,?)',(rel,'x',1,json.dumps(row)));c.execute('INSERT INTO entities VALUES (?,?,?)',('digimon','vmon',json.dumps({'raw':{'nombre':'Veemon','modelo':'M145VMON'}})))
                app.settings();parent=next(w for w in root.winfo_children() if isinstance(w,tk.Toplevel));app.sprite_manager(parent);win=next(w for w in parent.winfo_children() if isinstance(w,tk.Toplevel));root.update_idletasks()
                combos=[w for w in win.winfo_children() if isinstance(w,ttk.Combobox)];self.assertIn('m145vmon',combos[0].get());self.assertEqual(combos[1].get(),'');combos[1].current(0);combos[1].event_generate('<<ComboboxSelected>>');root.update();actions=next(w for w in win.winfo_children() if isinstance(w,ttk.Frame));buttons=actions.winfo_children();buttons[0].invoke();self.assertEqual(app.sprites.manual,{'m145vmon':rel});buttons[1].invoke();self.assertEqual(app.sprites.manual,{})
            finally:app.close()
