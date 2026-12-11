"""Read-only inventory sampling for the tested assembly; no process ownership."""
import struct, re
EXPECTED = '6cf482ac75fb4decbeb183848b8004b259d060479a99fba96ddc0f8e190605f9'
def decode(read, root):
    def u64(a): return struct.unpack('<Q',read(a,8))[0]
    def i32(a): return struct.unpack('<i',read(a,4))[0]
    def ptr(a):
        v=u64(a)
        if not 0x10000<=v<0x800000000000 or v%8: raise ValueError('invalid pointer')
        return v
    def string(a):
        n=i32(a+0x10)
        if not 0<n<=256: raise ValueError('invalid key length')
        return read(a+0x14,n*2).decode('utf-16-le')
    history=ptr(root+0x20); d=ptr(history+0x30)
    # Standard IL2CPP Dictionary layout: hypothesis, not live verified.
    entries=u64(d+0x18); count=i32(d+0x20); free=i32(d+0x28); version=i32(d+0x2c)
    if not 0<=free<=count<=100000: raise ValueError('invalid dictionary counts')
    items={}
    if count:
        entries=ptr(d+0x18); capacity=u64(entries+0x18)
        if not count<=capacity<=100000: raise ValueError('invalid array capacity')
        for i in range(count):
            h,n,k,v=struct.unpack('<iiQi4x',read(entries+0x20+i*24,24))
            if h<0: continue
            if not k or v<0: raise ValueError('invalid entry')
            key=string(k)
            if key in items: raise ValueError('duplicate key')
            items[key]=v
    if len(items)!=count-free: raise ValueError('entry count mismatch')
    if (ptr(root+0x20),ptr(history+0x30),u64(d+0x18),i32(d+0x20),i32(d+0x28),i32(d+0x2c))!=(history,d,entries,count,free,version): raise ValueError('inventory changed during read')
    return {'status':'candidate_snapshot','items':items,'count':count,'free':free,'layout_live_verified':False}

def sample(mem, root, assembly_sha256):
    if assembly_sha256 != EXPECTED:
        return None, 'unsupported_assembly'
    def read(a,n):
        b=mem.read(a,n)
        if len(b)!=n: raise OSError('short read')
        return b
    try:
        a=decode(read,root); b=decode(read,root)
        if a!=b: return None,'unstable'
        counts={}
        for k,v in a['items'].items():
            m=re.fullmatch(r'dw3:obj:0x([0-9a-fA-F]{1,6})',k)
            if not m: return None,'unknown_key'
            i=int(m[1],16)
            if not 1<=i<=65535 or str(i) in counts or not 0<=v<=999999: return None,'invalid_item'
            counts[str(i)]=v
        return counts,'stable_candidate'
    except (OSError,ValueError,struct.error,OverflowError):
        return None,'unavailable'


def active_sample(mem,root,binding,known,assembly):
    from . import live
    if live.active_binding(mem,*root,[binding[1]],known)!=binding:
        return None,{'items':'anchor_lost'}
    history=live.u64(mem,root[0]+0x20)
    if not live.class_named(mem,live.u64(mem,history),b'EstadoHistoria',b'Dw3.Nucleo'):
        return None,{'items':'history_type_unavailable'}
    dictionary=live.u64(mem,history+0x30)
    if not live.class_named(mem,live.u64(mem,dictionary),b'Dictionary`2',b'System.Collections.Generic'):
        return None,{'items':'dictionary_type_unavailable'}
    counts,status=sample(mem,root[0],assembly)
    if live.active_binding(mem,*root,[binding[1]],known)!=binding or live.u64(mem,root[0]+0x20)!=history or live.u64(mem,history+0x30)!=dictionary:
        return None,{'items':'anchor_lost'}
    return ({'items':counts} if counts is not None else None),{'items':status}
