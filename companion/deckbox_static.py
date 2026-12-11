"""Local installation catalog, independent of process and SQLite readiness."""
import json
from pathlib import Path
from functools import lru_cache
from . import desk_knowledge as dk

def load(data_dir, language):
    root=Path(data_dir).resolve()
    paths=['datos/cartas/cartas.json','datos/cartas/reglas.json','datos/cartas/rivales.json','datos/menu-campo/objetos.json','contenido/campo/objetos-custom.json']
    for code in dict.fromkeys((dk.LANG.get(language,'ENG'),'ENG')):
        paths.append(f'datos/textos/{code}/SITMNAM.json')
    stamps=[]
    for p in paths:
        f=root/p
        try:
            st=f.stat(); stamps.append((p,st.st_mtime_ns,st.st_size))
        except OSError:continue
    return _load(str(root),language,tuple(stamps))

@lru_cache(maxsize=4)
def _load(root,language,stamps):
    sources={}
    for p,_,size in stamps:
        f=(Path(root)/p).resolve()
        if not f.is_relative_to(Path(root)) or size>16*1024**2:continue
        sources[p]=json.loads(f.read_text(encoding='utf-8-sig'))
    if not all(p in sources for p in ('datos/cartas/cartas.json','datos/cartas/reglas.json')):raise ValueError('card_catalog_missing')
    # The projector requires item IDs for booster labels; retain packs even when item text is absent.
    objects=sources.setdefault('datos/menu-campo/objetos.json',{}).setdefault('objetos',[])
    ids={r.get('id') for r in objects if isinstance(r,dict)}
    for pack in sources['datos/cartas/reglas.json'].get('sobres',[]):
        i=pack.get('objeto')
        if type(i) is int and i not in ids:objects.append({'id':i,'nombre':f'Booster {i}'});ids.add(i)
    result=dk.project(sources,language)
    if not result['cards']:raise ValueError('empty_card_catalog')
    return {k:result[k] for k in ('cards','boosters','deck_rules','report')}
