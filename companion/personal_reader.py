"""Experimental personal state reader for the inspected build. No new memory search.
The generic Dictionary field order is present in the supplied metadata, but
inflated offsets/entry stride require live verification. Strict alternative
bucket and free-list crosschecks; never export contents or addresses.
"""
import re, struct
from . import live
from .card_reader import typed, int_array

MAX_ENTRIES=8192

# Read the field-description table directly, not by executing IL2CPP methods.
# Offsets confirmed against exports in the supported DLL: class fields +0x80,
# count +0x124, 32-byte FieldInfo, field name +0, offset +0x18,
# element class +0x40, boxed value instance size +0xf8.
DICT_NAMES=(b'_buckets',b'_entries',b'_count',b'_freeList',b'_freeCount',b'_version',b'_comparer',b'_keys',b'_values',b'_syncRoot')
ENTRY_NAMES=(b'hashCode',b'next',b'key',b'value')

def field_layout(mem,klass,names):
    nraw=mem.read(klass+0x124,2);ptr=live.u64(mem,klass+0x80)
    if len(nraw)!=2:return None,'metadata_unreadable'
    n=struct.unpack('<H',nraw)[0]
    if not n and not ptr:return None,'metadata_unavailable'
    if n!=len(names) or not live.valid_pointer(ptr):return None,'metadata_shape'
    raw=mem.read(ptr,n*32)
    if len(raw)!=n*32:return None,'metadata_unreadable'
    fields={}
    for i in range(n):
        name,t,parent,off=struct.unpack_from('<QQQi',raw,i*32)
        k=next((k for k in names if live.cstr(mem,name,k)),None)
        if k is None or k in fields or parent!=klass or not 16<=off<=128:return None,'metadata_field'
        fields[k]=off
    if mem.read(ptr,n*32)!=raw or live.u64(mem,klass+0x80)!=ptr or mem.read(klass+0x124,2)!=nraw:return None,'metadata_changed'
    return fields,'runtime_fields'

def dictionary(mem,p,boolean=False,details=None):
    details={} if details is None else details
    def reject(reason):
        details['reason']=reason
        return None,'layout_unconfirmed'
    if not typed(mem,p,b'Dictionary`2',b'System.Collections.Generic'):return None,'type_unavailable'
    klass=live.u64(mem,p)
    fields,mode=field_layout(mem,klass,DICT_NAMES)
    details['dictionary_layout']=mode
    if fields is None:
        if mode!='metadata_unavailable':return reject(mode)
        # Original RC13.3 fallback: only when field descriptors are absent.
        fields=dict(zip(DICT_NAMES,(16,24,32,36,40,44,48,56,64,72)))
        details['dictionary_layout']='legacy_candidate'
    widths=(8,8,4,4,4,4,8,8,8,8)
    def valid_offsets(fields,names,widths,limit):
        occupied=set()
        for k,w in zip(names,widths):
            o=fields[k];span=set(range(o,o+w))
            if o<0 or o+w>limit or o%w or span&occupied:return False
            occupied.update(span)
        return True
    if not valid_offsets(fields,DICT_NAMES,widths,144):return reject('dictionary_offsets')
    details['dictionary_field_offsets']={k.decode():fields[k] for k in DICT_NAMES[:6]}
    header_end=max(fields[k]+w for k,w in zip(DICT_NAMES[:6],widths[:6]))
    def sample():
        h=mem.read(p+16,header_end-16)
        if len(h)!=header_end-16:return None,'header_unreadable'
        buckets,entries,count,free,free_count,version=(struct.unpack_from('<Q' if w==8 else '<i',h,fields[k]-16)[0] for k,w in zip(DICT_NAMES[:6],widths[:6]))
        if not 0<=free_count<=count<=MAX_ENTRIES:return None,'header_counts'
        if not buckets and not entries and count==free_count==0:
            return (({},h,b'',b'',None),None) if free in (-1,0) else (None,'empty_header')
        if not typed(mem,buckets,b'Int32[]',b'System'):return None,'bucket_type'
        if not live.valid_pointer(entries):return None,'entry_reference'
        ak=live.u64(mem,entries);ek=live.u64(mem,ak+0x40)
        ef,em=field_layout(mem,ek,ENTRY_NAMES) if live.valid_pointer(ek) else (None,'metadata_unavailable')
        if ef is not None:
            # Value-type fields are boxed offsets; array elements omit object header.
            if live.u64(mem,ek+0x78)!=ek or not (live.class_named(mem,ek,b'Entry',None) or live.class_named(mem,ek,b'Entry`2',None)):return None,'element_type'
            size=live.i32(mem,ek+0xf8)
            if size is None:return None,'entry_size'
            stride=size-16;ef={k:v-16 for k,v in ef.items()}
            if not 16<=stride<=64 or stride%8 or not valid_offsets(ef,ENTRY_NAMES,(4,4,8,1 if boolean else 4),stride):return None,'entry_offsets'
        else:
            if em!='metadata_unavailable':return None,em
            if not any(typed(mem,entries,name,ns) for name in (b'Entry[]',b'Entry`2[]') for ns in (b'',b'System.Collections.Generic')):return None,'entry_array_type'
            stride=24;ef=dict(zip(ENTRY_NAMES,(0,4,8,16)));em='legacy_candidate'
        details['entry_layout']=em
        details['entry_stride']=stride
        details['entry_field_offsets']={k.decode():ef[k] for k in ENTRY_NAMES}
        bn=live.u64(mem,buckets+0x18);en=live.u64(mem,entries+0x18)
        if not 0<bn==en<=MAX_ENTRIES or count>en:return None,'array_lengths'
        br=mem.read(buckets+0x20,bn*4);er=mem.read(entries+0x20,count*stride) if count else b''
        if len(br)!=bn*4 or len(er)!=count*stride:return None,'array_unreadable'
        details['bucket_array_length']=bn
        details['bucket_markers']={'minus_one':any(v==-1 for (v,) in struct.iter_unpack('<i',br)),'zero':any(v==0 for (v,) in struct.iter_unpack('<i',br))}
        def unpack(j,k,fmt):return struct.unpack_from(fmt,er,j*stride+ef[k])[0]
        # Bucket heads may be zero-based (-1 = empty) or one-based
        # (0 = empty). Entry next remains a zero-based index. Some runtimes
        # encode the free-list links as -3-next instead of using hash=-1.
        # Do not infer identity or occupancy from the physical array position.
        def decode_chains(one_based,encoded_free):
            used=set();removed=set();out={}
            for b,(head,) in enumerate(struct.iter_unpack('<i',br)):
                j=head-1 if one_based else head
                while j!=-1:
                    if not 0<=j<count or j in used:return None,'bucket_chain'
                    hashcode=unpack(j,b'hashCode','<I' if encoded_free else '<i');nxt=unpack(j,b'next','<i')
                    if hashcode<0 or hashcode%bn!=b:return None,'bucket_hash'
                    key=live.managed_string(mem,unpack(j,b'key','<Q'),128)
                    if not key or not key.isprintable() or key in out:return None,'entry_key'
                    v=unpack(j,b'value','<B' if boolean else '<i')
                    if boolean and v not in (0,1):return None,'entry_boolean'
                    out[key]=bool(v) if boolean else v;used.add(j);j=nxt
            j=free
            while j!=-1:
                if not 0<=j<count or j in used or j in removed:return None,'free_chain'
                nxt=unpack(j,b'next','<i')
                if encoded_free:
                    if nxt>-2:return None,'free_encoding'
                    nxt=-3-nxt
                elif unpack(j,b'hashCode','<i')!=-1:return None,'free_hash'
                removed.add(j);j=nxt
            if len(removed)!=free_count or len(used)+len(removed)!=count:return None,'coverage'
            return out,None
        successes=[];failures={}
        for name,one_based,encoded_free in (('zero_based',False,False),('one_based',True,False),('one_based_encoded_free',True,True)):
            out,why=decode_chains(one_based,encoded_free)
            if out is None:failures[name]=why
            else:successes.append((name,out))
        details['chain_failures']=failures
        if not successes:return None,failures['zero_based']
        if any(out!=successes[0][1] for _,out in successes[1:]):return None,'ambiguous_bucket_layout'
        modes=tuple(name for name,_ in successes);out=successes[0][1]
        details['chain_modes']=list(modes)
        if mem.read(p+16,len(h))!=h or live.u64(mem,buckets+0x18)!=bn or live.u64(mem,entries+0x18)!=en or live.u64(mem,p)!=klass or live.u64(mem,entries)!=ak or live.u64(mem,ak+0x40)!=ek:return None,'changed_during_sample'
        return (out,h,br,er,(stride,ef,modes)),None
    a,reason=sample()
    if a is None:return reject(reason)
    b,reason=sample()
    if a!=b:return None,'changed_during_sample'
    if mode=='runtime_fields' and field_layout(mem,klass,DICT_NAMES)[0]!=fields:return None,'changed_during_sample'
    details['reason']='validated_chains'
    return a[0],'stable_candidate'


def bag_sample(mem,p):
    if not typed(mem,p,b'EstadoMochila',b'Dw3.Nucleo'):return None
    raw=mem.read(p+0x10,28)
    if len(raw)!=28 or raw!=mem.read(p+0x10,28):return None
    expansions,capacity=struct.unpack_from('<ii',raw)
    if not 0<=expansions<=100 or not 1<=capacity<=1000:return None
    # Nullable<Int32> layout is a candidate: hasValue then aligned value.
    if raw[8] not in (0,1) or raw[16] not in (0,1) or raw[20] not in (0,1):return None
    used=struct.unpack_from('<i',raw,12)[0] if raw[8] else None
    price=struct.unpack_from('<i',raw,24)[0] if raw[20] else None
    if (used is not None and not 0<=used<=capacity) or (price is not None and not 0<=price<=100000000):return None
    return {'expansions':expansions,'capacity':capacity,'used':used,'next_expansion':bool(raw[16]),'next_price':price}


def equipment_sample(mem,base):
    p=live.u64(mem,base+0x40)
    if not typed(mem,p,b'List`1',b'System.Collections.Generic'):return None
    h=mem.read(p+0x10,16)
    if len(h)!=16:return None
    arr,n,version=struct.unpack('<Qii',h)
    if not 1<=n<=3 or not n<=live.u64(mem,arr+0x18)<=4096:return None
    raw=mem.read(arr+0x20,n*8)
    if len(raw)!=n*8:return None
    result={}
    for (obj,) in struct.iter_unpack('<Q',raw):
        if not typed(mem,obj,b'DigimonPartida',b'Dw3.Pelea'):return None
        idx=live.i32(mem,obj+0x10);ptr=live.u64(mem,obj+0xb0)
        vals,shape=int_array(mem,ptr,32)
        if idx is None or idx<0 or str(idx) in result or vals is None or shape!='Int32[]' or any(not -1<=v<=0xffff for v in vals):return None
        if live.u64(mem,obj+0xb0)!=ptr or int_array(mem,ptr,32)[0]!=vals:return None
        result[str(idx)]=vals
    if live.u64(mem,base+0x40)!=p or mem.read(p+0x10,16)!=h or mem.read(arr+0x20,n*8)!=raw:return None
    return result


def item_counts(values):
    # Match exact IDs only. Profiles contain special encoded IDs (e.g. 0x8004).
    # Do not silently mask bits, merge aliases or assign unknown items a count.
    counts={};unmapped=0
    for k,v in values.items():
        m=re.fullmatch(r'dw3:obj:0x([0-9a-fA-F]{1,6})',k)
        if m is None:unmapped+=1;continue
        idx=int(m[1],16)
        if not 1<=idx<=0xffff or str(idx) in counts or type(v) is not int or not 0<=v<=999999:return None,unmapped
        counts[str(idx)]=v
    return counts,unmapped


class PersonalReader:
    def __init__(self):self.key=None;self.pending={};self.last={};self.changes={};self.item_events={"increased":0,"decreased":0,"new":0,"removed":0}
    def reset(self):self.__init__()
    def read(self,mem,root,binding,known):
        if self.key!=root:self.reset();self.key=root
        data={};report={};base=root[0];field=binding[1]
        if live.active_binding(mem,*root,[field],known)!=binding:self.pending={};return None,{'status':'anchor_lost'}
        h=live.u64(mem,base+0x20);bag=live.u64(mem,base+0x60)
        candidates={}
        if typed(mem,h,b'EstadoHistoria',b'Dw3.Nucleo'):
            for k,off,is_bool in [('objects',0x30,False),('flags',0x18,True),('vars',0x20,False)]:
                ptr=live.u64(mem,h+off);details={};v,st=dictionary(mem,ptr,is_bool,details);report[k+'_layout']=details
                if live.u64(mem,h+off)!=ptr:v=None;st='changed_during_sample'
                report[k]=st
                if v is not None:candidates[k]=v
            if 'objects' in candidates:
                counts,unknown=item_counts(candidates.pop('objects'))
                report['object_keys_unmapped']=unknown
                if counts is not None:candidates['items']=counts
                else:report['objects']='id_layout_unconfirmed'
            scenario=live.i32(mem,h+0x10)
            if scenario is not None and 0<=scenario<=1000 and live.i32(mem,h+0x10)==scenario:candidates['scenario']=scenario
        else:report['history']='unavailable'
        b=bag_sample(mem,bag);e=equipment_sample(mem,base)
        if b is not None and live.u64(mem,base+0x60)==bag:candidates['bag']=b
        if e is not None:candidates['equipment']=e
        if live.u64(mem,base+0x20)!=h or live.active_binding(mem,*root,[field],known)!=binding:self.pending={};return None,{'status':'anchor_lost'}
        for k in ('items','flags','vars','scenario','bag','equipment'):
            if k not in candidates:
                self.pending.pop(k,None);report.setdefault(k,'unavailable');continue
            v=candidates[k]
            if k in self.pending and self.pending[k]==v:
                data[k]=v;report[k]='stable_candidate'
                if k in self.last and self.last[k]!=v:
                    self.changes[k]=self.changes.get(k,0)+1
                    if k=='items':
                        old=self.last[k]
                        for i in set(old)|set(v):
                            a,b=old.get(i,0),v.get(i,0)
                            if b>a:self.item_events['increased']+=1
                            if b<a:self.item_events['decreased']+=1
                            if a==0 and b>0:self.item_events['new']+=1
                            if a>0 and b==0:self.item_events['removed']+=1
                self.last[k]=v
            else:report[k]='stabilizing'
            self.pending[k]=v
        report['changes']=dict(self.changes);report['item_change_events']=dict(self.item_events)
        report['status']='experimental' if data else 'waiting'
        return data,report
