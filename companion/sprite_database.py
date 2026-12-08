"""Local, rebuildable sprite metadata index; manual links are kept separately.
No game files are modified or copied. A saved link is not proof of visual identity.
"""
import json
import sqlite3
from pathlib import Path
from .core import connection, atomic_json

SCHEMA=1

class SpriteDatabase:
    def __init__(self,home):
        self.path=Path(home)/'sprites.sqlite3'
        self.overrides_path=Path(home)/'sprite_overrides.json'
        self.status='not_initialized'

    def load(self,context):
        if not self.path.is_file():return None
        try:
            with connection(self.path) as c:
                meta=dict(c.execute('SELECT key,value FROM meta'))
                if json.loads(meta['context'])!=list(context) or int(meta['schema'])!=SCHEMA:return None
                identities={ (k,n):tuple(json.loads(v)) if v!='null' else None for k,n,v in c.execute('SELECT kind,name,entry FROM identities') }
                aliases=dict(c.execute('SELECT alias,manifest FROM atlas_aliases'))
                counts=json.loads(meta['counts'])
                if len(identities)!=counts['named_identities'] or len(aliases)!=counts['atlas_aliases'] or any(v is not None and (len(v)!=5 or not all(isinstance(s,str) or s is None for s in v)) for v in identities.values()):return None
                self.status='reused';return identities,aliases,counts
        except (sqlite3.Error,ValueError,TypeError,KeyError,OSError):
            self.status='invalid_index';return None

    def save(self,context,index,atlases,counts):
        # Atomic replacement keeps the old index usable until the new one is complete.
        import tempfile, os
        tmp=None
        try:
            fd,tmp=tempfile.mkstemp(prefix='sprite-index-',suffix='.sqlite3',dir=self.path.parent);os.close(fd)
            with connection(tmp) as c:
                c.executescript('''CREATE TABLE meta(key TEXT PRIMARY KEY,value TEXT NOT NULL);
                    CREATE TABLE identities(kind TEXT,name TEXT,entry TEXT NOT NULL,PRIMARY KEY(kind,name));
                    CREATE TABLE atlas_aliases(alias TEXT PRIMARY KEY,manifest TEXT);
                    CREATE TABLE resolutions(kind TEXT,name TEXT,status TEXT NOT NULL,model TEXT,source TEXT,relative_path TEXT,frame TEXT,PRIMARY KEY(kind,name));''')
                c.executemany('INSERT INTO meta VALUES (?,?)',[('schema',str(SCHEMA)),('context',json.dumps(list(context))),('counts',json.dumps(counts))])
                c.executemany('INSERT INTO identities VALUES (?,?,?)',((k,n,json.dumps(v)) for (k,n),v in index.items()))
                c.executemany('INSERT INTO atlas_aliases VALUES (?,?)',atlases.items())
            os.replace(tmp,self.path);self.status='rebuilt';return True
        except (sqlite3.Error,OSError,ValueError,TypeError):
            self.status='memory_only';return False
        finally:
            if tmp and os.path.exists(tmp):
                try:os.unlink(tmp)
                except OSError:pass

    def sync_external(self, rows):
        """Mirror the durable portrait manifest in the rebuildable sprite index."""
        if self.status not in ('reused','rebuilt'):return
        try:
            with connection(self.path) as c:
                c.execute('CREATE TABLE IF NOT EXISTS external_portraits(kind TEXT,name TEXT,api_id INTEGER,api_name TEXT,url TEXT,file TEXT,PRIMARY KEY(kind,name))')
                c.execute('DELETE FROM external_portraits')
                c.executemany('INSERT INTO external_portraits VALUES (?,?,?,?,?,?)',((k,n,r['id'],r['name'],r['url'],r['file']) for (k,n),r in rows.items()))
        except (sqlite3.Error,OSError):pass

    def overrides(self):
        try:
            if self.overrides_path.stat().st_size>1024*1024:return {}
            data=json.loads(self.overrides_path.read_text(encoding='utf-8-sig'))
            if data.get('schema')!=SCHEMA or not isinstance(data.get('models'),dict):return {}
            return {k:v for k,v in data['models'].items() if isinstance(k,str) and isinstance(v,str) and len(k)<=100 and len(v)<=400}
        except (OSError,ValueError,TypeError,AttributeError):return {}

    def set_override(self,model,manifest):
        # Do not silently overwrite a malformed existing user file.
        values=self.overrides()
        if self.overrides_path.exists():
            data=json.loads(self.overrides_path.read_text(encoding='utf-8-sig'))
            if not isinstance(data,dict) or data.get('schema')!=SCHEMA or not isinstance(data.get('models'),dict):raise ValueError('invalid override file')
        if manifest is None:values.pop(model,None)
        else:values[model]=manifest
        atomic_json(self.overrides_path,{'schema':SCHEMA,'models':values})

    def record(self,identity,model,status,source=None,path=None,frame=None):
        if self.status not in ('reused','rebuilt'):return
        try:
            with connection(self.path) as c:
                c.execute('INSERT OR REPLACE INTO resolutions VALUES (?,?,?,?,?,?,?)',(*identity,status,model,source,path,json.dumps(frame) if frame else None))
        except (sqlite3.Error,OSError):pass
