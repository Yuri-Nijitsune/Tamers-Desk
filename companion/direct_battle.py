"""RC9.1: bounded read-only direct-link *evidence*, not a discovery authority.

Offsets of named fields originate in field_offsets.json (supported build).
Class-header offsets are hypotheses only: learn exact reference coincidences
with a separately validated controller. Never export addresses, raw bytes or
managed strings, and never allow this observer to publish a battle candidate.
"""
import struct
import time
from . import live

ROOT_FIELDS=(('_datosPelea',0x58),('_genDatosPelea',0x60),('DatosPeleaDisco',0x68),
             ('Motor',0x70),('_resultadoPelea',0x188),('_encuentros',0x278),('_pesca',0x288))
CLASS_HEADER_BYTES=0x140
MAX_ROUTES=12
MAX_VALIDATION_CANDIDATES=4
CONTROLLER='Dw3.PeleaVisual.ControladorPelea'
REQUEST='Dw3.PeleaVisual.SolicitudPelea'
STATE='Dw3.Pelea.EstadoPelea'


def pointer(mem,addr):
    b=mem.read(addr,8)
    if len(b)!=8:return None
    return struct.unpack('<Q',b)[0]


def typed(mem,obj):
    from .battle import type_label
    return 'unreadable' if obj is None else type_label(mem,obj)


class DirectEvidence:
    def __init__(self):
        self.routes=set();self.last_poll=-1e9;self.revision=0;self.samples=0;self.latest={};self.history=[]
        self.hint=None;self.first={};self.learned_for=None;self.confirmed=None;self.comparison={}

    def new_hint(self,started):
        if started!=self.hint:
            self.hint=started;self.first={};self.comparison={}

    def _record(self,shape):
        if shape==self.latest:return
        self.latest=shape;self.revision+=1
        self.history=(self.history+[dict(revision=self.revision,**shape)])[-24:]

    def _route_value(self,mem,klass,offset,indirect):
        value=pointer(mem,klass+offset)
        if indirect:
            if not live.valid_pointer(value):return None
            return pointer(mem,value)
        return value

    def confirm(self,mem,base,ctrl,enemy):
        """Only called after the original three-sample validation and map recheck."""
        from .battle import named,activity_snapshot,list_members,stable_list
        if not live.persistent_valid(mem,*base) or not named(mem,ctrl,b'ControladorPelea',b'Dw3.PeleaVisual'):return
        phase,token=activity_snapshot(mem,ctrl)
        if phase!='active_candidate':return
        state=token[0];req=pointer(mem,ctrl+0x20);klass=pointer(mem,ctrl)
        if not live.valid_pointer(klass):return
        if self.learned_for!=(ctrl,state,req):
            self.learned_for=(ctrl,state,req)
            targets={ctrl:CONTROLLER,state:STATE}
            if named(mem,req,b'SolicitudPelea',b'Dw3.PeleaVisual'):targets[req]=REQUEST
            header=mem.read(klass,CLASS_HEADER_BYTES)
            if len(header)==CLASS_HEADER_BYTES:
                for offset in range(0,CLASS_HEADER_BYTES,8):
                    value=struct.unpack_from('<Q',header,offset)[0]
                    for indirect in (False,True):
                        p=value if not indirect else pointer(mem,value) if live.valid_pointer(value) else None
                        if p in targets and self._route_value(mem,klass,offset,indirect)==p and len(self.routes)<MAX_ROUTES:
                            self.routes.add((klass,offset,indirect,targets[p]))
        # DirectorAcciones -> DirectorActor.Luchador -> Combatiente. The original
        # validation remains authoritative; compare against its actual active slot.
        actor=pointer(mem,token[2]+0x40);actor_kind=typed(mem,actor)
        if actor_kind=='Dw3.PeleaVisual.DirectorActor':luchador=pointer(mem,actor+0x10)
        else:luchador=actor
        comparison={'director_actor_type':actor_kind,'luchador_type':typed(mem,luchador),
                    'luchador_matches_active_slot':False}
        try:
            members,check=list_members(mem,live.u64(mem,state+0x28))
            comparison['luchador_matches_active_slot']=bool(luchador in members and named(mem,luchador,b'Combatiente')
                and live.i32(mem,luchador+0x14)==enemy.get('slot') and stable_list(mem,check)
                and pointer(mem,token[2]+0x40)==actor and (actor_kind!='Dw3.PeleaVisual.DirectorActor' or pointer(mem,actor+0x10)==luchador))
        except (OSError,ValueError,TypeError,OverflowError,struct.error):pass
        if activity_snapshot(mem,ctrl)!=(phase,token):return
        self.confirmed=ctrl
        comparison['direct_validated_before_reference']=ctrl in self.first
        if ctrl in self.first:comparison['direct_seconds_after_hint']=self.first[ctrl]
        self.comparison=comparison
        self.hint=None;self.first={}
        self.last_poll=-1e9  # capture changed evidence promptly
        return True

    def poll(self,mem,base,field_root,classes,*,force=False):
        from .battle import named,activity_snapshot,combat_sample
        now=time.monotonic()
        if not force and now-self.last_poll<1:return
        self.last_poll=now
        if not base or not mem.alive() or not live.persistent_valid(mem,*base):return
        self.samples+=1
        root_links={};routes=[];found=set()
        if field_root and live.field_root_valid(mem,field_root,base[0]):
            for name,offset in ROOT_FIELDS:
                p=pointer(mem,field_root+offset);kind=typed(mem,p)
                if pointer(mem,field_root+offset)!=p:kind='changed'
                root_links[name]=kind
                if kind==CONTROLLER:found.add(p)
                if kind=='Dw3.PeleaVisual.FinPelea':
                    state=pointer(mem,p+0x20)
                    root_links[name+'.Estado']=typed(mem,state)
            if not live.field_root_valid(mem,field_root,base[0]):root_links={};found.clear()
        for klass,offset,indirect,expected in sorted(self.routes):
            if klass not in classes or not live.class_named(mem,klass,b'ControladorPelea',b'Dw3.PeleaVisual'):continue
            p=self._route_value(mem,klass,offset,indirect);kind=typed(mem,p)
            if self._route_value(mem,klass,offset,indirect)!=p:kind='changed'
            routes.append({'class_offset':hex(offset),'indirect':indirect,'expected':expected,'type':kind})
            if expected==CONTROLLER and kind==CONTROLLER:found.add(p)
        valid=set()
        for ctrl in (sorted(found) if len(found)<=MAX_VALIDATION_CANDIDATES else ()):
            phase,token=activity_snapshot(mem,ctrl)
            if phase!='active_candidate':continue
            value,_=combat_sample(mem,ctrl,*base,allow_copy=True)
            if value and activity_snapshot(mem,ctrl)==(phase,token):
                valid.add(ctrl)
                if self.hint is not None and ctrl not in self.first and len(self.first)<32:
                    self.first[ctrl]=round(max(0,now-self.hint),3)
        shape={'root_links':root_links,'class_reference_hypotheses':routes,
               'typed_controller_count':len(found),'validated_controller_count':len(valid),
               'validation_limit_reached':len(found)>MAX_VALIDATION_CANDIDATES,
               'reference_controller_matches':self.confirmed in valid if self.confirmed else None,
               'comparison':dict(self.comparison)}
        self._record(shape)

    def status(self):
        return {'battle_direct_revision':self.revision,'battle_direct_samples':self.samples,
                'battle_direct_evidence':dict(self.latest),'battle_direct_history':list(self.history),
                'battle_direct_experimental':True}
