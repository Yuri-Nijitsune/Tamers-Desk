"""Run using a real display or xvfb-run. No external game required."""
import tkinter as tk, tempfile, unittest
from pathlib import Path
from tamers_desk.ui import Desk,SIZES,HOTSPOTS
from tamers_desk.backend import DemoBackend,OfflineBackend
class Gui(unittest.TestCase):
    def setUp(self):
        try:self.root=tk.Tk()
        except tk.TclError:self.skipTest('No display')
        self.tmp=tempfile.TemporaryDirectory();self.app=Desk(self.root,DemoBackend(),Path(self.tmp.name)/'state.json');self.errors=[];self.root.report_callback_exception=lambda *args:self.errors.append(args);self.root.update();self.root.after(70,self.root.quit);self.root.mainloop();self.root.update()
    def tearDown(self):
        if hasattr(self,'app'):
            self.app.close();self.tmp.cleanup()
    def test_hotspots_and_windows(self):
        from types import SimpleNamespace
        self.assertTrue(self.root.title().startswith('Tamers Desk'))
        for key in SIZES:
            a,b,c,d=HOTSPOTS[key][0];x,y=self.app.xy((a+c)/2,(b+d)/2)
            self.assertEqual(self.app.find(SimpleNamespace(x=x,y=y)),key);self.app.activate(key);self.root.update();self.assertIn(key,self.app.windows);self.assertEqual(self.app.windows[key].title(),'Tamers Desk – '+key)
        self.assertEqual(len(self.app.windows),len(SIZES));self.app.open('Inventory');self.assertEqual(len(self.app.windows),len(SIZES));self.assertFalse(self.errors,self.errors)
    def test_tabs(self):
        for k,tabs in {'Rankings':['Story','Clans'],'News & Updates':['News','Updates','Tamers Desk Updates'],'Inventory':['Equip','Special Items','Items'],'Quest Journal':['Side','Repeatable','Completed'],'Deckbox':['Card Library','Deck Builder','My Decks','Wishlist','Booster Packs'],'Settings':['Appearance','Notifications','Game & Data','Privacy']}.items():
            v=self.app.open(k)
            for t in tabs:v.switch(t);self.root.update()
        v=self.app.open('Tools & Diagnostics');v.dev=True;v.render();self.root.update();self.assertFalse(self.errors,self.errors)
    def test_restore(self):
        self.app.open('Inventory');self.root.update();w=self.app.windows['Inventory'];w.geometry('640x590+40+50');self.root.update();self.app.close()
        self.root=tk.Tk();self.app=Desk(self.root,DemoBackend(),Path(self.tmp.name)/'state.json');self.root.update();self.assertIn('Inventory',self.app.windows);self.assertEqual(self.app.state.data['windows']['Inventory'][:2],[640,590])
    def test_offline(self):
        self.app.backend=OfflineBackend();self.app.poll(initial=True)
        for k in SIZES:self.app.open(k);self.root.update()
        self.assertFalse(self.errors,self.errors)
if __name__=='__main__':unittest.main()
