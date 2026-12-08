"""Experimental, bounded collection reader. Metadata candidates, not field-verified.
Read only active field-linked session, no account fields, server calls or process writes.
"""
import struct
import time
from .live import active_binding, class_named, u64, i32, managed_string

NS=b'Dw3.Cartas.Nucleo'; RED=b'Dw3.Red'; CARD_MAX=316
SUPPORTED_BUILD='7e955cb53b2a10b25efa9e78da6ca8531c84ed35e00989a95150a1e088c22e01'

def typed(mem,p,name,ns):
    return bool(p and p%8==0 and class_named(mem,u64(mem,p),name,ns))

def byte(mem,p):
    b=mem.read(p,1);return b[0] if len(b)==1 else None

def int_array(mem,p,limit):
    """Only explicitly typed primitive arrays; no guessed generic layout."""
    for name,fmt,width in ((b'Int32[]','i',4),(b'UInt32[]','I',4),(b'UInt16[]','H',2),(b'Byte[]','B',1)):
        if typed(mem,p,name,b'System'):
            n=u64(mem,p+0x18)
            if len(mem.read(p+0x18,8))!=8 or not 0<=n<=limit:return None,name.decode()
            raw=mem.read(p+0x20,n*width)
            if len(raw)!=n*width or len(mem.read(p+0x18,8))!=8 or u64(mem,p+0x18)!=n:return None,name.decode()
            return list(struct.unpack('<'+str(n)+fmt,raw)),name.decode()
    for name in (b'Dictionary`2',b'List`1',b'HashSet`1'):
        if typed(mem,p,name,b'System.Collections.Generic'):return None,name.decode()
    return None,'unsupported_or_missing'

def folder_data(mem,p):
    if not p:return None,'unavailable'
    # Array or List<CarpetaCartas> with each non-null object individually typed.
    if typed(mem,p,b'CarpetaCartas[]',NS):
        arr=p;n=u64(mem,arr+0x18);version=None
    elif typed(mem,p,b'List`1',b'System.Collections.Generic'):
        arr=u64(mem,p+0x10);n=i32(mem,p+0x18);version=i32(mem,p+0x1c)
        if not typed(mem,arr,b'CarpetaCartas[]',NS) or type(n) is not int or n>u64(mem,arr+0x18) or version is None:return None,'unsupported_list'
    else:return None,'unsupported_or_missing'
    if not 0<=n<=32 or len(mem.read(arr+0x18,8))!=8:return None,'invalid_length'
    ptrs=[u64(mem,arr+0x20+i*8) for i in range(n)];out=[]
    if len(mem.read(arr+0x20,n*8))!=n*8:return None,'unreadable'
    for i,ptr in enumerate(ptrs):
        if not ptr:continue
        if not typed(mem,ptr,b'CarpetaCartas',NS):return None,'invalid_folder'
        nameptr=u64(mem,ptr+0x10);cards_ptr=u64(mem,ptr+0x18)
        name=managed_string(mem,nameptr,80);cards,_=int_array(mem,cards_ptr,128)
        if name is None or not name.isprintable() or cards is None or any(not 1<=c<=CARD_MAX for c in cards):return None,'unsupported_folder_data'
        if u64(mem,ptr+0x10)!=nameptr or u64(mem,ptr+0x18)!=cards_ptr:return None,'changed'
        out.append({'slot':i,'name':name,'cards':cards})
    if ptrs!=[u64(mem,arr+0x20+i*8) for i in range(n)] or (version is not None and (u64(mem,p+0x10)!=arr or i32(mem,p+0x18)!=n or i32(mem,p+0x1c)!=version)):return None,'changed'
    return out,'typed_candidate'

# Static routes from the supplied declared types. No use of EstadoPartida.Online,
# SesionRed.Cartas (PvP) or CampoRaiz._guardado (deferred save).
class CardReader:
    def __init__(self,locator=None):
        self.locator=locator;self.key=None;self.previous=None;self.report={};self.data=None
    def reset(self):
        self.key=None;self.previous=None;self.data=None;self.report={}
    def routes(self,mem,root,field):
        if not self.locator:return []
        get=lambda name,off=0:self.locator.get(mem,name,off)
        session=get('ClienteOnline');client=self.locator.block(mem,'ClienteOnline')
        service=get('ServiciosColeccionCartas')
        rows=[]
        if typed(mem,session,b'SesionRed',RED) and byte(mem,session+0x138)==0 and client and byte(mem,client+8)==1:
            if typed(mem,service,b'ColeccionCartasRed',RED) and u64(mem,service+0x10)==session:
                col=u64(mem,service+0x28)
                if typed(mem,col,b'ColeccionCartas',NS):rows.append(('static_service',col))
            store=get('AlmacenCartas')
            if typed(mem,store,b'AlmacenCartasServidor',NS):
                svc=u64(mem,store+0x18)
                if typed(mem,svc,b'ColeccionCartasRed',RED) and u64(mem,svc+0x10)==session:
                    other=u64(mem,store+0x10)
                    if typed(mem,other,b'ColeccionCartas',NS):rows.append(('static_store',other))
                    # Cache only if it explicitly belongs to this current store.
                    cached=get('AlmacenCartas',8)
                    if get('AlmacenCartas',16)==store and typed(mem,cached,b'ColeccionCartas',NS):rows.append(('store_cache',cached))
        menu=get('PeleaCartasCampo')
        if typed(mem,menu,b'PeleaCartasCampo',b'Dw3.Cartas') and u64(mem,menu+0x20)==field:
            shop=u64(mem,menu+0x38)
            if typed(mem,shop,b'PantallaTiendaCartas',b'Dw3.Cartas') and u64(mem,shop+0x28)==root[0] and byte(mem,shop+0x6d)==0:
                col=u64(mem,shop+0x20)
                if typed(mem,col,b'ColeccionCartas',NS):rows.append(('active_shop',col))
            folder=u64(mem,menu+0x30)
            if typed(mem,folder,b'PantallaCarpetasCartas',b'Dw3.Cartas') and byte(mem,folder+0x38)==0:
                col=u64(mem,folder+0x20)
                if typed(mem,col,b'ColeccionCartas',NS):rows.append(('active_folder',col))
        return rows
    def read(self,mem,root,binding,known,stop):
        field=binding[1]
        if self.key!=root:self.reset();self.key=root
        self.data=None;self.report={'status':'no_active_collection','search':'typed_static_routes'}
        if self.locator:self.report['static_discovery']=self.locator.status(mem)
        if stop.is_set() or active_binding(mem,*root,[field],known)!=binding:self.previous=None;return None,self.report
        routes=self.routes(mem,root,field);collections={c for _,c in routes}
        if len(collections)!=1:
            self.previous=None
            if collections:self.report['status']='ambiguous_collection'
            return None,self.report
        col=next(iter(collections));self.report['routes']=[name for name,_ in routes]
        self.report['status']='collection_unavailable'
        if byte(mem,col+0x28)!=1:self.previous=None;return None,self.report
        ptr=u64(mem,col+0x10);values,shape=int_array(mem,ptr,4096);self.report['copies_type']=shape
        if values is not None:self.report['copies_length']=len(values)
        if shape!='Int32[]' or values is None or len(values)!=CARD_MAX+1 or values[0]!=0 or any(not 0<=v<=9999 for v in values):
            self.previous=None;self.report['status']='copies_layout_unconfirmed';return None,self.report
        folders_ptr=u64(mem,col+0x20);folders,folder_status=folder_data(mem,folders_ptr);self.report['folders_status']=folder_status
        second,shape2=int_array(mem,ptr,4096);folders2,_=folder_data(mem,folders_ptr)
        if stop.is_set() or second!=values or shape2!=shape or folders2!=folders or u64(mem,col+0x10)!=ptr or u64(mem,col+0x20)!=folders_ptr or byte(mem,col+0x28)!=1 or set(routes)!=set(self.routes(mem,root,field)) or active_binding(mem,*root,[field],known)!=binding:
            self.previous=None;self.report['status']='changed_during_sample';return None,self.report
        data={'counts':{str(i):values[i] for i in range(1,CARD_MAX+1)},'decks':folders}
        signature=(col,data)
        if self.previous!=signature:
            self.previous=signature;self.report['status']='stabilizing';return None,self.report
        self.report['status']='stable_candidate';self.data=data
        return data,self.report
