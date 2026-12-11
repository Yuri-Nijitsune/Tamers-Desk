"""Read-only bounded Equipo reader, port of supplied party_inspector.py.
Only active slots; no raw blocks, account data or coordinates. Layout candidates.
"""
import struct
from . import live


def team_sample(mem, base, klass):
    layout=live.reader_build.for_memory(mem).team_layout
    if layout is None:return None
    def exact(a,n):
        data=mem.read(a,n)
        if len(data)!=n: raise ValueError('short_read')
        return data
    def ptr(a): return struct.unpack('<Q',exact(a,8))[0]
    try:
        if not live.persistent_valid(mem,base,klass):return None
        p=ptr(base+layout.save_list); k=ptr(p)
        if not live.class_named(mem,k,*layout.list_type):return None
        header=exact(p+layout.list_header,16); arr,n,version=struct.unpack('<Qii',header)
        if not 1<=n<=3 or not n<=ptr(arr+layout.array_length)<=4096:return None
        raw=exact(arr+layout.array_items,n*8); slots=[]; checks=[]
        for (obj,) in struct.iter_unpack('<Q',raw):
            c=ptr(obj)
            if not live.class_named(mem,c,*layout.member_type):return None
            ids=exact(obj+layout.member_ids,16); idx,species,nameptr=struct.unpack('<iiQ',ids)
            stats=exact(obj+layout.member_stats,24); level,exp,hp,hmax,mp,mmax=struct.unpack('<6i',stats)
            name=live.managed_string(mem,nameptr,80)
            if not name or not name.isprintable() or not (idx>=0 and species>=0 and exp>=0 and 1<=level<=999 and 0<=hp<=hmax<=1000000 and hmax>0 and 0<=mp<=mmax<=1000000):return None
            slots.append(dict(index=idx,species=species,name=name,level=level,exp=exp,hp=hp,hp_max=hmax,mp=mp,mp_max=mmax))
            checks.append((obj,c,ids,stats,nameptr,name))
        if len({s['index'] for s in slots})!=n:return None
        if len({x[0] for x in checks})!=n:return None
        for obj,c,ids,stats,nameptr,name in checks:
            if ptr(obj)!=c or exact(obj+layout.member_ids,16)!=ids or exact(obj+layout.member_stats,24)!=stats or live.managed_string(mem,nameptr,80)!=name:return None
        if ptr(base+layout.save_list)!=p or exact(p+layout.list_header,16)!=header or exact(arr+layout.array_items,n*8)!=raw or not live.persistent_valid(mem,base,klass):return None
        return slots
    except (ValueError,OSError,OverflowError,struct.error):return None


class PartyState:
    def __init__(self):self.pending=None;self.count=0;self.last=None
    def observe(self, sample):
        if not sample:self.pending=None;self.count=0;return None
        key=tuple((s['index'],s['species'],s['name']) for s in sample)
        self.count=self.count+1 if key==self.pending else 1;self.pending=key
        if self.count<2:return None
        self.last=sample;return sample
