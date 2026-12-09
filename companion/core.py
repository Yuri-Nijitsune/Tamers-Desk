"""Standalone local data layer. Never writes to the game installation."""
import csv
import hashlib
import io
import json
import locale
import os
import platform
import re
import sqlite3
import subprocess
import tempfile
import threading
import time
import zipfile
import unicodedata
import uuid
from datetime import datetime, timezone
from contextlib import contextmanager
from pathlib import Path
from . import VERSION, APP_NAME, FILE_PREFIX
from . import catalog_source, native, observations


def now():
    return datetime.now(timezone.utc).isoformat()


def dump(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True)


def load_json(path):
    return json.loads(path.read_text(encoding='utf-8-sig'))


def atomic_json(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp = tempfile.mkstemp(dir=path.parent, prefix='.tmp-')
    try:
        with os.fdopen(fd, 'w', encoding='utf-8') as f:
            f.write(dump(value)); f.flush(); os.fsync(f.fileno())
        for attempt in range(5):
            try:
                os.replace(tmp, path); break
            except PermissionError:
                if attempt == 4: raise
                time.sleep(.05 * (attempt + 1))
    finally:
        if os.path.exists(tmp): os.unlink(tmp)


def data_home():
    from .app_paths import data_directory
    return data_directory()


def system_language():
    return (locale.getlocale()[0] or 'en').replace('_', '-')


def default_config():
    lang = system_language().split('-')[0]
    return dict(language=lang if lang in ('de','en','es','pt') else 'en', game_language='unknown', nickname='', game_dir='', data_dir='', auto_update=True, battle_enabled=False, area_expanded=False, sprite_dir='', configured=False, log_level='normal')


def read_config(home):
    result = default_config()
    try:
        saved = load_json(home / 'config.json')
        if isinstance(saved, dict): result.update({k:v for k,v in saved.items() if k in result})
    except (OSError, ValueError): pass
    if not valid_nickname(result['nickname']) or not valid_setup_paths(result['game_dir'],result['data_dir']):
        result['configured']=False
    return result


def valid_nickname(value):
    return isinstance(value,str) and 1 <= len(value.strip()) <= 40 and not any(unicodedata.category(c).startswith('C') for c in value)


def diagnostic_filename(nickname):
    safe=re.sub(r'[^\w.-]+','_',nickname.strip(),flags=re.UNICODE).strip('._')[:40] or 'anonymous'
    return f'{FILE_PREFIX}_{safe}_{datetime.now().strftime("%Y%m%d_%H%M%S")}_Diagnose.zip'


class SetupError(ValueError):
    def __init__(self,code):
        self.code=code; super().__init__(code)


def valid_setup_paths(game,root):
    try:
        if not game or not root: return False
        source_roots(Path(game),Path(root)); return True
    except (OSError,ValueError,TypeError): return False


def valid_game(path):
    return path.is_dir() and any((path / x).is_file() for x in ('PranexWorld-DW3.exe','PranexWorld DW3.exe'))


def source_roots(game, extra=None):
    """The selected complete installation is scanned once, not as overlapping roots."""
    if not valid_game(game): raise SetupError('invalid_exe_folder')
    if extra is None or not extra.is_dir(): raise SetupError('missing_data_root')
    root=extra.resolve(); exe=game.resolve()
    if root == Path(root.anchor): raise SetupError('drive_root_not_allowed')
    if not exe.is_relative_to(root): raise SetupError('data_root_must_contain_exe_folder')
    return [('root',root)]


def stamp(path):
    s=path.stat(); return (s.st_size,s.st_mtime_ns,s.st_ctime_ns,s.st_ino)

# Exclude typical private/runtime directories. Only JSON files are imported.
EXCLUDED_DIRS={'logs','log','saves','savegames','savedata','save','profiles','userdata','user_data','cache','temp','tmp','crashdumps','crashreports','tamershandbook','pranexworldcompanion','tamers_handbook','tamersdesk','tamers_desk','tamers desk','tamersdeskui','reader_profiles'}
EXCLUDED_FILES={'credentials.json','tokens.json','accounts.json','auth.json','session.json','user.json','profile.json','settings.json','config.json','preferences.json','installation_index.json','reader_class_slots.json'}


def file_inventory(game, extra=None):
    result={}
    def fail(error): raise error
    for prefix, root in source_roots(game,extra):
        for directory, dirs, files in os.walk(root,followlinks=False,onerror=fail):
            base=Path(directory)
            dirs[:]=[d for d in dirs if d.casefold() not in EXCLUDED_DIRS and not (base/d).is_symlink() and (base/d).resolve().parent==base.resolve() and (base/d).resolve().name==(base/d).name]
            for name in files:
                p=base/name
                if p.suffix.lower()!='.json' or name.casefold() in EXCLUDED_FILES or p.is_symlink() or not p.is_file(): continue
                if p.resolve().is_relative_to(root): result[prefix+'/'+p.relative_to(root).as_posix()]=p
    return result


def detect_game():
    """Process presence only; not a validated game connection."""
    if os.name != 'nt': return {'state':'unsupported','pid':None}
    try:
        result = subprocess.run(['tasklist','/FO','CSV','/NH'],capture_output=True,encoding='oem',errors='replace',timeout=6,creationflags=getattr(subprocess,'CREATE_NO_WINDOW',0))
        if result.returncode: return {'state':'error','pid':None}
        pids = [int(r[1]) for r in csv.reader(io.StringIO(result.stdout)) if len(r)>1 and r[0].lower() in ('pranexworld-dw3.exe','pranexworld dw3.exe') and r[1].isdigit()]
        return {'state':'detected' if len(pids)==1 else 'multiple' if pids else 'waiting','pid':pids[0] if len(pids)==1 else None}
    except (OSError, subprocess.SubprocessError, ValueError): return {'state':'error','pid':None}


class Log:
    def __init__(self,home,config):
        self.home=home; self.config=config; self.lock=threading.Lock(); self.dir=home/'logs'; self.dir.mkdir(parents=True,exist_ok=True)
        self.file=self.dir/'events.jsonl'; self.session=now(); self.session_id=uuid.uuid4().hex; self.cleanup()
    def cleanup(self):
        for p in self.dir.glob('events*.jsonl'):
            if p != self.file and time.time()-p.stat().st_mtime>7*86400: p.unlink(missing_ok=True)
        if self.file.exists() and time.time()-self.file.stat().st_mtime>7*86400: self.file.unlink()
    def event(self,event,**fields):
        # Only structured, explicitly selected fields are logged by callers.
        record=dict(time=now(),event=event,app_name=APP_NAME,app_version=VERSION,app_language=self.config['language'],game_language=self.config['game_language'],nickname=self.config.get('nickname','') or None,session_id=self.session_id,**fields)
        with self.lock:
            if self.file.exists() and self.file.stat().st_size>2_000_000:
                for i in range(4,0,-1):
                    src=self.dir/('events.jsonl' if i==1 else f'events.{i-1}.jsonl')
                    if src.exists(): os.replace(src,self.dir/f'events.{i}.jsonl')
            with self.file.open('a',encoding='utf-8') as f: f.write(dump(record)+'\n')
    def snapshot(self):
        with self.lock:
            result={}
            for p in sorted(self.dir.glob('events*.jsonl')):
                result['logs/'+p.name]=p.read_text(encoding='utf-8',errors='replace')
            return result
    def package(self,info,description='',reports=()):
        out=self.snapshot(); out['system_info.json']=dump(dict(app_name=APP_NAME,app_version=VERSION,platform=platform.system(),windows_release=platform.release(),architecture=platform.machine(),windows_language=system_language(),app_language=self.config['language'],game_language=self.config['game_language'],session_started=self.session,session_id=self.session_id,nickname=self.config.get('nickname','') or None,**info))
        out['user_report.txt']=description; out['translation_reports.json']=dump(list(reports)); return out
    @staticmethod
    def export(path,contents):
        with zipfile.ZipFile(path,'w',zipfile.ZIP_DEFLATED) as z:
            for key,value in contents.items(): z.writestr(key,value)


@contextmanager
def connection(path):
    db=sqlite3.connect(path,timeout=10)
    try:
        with db: yield db
    finally: db.close()


# Local derived index. It is not game data, and is never exported in full.
INDEX_SCHEMA=2
FULL_CHECK_SECONDS=24*3600

def installation_identity(game,root):
    return hashlib.sha256(dump([os.path.normcase(str(game.resolve())),os.path.normcase(str(root.resolve()))]).encode()).hexdigest()

def index_files(paths,stamps,hashes):
    return {name:dict(stamp=list(stamps[name]),sha256=hashes[name],role=list(native.identify(name) or ("raw",))) for name in paths}

def catalog_index_matches(index, meta):
    return (index['catalog_selection']==json.loads(meta['catalog_selection'])
            and index['catalog_sha256']==meta['catalog_sha256'])

def catalog_inputs_match(index, paths):
    selected=index['catalog_selection']['catalog_path']
    inputs=catalog_source.MANIFESTS+((selected,) if selected else ())
    for path in inputs:
        name='root/'+path
        if name in paths and hashlib.sha256(paths[name].read_bytes()).hexdigest()!=index['files'][name]['sha256']:
            return False
    return True

def index_matches(index,identity,stamps,build_stamps,previous,meta):
    try:
        age=time.time()-index['full_check_epoch']
        if not (0<=age<FULL_CHECK_SECONDS and index['schema']==INDEX_SCHEMA and index['installation']==identity and index['adapter']==native.VERSION and index['fingerprint']==meta['fingerprint'] and index['game_build']==meta['game_build'] and meta['adapter_version']==native.VERSION):return False
        if not catalog_index_matches(index,meta):return False
        files=index['files']
        return (set(files)==set(stamps)==set(previous) and index['build_files']==build_stamps and all(files[n]['stamp']==list(v) and files[n]['sha256']==previous[n] for n,v in stamps.items()) and hashlib.sha256(dump(previous).encode()).hexdigest()==meta['fingerprint'])
    except (TypeError,KeyError,ValueError,AttributeError):return False


class Catalog:
    """Atomic raw JSON index plus strict optional normalized catalog schema v1."""
    def __init__(self, home):
        home.mkdir(parents=True,exist_ok=True); self.path=home/'game.sqlite3'
        self.lock=threading.Lock(); self.index_path=home/'installation_index.json'
        with self.connect() as db:
            db.executescript('''CREATE TABLE IF NOT EXISTS files(path TEXT PRIMARY KEY, sha TEXT NOT NULL, size INTEGER NOT NULL, payload TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS meta(key TEXT PRIMARY KEY, value TEXT NOT NULL);
            CREATE TABLE IF NOT EXISTS entities(kind TEXT,id TEXT, payload TEXT NOT NULL,PRIMARY KEY(kind,id));
            CREATE TABLE IF NOT EXISTS translations(kind TEXT,id TEXT,field TEXT,language TEXT,value TEXT NOT NULL,PRIMARY KEY(kind,id,field,language));
            CREATE TABLE IF NOT EXISTS encounters(map_id TEXT,enemy_id TEXT,PRIMARY KEY(map_id,enemy_id));''')
        self.user_path=home/'user.sqlite3'
        with connection(self.user_path) as db:
            db.execute('CREATE TABLE IF NOT EXISTS corrections(kind TEXT,id TEXT,field TEXT,language TEXT,value TEXT NOT NULL,PRIMARY KEY(kind,id,field,language))')
            observations.initialize(db)
            from .beta_features import initialize
            initialize(db)
    def record_observation(self,key):
        if key is None or self.info().get('game_build')!=key[0]:return False
        with connection(self.user_path) as db:return observations.insert(db,key)
    def observed(self,build,stage=None,limit=500):
        with connection(self.user_path) as db:return observations.rows(db,build,stage,limit)
    def combined_observed(self,build,stage=None):
        with connection(self.user_path) as db:return observations.combined_rows(db,build,stage)
    def enemy_aliases(self,ids):
        # Only source names and source translations, not user-entered corrections.
        ids=set(ids); result={i:set() for i in ids}
        with self.connect() as db:
            for i,payload in db.execute("SELECT id,payload FROM entities WHERE kind='enemy'"):
                if i not in ids:continue
                raw=json.loads(payload).get('raw',{})
                if isinstance(raw,dict):
                    for field in ('nombre','name'):
                        if isinstance(raw.get(field),str):result[i].add(raw[field])
            for i,value in db.execute("SELECT id,value FROM translations WHERE kind='enemy' AND field='name'"):
                if i in ids:result[i].add(value)
        return result
    def observation_export(self):
        build=self.info().get('game_build','')
        with connection(self.user_path) as db:
            count=db.execute('SELECT count(*) FROM observed_encounters_v1 WHERE build=?',(build,)).fetchone()[0]
            return dict(schema=observations.SCHEMA,build=build,count=count,truncated=count>5000,rows=observations.rows(db,build,limit=5000))
    def connect(self): return connection(self.path)
    def info(self):
        with self.connect() as db:
            info=dict(db.execute("SELECT key,value FROM meta WHERE key != 'native_report'")); info['files']=db.execute('SELECT count(*) FROM files').fetchone()[0]; info['entities']=db.execute('SELECT count(*) FROM entities').fetchone()[0]; info['encounters']=db.execute('SELECT count(*) FROM encounters').fetchone()[0]; return info
    def update(self,game,extra=None,progress=lambda n,total:None,*,force_full=True):
        with self.lock:
            if not valid_game(game): raise SetupError('invalid_exe_folder')
            paths=file_inventory(game,extra)
            if not paths: raise SetupError('no_json_files')
            with self.connect() as db:
                previous=dict(db.execute('SELECT path,sha FROM files')); old_info=dict(db.execute('SELECT key,value FROM meta'))
                current={}; changes=[]; normalized=[]; native_files=[]; catalog_files={}; stamps={name:stamp(path) for name,path in paths.items()}
                build_files=[p for p in (game/'PranexWorld-DW3.exe',game/'PranexWorld DW3.exe',game/'GameAssembly.dll',game/'PranexWorld-DW3_Data'/'il2cpp_data'/'Metadata'/'global-metadata.dat') if p.is_file()]
                build_stamps={p:stamp(p) for p in build_files}
                identity=installation_identity(game,extra)
                build_index={p.relative_to(game).as_posix():list(v) for p,v in build_stamps.items()}
                def save_index(hashes, fingerprint, build_id, selection, catalog_sha):
                    try:
                        atomic_json(self.index_path,dict(schema=INDEX_SCHEMA,installation=identity,adapter=native.VERSION,fingerprint=fingerprint,game_build=build_id,catalog_selection=selection,catalog_sha256=catalog_sha,full_check_epoch=time.time(),files=index_files(paths,stamps,hashes),build_files=build_index))
                        return True
                    except (OSError,ValueError):return False
                if not force_full:
                    try:index=load_json(self.index_path)
                    except (OSError,ValueError):index={}
                    if index_matches(index,identity,stamps,build_index,previous,old_info) and catalog_inputs_match(index,paths):
                        progress(len(paths),len(paths))
                        return dict(added=0,modified=0,removed=0,files=len(paths),fingerprint=old_info['fingerprint'],normalized=old_info.get('normalized')=='yes',changed=False,cache_mode='installation_index',index_saved=True)
                build_hash=hashlib.sha256()
                for p in build_files:
                    build_hash.update(p.name.encode())
                    with p.open('rb') as f:
                        for chunk in iter(lambda:f.read(1024*1024),b''): build_hash.update(chunk)
                build_id=build_hash.hexdigest()
                for i,(name,path) in enumerate(sorted(paths.items()),1):
                    raw=path.read_bytes(); digest=hashlib.sha256(raw).hexdigest(); current[name]=digest
                    relative=name.removeprefix('root/')
                    is_catalog_input=catalog_source.relevant(relative)
                    is_normalized=path.name=='companion_catalog_v1.json'
                    native_role=native.identify(name)
                    changed=previous.get(name)!=digest
                    if changed or is_catalog_input or is_normalized or native_role:
                        try: obj=json.loads(raw.decode('utf-8-sig'))
                        except (ValueError,UnicodeError) as e:
                            if not is_catalog_input:raise SetupError('invalid_json') from e
                            obj=None
                    if changed:
                        changes.append((name,digest,len(raw),dump(obj)))
                    if is_normalized: normalized.append(obj)
                    if native_role: native_files.append((name,obj))
                    if is_catalog_input: catalog_files[relative]=obj
                    progress(i,len(paths))
                removed=sorted(set(previous)-set(current)); added=sum(n not in previous for n,*_ in changes); modified=len(changes)-added
                # Reject partially written data if inventory or content changed while scanning.
                if set(file_inventory(game,extra))!=set(paths) or any(stamp(p)!=stamps[n] for n,p in paths.items()) or any(stamp(p)!=v for p,v in build_stamps.items()) or {p for p in (game/'PranexWorld-DW3.exe',game/'PranexWorld DW3.exe',game/'GameAssembly.dll',game/'PranexWorld-DW3_Data'/'il2cpp_data'/'Metadata'/'global-metadata.dat') if p.is_file()}!=set(build_stamps): raise SetupError('files_changed_during_scan')
                if len(normalized)>1: raise SetupError('multiple_normalized_catalogs')
                fingerprint=hashlib.sha256(dump(current).encode()).hexdigest()
                selection,_=catalog_source.select(catalog_files)
                catalog_sha=current.get('root/'+(selection['catalog_path'] or ''),'')
                selection_meta=dump(selection)
                if not changes and not removed and old_info.get('fingerprint')==fingerprint and old_info.get('game_build')==build_id and old_info.get('adapter_version')==native.VERSION and old_info.get('catalog_selection')==selection_meta and old_info.get('catalog_sha256')==catalog_sha:
                    return dict(added=0,modified=0,removed=0,files=len(paths),fingerprint=fingerprint,normalized=old_info.get('normalized')=='yes',changed=False,cache_mode='full_check',index_saved=save_index(current,fingerprint,build_id,selection,catalog_sha))
                try: native_records, report=native.adapt(native_files)
                except ValueError as e: raise SetupError('native_source_conflict') from e
                # Explicit normalized catalog, if supplied, remains authoritative and isolated.
                records=validate_catalog(normalized[0]) if normalized else native_records
                if not normalized and old_info.get('native_report'):
                    previous_report=json.loads(old_info['native_report'])
                    new_sources={r['file']:r for r in report['sources']}
                    for old in previous_report['sources']:
                        if old['records'] and old['file'] in new_sources and not new_sources[old['file']]['records'] and not catalog_source.relevant(old['file'].removeprefix('root/')):
                            raise SetupError('native_schema_regression')
                normalized_state='yes' if records[0] else 'no'
                # Explicit backup via SQLite backup; source DB stays untouched until transaction.
                if previous:
                    with connection(self.path.with_name('game.previous.sqlite3')) as backup: db.backup(backup)
                db.execute('BEGIN IMMEDIATE')
                db.executemany('DELETE FROM files WHERE path=?',[(p,) for p in removed]); db.executemany('INSERT OR REPLACE INTO files VALUES (?,?,?,?)',changes)
                for table in ('entities','translations','encounters'): db.execute('DELETE FROM '+table)
                for table,rows,cols in zip(('entities','translations','encounters'),records,(3,5,2)):
                    db.executemany('INSERT INTO '+table+' VALUES ('+','.join('?'*cols)+')',rows)
                db.executemany('INSERT OR REPLACE INTO meta VALUES (?,?)',[('fingerprint',fingerprint),('game_build',build_id),('updated',now()),('normalized',normalized_state),('adapter_version',native.VERSION),('native_report',dump(report)),('catalog_selection',selection_meta),('catalog_sha256',catalog_sha),('catalog_mode','explicit' if normalized else 'native_partial' if records[0] else 'raw')]); db.commit()
                return dict(added=added,modified=modified,removed=len(removed),files=len(paths),fingerprint=fingerprint,normalized=bool(records[0]),changed=True,adapter_records=report['records'],adapter_translations=report['translations'],adapter_sources=len(report['sources']),cache_mode='full_check',index_saved=save_index(current,fingerprint,build_id,selection,catalog_sha))
    def native_report(self):
        with self.connect() as db:
            row=db.execute("SELECT value FROM meta WHERE key='native_report'").fetchone()
            return json.loads(row[0]) if row else {'adapter':native.VERSION,'sources':[],'records':0,'translations':0,'counts':{},'languages':[]}
    def source_preview(self,path,limit=30000):
        if not native.identify(path):return None
        with self.connect() as db:
            row=db.execute('SELECT substr(payload,1,?), length(payload) FROM files WHERE path=?',(limit,str(path))).fetchone()
        if not row:return None
        value,total=row
        if total<=limit:value=json.dumps(json.loads(value),ensure_ascii=False,indent=2)
        return {'text':value[:limit],'truncated':total>limit or len(value)>limit}
    def entries(self,kind):
        with self.connect() as db:
            return [key for key,payload in db.execute('SELECT id,payload FROM entities WHERE kind=? ORDER BY id',(kind,)) if not json.loads(payload).get('superseded_by')]
    def kinds(self):
        with self.connect() as db:
            return sorted(r[0] for r in db.execute('SELECT DISTINCT kind FROM entities'))
    def schema_summary(self):
        # Only structure, no player data or full JSON contents.
        with self.connect() as db:
            result=[]
            for path,payload in db.execute('SELECT path,payload FROM files ORDER BY path'):
                obj=json.loads(payload); example=obj[0] if isinstance(obj,list) and obj else obj
                result.append({'file':path,'type':type(obj).__name__,'count':len(obj) if isinstance(obj,(dict,list)) else None,'keys':list(example)[:40] if isinstance(example,dict) else []})
            return result
    def languages(self):
        with self.connect() as db: return sorted(r[0] for r in db.execute('SELECT DISTINCT language FROM translations'))
    def name(self,kind,id,language,field='name'):
        # Overrides apply only to the same language; no cross-language correction.
        with self.connect() as db, connection(self.user_path) as user:
            for lang in dict.fromkeys((language, 'pt-BR' if language=='pt' else language.split('-')[0], 'en')):
                key=(kind,str(id),field,lang)
                row=user.execute('SELECT value FROM corrections WHERE kind=? AND id=? AND field=? AND language=?',key).fetchone()
                if not row: row=db.execute('SELECT value FROM translations WHERE kind=? AND id=? AND field=? AND language=?',key).fetchone()
                if row: return row[0],lang
        return str(id),'unknown'
    def entity(self,kind,id):
        with self.connect() as db:
            row=db.execute('SELECT payload FROM entities WHERE kind=? AND id=?',(kind,str(id))).fetchone(); return json.loads(row[0]) if row else None
    def enemies(self,map_id):
        with self.connect() as db: return [r[0] for r in db.execute('SELECT enemy_id FROM encounters WHERE map_id=? ORDER BY enemy_id',(str(map_id),))]


def validate_catalog(obj):
    if not isinstance(obj,dict) or obj.get('schema')!=1: raise ValueError('Unsupported catalog schema')
    entities=[]; texts=[]; links=[]; known=set()
    for item in obj.get('entities',[]):
        kind=item['kind']; id=str(item['id']); key=(kind,id)
        if kind not in ('map','enemy','digimon','item','attack') or not id or key in known: raise ValueError('Invalid/duplicate entity')
        known.add(key); payload=item.get('data',{})
        if not isinstance(payload,dict): raise ValueError('Invalid entity data')
        entities.append((kind,id,dump(payload)))
        for field,translations in item.get('translations',{}).items():
            for lang,value in translations.items():
                if not re.fullmatch(r'[a-z]{2,3}(?:-[A-Za-z0-9]{2,8})*',lang) or not isinstance(value,str): raise ValueError('Invalid translation')
                texts.append((kind,id,field,lang,value))
    seen=set()
    for item in obj.get('encounters',[]):
        pair=(str(item['map_id']),str(item['enemy_id']))
        if ('map',pair[0]) not in known or ('enemy',pair[1]) not in known or pair in seen: raise ValueError('Invalid encounter reference')
        seen.add(pair); links.append(pair)
    return entities,texts,links


def translation_report(kind,id,field,displayed,suggested,lang,resolved,game_lang,fingerprint,reason='',app_lang=None,nickname=None):
    return dict(event='translation_error_report',time=now(),nickname=nickname,entity_type=kind,entity_id=str(id),translation_key=field,displayed_text=displayed,suggested_text=suggested,app_language=app_lang or lang,game_language=game_lang,requested_language=lang,resolved_language=resolved,correction_scope=resolved if resolved!='unknown' else lang,database_fingerprint=fingerprint,translation_version=hashlib.sha256(dump([kind,str(id),field,resolved,displayed]).encode()).hexdigest(),reason=reason)
