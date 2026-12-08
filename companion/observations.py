"""Local, build-scoped observations of already validated enemy/map samples.
Not spawn tables, encounter counts, probabilities or encounter-type evidence.
Only public game entity attributes; no account or team data and no process pointers.
"""
import re
from datetime import datetime, timezone

SCHEMA='observed_encounters_v1'

def initialize(conn):
    conn.execute('''CREATE TABLE IF NOT EXISTS observed_encounters_v1 (
        build TEXT NOT NULL, stage TEXT NOT NULL, species INTEGER NOT NULL,
        name TEXT NOT NULL, level INTEGER NOT NULL, first_seen TEXT NOT NULL,
        PRIMARY KEY(build,stage,species,name,level))''')

def sample_key(snapshot):
    if snapshot.get('state')!='live_candidate' or snapshot.get('validation')!='campo_root_crosscheck' or snapshot.get('battle_state')!='candidate':return None
    if snapshot.get('battle_reason')!='structural_candidate' or snapshot.get('observation_map_valid') is False:return None
    build=snapshot.get('build');stage=snapshot.get('map_id');enemy=snapshot.get('battle_enemy')
    if not isinstance(build,str) or not re.fullmatch(r'[0-9a-f]{64}',build):return None
    if not isinstance(stage,str) or not re.fullmatch(r'0x[0-9a-f]{1,6}',stage):return None
    if not isinstance(enemy,dict):return None
    species=enemy.get('species');level=enemy.get('level');name=enemy.get('name')
    if type(species) is not int or not 0<=species<=2147483647 or type(level) is not int or not 1<=level<=999:return None
    if not isinstance(name,str) or not name.strip() or len(name)>80 or not name.isprintable():return None
    return build,hex(int(stage,16)),species,name.strip(),level

def insert(conn,key):
    return conn.execute('INSERT OR IGNORE INTO observed_encounters_v1 VALUES (?,?,?,?,?,?)',(*key,datetime.now(timezone.utc).isoformat())).rowcount==1

def rows(conn,build,stage=None,limit=500):
    sql='SELECT stage,species,name,level FROM observed_encounters_v1 WHERE build=?';args=[build]
    if stage is not None:sql+=' AND stage=?';args.append(stage)
    sql+=' ORDER BY stage,name,species,level LIMIT ?';args.append(limit)
    return [dict(stage=s,species_id=sp,name=n,level=l,encounter_type='unknown',evidence='live_map_and_enemy_candidate') for s,sp,n,l in conn.execute(sql,args)]


def combined_rows(conn, build, stage=None):
    """Merge evidence at read time. Shared seed never masquerades as local play."""
    from .encounter_seed import SEED
    merged = {}
    def add(s, species, name, level, source):
        key = (s, species, name, level)
        row = merged.setdefault(key, dict(stage=s, species_id=species, name=name,
            level=level, encounter_type='unknown', evidence='live_map_and_enemy_candidate', sources=[]))
        if source not in row['sources']: row['sources'].append(source)
    for s, sp, n, l in SEED.get(build, ()):
        if stage is None or s == stage: add(s, sp, n, l, 'shared')
    sql = 'SELECT stage,species,name,level FROM observed_encounters_v1 WHERE build=?'
    args = [build]
    if stage is not None:
        sql += ' AND stage=?'; args.append(stage)
    for s, sp, n, l in conn.execute(sql, args): add(s, sp, n, l, 'local')
    return sorted(merged.values(), key=lambda r: (r['stage'], r['name'].casefold(), r['species_id'], r['level']))


def level_groups(records):
    """Keep exact levels and separate species, even if names coincide."""
    groups = {}
    for r in records:
        key = (r['stage'], r['species_id'])
        g = groups.setdefault(key, dict(stage=r['stage'], species_id=r['species_id'], names=set(), levels=set(), sources=set()))
        g['names'].add(r['name']); g['levels'].add(r['level']); g['sources'].update(r.get('sources', []))
    result = []
    for g in groups.values():
        g = {**g, 'names': sorted(g['names']), 'levels': sorted(g['levels']), 'sources': sorted(g['sources'])}
        g.update(name=g['names'][0], min_level=min(g['levels']), max_level=max(g['levels']))
        result.append(g)
    return sorted(result, key=lambda g: (g['stage'], g['name'].casefold(), g['species_id']))
