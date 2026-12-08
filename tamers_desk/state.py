from pathlib import Path
import json, os, tempfile

DEFAULTS={'windows':{},'open_windows':[],'nickname':'','language':'English','client_folder':'','original_folder':'','remember':True,'auto_connect':True,'animations':True,'windows_notifications':False,'include_encounters':True,'include_system':True,'notifications':{},'notes':{},'tracked':[],'read_news':[],'activity_overrides':{},'favorites':[],'stock_limits':{},'wishlist':{},'decks':{},'deck_draft':{},'deck_name':'New deck','theme':'Asuka','manual_journals':{}}
class State:
    def __init__(self,path=None):
        from companion.app_paths import ui_settings_path
        self.path=Path(path) if path is not None else ui_settings_path()
        from copy import deepcopy
        self.data=deepcopy(DEFAULTS)
        self.error=''
        try:
            v=json.loads(self.path.read_text(encoding='utf-8'))
            if isinstance(v,dict):
                for k,default in DEFAULTS.items():
                    if k in v and isinstance(v[k],type(default)): self.data[k]=v[k]
        except FileNotFoundError: pass
        except (OSError,ValueError) as e: self.error=str(e)
    def save(self):
        try:
            self.path.parent.mkdir(parents=True,exist_ok=True)
            fd,p=tempfile.mkstemp(prefix='settings-',suffix='.tmp',dir=self.path.parent)
            try:
                with os.fdopen(fd,'w',encoding='utf-8') as f: json.dump(self.data,f,indent=2,ensure_ascii=False)
                os.replace(p,self.path)
            finally:
                if os.path.exists(p): os.unlink(p)
            self.error=''; return True
        except OSError as e: self.error=str(e); return False
