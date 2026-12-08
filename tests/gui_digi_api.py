import io,json,tempfile,tkinter as tk,unittest,threading,queue
from pathlib import Path
from unittest.mock import patch
from PIL import Image,ImageTk
from companion.core import Catalog, atomic_json, default_config
from companion.sprites import Sprites
from companion.app import App
from companion import digi_api as d

URL='https://digi-api.com/images/digimon/w/Agumon.png'
def fake_get(url,_):
    if url.startswith(d.API):return json.dumps({'content':[{'id':1,'name':'Agumon','image':URL}],'pageable':{'totalPages':1}}).encode()
    b=io.BytesIO();Image.new('RGBA',(256,256),(16,224,64,255)).save(b,format='PNG');return b.getvalue()

class DigiAPIGUI(unittest.TestCase):
    def test_import_offline_display_and_corrupt_fallback(self):
        with tempfile.TemporaryDirectory() as td:
            base=Path(td);db=Catalog(base/'home');root=tk.Tk()
            try:
                with db.connect() as c:c.execute('INSERT INTO entities VALUES (?,?,?)',('digimon','1',json.dumps({'raw':{'nombre':'Agumon','modelo':'m001agum'}})))
                sprites=Sprites(root,db);sprites.sync(base,'a')
                self.assertIsNone(sprites.image(base,'a','digimon','Agumon',42))
                d.import_portraits(db.path.parent,sprites.index,d.targets(db,sprites.index),get=fake_get)
                sprites=Sprites(root,db)
                with patch.object(d,'fetch',side_effect=AssertionError('unexpected network')):
                    self.assertIsNone(sprites.image(base,'a','digimon','Agumon',42))
                    live_status=sprites.last_status
                    image=sprites.digipedia_image(base,'a','Agumon',42);self.assertIsNotNone(image);self.assertEqual(ImageTk.getimage(image).getpixel((0,0))[:3],(16,224,64));self.assertEqual(sprites.last_status,live_status)
                    self.assertIs(sprites.digipedia_image(base,'a','Agumon',42),image)
                    path=d.portrait_path(db.path.parent,d.manifest(db.path.parent)['digimon','agumon']);path.write_bytes(b'broken');sprites.invalidate()
                    self.assertIsNone(sprites.digipedia_image(base,'a','Agumon',42))
                    self.assertIsNone(sprites.image(base,'a','digimon','Agumon',42))
            finally:root.destroy()
    def test_real_dialog_and_no_layout_rebuild(self):
        with tempfile.TemporaryDirectory() as td:
            base=Path(td);game=base/'game';game.mkdir();(game/'PranexWorld-DW3.exe').write_bytes(b'test');home=base/'home';cfg=default_config();cfg.update(configured=True,game_dir=str(game),data_dir=str(game),nickname='Test',auto_update=False,language='de');atomic_json(home/'config.json',cfg)
            root=tk.Tk();app=App(root,home)
            try:
                root.after_cancel(app.after_tick);app.after_tick=None
                with app.db.connect() as c:
                    c.execute('INSERT OR REPLACE INTO meta VALUES (?,?)',('fingerprint','a'))
                    c.execute('INSERT INTO entities VALUES (?,?,?)',('digimon','1',json.dumps({'raw':{'nombre':'Agumon','modelo':'m001agum'}})))
                    c.execute('INSERT INTO entities VALUES (?,?,?)',('enemy','2',json.dumps({'raw':{'nombre':'Agumon','modelo':'m001agum'}})))
                app.asset_fingerprint='a';app.settings();parent=next(w for w in root.winfo_children() if isinstance(w,tk.Toplevel));root.update_idletasks()
                layout=app.ui_counts['layout_builds'];widget=app.team_sprites[0];original=d.import_portraits
                with patch('companion.app.messagebox.askyesno',return_value=True),patch.object(d,'import_portraits',side_effect=lambda *args:original(*args,get=fake_get)):
                    app.import_digi_portraits(parent);app.digi_job.join(5);self.assertFalse(app.digi_job.is_alive())
                while True:
                    try:k,v=app.events.get_nowait()
                    except queue.Empty:break
                    if k.startswith('digi_'):app.digi_event(k,v)
                self.assertEqual(app.digi_result['downloaded'],1);self.assertEqual(set(d.manifest(home)),{('digimon','agumon')});self.assertEqual(app.ui_counts['layout_builds'],layout);self.assertIs(app.team_sprites[0],widget);self.assertIsNone(app.digi_job)
                app.digi_status[0].close_import();self.assertEqual(parent.grab_current(),parent)
            finally:app.close()
