"""RC10: bounded client setup, local field-test annotations and diagnostics.
No automatic classification of unverified fishing/kicking data.
"""
from collections import Counter
from pathlib import Path
import json
import hashlib
import sqlite3
import re
import time

TYPES=('wild','fishing','kicking','special','unknown')


def resolve_client(folder):
    from .core import valid_game, valid_setup_paths, SetupError
    if not str(folder).strip(): raise SetupError('client_folder_invalid')
    selected=Path(folder).resolve()
    if not selected.is_dir() or selected==Path(selected.anchor):raise SetupError('client_folder_invalid')
    def data(root):return any((root/d).is_dir() for d in ('datos','contenido'))
    # The observed layout is root/cliente + root/datos + root/contenido.
    # No recursive disk search, no silent choice between multiple clients.
    roots=[selected]
    if selected.name.casefold()=='cliente' and data(selected.parent):roots.append(selected.parent)
    found=set()
    for root in roots:
        if root==Path(root.anchor) or not data(root):continue
        for exe in (root,root/'cliente'):
            if exe.is_symlink() or exe.resolve().parent not in (root,root.parent):continue
            if valid_game(exe) and valid_setup_paths(str(exe),str(root)):
                found.add((str(exe.resolve()),str(root)))
    if len(found)!=1:raise SetupError('client_folder_ambiguous' if found else 'client_folder_invalid')
    return next(iter(found))


def cached_start_allowed(db,game,root):
    """Only a matching, intact prior index may permit early Reader startup.
    The Reader still hashes the binary and validates every live binding.
    The usual full inventory check runs independently, and changed data restarts it.
    """
    from .core import load_json, installation_identity, INDEX_SCHEMA, FULL_CHECK_SECONDS, stamp, native, dump, valid_setup_paths, catalog_source, catalog_index_matches, catalog_inputs_match
    from .live import build_files
    try:
        if not valid_setup_paths(str(game),str(root)):return False
        index=load_json(db.index_path);info=db.info()
        if not 0<=time.time()-index['full_check_epoch']<FULL_CHECK_SECONDS:return False
        if not (index['schema']==INDEX_SCHEMA and index['installation']==installation_identity(game,root)
                and index['adapter']==native.VERSION and info['adapter_version']==native.VERSION
                and info['fingerprint']==index['fingerprint'] and info['game_build']==index['game_build']
                and info['files']>0 and info['entities']>0 and catalog_index_matches(index,info)):return False
        root=Path(root).resolve()
        inputs=[root/p for p in catalog_source.MANIFESTS]
        inputs.extend((root/'datos/contenido-servidor').glob('contenido-v*.json'))
        catalog_paths={'root/'+rel:p for p in inputs
                       if catalog_source.relevant(rel:=p.relative_to(root).as_posix())
                       and p.is_file() and not p.is_symlink() and p.resolve().is_relative_to(root)}
        catalog_stamps={name:list(stamp(p)) for name,p in catalog_paths.items()}
        indexed_stamps={p:row['stamp'] for p,row in index['files'].items()
                        if catalog_source.relevant(p.removeprefix('root/'))}
        if catalog_stamps!=indexed_stamps or not catalog_inputs_match(index,catalog_paths):return False
        files={p.relative_to(game).as_posix():list(stamp(p)) for p in build_files(game)}
        if not files or files!=index['build_files']:return False
        with db.connect() as conn:previous=dict(conn.execute('SELECT path,sha FROM files'))
        return (len(previous)==info['files'] and set(index['files'])==set(previous)
                and all(index['files'][n]['sha256']==v for n,v in previous.items())
                and hashlib.sha256(dump(previous).encode()).hexdigest()==info['fingerprint'])
    except (OSError,ValueError,TypeError,KeyError,AttributeError,sqlite3.Error):return False


def initialize(conn):
    conn.execute('''CREATE TABLE IF NOT EXISTS encounter_annotations_v1 (
        build TEXT NOT NULL,stage TEXT NOT NULL,species INTEGER NOT NULL,name TEXT NOT NULL,
        level INTEGER NOT NULL,kind TEXT NOT NULL,PRIMARY KEY(build,stage,species,name,level,kind))''')
    conn.execute('''CREATE TABLE IF NOT EXISTS map_names_v1 (
        build TEXT NOT NULL,stage TEXT NOT NULL,language TEXT NOT NULL,name TEXT NOT NULL,
        PRIMARY KEY(build,stage,language))''')


def annotate(db,key,kind):
    from .core import connection
    if key is None or kind not in TYPES or db.info().get('game_build')!=key[0]:return False
    with connection(db.user_path) as c:
        return c.execute('INSERT OR IGNORE INTO encounter_annotations_v1 VALUES (?,?,?,?,?,?)',(*key,kind)).rowcount==1


def annotations(db,build,stage=None):
    from .core import connection
    sql='SELECT stage,species,name,level,kind FROM encounter_annotations_v1 WHERE build=?';args=[build]
    if stage is not None:sql+=' AND stage=?';args.append(stage)
    with connection(db.user_path) as c:
        return [dict(stage=s,species_id=sp,name=n,level=l,encounter_type=k,evidence='user_annotation') for s,sp,n,l,k in c.execute(sql+' ORDER BY stage,kind,name,species,level LIMIT 5000',args)]


def set_map_name(db,build,stage,lang,name):
    from .core import connection
    if db.info().get('game_build')!=build or not build or not re.fullmatch(r'0x[0-9a-f]{1,6}',stage or ''):return False
    if not isinstance(name,str) or len(name.strip())>100 or (name and not name.isprintable()):return False
    with connection(db.user_path) as c:
        if name.strip():c.execute('INSERT OR REPLACE INTO map_names_v1 VALUES (?,?,?,?)',(build,stage,lang,name.strip()))
        else:c.execute('DELETE FROM map_names_v1 WHERE build=? AND stage=? AND language=?',(build,stage,lang))
    return True


def map_names(db,build,stage=None):
    from .core import connection
    sql='SELECT stage,language,name FROM map_names_v1 WHERE build=?';args=[build]
    if stage is not None:sql+=' AND stage=?';args.append(stage)
    with connection(db.user_path) as c:
        return [dict(stage=s,language=l,name=n,evidence='user_annotation') for s,l,n in c.execute(sql+' ORDER BY stage,language LIMIT 5000',args)]


def summary(package,session_id,metrics):
    """Only retained logs of this session; no identifiers or raw payloads copied."""
    events=Counter();reasons=Counter();searches=Counter();markers=Counter();durations=[];bad=0;count=0
    for path,content in package.items():
        if not path.startswith('logs/'):continue
        for line in content.splitlines():
            try:r=json.loads(line)
            except ValueError:bad+=1;continue
            if not isinstance(r,dict) or r.get('session_id')!=session_id:continue
            count+=1;events[str(r.get('event','unknown'))]+=1
            if r.get('event')=='reader_state':
                for field in ('reason','battle_reason'):
                    if isinstance(r.get(field),str):reasons[field+':'+r[field]]+=1
                if isinstance(r.get('battle_discovery_source'),str):searches[r['battle_discovery_source']]+=1
                d=r.get('battle_hint_to_candidate_seconds')
                if type(d) in (float,int) and 0<=d<=86400:durations.append(round(d,3))
            if r.get('event')=='encounter_test_marker':markers[str(r.get('encounter_type','unknown'))]+=1
    return dict(schema=1,scope='retained_current_session_events_not_unique_battles',event_count=count,malformed_lines=bad,events=dict(events),reader_reasons=dict(reasons),discovery_source_messages=dict(searches),hint_to_candidate_seconds_samples=sorted(set(durations)),test_markers=dict(markers),startup=dict(metrics))


def source_evidence(db):
    """Export bounded structural evidence for the next data mapping pass.
    Only selected game tables; identifier tokens, not arbitrary strings or text.
    """
    from .native import shape
    tables=[];maps=[]
    safe_id=re.compile(r'[A-Za-z0-9_./-]{1,120}')
    def token(v):
        if type(v) is int:return v if 0<=v<=0xffffffff else None
        if isinstance(v,str) and safe_id.fullmatch(v) and not v.startswith(('/', '.')) and '..' not in v.split('/'):
            return v
        return None
    with db.connect() as c:
        for path,payload in c.execute("SELECT path,payload FROM files WHERE path LIKE '%/datos/campo.json' OR path LIKE '%/contenido/campo/carteles.json' OR path LIKE '%/contenido/campo/carteles-propios.json' OR path LIKE '%/datos/mapas/%/mapa.json' ORDER BY path"):
            obj=json.loads(payload)
            if not isinstance(obj,dict):continue
            if path.endswith('/datos/campo.json'):
                tables.append(dict(file=path,fields={k:shape(obj[k]) for k in ('pesca','pesca_filas','arboles') if k in obj}))
            elif '/contenido/campo/' in path:
                tables.append(dict(file=path,fields={k:shape(obj[k]) for k in ('stages','textos') if k in obj}))
            elif len(maps)<1000:
                stage=path.split('/')[-2]
                if re.fullmatch(r'0x[0-9a-fA-F]{1,6}',stage):maps.append(dict(stage=stage,declared_id=token(obj.get('id')),text_reference=token(obj.get('textos'))))
    return dict(schema=1,meaning='unverified_source_structure_not_encounter_links',tables=tables,map_identifiers=maps)
