"""Read-only, build-specific TypeInfo slot candidates from the inspected DLL.
The on-disk encoded TypeInfo usage words were matched to decoded native types.
The live runtime must replace a usage word with a correctly named class pointer.
Il2CppClass static_fields +0xb8 is confirmed by the supplied DLL export
il2cpp_class_get_static_field_data (RVA 0x2450); actual contents are runtime candidates.
Never initialize classes, invoke methods, or search for credentials.
"""
from . import live

# RVA in GameAssembly.dll, metadata usage encoding, expected namespace.
# Only enabled by the exact build fingerprint (both supplied binary SHA256s).
SLOTS={
 'ClienteOnline':(0x3a8f688,0x2000971d,b'Dw3.Online'),
 'ServiciosColeccionCartas':(0x3a9bcb8,0x2000e3f3,b'Dw3.Cartas.Nucleo'),
 'AlmacenCartas':(0x3a77578,0x20008b4f,b'Dw3.Cartas.Nucleo'),
 'PeleaCartasCampo':(0x3a7a9f8,0x2000d2d9,b'Dw3.Cartas'),
 'ReporteBugHud':(0x3a90270,0x2000de93,b'Dw3.Hud'),
}
STATIC_FIELDS=0xb8

def typed(mem,p,name,namespace):
    return bool(live.valid_pointer(p) and live.class_named(mem,live.u64(mem,p),name,namespace))

class StaticRoots:
    def __init__(self):self.module=None
    def tick(self,mem,root,field,stop):
        if not stop.is_set() and self.module is None:self.module=live.module_span(mem)
    def klass(self,mem,name):
        if not self.module:return 0,'module_unavailable'
        base,size=self.module;rva,token,namespace=SLOTS[name]
        if rva+8>size:return 0,'slot_outside_module'
        k=live.u64(mem,base+rva)
        if k==token:return 0,'not_initialized'
        if not live.class_named(mem,k,name.encode(),namespace) or live.u64(mem,k+0x78)!=k:return 0,'class_unconfirmed'
        if live.u64(mem,base+rva)!=k:return 0,'changed'
        return k,'typed_class'
    def block(self,mem,name):
        k,_=self.klass(mem,name)
        if not k:return 0
        p=live.u64(mem,k+STATIC_FIELDS)
        return p if live.valid_pointer(p) and self.klass(mem,name)[0]==k else 0
    def get(self,mem,name,offset=0):
        p=self.block(mem,name)
        if not p:return 0
        value=live.u64(mem,p+offset)
        return value if self.block(mem,name)==p and live.valid_pointer(value) else 0
    def status(self,mem):
        return {'strategy':'dll_typeinfo_slots','class_status':{n:('static_fields_candidate' if self.block(mem,n) else self.klass(mem,n)[1]) for n in SLOTS}}
    def battle_controller(self,mem):
        hud=self.get(mem,'ReporteBugHud')
        if not typed(mem,hud,b'ReporteBugHud',b'Dw3.Hud'):return 0
        ctrl=live.u64(mem,hud+0x80)
        if typed(mem,ctrl,b'ControladorPelea',b'Dw3.PeleaVisual') and self.get(mem,'ReporteBugHud')==hud and live.u64(mem,hud+0x80)==ctrl:return ctrl
        return 0
