"""Opt-in Digi-API portrait importer. Never called by the live reader.
Only public catalogue/image URLs are requested. Exact identities are conservative;
Digi-API numeric IDs are NOT game species IDs. Local manifest survives index rebuilds.
"""
from . import VERSION
import hashlib
import io
import json
import os
import tempfile
import threading
import unicodedata
from collections import defaultdict
from pathlib import Path
from urllib.parse import urlsplit
from urllib.request import Request, build_opener, HTTPRedirectHandler
from urllib.error import HTTPError, URLError
from .core import atomic_json

API='https://digi-api.com/api/v1/digimon'
HOSTS={'digi-api.com','www.digi-api.com'}
MAX_BYTES=8*1024**2
MAX_PAGES=100
PAGE_SIZE=100
MAX_IMAGES=600


def allowed(url):
    try:
        u=urlsplit(url)
        return u.scheme=='https' and u.hostname in HOSTS and u.username is None and u.password is None and u.port in (None,443)
    except (ValueError,TypeError):return False

class SafeRedirect(HTTPRedirectHandler):
    def redirect_request(self,req,fp,code,msg,headers,newurl):
        if not allowed(newurl):raise ValueError('external_redirect')
        return super().redirect_request(req,fp,code,msg,headers,newurl)


def fetch(url,limit):
    if not allowed(url):raise ValueError('untrusted_url')
    req=Request(url,headers={'User-Agent':f'TamersDesk/{VERSION} (optional portrait import)','Accept':'application/json,image/*'})
    with build_opener(SafeRedirect()).open(req,timeout=12) as response:
        if not allowed(response.geturl()):raise ValueError('untrusted_url')
        data=response.read(limit+1)
    if len(data)>limit:raise ValueError('response_too_large')
    return data


def name_key(name):
    # Case and whitespace only. Retain all variant qualifiers and punctuation.
    return ' '.join(unicodedata.normalize('NFC',name).casefold().split()) if isinstance(name,str) else ''


def catalogue(stop, get=fetch):
    rows=defaultdict(dict); seen=set();expected_pages=None
    for page in range(MAX_PAGES):
        if stop.is_set():return None
        data=json.loads(get(f'{API}?page={page}&pageSize={PAGE_SIZE}',MAX_BYTES))
        if not isinstance(data,dict):raise ValueError('catalogue_schema')
        content=data.get('content'); pageable=data.get('pageable')
        if not isinstance(content,list) or not isinstance(pageable,dict):raise ValueError('catalogue_schema')
        total=pageable.get('totalPages')
        if type(total) is not int or not 1<=total<=MAX_PAGES or page>=total:raise ValueError('catalogue_pagination')
        if expected_pages is not None and expected_pages!=total:raise ValueError('catalogue_changed')
        expected_pages=total
        for row in content:
            if not isinstance(row,dict):raise ValueError('catalogue_entry')
            id=row.get('id');name=row.get('name');image=row.get('image')
            if type(id) is not int or id<=0 or not name_key(name):raise ValueError('catalogue_entry')
            if id in seen:raise ValueError('catalogue_duplicate_id')
            seen.add(id);rows[name_key(name)][id]={'id':id,'name':name,'url':image if isinstance(image,str) and allowed(image) else None}
        if page+1==total:return rows
        if not content:raise ValueError('catalogue_empty_page')
        if stop.wait(.15):return None
    raise ValueError('catalogue_page_limit')


def targets(db,index):
    """Use explicit names/translation rows of the SAME entity as aliases.
    If multiple entities claim a name, only use a result if all agree.
    """
    names=defaultdict(set)
    with db.connect() as c:
        for kind,id,payload in c.execute("SELECT kind,id,payload FROM entities WHERE kind IN ('digimon','enemy')"):
            row=json.loads(payload);raw=row.get('raw',{})
            if row.get('superseded_by') or not isinstance(raw,dict):continue
            names[kind,id].update(x.strip().casefold() for x in (raw.get('nombre'),raw.get('name'),row.get('enemy_details',{}).get('source_name')) if isinstance(x,str) and x.strip())
        for kind,id,name in c.execute("SELECT kind,id,value FROM translations WHERE field='name' AND kind IN ('digimon','enemy')"):
            if (kind,id) in names and isinstance(name,str) and name.strip():names[kind,id].add(name.strip().casefold())
    return {key:tuple(sorted(values)) for key,values in names.items() if values}


def match_report(index, aliases, api):
    # Never resolve conflicting aliases or ambiguous local model identities by guessing.
    proposals=defaultdict(list)
    for (kind,_), names in aliases.items():
        hits={id:row for name in names for id,row in api.get(name_key(name),{}).items()}
        for name in names:
            if (kind,name) in index:proposals[kind,name].append(hits)
    matches={};counts=defaultdict(int);examples=defaultdict(list)
    for key,entry in sorted(index.items()):
        groups=proposals.get(key,[])
        ids={id:row for group in groups for id,row in group.items()}
        if entry is None:reason='local_identity_ambiguous'
        elif not groups:reason='local_alias_missing'
        elif not ids:reason='no_catalogue_name_match'
        elif len(ids)!=1 or any(len(group)!=1 for group in groups):reason='conflicting_or_ambiguous_match'
        elif not next(iter(ids.values()))['url']:reason='image_url_missing_or_unapproved'
        else:
            matches[key]=next(iter(ids.values()));continue
        counts[reason]+=1
        if len(examples[reason])<40:examples[reason].append({'kind':key[0],'name':key[1]})
    return matches,dict(counts),dict(examples)


def match(index, aliases, api):
    return match_report(index,aliases,api)[0]


def filename(row):
    digest=hashlib.sha256((row['name']+'\0'+row['url']).encode()).hexdigest()[:20]
    return f"{row['id']}-{digest}.png"


def manifest(home):
    path=Path(home)/'digi_api_manifest.json'
    try:
        if path.stat().st_size>4*1024**2:return {}
        doc=json.loads(path.read_text(encoding='utf-8'))
        if doc.get('schema')!=1 or not isinstance(doc.get('portraits'),list):return {}
        out={}
        for r in doc['portraits']:
            if (r.get('kind') in ('digimon','enemy') and isinstance(r.get('identity'),str) and isinstance(r.get('entry'),list)
                and type(r.get('id')) is int and r['id']>0 and isinstance(r.get('name'),str) and allowed(r.get('url',''))
                and r.get('file')==filename(r)):
                out[r['kind'],r['identity']]=r
        return out
    except (OSError,ValueError,TypeError,AttributeError,KeyError):return {}


def portrait_path(home,row):
    if not row:return None
    base=(Path(home)/'digi_api_images').resolve();p=base/row['file']
    return p if p.is_file() and not p.is_symlink() and p.resolve().parent==base else None


def save_png(home,row,data):
    from PIL import Image
    base=Path(home)/'digi_api_images';base.mkdir(parents=True,exist_ok=True)
    try:im=Image.open(io.BytesIO(data))
    except Image.DecompressionBombError as e:raise ValueError('image_dimensions') from e
    with im:
        if not (0<im.width<=4096 and 0<im.height<=4096 and im.width*im.height<=8_000_000):raise ValueError('image_dimensions')
        image=im.convert('RGBA');image.thumbnail((256,256),Image.Resampling.LANCZOS)
        canvas=Image.new('RGBA',(256,256));canvas.paste(image,((256-image.width)//2,(256-image.height)//2))
    fd,tmp=tempfile.mkstemp(suffix='.png',dir=base);os.close(fd)
    try:
        canvas.save(tmp,format='PNG');os.replace(tmp,base/filename(row))
    finally:
        if os.path.exists(tmp):os.unlink(tmp)


def valid_png(path):
    if not path:return False
    try:from PIL import Image
    except ImportError:return False
    try:
        if path.stat().st_size>MAX_BYTES:return False
        with Image.open(path) as im:
            if im.format!='PNG' or im.size!=(256,256):return False
            im.verify()
        return True
    except (OSError,ValueError,SyntaxError,Image.DecompressionBombError):return False


def import_portraits(home,index,aliases,stop=None,progress=lambda **kw:None,get=fetch):
    home=Path(home);stop=stop or threading.Event();stats=dict(downloaded=0,reused=0,failed=0,matched=0,unmatched=0,cancelled=False)
    progress(phase='catalogue',**stats)
    api=catalogue(stop,get)
    if api is None:stats['cancelled']=True;return stats
    matched,counts,examples=match_report(index,aliases,api);stats['matched']=len(matched);stats['unmatched']=len(index)-len(matched)
    stats['unmatched_reasons']=counts;stats['unmatched_examples']=examples
    groups=defaultdict(list)
    for key,row in matched.items():groups[row['id']].append((key,row))
    existing=manifest(home)
    if (home/'digi_api_manifest.json').exists() and not existing:
        # Do not destroy an unreadable or foreign manifest.
        doc=json.loads((home/'digi_api_manifest.json').read_text(encoding='utf-8'))
        if doc!={'schema':1,'portraits':[]}:raise ValueError('invalid_local_manifest')
    # Revoke stale or ambiguous mappings for this catalogue, not files or other installs.
    for key in index:
        if key in existing and (key not in matched or existing[key].get('id')!=matched[key]['id'] or existing[key].get('url')!=matched[key]['url']):existing.pop(key)
    atomic_json(home/'digi_api_manifest.json',{'schema':1,'portraits':list(existing.values())})
    for n,items in enumerate(sorted(groups.values(),key=lambda g:g[0][1]['id'])):
        if stop.is_set():stats['cancelled']=True;break
        if n>=MAX_IMAGES:break
        row=items[0][1];record={**row,'file':filename(row)}
        try:
            if valid_png(portrait_path(home,record)):stats['reused']+=1
            else:
                save_png(home,row,get(row['url'],MAX_BYTES));stats['downloaded']+=1
            for key,_ in items:
                existing[key]={**record,'kind':key[0],'identity':key[1],'entry':list(index[key])}
            atomic_json(home/'digi_api_manifest.json',{'schema':1,'portraits':list(existing.values())})
        except HTTPError as e:
            stats['failed']+=1
            if e.code in (403,429,503):stats['interrupted']='http_'+str(e.code);break
        except URLError:
            stats['failed']+=1;stats['interrupted']='network';break
        except (OSError,ValueError,ImportError,SyntaxError):stats['failed']+=1
        progress(phase='images',processed=n+1,total=min(MAX_IMAGES,len(groups)),**stats)
        if stop.wait(.15):stats['cancelled']=True;break
    try:atomic_json(home/'digi_api_import_report.json',{'schema':1,**stats})
    except OSError:pass
    return stats
