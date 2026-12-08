import tempfile, tkinter as tk, unittest, json
from pathlib import Path
from companion.app import App
from companion.core import Catalog, default_config, atomic_json, read_config
from companion.sprites import Sprites
from unittest.mock import Mock

class SplitSpritesGUI(unittest.TestCase):
    def test_toggle_geometry_mode_and_late_snapshot(self):
        with tempfile.TemporaryDirectory() as d:
            base=Path(d);game=base/'game';game.mkdir();(game/'PranexWorld-DW3.exe').write_bytes(b'test');home=base/'home';cfg=default_config();cfg.update(configured=True,game_dir=str(game),data_dir=str(game),nickname='Test',language='de',auto_update=False);atomic_json(home/'config.json',cfg)
            root=tk.Tk();app=App(root,home)
            try:
                root.after_cancel(app.after_tick);app.after_tick=None;root.update_idletasks();width=root.winfo_width();gen=app.live_generation;app.worker=Mock();app.worker.thread.is_alive.return_value=True
                snap=dict(state='live_candidate',map_id='0x200',party_status='candidate',party_count=0,party=[],battle_state='candidate',battle_enemy=dict(name='Kunemon',level=5,hp=4,hp_max=10,mp=0,mp_max=0,str=1,defense=2,spt=3,wis=4,spd=5),battle_revision=0)
                app.apply_reader(snap);self.assertFalse(hasattr(app,'battle_label'));self.assertNotIn('battle_enemy',app.live_state)
                app.toggle_battle_reader();root.update_idletasks();self.assertEqual(root.winfo_width(),width+390);self.assertEqual(app.live_generation,gen);app.worker.set_battle_enabled.assert_called_with(True,1);self.assertTrue(read_config(home)['battle_enabled'])
                app.apply_reader(snap);self.assertNotIn('Kunemon',app.battle_details['text']);app.apply_reader(dict(snap,battle_revision=1));root.update_idletasks();self.assertIn('Kunemon',app.battle_details['text']);self.assertEqual(app.battle_stats['str']['text'],'1');self.assertEqual(float(app.battle_gauges[0][1]['value']),40)
                app.toggle_battle_reader();root.update_idletasks();self.assertEqual(root.winfo_width(),width);self.assertFalse(app.battle_label.winfo_exists());self.assertNotIn('battle_enemy',app.live_state);self.assertEqual(app.live_state['map_id'],'0x200');app.worker.set_battle_enabled.assert_called_with(False,2);self.assertFalse(read_config(home)['battle_enabled']);app.worker.close.assert_not_called()
            finally:app.worker=None;app.close()
    def test_sprite_crop_exact_name_cache_and_conflict(self):
        with tempfile.TemporaryDirectory() as d:
            base=Path(d);db=Catalog(base/'home');root=tk.Tk()
            try:
                path=base/'contenido/digimons/gabumon/sprites';path.mkdir(parents=True);rel='root/contenido/digimons/gabumon/sprites/BT030.json';sheet=tk.PhotoImage(master=root,width=30,height=30);sheet.put('#ff0000',to=(0,0,30,30));sheet.put('#00ff00',to=(10,10,20,20));sheet.write(str(path/'BT030.png'),format='png');(path/'BT030.json').write_text(json.dumps(dict(sheet='BT030.png',frames=[dict(x=10,y=10,w=10,h=10)])))
                with db.connect() as c:
                    c.executemany('INSERT INTO entities VALUES (?,?,?)',[('sprite_reference',rel,json.dumps(dict(source_file=rel,model_key='bt030',sheet='BT030.png'))),('digimon','profile',json.dumps(dict(raw={'nombre':'Gabumon'},handbook={'sprite_reference':rel}))),('digimon','text:name',json.dumps(dict(identity='text_index_only')))])
                    c.execute('INSERT INTO translations VALUES (?,?,?,?,?)',('digimon','text:name','name','de','Gabumon'))
                sprites=Sprites(root,db);image=sprites.image(base,'a','digimon','Gabumon',42);self.assertIsNotNone(image);self.assertEqual(image.get(0,0),(0,255,0));self.assertIs(sprites.image(base,'a','digimon','Gabumon',42),image);self.assertIsNone(sprites.image(base,'a','digimon','Other',42))
                with db.connect() as c:c.execute('INSERT INTO entities VALUES (?,?,?)',('digimon','conflict',json.dumps(dict(raw={'nombre':'Gabumon'},handbook={'sprite_reference':'other'}))))
                self.assertIsNone(sprites.image(base,'b','digimon','Gabumon',42))
            finally:root.destroy()
