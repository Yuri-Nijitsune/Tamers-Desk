"""Experimental Windows read-only map reader. No injection or input.
Layout adapted from uploaded DW2003_AI Game State Reader and Actor Tracker.
Validate saved map against CampoRaiz; RC15 samples display-only player coordinates. Never log
addresses, raw memory, user strings, or player attributes.
"""
import ctypes as C
from ctypes import wintypes as W
import hashlib
import json
import os
import re
import struct
import threading
import time
from pathlib import Path
from . import process_discovery, reader_build

PROFILE='estado-partida-campo-anchor-2'
PAGE=4096
ROOT_GRACE=5.0
MAX_SKIPPED=256*1024**2
MAX_SCAN=12*1024**3
CHUNK=2*1024**2
MAX_MATCHES=8192
MAX_CLASSES=32
STAGE_RE=re.compile(r'0x[0-9a-f]{1,6}',re.I)

class ReaderError(Exception): pass
class Cancelled(ReaderError): pass

def stage_id(value):
    if not isinstance(value,str) or not STAGE_RE.fullmatch(value): return None
    return hex(int(value,16))

def build_files(game):
    return [p for p in (game/'PranexWorld-DW3.exe',game/'PranexWorld DW3.exe',game/'GameAssembly.dll',game/'PranexWorld-DW3_Data'/'il2cpp_data'/'Metadata'/'global-metadata.dat') if p.is_file()]

def stamps(game):
    return tuple((str(p),p.stat().st_size,p.stat().st_mtime_ns) for p in build_files(game))

def build_fingerprint(game):
    build, before, _ = inspect_build(game)
    return build,before

def inspect_build(game):
    before=stamps(game); h=hashlib.sha256()
    binaries={}
    for p in build_files(game):
        h.update(p.name.encode())
        binary=hashlib.sha256() if p.name in ('GameAssembly.dll','global-metadata.dat') else None
        with p.open('rb') as f:
            for index,block in enumerate(iter(lambda:f.read(1024**2),b'')):
                h.update(block)
                if binary is not None:binary.update(block)
                if index==0 and p.name=='global-metadata.dat' and block.startswith(b'\xaf\x1b\xb1\xfa') and len(block)>=8:
                    binaries['metadata_version']=struct.unpack_from('<I',block,4)[0]
        if binary is not None:binaries[p.name]=binary.hexdigest()
    if before!=stamps(game): raise ReaderError('build_changed_during_hash')
    return h.hexdigest(),before,binaries

class WindowsMemory:
    def __init__(self,pid,game):
        if os.name!='nt' or C.sizeof(C.c_void_p)!=8: raise ReaderError('windows_x64_required')
        self.pid=pid
        self.k=C.WinDLL('kernel32',use_last_error=True)
        k=self.k
        k.OpenProcess.argtypes=[W.DWORD,W.BOOL,W.DWORD]; k.OpenProcess.restype=W.HANDLE
        k.CloseHandle.argtypes=[W.HANDLE];k.CloseHandle.restype=W.BOOL
        k.ReadProcessMemory.argtypes=[W.HANDLE,C.c_void_p,C.c_void_p,C.c_size_t,C.POINTER(C.c_size_t)];k.ReadProcessMemory.restype=W.BOOL
        k.QueryFullProcessImageNameW.argtypes=[W.HANDLE,W.DWORD,W.LPWSTR,C.POINTER(W.DWORD)];k.QueryFullProcessImageNameW.restype=W.BOOL
        k.GetExitCodeProcess.argtypes=[W.HANDLE,C.POINTER(W.DWORD)];k.GetExitCodeProcess.restype=W.BOOL
        # Query + read only; never request write, operation, or thread rights.
        self.handle=k.OpenProcess(0x0400|0x0010,False,pid)
        if not self.handle: raise ReaderError('read_access_denied')
        try:
            buf=C.create_unicode_buffer(32768); n=W.DWORD(len(buf))
            if not k.QueryFullProcessImageNameW(self.handle,0,buf,C.byref(n)): raise ReaderError('image_path_unavailable')
            p=Path(buf.value)
            if not process_discovery.installation_match(p,game): raise ReaderError('configured_game_path_mismatch')
            if hasattr(k,'IsWow64Process2'):
                k.IsWow64Process2.argtypes=[W.HANDLE,C.POINTER(W.USHORT),C.POINTER(W.USHORT)];k.IsWow64Process2.restype=W.BOOL
                pm=W.USHORT();nm=W.USHORT()
                if not k.IsWow64Process2(self.handle,C.byref(pm),C.byref(nm)) or pm.value!=0 or nm.value!=0x8664: raise ReaderError('game_x64_required')
        except BaseException:
            self.close();raise
    def close(self):
        if self.handle:self.k.CloseHandle(self.handle);self.handle=None
    def alive(self):
        code=W.DWORD();return bool(self.handle and self.k.GetExitCodeProcess(self.handle,C.byref(code)) and code.value==259)
    def process_token(self):
        # Creation FILETIME distinguishes recycled PIDs and survives app restarts.
        return process_discovery.creation_time(self.k,self.handle) if self.alive() else None
    def read(self,addr,n):
        if not self.handle or not 0x10000<=addr<0x800000000000 or n<=0 or n>CHUNK:return b''
        buf=C.create_string_buffer(n); got=C.c_size_t()
        ok=self.k.ReadProcessMemory(self.handle,C.c_void_p(addr),buf,n,C.byref(got))
        return buf.raw if ok and got.value==n else b''
    def query_region(self,addr,writable=False):
        class MBI(C.Structure):
            _fields_=[('base',C.c_void_p),('alloc',C.c_void_p),('alloc_protect',W.DWORD),('partition',W.WORD),('size',C.c_size_t),('state',W.DWORD),('protect',W.DWORD),('type',W.DWORD)]
        query=self.k.VirtualQueryEx;query.argtypes=[W.HANDLE,C.c_void_p,C.POINTER(MBI),C.c_size_t];query.restype=C.c_size_t
        mbi=MBI()
        if not query(self.handle,C.c_void_p(addr),C.byref(mbi),C.sizeof(mbi)):return None
        base=mbi.base or 0;size=mbi.size;p=mbi.protect&0xff
        readable=mbi.state==0x1000 and not mbi.protect&0x100 and p in ((4,8,0x40,0x80) if writable else (2,4,8,0x20,0x40,0x80))
        return base,size,bool(readable)
    def regions(self,writable=False):
        addr=0
        while addr<0x800000000000:
            info=self.query_region(addr,writable)
            if info is None:break
            base,size,readable=info
            if not size or base+size<=addr:break
            if readable:yield base,size
            addr=base+size

    def module_range(self):
        # Toolhelp snapshot of modules of this exact process, read-only.
        class MODULEENTRY32W(C.Structure):
            _fields_=[('dwSize',W.DWORD),('th32ModuleID',W.DWORD),('th32ProcessID',W.DWORD),('GlblcntUsage',W.DWORD),('ProccntUsage',W.DWORD),('modBaseAddr',C.c_void_p),('modBaseSize',W.DWORD),('hModule',W.HMODULE),('szModule',W.WCHAR*256),('szExePath',W.WCHAR*260)]
        k=self.k; snap=k.CreateToolhelp32Snapshot;snap.argtypes=[W.DWORD,W.DWORD];snap.restype=W.HANDLE
        first=k.Module32FirstW;next_=k.Module32NextW
        for f in (first,next_):f.argtypes=[W.HANDLE,C.POINTER(MODULEENTRY32W)];f.restype=W.BOOL
        h=snap(0x8|0x10,self.pid)
        if not h or h==C.c_void_p(-1).value:return None
        try:
            entry=MODULEENTRY32W();entry.dwSize=C.sizeof(entry);ok=first(h,C.byref(entry))
            while ok:
                if entry.szModule.casefold()=='gameassembly.dll' and entry.modBaseAddr and 0<entry.modBaseSize<=512*1024**2:
                    return int(entry.modBaseAddr),int(entry.modBaseSize)
                ok=next_(h,C.byref(entry))
        finally:k.CloseHandle(h)
        return None


def u64(mem,addr):
    data=mem.read(addr,8);return struct.unpack('<Q',data)[0] if len(data)==8 else 0

def cstr(mem,addr,expected):
    return mem.read(addr,len(expected)+1)==expected+b'\0'

def class_named(mem,addr,name,namespace=None):
    layout=reader_build.for_memory(mem).map_layout
    if not layout or not addr or addr%8:return False
    p=u64(mem,addr+layout.class_name); ns=u64(mem,addr+layout.class_namespace)
    return cstr(mem,p,name) and (namespace is None or cstr(mem,ns,namespace))

def i32(mem,addr):
    data=mem.read(addr,4);return struct.unpack('<i',data)[0] if len(data)==4 else None

def persistent_class(mem,klass):
    # game_state_reader.py class_valid(): three IL2CPP self references.
    layout=reader_build.for_memory(mem).map_layout
    return bool(layout and class_named(mem,klass,*layout.save_type) and all(u64(mem,klass+off)==klass for off in layout.class_self))

def field_class(mem,klass):
    layout=reader_build.for_memory(mem).map_layout
    return bool(layout and class_named(mem,klass,*layout.field_type))

def persistent_valid(mem,base,klass):
    # BIT is only a plausibility check, never displayed or exported.
    layout=reader_build.for_memory(mem).map_layout
    if not layout:return False
    bits=i32(mem,base+layout.save_bits)
    return u64(mem,base)==klass and persistent_class(mem,klass) and bits is not None and bits>=0

def managed_string(mem,obj,maxlen=32):
    layout=reader_build.for_memory(mem).map_layout
    if not layout or not obj or obj%8 or not class_named(mem,u64(mem,obj),b'String',b'System'):return None
    n=i32(mem,obj+layout.string_length)
    if n is None or not 1<=n<=maxlen:return None
    data=mem.read(obj+layout.string_data,n*2)
    if len(data)!=n*2 or i32(mem,obj+layout.string_length)!=n:return None
    try:return data.decode('utf-16-le','strict')
    except UnicodeError:return None

def read_stage(mem,root,klass,known):
    if not persistent_valid(mem,root,klass):return None
    layout=reader_build.for_memory(mem).map_layout
    mp=u64(mem,root+layout.save_position)
    if not mp or mp%8 or not class_named(mem,u64(mem,mp),*layout.saved_position_type):return None
    obj=u64(mem,mp+layout.position_stage);value=stage_id(managed_string(mem,obj,8))
    if value not in known:return None
    if u64(mem,root)!=klass or u64(mem,root+layout.save_position)!=mp or u64(mem,mp+layout.position_stage)!=obj or stage_id(managed_string(mem,obj,8))!=value:return None
    return value

def field_root_valid(mem,field_root,base):
    layout=reader_build.for_memory(mem).map_layout
    return bool(layout and u64(mem,field_root+layout.field_save)==base and field_class(mem,u64(mem,field_root)))

def display_hold(mem,root,known,stage,confirmed_at,battle_at,now):
    """Display-only reward grace; never a new active binding or observation."""
    if stage and 0<=now-confirmed_at<3 and 0<=now-battle_at<6 and persistent_valid(mem,*root) and read_stage(mem,*root,known) in (None,stage):
        return {'display_map_id':stage,'display_map_stale':True}
    return {}


def active_matches(mem,base,klass,field_roots,known):
    # Same cross references as source snapshot(), but no X/Z/Dir or map dimensions.
    stage=read_stage(mem,base,klass,known)
    if stage is None:return []
    layout=reader_build.for_memory(mem).map_layout
    matches=[]
    for r in set(field_roots):
        if not field_root_valid(mem,r,base):continue
        mid=u64(mem,r+layout.field_stage);map_obj=u64(mem,r+layout.field_map);actor=u64(mem,r+layout.field_actor)
        if stage_id(managed_string(mem,mid,8))!=stage:continue
        if not class_named(mem,u64(mem,map_obj),*layout.map_type):continue
        if not class_named(mem,u64(mem,actor),*layout.actor_type):continue
        if managed_string(mem,u64(mem,actor+layout.actor_name))!=layout.player_name or i32(mem,actor+layout.actor_id)!=layout.player_id:continue
        if not field_root_valid(mem,r,base) or u64(mem,r+layout.field_stage)!=mid or u64(mem,r+layout.field_map)!=map_obj or u64(mem,r+layout.field_actor)!=actor or stage_id(managed_string(mem,mid,8))!=stage:continue
        matches.append(r)
    if read_stage(mem,base,klass,known)!=stage:return []
    return [(stage,r) for r in matches]

def active_binding(mem,base,klass,field_roots,known):
    matches=active_matches(mem,base,klass,field_roots,known)
    return matches[0] if len(matches)==1 else None


def scan(mem,patterns,stop,*,writable=False,aligned=False,limit=MAX_MATCHES,progress=lambda n:None,report=lambda **kw:None,detail=lambda **kw:None):
    """Scan current readable regions, tolerating confirmed disappearing pages.

    Never silently discard still-readable bytes: retry and split a failed read;
    at page granularity an unexplained failure aborts this phase. A moving
    process is not an atomic snapshot and all results remain candidates.
    """
    if not patterns:return set()
    overlap=max(map(len,patterns))-1; result=set();used=0;last=0
    stats=dict(read_bytes=0,skipped_bytes=0,retries=0,failed_reads=0,split_reads=0)
    carry=b'';end=None;total=0;processed=0;started=time.monotonic();last_detail=-1e9
    def update_detail():
        detail(processed_bytes=processed,total_bytes=total,elapsed_seconds=round(time.monotonic()-started,1),scanned_mib=processed//1024**2)
    def check():
        if stop.is_set():raise Cancelled('cancelled')
        if not mem.alive():raise ReaderError('game_exited')
    def blocks(addr,n):
        check()
        query=getattr(mem,'query_region',None)
        info=query(addr,writable) if query else None
        if info and info[0]<=addr<info[0]+info[1]:
            length=min(n,info[0]+info[1]-addr)
            if not info[2]:
                stats['skipped_bytes']+=length
                if stats['skipped_bytes']>MAX_SKIPPED:raise ReaderError('scan_gap_budget_exceeded')
                yield addr,None,length
                if length<n:yield from blocks(addr+length,n-length)
                return
            if length<n:
                stats['split_reads']+=1
                yield from blocks(addr,length);yield from blocks(addr+length,n-length);return
        data=mem.read(addr,n)
        if len(data)==n:yield addr,data,n;return
        stats['failed_reads']+=1;check()
        query=getattr(mem,'query_region',None)
        info=query(addr,writable) if query else None
        if info and info[0]<=addr<info[0]+info[1]:
            length=min(n,info[0]+info[1]-addr)
            if not info[2]:
                stats['skipped_bytes']+=length
                if stats['skipped_bytes']>MAX_SKIPPED:raise ReaderError('scan_gap_budget_exceeded')
                yield addr,None,length
                if length<n:yield from blocks(addr+length,n-length)
                return
            if length<n:
                stats['split_reads']+=1
                yield from blocks(addr,length);yield from blocks(addr+length,n-length);return
        stats['retries']+=1
        data=mem.read(addr,n)
        if len(data)==n:yield addr,data,n;return
        stats['failed_reads']+=1;check()
        info=query(addr,writable) if query else None
        if info and info[0]<=addr<info[0]+info[1] and not info[2]:
            length=min(n,info[0]+info[1]-addr)
            stats['skipped_bytes']+=length
            if stats['skipped_bytes']>MAX_SKIPPED:raise ReaderError('scan_gap_budget_exceeded')
            yield addr,None,length
            if length<n:yield from blocks(addr+length,n-length)
            return
        if n>PAGE:
            cut=((addr+n//2)//PAGE)*PAGE-addr
            if not 0<cut<n:cut=n//2
            stats['split_reads']+=1
            yield from blocks(addr,cut);yield from blocks(addr+cut,n-cut);return
        raise ReaderError('scan_readable_page_failed' if info and info[2] else 'scan_region_unconfirmed')
    try:
        regions=[]
        for base,size in mem.regions(writable):
            check();regions.append((base,size));total+=size
        if total>MAX_SCAN:raise ReaderError('scan_budget_exceeded')
        update_detail();last_detail=time.monotonic()
        for base,size in regions:
            check()
            for off in range(0,size,CHUNK):
                n=min(CHUNK,size-off);used+=n
                if used>MAX_SCAN:raise ReaderError('scan_budget_exceeded')
                for addr,data,length in blocks(base+off,n):
                    if data is None:carry=b'';end=None;continue
                    stats['read_bytes']+=length
                    prefix=carry if end==addr else b'';joined=prefix+data;start=addr-len(prefix)
                    for p in patterns:
                        idx=joined.find(p)
                        while idx!=-1:
                            found=start+idx
                            if not aligned or found%8==0:result.add(found)
                            if len(result)>limit:raise ReaderError('too_many_matches')
                            idx=joined.find(p,idx+1)
                    carry=joined[-overlap:] if overlap else b'';end=addr+length
                processed=stats['read_bytes']+stats['skipped_bytes']
                if time.monotonic()-last_detail>=.5:
                    update_detail();last_detail=time.monotonic()
                if used-last>=256*1024**2:progress(used//1024**2);last=used
                if stop.is_set():raise Cancelled('cancelled')
        check();report(**stats,processed_bytes=processed,total_bytes=total,elapsed_seconds=round(time.monotonic()-started,1),complete=True);return result
    except ReaderError as e:
        report(**stats,processed_bytes=stats['read_bytes']+stats['skipped_bytes'],total_bytes=total,elapsed_seconds=round(time.monotonic()-started,1),complete=False,reason=str(e));raise

def module_span(mem):
    try:return mem.module_range()
    except (AttributeError,OSError,ValueError):return None


def load_class_slots(mem,path,build,partial=False):
    span=module_span(mem)
    if not span or not path:return {}
    try:
        profile=json.loads(Path(path).read_text(encoding='utf-8'))
        if profile.get('build')!=build or profile.get('schema')!=1:return {}
        base,size=span; slots=profile['slots'];out={}
        for key,validator in [('classes',lambda k:persistent_class(mem,k)),('field_classes',lambda k:field_class(mem,k))]:
            offsets=slots.get(key,[])
            if not isinstance(offsets,list) or len(offsets)>128:return {}
            out[key]={k for off in offsets if type(off) is int and 0<=off<=size-8 and off%8==0 and (k:=u64(mem,base+off)) and validator(k)}
        return {k:v for k,v in out.items() if v} if partial else out if all(out.values()) else {}
    except (OSError,ValueError,TypeError,KeyError,AttributeError):return {}


def learn_class_slots(mem,path,build,base_class,field_class,stop):
    span=module_span(mem)
    if not span or not path:return False
    base,size=span
    class Window:
        def alive(self):return mem.alive()
        def read(self,a,n):return mem.read(a,n)
        def query_region(self,a,writable=False):
            query=getattr(mem,'query_region',None)
            return query(a,writable) if query else None
        def regions(self,writable=False):
            for a,n in mem.regions(writable):
                lo=max(a,base);hi=min(a+n,base+size)
                if lo<hi:yield lo,hi-lo
    hits=scan(Window(),[struct.pack('<Q',k) for k in (base_class,field_class)],stop,aligned=True)
    slots={key:sorted(a-base for a in hits if u64(mem,a)==k)[:128] for key,k in [('classes',base_class),('field_classes',field_class)]}
    if not any(slots.values()):return False
    # Keep previously learned module offsets for the same build, even if they
    # are temporarily uninitialized. Newly confirmed offsets have priority.
    try:
        old=json.loads(Path(path).read_text(encoding='utf-8'))
        if old.get('schema')==1 and old.get('build')==build:
            for key,values in slots.items():
                prior=old['slots'].get(key,[])
                if isinstance(prior,list):
                    slots[key]=list(dict.fromkeys(values+[x for x in prior[:128] if type(x) is int and 0<=x<=size-8 and x%8==0]))[:128]
    except (OSError,ValueError,TypeError,KeyError,AttributeError):pass
    from .core import atomic_json
    atomic_json(Path(path),dict(schema=1,build=build,slots=slots));return all(slots.values())


def process_token(mem):
    try:
        token=mem.process_token()
        return token if type(token) is int and token>0 else None
    except (AttributeError,OSError,ValueError):return None


def valid_pointer(a):
    return type(a) is int and 0x10000<=a<0x800000000000 and a%8==0


def save_session_binding(mem,path,pid,build,cache,root):
    """Local, process-bound hints only. Never exported or used across processes."""
    token=process_token(mem)
    if not path or token is None:return False
    try:
        from .core import atomic_json
        rows=list(cache.get('rows',()));roots=list(cache.get('field_roots',()))
        if len(rows)>MAX_MATCHES or len(roots)>MAX_MATCHES:return False
        atomic_json(Path(path),dict(schema=1,build=build,pid=pid,created=token,
                    selected=list(root),rows=rows,roots=roots))
        return True
    except (OSError,ValueError,TypeError):return False


def load_session_binding(mem,path,pid,build,known):
    layout=reader_build.for_memory(mem).map_layout
    token=process_token(mem)
    if not layout or not path or token is None:return {}
    try:
        p=Path(path)
        if p.stat().st_size>1024*1024:return {}
        doc=json.loads(p.read_text(encoding='utf-8'))
        if (doc.get('schema'),doc.get('build'),doc.get('pid'),doc.get('created'))!=(1,build,pid,token):return {}
        raw_rows=doc['rows'];raw_roots=doc['roots'];selected=doc['selected']
        if not isinstance(raw_rows,list) or not isinstance(raw_roots,list) or len(raw_rows)>MAX_MATCHES or len(raw_roots)>MAX_MATCHES:return {}
        if not isinstance(selected,list) or len(selected)!=2 or not all(valid_pointer(a) for a in selected):return {}
        if not all(isinstance(row,list) and len(row)==2 and all(valid_pointer(a) for a in row) for row in raw_rows):return {}
        if not all(valid_pointer(a) for a in raw_roots):return {}
        roots=list(dict.fromkeys(raw_roots));rows=set(tuple(x) for x in raw_rows if persistent_valid(mem,*x))
        # Re-evaluate current save references for all cached root candidates.
        # Roots can have been rebound while the companion was closed.
        fields=set()
        for r in roots:
            k=u64(mem,r)
            if not field_class(mem,k):continue
            fields.add(k);b=u64(mem,r+layout.field_save);c=u64(mem,b)
            if persistent_valid(mem,b,c):rows.add((b,c))
        cache=dict(rows=sorted(rows),field_roots=roots,classes={k for b,k in rows},field_classes=fields)
        if select_binding(mem,known,cache)!=tuple(selected) or not mem.alive() or process_token(mem)!=token:return {}
        return cache
    except (OSError,ValueError,TypeError,KeyError,AttributeError,ReaderError):return {}


def discover(mem,known,stop,emit=lambda **k:None,cache=None):
    # Search both classes in the same passes, instead of scanning for CampoRaiz
    # after finding EstadoPartida. Keep addresses only within this handle.
    cache={} if cache is None else cache
    layout=reader_build.for_memory(mem).map_layout
    if not layout:raise ReaderError('unsupported_build')
    save_name,field_name=layout.save_type[0],layout.field_type[0]
    def find(phase,patterns,**options):
        return scan(mem,patterns,stop,**options,detail=lambda **stats:emit(state='scanning',phase=phase,scan_progress=True,**stats),report=lambda **stats:emit(state='scanning',phase=phase,scan_summary=True,**stats))
    def valid_classes(classes,fields):
        return (classes and fields and all(persistent_class(mem,k) for k in classes) and all(field_class(mem,k) for k in fields))
    classes=cache.get('classes',set());fields=cache.get('field_classes',set())
    if fields and not classes and all(field_class(mem,k) for k in fields):
        emit(state='scanning',phase='object_references',field_class_candidates=len(fields),partial_profile=True)
        refs=find('object_references',[struct.pack('<Q',p) for p in fields],writable=True,aligned=True)
        roots=[r for r in refs if u64(mem,r) in fields];rows=set()
        for r in roots:
            b=u64(mem,r+layout.field_save);k=u64(mem,b)
            if persistent_valid(mem,b,k):rows.add((b,k))
        cache.update(rows=sorted(rows),field_roots=roots,classes={k for b,k in rows})
        try:return select_binding(mem,known,cache,emit)
        except ReaderError:
            cache.clear();classes=set();fields=set()
            emit(state='connecting',reason='partial_profile_fallback')
    if valid_classes(classes,fields):
        emit(state='scanning',phase='object_references',class_candidates=len(classes),field_class_candidates=len(fields),class_cache_reused=True)
    else:
        # Completed name phase is reusable inside this exact process, after revalidation.
        names={a for a in cache.get('names',()) if cstr(mem,a,save_name)}
        field_names={a for a in cache.get('field_names',()) if cstr(mem,a,field_name)}
        reused=bool(names and field_names)
        if not reused:
            cache.clear();emit(state='scanning',phase='class_names')
            hits=find('class_names',[save_name+b'\0',field_name+b'\0'])
            names={a for a in hits if cstr(mem,a,save_name)};field_names={a for a in hits if cstr(mem,a,field_name)}
        if not names or not field_names:raise ReaderError('class_name_missing')
        if len(names)+len(field_names)>MAX_CLASSES:raise ReaderError('too_many_class_names')
        cache.update(names=names,field_names=field_names)
        emit(state='scanning',phase='class_references',name_candidates=len(names),field_name_candidates=len(field_names),name_cache_reused=reused)
        refs=find('class_references',[struct.pack('<Q',p) for p in names|field_names],writable=True,aligned=True)
        classes={a-layout.class_name for a in refs if persistent_class(mem,a-layout.class_name)}
        fields={a-layout.class_name for a in refs if field_class(mem,a-layout.class_name)}
        if not classes or not fields:
            cache.clear();raise ReaderError('class_layout_unconfirmed')
        if len(classes)+len(fields)>MAX_CLASSES:raise ReaderError('too_many_classes')
        cache.update(classes=classes,field_classes=fields)
        emit(state='scanning',phase='object_references',class_candidates=len(classes),field_class_candidates=len(fields))
    refs=find('object_references',[struct.pack('<Q',p) for p in classes|fields],writable=True,aligned=True)
    rows=[];roots=[]
    for a in refs:
        k=u64(mem,a)
        if k in classes and persistent_valid(mem,a,k):rows.append((a,k))
        elif k in fields and field_class(mem,k):roots.append(a)
    # Root-first link from MemoryEngine.discover: verify the referenced save directly.
    for r in roots:
        b=u64(mem,r+layout.field_save);k=u64(mem,b)
        if persistent_valid(mem,b,k) and (b,k) not in rows:rows.append((b,k))
    cache.update(rows=rows,field_roots=roots)
    return select_binding(mem,known,cache,emit)

def select_binding(mem,known,cache,emit=lambda **k:None):
    candidates=[(base,k) for base,k in cache.get('rows',()) for _ in active_matches(mem,base,k,cache.get('field_roots',()),known)]
    emit(state='validating',object_candidates=len(candidates),persistent_candidates=len(cache.get('rows',())),field_root_candidates=len(cache.get('field_roots',())))
    if len(candidates)!=1:raise ReaderError('ambiguous_objects' if candidates else 'no_valid_object')
    return candidates[0]



def refresh_cached_rows(mem,cache):
    """Re-read typed cached field roots; a new save may be linked to an old root.
    No unvalidated base or stage is accepted; select_binding still requires uniqueness.
    """
    rows={(b,k) for b,k in cache.get('rows',()) if persistent_valid(mem,b,k)}
    layout=reader_build.for_memory(mem).map_layout
    for r in cache.get('field_roots',()):
        if not field_class(mem,u64(mem,r)):continue
        base=u64(mem,r+layout.field_save);klass=u64(mem,base)
        if persistent_valid(mem,base,klass):rows.add((base,klass))
    cache['rows']=sorted(rows)


def recovery_delay(failures):
    return min(60,10*2**min(3,max(0,failures-1)))


def nearby_roots(mem,base,old_root,stop,*,radius=262144):
    """Port of Actor Tracker targeted_roots: +/-256 KiB around old root.
    Only the Partida reference is searched, no coordinate data is read.
    """
    layout=reader_build.for_memory(mem).map_layout
    if layout is None:return []
    lo=max(0x10000,old_root-radius);hi=min(0x800000000000,old_root+radius)
    class Window:
        def alive(self):return mem.alive()
        def read(self,a,n):return mem.read(a,n)
        def query_region(self,a,writable=False):
            query=getattr(mem,'query_region',None)
            return query(a,writable) if query else None
        def regions(self,writable=False):
            for a,n in mem.regions(writable):
                start=max(a,lo);end=min(a+n,hi)
                if start<end:yield start,end-start
    refs=scan(Window(),[struct.pack('<Q',base)],stop,writable=True,aligned=True)
    return sorted({a-layout.field_save for a in refs if field_root_valid(mem,a-layout.field_save,base)})


class LiveWorker:
    def __init__(self,pid,game,known,expected_build,emit,backend=WindowsMemory,profile_path=None,battle_enabled=True,battle_revision=0,map_profile_provider=None,expected_creation=None):
        self.stop=threading.Event();self.battle_request=threading.Event();self.battle_cancel=threading.Event();self.pid=pid;self.game=Path(game);self.known=frozenset(filter(None,map(stage_id,known)));self.expected_build=expected_build;self.emit_callback=emit;self.backend=backend;self.profile_path=profile_path
        self.battle_mode=(bool(battle_enabled),battle_revision);self.applied_battle_revision=battle_revision;self.map_profile_provider=map_profile_provider
        self.build_report={};self.rejected_stamp=None
        self.expected_creation=expected_creation
    def set_battle_enabled(self,enabled,revision):
        self.battle_request.clear();self.battle_cancel.clear()
        self.battle_mode=(bool(enabled),revision)
    def start(self):
        self.thread=threading.Thread(target=self.run,daemon=True);self.thread.start()
    def close(self):self.stop.set()
    def emit(self,state,**kw):
        if not self.stop.is_set():self.emit_callback(dict(self.build_report,**kw,state=state,profile=PROFILE,battle_revision=self.applied_battle_revision))
    def run(self):
        mem=None;log_monitor=None
        try:
            self.emit('checking_build')
            if self.expected_creation is not None:
                image=process_discovery.inspect_image(self.pid)
                if image.get('reason'):raise ReaderError(image['reason'])
                if image.get('created')!=self.expected_creation:raise ReaderError('stale_pid')
                if not process_discovery.installation_match(image['path'],self.game):raise ReaderError('configured_game_path_mismatch')
            build,stamp,hashes=inspect_build(self.game)
            assembly=hashes.get('GameAssembly.dll');metadata=hashes.get('global-metadata.dat')
            metadata_version=hashes.get('metadata_version')
            profile=reader_build.select(build,assembly,metadata,metadata_version) if self.backend is WindowsMemory else reader_build.FIXTURE
            enabled=profile.enabled
            self.build_report=dict(build=build,assembly_sha256=assembly,metadata_sha256=metadata,
                                   metadata_version=metadata_version,reader_build=profile.name,
                                   reader_components=profile.report(),reader_evidence=profile.evidence_report())
            if self.expected_build and build!=self.expected_build:raise ReaderError('catalog_build_mismatch')
            if 'current_map' not in enabled:
                self.rejected_stamp=stamp
                reason=('assembly_missing' if assembly is None else 'unsupported_assembly'
                        if assembly!=reader_build.HISTORICAL_ASSEMBLY else 'unsupported_build')
                self.emit('unavailable',reason=reason);return
            if not self.known or not self.expected_build:raise ReaderError('catalog_required')
            if stamps(self.game)!=stamp:raise ReaderError('build_changed')
            mem=self.backend(self.pid,self.game)
            mem.reader_profile=profile
            if profile is reader_build.PRANEXWORLD_027 and self.backend is WindowsMemory:
                from .log_monitor import LogMonitor
                created=process_token(mem)
                log_monitor=LogMonitor(min_mtime=created/10_000_000-11644473600 if created else None)
            log_seen={};last_team_at=0.;last_team_root=None
            if self.expected_creation is not None and process_token(mem)!=self.expected_creation:raise ReaderError('stale_pid')
            self.emit('connecting',build=build,profile_verified=False,validation='campo_root_crosscheck')
            from .party import PartyState,team_sample
            from .position_reader import sample as position_sample
            from .battle import ControllerProbe
            from .battle_cache import BattleCache
            from .battle_observer import BattleObserver, EncounterMethodEvidence
            observer=BattleObserver();methods=EncounterMethodEvidence()
            battle_supported={'battle_detection','enemy_identification','tech_scanner'}<=enabled
            probe=ControllerProbe(BattleCache(Path(self.profile_path).parent,build,self.pid) if self.profile_path and battle_supported else None,passive=True);probe_enabled=self.battle_mode[0] and battle_supported
            party=PartyState();party_anchor=None;save_binding_revision=0;learned=False;slots_saved=False;live_samples=0;next_slot_learning=0.
            profile_stage=None;map_profile=None;profile_at=0.
            from .personal_probe import sample as personal_sample
            personal_key=None;personal_at=0.;personal_bits=None;personal_probe={}
            from .card_reader import CardReader
            from .static_roots import StaticRoots
            from .personal_reader import PersonalReader
            from .activity_live import LiveEvidence, online_status
            activity_live=LiveEvidence();activity_online={};activity_online_at=-1e9
            static_roots=StaticRoots();cards_reader=CardReader(static_roots);personal_reader=PersonalReader()
            card_collection=None;card_probe={};personal_data=None;personal_report={};last_battle_at=-1e9;display_confirmed_stage=None;display_confirmed_at=-1e9
            typed_build=profile is reader_build.HISTORICAL
            root=None;previous=None;stable=0
            # New build-specific profiles, with the old single-profile file as migration input.
            profile_file=Path(self.profile_path).parent/'reader_profiles'/f'{build}.json' if self.profile_path else None
            def profiles():
                primary=load_class_slots(mem,profile_file,build)
                legacy=load_class_slots(mem,self.profile_path,build)
                if primary:return primary,False
                if legacy:return legacy,True
                return {},False
            session_file=profile_file.with_suffix('.session.json') if profile_file else None
            legacy_session=Path(self.profile_path).parent/'reader_session_binding.json' if self.profile_path else None
            saved_binding=None
            session_cache=load_session_binding(mem,session_file,self.pid,build,self.known)
            if not session_cache:
                session_cache=load_session_binding(mem,legacy_session,self.pid,build,self.known)
            cache,legacy_hit=profiles()
            # Module slots can be zero while Unity initializes a new process.
            # Only wait if a profile exists; cap extra delay at three seconds.
            if not cache and not session_cache and any(p and Path(p).is_file() for p in (profile_file,self.profile_path)):
                self.emit('connecting',build=build,reason='profile_recheck')
                for _ in range(6):
                    if self.stop.wait(.5):return
                    if not mem.alive():raise ReaderError('game_exited')
                    cache,legacy_hit=profiles()
                    if cache:break
            if cache:
                learned=slots_saved=True
                if legacy_hit:
                    try:
                        from .core import atomic_json
                        legacy=json.loads(Path(self.profile_path).read_text(encoding='utf-8'))
                        atomic_json(profile_file,legacy)
                    except (OSError,ValueError,TypeError):pass
            else:
                for path in (profile_file,self.profile_path):
                    partial=load_class_slots(mem,path,build,partial=True)
                    if partial.get('field_classes'):
                        cache=partial;break
            self.emit('connecting',build=build,class_slots_reused=bool(cache.get('classes') and cache.get('field_classes')),partial_profile=bool(cache.get('field_classes') and not cache.get('classes')))
            if session_cache:
                try:root=select_binding(mem,self.known,session_cache)
                except ReaderError:root=None
                if root is not None:
                    cache.update(session_cache);party_anchor=root
                    self.emit('validating',reason='session_binding_reused',session_binding_reused=True)
            invalid_since=None;search_failures=0;next_scan=0;scan_failures=0;last_field_root=None;last_stage=None;last_target=-1e9;expanded_recovery=False;observation_pending=None;observation_stage=None
            while not self.stop.is_set() and mem.alive():
                if stamps(self.game)!=stamp:raise ReaderError('build_changed')
                requested,revision=self.battle_mode
                requested=requested and battle_supported
                if revision!=self.applied_battle_revision or requested!=probe_enabled:
                    self.applied_battle_revision=revision;probe_enabled=requested;activity_live=LiveEvidence()
                    if not requested:self.battle_request.clear()
                    self.battle_cancel.clear();probe.reset();observer.reset();methods=EncounterMethodEvidence();observation_pending=None;observation_stage=None
                if self.battle_cancel.is_set():
                    self.battle_cancel.clear();self.battle_request.clear();probe.reset();observer.reset();methods=EncounterMethodEvidence();probe.attempted=True;probe_enabled=False;self.battle_mode=(False,self.applied_battle_revision)
                if root is None:
                    try:
                        # Poll known objects during cooldown, including a changed save link.
                        # Failed scans must not immediately launch another multi-GiB scan.
                        if time.monotonic()<next_scan:
                            refresh_cached_rows(mem,cache)
                            try:root=select_binding(mem,self.known,cache)
                            except ReaderError as e:
                                self.emit('recovering',reason=str(e),cached_class=bool(cache.get('classes')),recovery_scope='cached_wait',next_scan_seconds=max(0,round(next_scan-time.monotonic(),1)),scan_failures=scan_failures)
                                self.stop.wait(1);continue
                            self.emit('validating',reason='cached_binding_recovered',recovery_scope='cached_relink')
                        else:
                            refresh_cached_rows(mem,cache)
                            try:root=select_binding(mem,self.known,cache)
                            except ReaderError:root=discover(mem,self.known,self.stop,self.emit,cache)
                            else:self.emit('validating',reason='cached_binding_reused')
                        previous=None;stable=0
                        if root!=party_anchor:
                            if party_anchor is not None:
                                save_binding_revision+=1;self.emit('validating',reason='save_binding_changed')
                            party=PartyState();party_anchor=root;probe.reset();observer.reset();methods=EncounterMethodEvidence();display_confirmed_stage=None;display_confirmed_at=-1e9;last_battle_at=-1e9;last_field_root=None;observation_pending=None;observation_stage=None
                        search_failures=0;scan_failures=0;next_scan=0
                    except Cancelled:return
                    except ReaderError as e:
                        if str(e)=='game_exited':break
                        scan_failures+=1;delay=recovery_delay(scan_failures);next_scan=time.monotonic()+delay
                        if str(e) not in ('no_valid_object','ambiguous_objects','scan_gap_budget_exceeded','scan_readable_page_failed','scan_region_unconfirmed'):
                            search_failures+=1
                            if search_failures>=3:cache.clear();search_failures=0
                        self.emit('recovering',reason=str(e),cached_class=bool(cache.get('classes')),recovery_scope='scan_backoff',next_scan_seconds=delay,scan_failures=scan_failures);self.stop.wait(1);continue
                if log_monitor:
                    log_state=log_monitor.snapshot().get('current') or {}
                    marks=log_state.get('observed_at') or {}
                    changed={k for k,v in marks.items() if v and log_seen.get(k)!=v}
                    log_seen=dict(marks)
                    if changed & {'team','bits','item_use','equipment','team_order','battle','map'}:personal_at=0.
                    if probe_enabled and 'battle' in changed and log_state.get('battle_state')=='active_reported':
                        if not probe.attempted:probe.prepare(mem,*root)
                        probe.request_hint()
                binding=active_binding(mem,*root,cache.get('field_roots',()),self.known)
                value=binding[0] if binding else None
                if value is None:
                    personal_key=None;personal_bits=None;personal_probe={};personal_data=None;personal_report={};personal_reader.pending.clear()
                    cards_reader.reset();card_collection=None;card_probe={}
                    probe.set_map_profile(None)
                    previous=None;stable=0
                    if probe_enabled and self.battle_request.is_set():
                        probe_enabled=True;self.battle_request.clear()
                        if probe.phase not in probe.SEARCH:probe.reload(mem,*root)
                    elif probe_enabled and not probe.attempted:probe.prepare(mem,*root)
                    if probe_enabled:
                        hint=observer.sample(mem,root,last_field_root)
                        if typed_build:methods.sample(mem,root,last_field_root,hint)
                        if hint:probe.request_hint()
                    if probe_enabled and typed_build:probe.offer_direct(mem,static_roots.battle_controller(mem))
                    if invalid_since is None:invalid_since=time.monotonic();expanded_recovery=False
                    now=time.monotonic()
                    refresh_cached_rows(mem,cache)
                    try:replacement=select_binding(mem,self.known,cache)
                    except ReaderError:replacement=None
                    if replacement is not None and replacement!=root:
                        root=None;next_scan=now+5;continue
                    if last_field_root and now-invalid_since>=1 and now-last_target>=2 and not display_hold(mem,root,self.known,display_confirmed_stage,display_confirmed_at,last_battle_at,now):
                        last_target=now
                        try:
                            wide=not expanded_recovery and now-invalid_since>=3
                            if wide:expanded_recovery=True
                            found=nearby_roots(mem,root[0],last_field_root,self.stop,radius=8*1024**2 if wide else 262144)
                            cache['field_roots']=list(set(cache.get('field_roots',()))|set(found))
                            self.emit('recovering',reason='targeted_root_scan',field_root_candidates=len(found),recovery_scope='expanded' if wide else 'nearby')
                        except Cancelled:return
                        except ReaderError as e:self.emit('recovering',reason='targeted_root_scan_failed',scan_error=str(e))
                        if active_binding(mem,*root,cache.get('field_roots',()),self.known):
                            invalid_since=None;continue
                    enemy=probe.step(mem,self.stop) if probe_enabled else None
                    if enemy or probe.reason=='completion_evidence':last_battle_at=time.monotonic() if enemy else last_battle_at
                    held=display_hold(mem,root,self.known,display_confirmed_stage,display_confirmed_at,last_battle_at,time.monotonic())
                    if held:held['build']=build
                    if probe.pending!=observation_pending:
                        observation_pending=probe.pending;observation_stage=None
                    battle_info={**probe.status(),**observer.status(),**methods.status()} if probe_enabled else {'battle_state':'idle','battle_passive':False}
                    if probe.phase in (*probe.SEARCH,'stabilizing','candidate') and persistent_valid(mem,*root) and (time.monotonic()-invalid_since<ROOT_GRACE or read_stage(mem,*root,self.known)==last_stage):
                        self.emit('recovering',reason='battle_probe',**battle_info,**held,battle_enemy=enemy)
                        self.stop.wait(.15);continue
                    if time.monotonic()-invalid_since>=(20 if persistent_valid(mem,*root) else ROOT_GRACE):
                        self.emit('recovering',reason='map_chain_invalid',cached_class=bool(cache.get('classes')),**battle_info)
                        root=None;invalid_since=None;next_scan=time.monotonic()+10
                        # Keep the independent battle discovery across a temporary map gap.
                        # A different verified save resets it in the binding branch above.
                    else:self.emit('recovering',reason='map_chain_wait',**battle_info,**held)
                    self.stop.wait(.5);continue
                invalid_since=None
                last_field_root=binding[1];last_stage=value
                # Refuse another cached active save appearing after initial discovery.
                if any((b,k)!=root and active_matches(mem,b,k,cache.get('field_roots',()),self.known) for b,k in cache.get('rows',())):
                    previous=None;stable=0;root=None;self.emit('recovering',reason='ambiguous_objects');self.stop.wait(.5);continue
                stable=stable+1 if previous==binding else 1;previous=binding
                if stable>=3:
                    tick_start=time.monotonic()
                    sample=team_sample(mem,*root) if 'live_team_tracker' in enabled else None
                    team=party.observe(sample);live_samples+=1
                    team_ms=round((time.monotonic()-tick_start)*1000,2);personal_start=time.monotonic()
                    if team:last_team_at=time.monotonic();last_team_root=root
                    # Confirm the map binding again after reading team data.
                    if active_binding(mem,*root,cache.get('field_roots',()),self.known)!=binding:
                        previous=None;stable=0;self.emit('recovering',reason='binding_changed_during_team_read');continue
                    # Small bounded sample, only while the normal active binding is validated.
                    if personal_key!=(root,binding) or time.monotonic()-personal_at>=.5:
                        personal_at=time.monotonic();personal_key=(root,binding)
                        try:
                            if 'personal_inventory' in enabled:personal_bits,personal_probe=personal_sample(mem,root,binding,self.known)
                        except Exception:personal_bits,personal_probe=None,{'status':'probe_unavailable'}
                        try:
                            if 'card_collection' in enabled and typed_build:card_collection,card_probe=cards_reader.read(mem,root,binding,self.known,self.stop)
                            else:card_collection,card_probe=None,{'status':'unsupported_static_routes'}
                        except Exception:cards_reader.reset();card_collection,card_probe=None,{'status':'probe_unavailable'}
                        try:
                            if profile is reader_build.PRANEXWORLD_027 and 'personal_inventory' in enabled:
                                from .inventory_native import active_sample
                                personal_data,personal_report=active_sample(mem,root,binding,self.known,assembly)
                                if 'quest_state' in enabled:
                                    try:
                                        extra,extra_report=personal_reader.read(mem,root,binding,self.known)
                                        personal_data={**{k:v for k,v in (extra or {}).items() if k!='items'},**(personal_data or {})} or None
                                        personal_report={**extra_report,**personal_report}
                                    except Exception:
                                        personal_report['quest_state']='probe_unavailable'
                            elif {'personal_inventory','quest_state'}<=enabled:
                                personal_data,personal_report=personal_reader.read(mem,root,binding,self.known)
                            else:personal_data,personal_report=None,{'status':'unsupported_build'}
                        except Exception:personal_reader.reset();personal_data,personal_report=None,{'status':'probe_unavailable'}
                    if active_binding(mem,*root,cache.get('field_roots',()),self.known)!=binding:
                        personal_key=None;personal_data=None;personal_report={};personal_bits=None;personal_probe={}
                        previous=None;stable=0;self.emit('recovering',reason='binding_changed_during_personal_read');continue
                    personal_ms=round((time.monotonic()-personal_start)*1000,2)
                    # Publish bounded personal samples before potentially expensive battle discovery.
                    if profile is reader_build.PRANEXWORLD_027 and probe_enabled and probe.phase in probe.SEARCH:
                        self.emit('live_candidate',build=build,map_id=value,validation='campo_root_crosscheck',save_binding_revision=save_binding_revision,party=team or [],party_status='candidate' if team else 'stabilizing',party_count=len(team or []),personal_bits=personal_bits,personal_probe=personal_probe,personal_data=personal_data,personal_report=personal_report,card_collection=card_collection,card_probe=card_probe,**probe.status())
                    binding_key=(root,binding[1],tuple(cache.get('field_roots',())))
                    if saved_binding!=binding_key:
                        if save_session_binding(mem,session_file,self.pid,build,cache,root):saved_binding=binding_key
                    if probe_enabled and not probe.attempted:probe.prepare(mem,*root)
                    if probe_enabled and self.map_profile_provider:
                        if profile_stage!=value or time.monotonic()>=profile_at:
                            profile_stage=value;profile_at=time.monotonic()+10
                            try:map_profile=self.map_profile_provider(value)
                            except Exception:map_profile=None  # hints must not interrupt the live reader
                        probe.set_map_profile(map_profile,binding[1])
                    if probe_enabled and self.battle_request.is_set():
                        self.battle_request.clear()
                        if probe.phase not in probe.SEARCH:probe.reload(mem,*root)
                    if probe_enabled:
                        hint=observer.sample(mem,root,binding[1])
                        if typed_build:methods.sample(mem,root,binding[1],hint)
                        if hint:probe.request_hint()
                    if typed_build:
                        static_roots.tick(mem,root,binding[1],self.stop)
                        if probe_enabled:probe.offer_direct(mem,static_roots.battle_controller(mem))
                    battle_start=time.monotonic()
                    battle_enemy=probe.step(mem,self.stop) if probe_enabled else None
                    battle_ms=round((time.monotonic()-battle_start)*1000,2)
                    # The battle scan can span a transition; do not publish a stale map/enemy pair.
                    if active_binding(mem,*root,cache.get('field_roots',()),self.known)!=binding:
                        if probe.pending!=observation_pending:
                            observation_pending=probe.pending;observation_stage=None
                        previous=None;stable=0
                        self.emit('recovering',reason='binding_changed_during_battle_read');continue
                    if probe.pending!=observation_pending:
                        observation_pending=probe.pending;observation_stage=value if probe.pending is not None else None
                    if battle_enemy:last_battle_at=time.monotonic()
                    if battle_enemy and observation_stage==value:probe.remember_map_candidate(mem,battle_enemy)
                    battle_info={**probe.status(),**observer.status(),**methods.status()} if probe_enabled else {'battle_state':'idle','battle_passive':False}
                    activity_ev=activity_live.read(mem,probe,root) if 'activity_intelligence' in enabled and probe_enabled else {}
                    if time.monotonic()-activity_online_at>=1:
                        activity_online_at=time.monotonic();activity_online=online_status(mem,static_roots) if 'activity_intelligence' in enabled else {'client_instance':'unsupported_build'}
                    position=position_sample(mem,root,binding,self.known) if 'player_position' in enabled and not battle_enemy else None
                    display_confirmed_stage=value;display_confirmed_at=time.monotonic()
                    self.emit('live_candidate',reader_timing_ms={'team':team_ms,'personal':personal_ms,'battle_step':battle_ms,'tick':round((time.monotonic()-tick_start)*1000,2)},activity_evidence_live=activity_ev,activity_online=activity_online,save_binding_revision=save_binding_revision,map_id=value,player_position=position,player_position_status='candidate' if position else 'unavailable',build=build,profile_verified=False,personal_bits=personal_bits,personal_probe=personal_probe,personal_data=personal_data,personal_report=personal_report,card_collection=card_collection,card_probe=card_probe,**battle_info,battle_enemy=battle_enemy,observation_map_valid=bool(probe.pending is not None and observation_stage==value),validation='campo_root_crosscheck',party=team or [],party_status='candidate' if team else 'stabilizing' if sample else 'sample_unavailable',party_count=len(team or []),class_slots_saved=slots_saved,session_binding_saved=saved_binding is not None)
                    if not learned and self.profile_path and (team or live_samples>=10) and time.monotonic()>=next_slot_learning and probe.phase not in (*probe.SEARCH,'stabilizing','candidate'):
                        next_slot_learning=time.monotonic()+60
                        try:
                            slots_saved=learn_class_slots(mem,profile_file,build,root[1],u64(mem,binding[1]),self.stop)
                            learned=slots_saved
                            self.emit('validating',reason='class_slot_learning',class_slots_saved=slots_saved)
                        except (ReaderError,OSError,ValueError):pass
                else:
                    held={'display_map_id':display_confirmed_stage,'display_map_stale':True,'build':build} if value==display_confirmed_stage and time.monotonic()-last_battle_at<6 and time.monotonic()-display_confirmed_at<3 else {}
                    self.emit('validating',reason='stable_samples',samples=stable,**held)
                self.stop.wait(.15 if probe_enabled and probe.phase in probe.SEARCH else .25 if probe_enabled else .5)
            if not self.stop.is_set():self.emit('disconnected',reason='game_exited')
        except ReaderError as e:self.emit('unavailable',reason=str(e))
        except (OSError,ValueError) as e:self.emit('unavailable',reason=type(e).__name__)
        except Exception as e:self.emit('unavailable',reason=type(e).__name__)
        finally:
            if log_monitor:log_monitor.close()
            if mem:mem.close()


def catalog_stages(db):
    import json
    result=set()
    with db.connect() as conn:
        for kind,key,payload in conn.execute("SELECT kind,id,payload FROM entities WHERE kind IN ('encounter_map','stage_definition','map')"):
            result.add(json.loads(payload).get('source_id') if kind=='stage_definition' else key)
    # Only literal stage IDs (no mapping from arbitrary SSTNAME indices).
    return {s for value in result if (s:=stage_id(value))}

def area_data(db,stage,lang):
    """Catalog-only candidates. Preserve ID and language provenance."""
    stage=stage_id(stage)
    if stage is None:return None
    name,resolved=db.name('map',stage,lang)
    row=db.entity('encounter_map',stage)
    result={'map_id':stage,'name':name,'language':resolved,'candidates':None,'unresolved':None}
    if row is not None:
        ids=row.get('candidate_enemy_definitions',[]); result['unresolved']=row.get('unresolved_references')
    elif db.info().get('catalog_mode')=='explicit':ids=db.enemies(stage)
    else:return result
    result['candidates']=[]
    for key in ids:
        item=db.entity('enemy',key) or {}; n,l=db.name('enemy',key,lang)
        if l=='unknown':n=item.get('raw',{}).get('nombre') or key
        result['candidates'].append({'id':key,'name':n,'language':l,'details':item.get('enemy_details',{})})
    return result
