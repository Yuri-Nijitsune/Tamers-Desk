import tempfile, tkinter as tk, unittest, json, time
from pathlib import Path
from companion.app import App
from companion.core import Catalog,default_config,atomic_json,read_config
from companion.sprites import Sprites

class AreaSpritesGUI(unittest.TestCase):
    def settle(self, root, predicate=lambda: True):
        # Windows can dispatch native mapping/configure events after idle tasks.
        deadline=time.monotonic()+3
        while True:
            root.update_idletasks();root.update()
            if predicate():return
            if time.monotonic()>=deadline:self.fail('Window did not reach expected layout: '+root.winfo_geometry())
            time.sleep(.01)

    def make_app(self, base, scale=None):
        game=base/'game';game.mkdir();(game/'PranexWorld-DW3.exe').write_bytes(b'test')
        home=base/'home';cfg=default_config()
        cfg.update(configured=True,game_dir=str(game),data_dir=str(game),nickname='Test',language='de',auto_update=False)
        atomic_json(home/'config.json',cfg)
        root=tk.Tk()
        if scale is not None:root.tk.call('tk','scaling',scale)
        app=App(root,home)
        # The layout test must not start actual process detection or readers.
        root.after_cancel(app.after_tick);app.after_tick=None
        return root,app,home

    def test_collapsible_area_and_independent_battle(self):
        with tempfile.TemporaryDirectory() as d:
            root,app,home=self.make_app(Path(d))
            try:
                self.settle(root,lambda:root.winfo_ismapped() and root.winfo_width()==app.compact_width)
                height=root.winfo_height();width=root.winfo_width();gen=app.live_generation
                self.assertFalse(app.area_outer.winfo_ismapped())
                self.assertEqual(len(app.team_sprites),3)
                self.assertTrue(all(f.winfo_ismapped() for f in app.team_sprites))
                app.area_button.invoke()
                self.settle(root,lambda:app.area_outer.winfo_ismapped() and root.winfo_width()==app.compact_width+app.side_width)
                self.assertEqual(root.winfo_height(),height)
                self.assertGreater(app.area_outer.winfo_rootx(),app.left_panel.winfo_rootx())
                self.assertTrue(read_config(home)['area_expanded'])
                app.toggle_battle_reader()
                self.settle(root,lambda:app.area_outer.winfo_ismapped() and app.battle_scroll_canvas.winfo_ismapped() and root.winfo_width()==app.compact_width+2*app.side_width)
                self.assertGreater(app.area_outer.winfo_rootx(),app.battle_scroll_canvas.winfo_rootx())
                self.assertEqual(root.winfo_height(),height)
                app.area_button.invoke()
                self.settle(root,lambda:not app.area_outer.winfo_ismapped() and app.battle_scroll_canvas.winfo_ismapped())
                self.assertFalse(read_config(home)['area_expanded'])
                app.toggle_battle_reader()
                self.settle(root,lambda:root.winfo_width()==app.compact_width)
                self.assertEqual(root.winfo_height(),height)
                # Standard displays have room for the original 410px team column.
                if root.winfo_screenwidth()>=800:self.assertEqual(root.winfo_width(),width)
                self.assertEqual(app.live_generation,gen)
            finally:app.close()

    def test_high_dpi_team_and_controls_reachable(self):
        with tempfile.TemporaryDirectory() as d:
            root,app,home=self.make_app(Path(d),scale=2.5)
            try:
                self.settle(root,lambda:root.winfo_ismapped() and root.winfo_width()==app.compact_width)
                canvas=app.team_scroll_canvas
                expected=min(max(1,root.winfo_screenheight()-70),max(500,app.team_content.winfo_reqheight()+12))
                self.assertEqual(root.winfo_height(),expected)
                self.assertEqual(len(app.team_sprites),3)
                self.assertTrue(all(f.winfo_ismapped() for f in app.team_sprites))
                def in_view(widget):
                    offset=widget.winfo_rooty()-canvas.winfo_rooty()
                    return offset>=0 and offset+widget.winfo_height()<=canvas.winfo_height()
                # With adequate screen height all team cards are visible at the top.
                # On a shorter screen every sprite must still be individually reachable.
                for sprite in app.team_sprites:
                    if not in_view(sprite):
                        top=sprite.winfo_rooty()-app.team_content.winfo_rooty()
                        canvas.yview_moveto(top/max(1,app.team_content.winfo_height()));self.settle(root)
                    self.assertTrue(in_view(sprite),'Team sprite clipped or unreachable')
                # Force a short window and check the footer is reachable by scrolling.
                root.geometry(f'{app.compact_width}x460');self.settle(root,lambda:root.winfo_height()==460)
                self.assertLess(canvas.yview()[1]-canvas.yview()[0],1.0)
                canvas.yview_moveto(1);self.settle(root)
                self.assertAlmostEqual(canvas.yview()[1],1.0)
                self.assertTrue(in_view(app.db_label),'Database/diagnostic footer unreachable')
            finally:app.close()
    def test_gif_manual_model_and_custom_portrait(self):
        with tempfile.TemporaryDirectory() as d:
            base=Path(d);db=Catalog(base/'home');root=tk.Tk()
            try:
                extra=base/'extra';extra.mkdir();folder=base/'contenido/digimons/Gabumon';folder.mkdir(parents=True);im=tk.PhotoImage(master=root,width=20,height=20);im.put('#00ff00',to=(0,0,20,20));im.write(str(extra/'BT030.gif'),format='gif');im.write(str(folder/'face.gif'),format='gif');
                with db.connect() as c:
                    c.executemany('INSERT INTO entities VALUES (?,?,?)',[('digimon','a',json.dumps({'raw':{'nombre':'Gabumon','modelo':'BT030'}})),('enemy','b',json.dumps({'raw':{'nombre':'Goburimon','carpeta':'Gabumon','carita':'face.gif'}}))])
                s=Sprites(root,db);self.assertIsNone(s.image(base,'a','digimon','Gabumon',42));self.assertEqual(s.last_status,'model_without_manifest');self.assertIsNotNone(s.image(base,'a','digimon','Gabumon',42,str(extra)));self.assertIsNotNone(s.image(base,'a','enemy','Goburimon',42,str(extra)));self.assertEqual(s.last_status,'loaded')
            finally:root.destroy()

    def test_real_png_atlas_crop_and_ambiguous_code(self):
        with tempfile.TemporaryDirectory() as d:
            base=Path(d);db=Catalog(base/'home');root=tk.Tk()
            try:
                rel='root/datos/sprites/P006AGUM_115/sprite.json';p=base/rel[5:];p.parent.mkdir(parents=True)
                data=dict(archivo='P006AGUM',atlas='atlas.png',cuadros={'0':dict(x=10,y=10,w=8,h=8,clut=[])})
                p.write_text(json.dumps(data));im=tk.PhotoImage(master=root,width=30,height=30);im.put('#ff0000',to=(0,0,30,30));im.put('#00ff00',to=(10,10,18,18));im.write(str(p.parent/'atlas.png'),format='png')
                with db.connect() as c:
                    c.execute('INSERT INTO files(path,sha,size,payload) VALUES(?,?,?,?)',(rel,'x',1,json.dumps(data)))
                    c.execute('INSERT INTO entities VALUES (?,?,?)',('digimon','a',json.dumps({'raw':{'nombre':'Agumon','modelo':'a001','sprite_entrega':'P006AGUM'}})))
                s=Sprites(root,db);image=s.image(base,'a','digimon','Agumon',42);self.assertIsNotNone(image);self.assertEqual(image.get(0,0),(0,255,0))
                with db.connect() as c:c.execute('INSERT INTO files(path,sha,size,payload) VALUES(?,?,?,?)',('root/datos/sprites/P006AGUM_116/sprite.json','x',1,json.dumps(data)))
                self.assertIsNone(s.image(base,'b','digimon','Agumon',42));self.assertEqual(s.last_status,'atlas_identity_ambiguous')
            finally:root.destroy()
