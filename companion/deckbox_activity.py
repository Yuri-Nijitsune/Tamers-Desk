"""Local card activity journal; no process access or inferred starting stock."""
import re, sqlite3, hashlib, json
from pathlib import Path
BUY=re.compile(r'^\[cartas\] tienda online: compró la carta (\d+); quedan (\d+) bits$')
PACK=re.compile(r'^\[cartas\] tienda online: abrió el sobre (\d+): (.+)$')
SHOP=re.compile(r'^\[cartas\] tienda (\d+) en (0x[0-9A-Fa-f]+): (.+)$')
def parse(line):
    m=BUY.fullmatch(line)
    if m and 1<=int(m[1])<=316:return dict(kind='buy',card=int(m[1]),bits=int(m[2]))
    m=PACK.fullmatch(line)
    if m:
        rows=[]
        for token in m[2].split(','):
            t=re.fullmatch(r'\s*(\d+)(\(9\))?\s*',token)
            if not t or not 1<=int(t[1])<=316:return None
            rows.append(dict(card=int(t[1]),limit_marker=bool(t[2])))
        return dict(kind='booster',booster=int(m[1]),draws=rows)
    m=SHOP.fullmatch(line)
    if m:
        try:ids=[int(x.strip()) for x in m[3].split(',')]
        except ValueError:return None
        if all(1<=x<=316 for x in ids):return dict(kind='shop',shop=int(m[1]),stage=m[2],cards=ids)

def ingest(db,path,scope):
    # Full current log, bounded; session fingerprint and byte offset deduplicate repeated purchases.
    path=Path(path)
    if not path.exists():return {'status':'waiting'}
    with path.open('rb') as f:
        import os
        st=os.fstat(f.fileno()); data=f.read(16*1024*1024+1)
    if len(data)>16*1024*1024:return {'status':'log_too_large'}
    lines=data.splitlines(keepends=True); session=hashlib.sha256(str((st.st_dev,st.st_ino,getattr(st,'st_birthtime',0))).encode()+b'\0'+b''.join(lines[:1])).hexdigest()
    with sqlite3.connect(db,timeout=.1) as c:
        c.execute('CREATE TABLE IF NOT EXISTS card_events(scope TEXT, session TEXT, offset INTEGER, digest TEXT, payload TEXT, PRIMARY KEY(scope,session,offset,digest))')
        offset=0; character=None
        for raw in lines:
            if not raw.endswith(b'\n'):break
            line=raw.decode('utf-8-sig',errors='replace').strip()
            if line.startswith('[online] jugando con '):character=line[len('[online] jugando con '):].strip()
            elif line.startswith('[titulo] pantalla de título'):character=None
            event=parse(line)
            if event:
                event['character_report']=character
                c.execute('INSERT OR IGNORE INTO card_events VALUES(?,?,?,?,?)',(scope,session,offset,hashlib.sha256(raw).hexdigest(),json.dumps(event,ensure_ascii=False)))
            offset+=len(raw)
        rows=[json.loads(r[0]) for r in c.execute('SELECT payload FROM card_events WHERE scope=? ORDER BY rowid',(scope,))]
    return dict(status='observed',events=len(rows),purchases=sum(r['kind']=='buy' for r in rows),boosters=sum(r['kind']=='booster' for r in rows),recent=rows[-100:],collection_status='unknown',collection_cap=9)
