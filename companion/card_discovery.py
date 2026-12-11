"""Read-only class discovery for the exact selected 0.2.7 profile.
Separate process handle; no historical RVAs or unbound collection objects.
"""
import threading, time, struct
from . import live, reader_build
from .reader_profiles.historical import STATIC_SLOTS, STATIC_FIELDS

TYPES={name:ns for name,_,_,ns in STATIC_SLOTS if name!='ReporteBugHud'}
class CardDiscovery:
    def __init__(self,pid,game,profile):
        self.pid=pid;self.game=game;self.profile=profile;self.stop=threading.Event()
        self.classes={};self.phase='waiting';self.worker=None;self.next_scan=0
    def tick(self):
        if self.stop.is_set() or (self.worker and self.worker.is_alive()) or time.monotonic()<self.next_scan:return
        self.next_scan=time.monotonic()+120
        self.worker=threading.Thread(target=self.discover,daemon=True);self.worker.start()
    def discover(self):
        mem=None
        try:
            mem=live.WindowsMemory(self.pid,self.game);mem.reader_profile=self.profile
            if self.profile is not reader_build.PRANEXWORLD_027:return
            self.phase='class_names'
            hits=live.scan(mem,[n.encode()+b'\0' for n in TYPES],self.stop)
            names={a for a in hits if any(live.cstr(mem,a,n.encode()) for n in TYPES)}
            if not names or len(names)>128:self.phase='names_unavailable';return
            self.phase='class_references'
            refs=live.scan(mem,[struct.pack('<Q',a) for a in names],self.stop,writable=True,aligned=True)
            found={n:set() for n in TYPES}
            for a in refs:
                k=a-self.profile.map_layout.class_name
                if live.u64(mem,k+0x78)!=k:continue
                for n,ns in TYPES.items():
                    if live.class_named(mem,k,n.encode(),ns):found[n].add(k)
            self.classes={n:next(iter(v)) for n,v in found.items() if len(v)==1}
            self.phase='classes_found' if self.classes else 'classes_unavailable'
        except Exception as e:self.phase='discovery_'+type(e).__name__
        finally:
            self.next_scan=time.monotonic()+120
            if mem:mem.close()
    def block(self,mem,name):
        k=self.classes.get(name,0)
        if not k or not live.class_named(mem,k,name.encode(),TYPES[name]) or live.u64(mem,k+0x78)!=k:return 0
        p=live.u64(mem,k+STATIC_FIELDS)
        return p if live.valid_pointer(p) and live.u64(mem,k+STATIC_FIELDS)==p else 0
    def get(self,mem,name,offset=0):
        p=self.block(mem,name)
        if not p:return 0
        v=live.u64(mem,p+offset)
        return v if live.valid_pointer(v) and self.block(mem,name)==p else 0
    def status(self,mem):
        return {'strategy':'background_typed_classes','phase':self.phase,'class_status':{n:'static_fields_candidate' if self.block(mem,n) else 'unavailable' for n in TYPES}}
    def close(self):self.stop.set()
