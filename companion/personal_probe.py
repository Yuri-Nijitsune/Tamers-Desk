"""Bounded read-only samples on an already validated active save. No new scans.
BIT offset is previously observed; other field offsets are metadata candidates only.
No raw personal data (except BIT, kept in memory only), addresses, flags or item values exported.
"""
def sample(mem, root, binding, known):
    from .live import active_binding, i32, u64, class_named
    base,klass=root;stage,field=binding
    if active_binding(mem,base,klass,[field],known)!=binding:return None,{}
    bits=i32(mem,base+0x58)
    history=u64(mem,base+0x20)
    valid_history=bool(history and history%8==0 and class_named(mem,u64(mem,history),b'EstadoHistoria',b'Dw3.Nucleo'))
    def shape(ptr):
        if not ptr or ptr%8:return 'unavailable'
        k=u64(mem,ptr)
        if not k:return 'unavailable'
        for n in (b'Dictionary`2',b'List`1',b'HashSet`1'):
            if class_named(mem,k,n,b'System.Collections.Generic'):return n.decode('ascii')
        for n in (b'Int32[]',b'UInt32[]',b'UInt16[]',b'Byte[]',b'Boolean[]',b'String[]'):
            if class_named(mem,k,n,b'System'):return n.decode('ascii')
        return 'unverified'
    result={'history':'typed' if valid_history else 'unverified','flags_container':'unavailable','objects_container':'unavailable','vars_container':'unavailable','mochila_reference':'unavailable','equipment_container_types':[],'collection':'no_verified_anchor'}
    if valid_history:
        result['flags_container']=shape(u64(mem,history+0x18))
        result['objects_container']=shape(u64(mem,history+0x30))
        result['vars_container']=shape(u64(mem,history+0x20))
    # Metadata candidates: type-only probes on the already known save and active team.
    # Mochila might be an integer instead; never interpret an untyped value.
    result['mochila_reference']=shape(u64(mem,base+0x60))
    team=u64(mem,base+0x40)
    if team and class_named(mem,u64(mem,team),b'List`1',b'System.Collections.Generic'):
        arr=u64(mem,team+0x10);count=i32(mem,team+0x18);version=i32(mem,team+0x1c)
        capacity=u64(mem,arr+0x18) if arr else None
        if type(count) is int and 1<=count<=3 and type(capacity) is int and count<=capacity<=4096:
            slots=[u64(mem,arr+0x20+i*8) for i in range(count)];types=[]
            if all(p and class_named(mem,u64(mem,p),b'DigimonPartida',b'Dw3.Pelea') for p in slots):
                types=[shape(u64(mem,p+0xb0)) for p in slots]
            if u64(mem,base+0x40)==team and u64(mem,team+0x10)==arr and i32(mem,team+0x18)==count and i32(mem,team+0x1c)==version and slots==[u64(mem,arr+0x20+i*8) for i in range(count)]:
                result['equipment_container_types']=sorted(set(types))
    # No contents, raw addresses or generic search.
    if active_binding(mem,base,klass,[field],known)!=binding or (valid_history and u64(mem,base+0x20)!=history):return None,{}
    second=i32(mem,base+0x58)
    bits=bits if type(bits) is int and bits>=0 and bits==second else None
    result['bits_status']='stable_candidate' if bits is not None else 'unavailable'
    return bits,result
