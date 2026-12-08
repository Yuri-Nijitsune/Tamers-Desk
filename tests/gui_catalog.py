import tempfile,unittest,tkinter as tk,zipfile,json
from tkinter import ttk
from unittest.mock import patch
from pathlib import Path
from companion.core import default_config,atomic_json
from companion.app import App

class CatalogGUI(unittest.TestCase):
    def test_browser_and_report(self):
        with tempfile.TemporaryDirectory() as tmp:
            base=Path(tmp);game=base/'game';home=base/'home';home.mkdir();(game/'datos/textos/SPN').mkdir(parents=True);(game/'PranexWorld-DW3.exe').write_bytes(b'test');(game/'datos/textos/SPN/SNAMEET.json').write_text('{"cadenas":["Prueba"],"idioma":"SPN"}')
            cfg=default_config();cfg.update(configured=True,game_dir=str(game),data_dir=str(game),nickname='Test',language='es');atomic_json(home/'config.json',cfg)
            root=tk.Tk()
            try:
                app=App(root,home);app.db.update(game,game);app.browse_catalog();root.update_idletasks();win=next(w for w in root.winfo_children() if isinstance(w,tk.Toplevel))
                def descendants(w):
                    for c in w.winfo_children():yield c;yield from descendants(c)
                tree=next(w for w in descendants(win) if isinstance(w,ttk.Treeview));items=tree.get_children();self.assertEqual(len(items),1);self.assertEqual(tree.item(items[0],'values')[0],'Prueba');tree.selection_set(items[0]);tree.event_generate('<<TreeviewSelect>>');root.update()
                button=next(w for w in win.winfo_children() if isinstance(w,ttk.Button) and w.cget('text')==app.tr('report'));self.assertNotIn('disabled',button.state())
                with patch('companion.app.simpledialog.askstring',return_value='Otro'),patch('companion.app.messagebox.showinfo'):button.invoke()
                self.assertEqual(app.reports[-1]['correction_scope'],'es');self.assertEqual(app.reports[-1]['nickname'],'Test');self.assertEqual(app.reports[-1]['entity_id'],'text:SNAMEET:0');app.inspect_sources();root.update_idletasks();source=next(w for w in root.winfo_children() if isinstance(w,tk.Toplevel) and w.title()=='Tamers Desk – '+app.tr('inspect_sources'));self.assertTrue(any('Prueba' in w.get('1.0','end') for w in descendants(source) if isinstance(w,tk.Text)));app.close()
            finally:
                try:root.destroy()
                except tk.TclError:pass
if __name__=='__main__':unittest.main()
