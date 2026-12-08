"""Read-only field position candidate from existing validated player actor.
Offsets and float layout correspond to supplied actor_tracker/game_state_reader.
No coordinate scanning, logging or automated movement. Geometry bounds in bridge.
"""
import math,struct
from . import live

def sample(mem,root,binding,known):
    try:
        stage,field=binding
        if live.active_binding(mem,*root,(field,),known)!=binding:return None
        actor=live.u64(mem,field+0xa0);klass=live.u64(mem,actor)
        if not live.class_named(mem,klass,b'ActorCampo',b'Dw3.Campo'):return None
        data=mem.read(actor+0x28,16)
        if len(data)!=16:return None
        aid,x,z,d=struct.unpack('<iffi',data)
        if aid!=2 or not (math.isfinite(x) and math.isfinite(z) and 0<=x<10000 and 0<=z<10000 and 0<=d<=7):return None
        if live.u64(mem,field+0xa0)!=actor or live.u64(mem,actor)!=klass or live.active_binding(mem,*root,(field,),known)!=binding:return None
        return dict(stage=stage,x=round(x,1),z=round(z,1),direction=d)
    except (OSError,ValueError,TypeError,OverflowError,struct.error):return None
