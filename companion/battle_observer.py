"""Experimental independent hint from the already validated CampoRaiz.

Offsets are metadata candidates for the supported build, not proven semantics.
A counter increase requests discovery; it never establishes battle activity.
No raw counters, pointers or player data are exported by status().
"""
from . import live

COUNTER_OFFSET=0x194  # <PeleasPedidas>k__BackingField

class BattleObserver:
    def __init__(self):
        self.reset()

    def reset(self):
        self.anchor=None;self.counter=None;self.state='unknown';self.hints=0;self.resets=0

    def sample(self,mem,base,field_root):
        def invalid():
            self.anchor=None;self.counter=None;self.state='unknown';return False
        if not base or not field_root or not live.persistent_valid(mem,*base) or not live.field_root_valid(mem,field_root,base[0]):
            return invalid()
        first=live.i32(mem,field_root+COUNTER_OFFSET)
        second=live.i32(mem,field_root+COUNTER_OFFSET)
        if first is None or first<0 or first!=second or not live.field_root_valid(mem,field_root,base[0]) or not live.persistent_valid(mem,*base):
            return invalid()
        anchor=(base,field_root)
        if anchor!=self.anchor or self.counter is None:
            self.anchor=anchor;self.counter=first;self.state='baseline';return False
        delta=first-self.counter;self.counter=first
        if 0<delta<=100:
            self.hints+=1;self.state='counter_increased';return True
        if delta:
            self.resets+=1;self.state='baseline_reset';return False
        self.state='monitoring';return False

    def status(self):
        return dict(battle_observer_state=self.state,battle_observer_hints=self.hints,battle_observer_resets=self.resets,battle_observer_verified=False)


class EncounterMethodEvidence:
    """Only a temporal interaction hint, not proof of encounter category."""
    def __init__(self):self.field=None;self.recent={};self.hint='unknown';self.current={}
    def sample(self,mem,root,field,hint=False):
        import time
        now=time.monotonic()
        if not field or not live.field_root_valid(mem,field,root[0]):return
        if self.field!=field:self.field=field;self.recent={};self.current={};self.hint='unknown'
        for name,offset,cls,active in [('fishing',0x288,b'PescaCampo',0x88),('kicking',0x20,b'ArbolesCampo',0x3c)]:
            p=live.u64(mem,field+offset)
            if not live.class_named(mem,live.u64(mem,p),cls,b'Dw3.Campo') or live.u64(mem,p+0x20)!=field:
                self.current[name]='unavailable';continue
            v=mem.read(p+active,1)
            if v not in (b'\0',b'\1') or mem.read(p+active,1)!=v or live.u64(mem,field+offset)!=p:
                self.current[name]='unavailable';continue
            self.current[name]='active' if v==b'\1' else 'inactive'
            if v==b'\1':self.recent[name]=now
        if hint:
            near=[n for n,t in self.recent.items() if now-t<=5]
            self.hint='recent_'+near[0]+'_activity' if len(near)==1 else 'ambiguous' if near else 'unknown'
    def status(self):return {'encounter_interaction':dict(self.current),'encounter_method_hint':self.hint,'encounter_method_verified':False}
