"""Read-only field position candidate from existing validated player actor.
Offsets and float layout correspond to supplied actor_tracker/game_state_reader.
No coordinate scanning, logging or automated movement. Geometry bounds in bridge.
"""
import math,struct
from . import live

def sample(mem,root,binding,known):
    profile=live.reader_build.for_memory(mem)
    layout=profile.position_layout
    field_layout=profile.map_layout
    if layout is None or field_layout is None:return None
    try:
        stage,field=binding
        if live.active_binding(mem,*root,(field,),known)!=binding:return None
        actor=live.u64(mem,field+field_layout.field_actor);klass=live.u64(mem,actor)
        if not live.class_named(mem,klass,*field_layout.actor_type):return None
        data=mem.read(actor+layout.actor_sample,16)
        if len(data)!=16:return None
        aid,x,z,d=struct.unpack('<iffi',data)
        if aid!=field_layout.player_id or not (math.isfinite(x) and math.isfinite(z) and 0<=x<layout.coordinate_limit and 0<=z<layout.coordinate_limit and 0<=d<=7):return None
        if live.u64(mem,field+field_layout.field_actor)!=actor or live.u64(mem,actor)!=klass or live.active_binding(mem,*root,(field,),known)!=binding:return None
        return dict(stage=stage,x=round(x,1),z=round(z,1),direction=d)
    except (OSError,ValueError,TypeError,OverflowError,struct.error):return None
