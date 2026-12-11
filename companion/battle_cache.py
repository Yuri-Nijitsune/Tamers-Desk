"""Local read-only discovery hints. No game writes, no exported pointers."""
import json
import struct
from pathlib import Path
from . import live
from .core import atomic_json

NAME=b'ControladorPelea'; NS=b'Dw3.PeleaVisual'
MAX_SLOTS=128; MAX_OBJECTS=128; MAX_CLASSES=live.MAX_CLASSES
MODULE_SLICE=2*1024**2


def class_ok(mem,k):
    return live.valid_pointer(k) and live.class_named(mem,k,NAME,NS)


def read_doc(path):
    try:
        if path.stat().st_size>128*1024:return {}
        d=json.loads(path.read_text(encoding='utf-8'))
        return d if isinstance(d,dict) else {}
    except (OSError,ValueError,TypeError):return {}


def pointers(values,limit):
    if not isinstance(values,list) or len(values)>limit or not all(live.valid_pointer(x) for x in values):return set()
    return set(values)


class BattleCache:
    def __init__(self,home,build,pid):
        self.profile=Path(home)/'reader_profiles'/f'{build}.battle.json'
        self.session=self.profile.with_name(f'{build}.battle-session.json')
        self.legacy_session=Path(home)/'reader_battle_session.json'
        self.build=build;self.pid=pid;self.learned_key=None;self.windows=[];self.slots=set();self.saved_key=None;self.module=None;self.module_checked=False
    def profile_slots(self,mem):
        d=read_doc(self.profile);span=live.module_span(mem)
        if not span or (d.get('schema'),d.get('build'))!=(1,self.build):return set()
        _,size=span;v=d.get('slots')
        if not isinstance(v,list) or len(v)>MAX_SLOTS:return set()
        return {x for x in v if type(x) is int and 0<=x<=size-8 and x%8==0}
    def load(self,mem,base):
        span=live.module_span(mem);classes=set()
        if span:
            classes={k for off in self.profile_slots(mem) if class_ok(mem,k:=live.u64(mem,span[0]+off))}
        profile_hit=bool(classes);d=read_doc(self.session);token=live.process_token(mem)
        if token is None:return classes,set(),profile_hit,False
        expected=(1,self.build,self.pid,token)
        if not self.session.exists():d=read_doc(self.legacy_session)
        if (d.get('schema'),d.get('build'),d.get('pid'),d.get('created'))!=expected:
            return classes,set(),profile_hit,False
        classes.update(k for k in pointers(d.get('classes'),MAX_CLASSES) if class_ok(mem,k))
        if len(classes)>MAX_CLASSES:return set(),set(),False,False
        # Objects are save-specific; class hints are process-specific.
        objs=set()
        if d.get('base')==list(base):
            objs={a for a in pointers(d.get('controllers'),MAX_OBJECTS) if live.u64(mem,a) in classes}
        return classes,objs,profile_hit,bool(objs)
    def save(self,mem,base,classes,objects):
        token=live.process_token(mem)
        if token is None or not classes or len(classes)>MAX_CLASSES or len(objects)>MAX_OBJECTS:return False
        key=(token,base,tuple(sorted(classes)),tuple(sorted(objects)))
        if key==self.saved_key:return True
        try:
            atomic_json(self.session,dict(schema=1,build=self.build,pid=self.pid,created=token,base=list(base),classes=sorted(classes),controllers=sorted(objects)))
        except (OSError,ValueError,TypeError):return False
        self.saved_key=key;return True
    def learn_step(self,mem,classes):
        """At most 2 MiB per call; never a second full process scan."""
        if not classes:return False
        if not self.module_checked:
            self.module=live.module_span(mem);self.module_checked=True
        span=self.module
        if not span:return False
        key=(span,tuple(sorted(classes)))
        if key!=self.learned_key:
            self.learned_key=key;self.slots=set();self.windows=[];self.learn_complete=False
            base,size=span
            for a,n in mem.regions(False):
                lo=max(a,base);hi=min(a+n,base+size)
                if lo<hi:self.windows.append((lo,hi))
        if self.learn_complete:return bool(self.slots)
        base,size=span;budget=MODULE_SLICE
        while self.windows and budget>0:
            a,end=self.windows[0];n=min(end-a,budget)
            b=mem.read(a,n);budget-=n
            if len(b)==n:
                for k in classes:
                    pat=struct.pack('<Q',k);i=b.find(pat)
                    while i>=0:
                        if (a+i-base)%8==0 and a+i+8<=end:self.slots.add(a+i-base)
                        i=b.find(pat,i+1)
            # Module pages and slices are aligned; no pointer crosses their boundary.
            if a+n==end:self.windows.pop(0)
            else:self.windows[0]=(a+n,end)
        if self.windows:return False
        self.learn_complete=True
        if not self.slots:return False
        slots=sorted(self.slots)[:MAX_SLOTS]
        slots=list(dict.fromkeys(slots+sorted(self.profile_slots(mem))))[:MAX_SLOTS]
        try:atomic_json(self.profile,dict(schema=1,build=self.build,slots=slots));return True
        except (OSError,ValueError,TypeError):self.slots.clear();return False


def nearby(mem,classes,anchors,stop,*,radius=512*1024,preferred=None):
    """Bounded local hint search, not proof of global uniqueness. All or nothing.
    Only readable writable ranges near at most four known controllers.
    Idle: <=4 MiB; hint-triggered expansion: <=64 MiB.
    """
    from .battle import controller_links
    radius=max(512*1024,min(8*1024**2,radius))
    windows=[]
    for a in sorted(tuple(dict.fromkeys(preferred))[:4] if preferred is not None else sorted(anchors)[-4:]):windows.append((max(0x10000,(a-radius)&~7),(a+radius)&~7))
    merged=[]
    for a,b in windows:
        if merged and a<=merged[-1][1]:merged[-1]=(merged[-1][0],max(b,merged[-1][1]))
        else:merged.append((a,b))
    hits=set();count=0
    for a,n in mem.regions(True):
        for lo,hi in merged:
            start=max(a,lo);end=min(a+n,hi)
            if start>=end:continue
            if stop.is_set() or not mem.alive():return set(),count,False
            while start<end:
                if stop.is_set() or not mem.alive():return set(),count,False
                size=min(live.CHUNK,end-start);data=mem.read(start,size);count+=size
                if len(data)!=size:return set(),count,False
                for k in classes:
                    pat=struct.pack('<Q',k);i=data.find(pat)
                    while i>=0:
                        obj=start+i
                        if obj%8==0 and controller_links(mem,obj) in ('both','request_only','state_only'):
                            hits.add(obj)
                            if len(hits)>MAX_OBJECTS:return set(),count,False
                        i=data.find(pat,i+1)
                start+=size
    return hits,count,not stop.is_set() and mem.alive()
