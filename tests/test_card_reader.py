import struct,threading,unittest
from companion.card_reader import CardReader, CARD_MAX
from companion.static_roots import StaticRoots, SLOTS
from companion.desk_bridge import apply_collection
from test_live import Memory

def fixture():
    m=Memory();m.data.extend(b'\0'*0x20000)
    types=[(b'CampoOnline',b'Dw3.Online'),(b'SesionRed',b'Dw3.Red'),(b'ColeccionCartasRed',b'Dw3.Red'),(b'ColeccionCartas',b'Dw3.Cartas.Nucleo'),(b'Int32[]',b'System'),(b'CarpetaCartas[]',b'Dw3.Cartas.Nucleo'),(b'CarpetaCartas',b'Dw3.Cartas.Nucleo'),(b'ClienteOnline',b'Dw3.Online'),(b'ServiciosColeccionCartas',b'Dw3.Cartas.Nucleo')]
    for i,(name,ns) in enumerate(types):
        c=0x20000+i*0x100;p=0x21000+i*0x100;m.ptr(c+0x10,p);m.ptr(c+0x18,p+0x40);m.write(p,name+b'\0');m.write(p+0x40,ns+b'\0')
    online,session,service,col,arr,folders,folder=0x22000,0x23000,0x24000,0x25000,0x26000,0x27000,0x28000
    for i,p in enumerate((online,session,service,col,arr,folders,folder)):m.ptr(p,0x20000+i*0x100)
    m.ptr(online+0x20,m.field_root);m.ptr(online+0x28,session);m.ptr(session+0xa8,0); # PvP field must not be interpreted as collection service
    m.ptr(service+0x10,session);m.ptr(service+0x28,col);m.ptr(col+0x10,arr);m.ptr(col+0x20,folders);m.write(col+0x28,b'\1');m.ptr(arr+0x18,317);m.write(arr+0x20+4,struct.pack('<i',7));m.write(arr+0x20+316*4,struct.pack('<i',2));m.ptr(folders+0x18,1);m.ptr(folders+0x20,folder);m.ptr(folder+0x10,0x29000);m.ptr(0x29000,0x11200);m.write(0x29010,struct.pack('<i',4)+'Test'.encode('utf-16-le'));m.ptr(folder+0x18,0x2a000);m.ptr(0x2a000,0x20400);m.ptr(0x2a018,3);m.write(0x2a020,struct.pack('<3i',1,316,1))
    m.ptr(0x20778,0x20700);m.ptr(0x20878,0x20800);m.ptr(0x207b8,0x2b000);m.ptr(0x208b8,0x2b100)
    m.ptr(0x2b000,session);m.write(0x2b008,b'\1');m.ptr(0x2b100,service)
    module=0x10000000;actual_read=m.read
    slots={module+SLOTS['ClienteOnline'][0]:0x20700,module+SLOTS['ServiciosColeccionCartas'][0]:0x20800}
    m.slots=slots
    def read(a,n):
        if a in slots and n==8:return struct.pack('<Q',slots[a])
        return actual_read(a,n)
    m.read=read;m.module_range=lambda:(module,0x4000000);return m

def reader(m):
    loc=StaticRoots();loc.tick(m,(m.root,m.klass),m.field_root,threading.Event());return CardReader(loc)


class CollectionReaderTest(unittest.TestCase):
    def read(self,r,m):return r.read(m,(m.root,m.klass),('0x200',m.field_root),{'0x200'},threading.Event())
    def test_field_link_and_stable_counts(self):
        m=fixture();r=reader(m);self.assertEqual(self.read(r,m)[1]['status'],'stabilizing');d,p=self.read(r,m);self.assertEqual(p['status'],'stable_candidate');self.assertEqual((d['counts']['1'],d['counts']['316'],d['counts']['2']),(7,2,0));self.assertEqual(d['decks'],[{'slot':0,'name':'Test','cards':[1,316,1]}]);self.assertNotIn('Test',str(p))
        m.write(0x26024,struct.pack('<i',8));self.assertIsNone(self.read(r,m)[0]);self.assertEqual(self.read(r,m)[0]['counts']['1'],8)
    def test_invalid_layout_and_terminated_session(self):
        m=fixture();r=reader(m);m.ptr(0x26018,316);self.assertEqual(self.read(r,m)[1]['status'],'copies_layout_unconfirmed');m.ptr(0x26018,317);m.write(0x23138,b'\1');self.assertIsNone(self.read(r,m)[0]);self.assertEqual(self.read(r,m)[1]['status'],'no_active_collection')
    def test_field_unlinked_never_adopts(self):
        m=fixture();m.ptr(0x24010,0x99990);self.assertEqual(self.read(reader(m),m)[1]['status'],'no_active_collection');self.assertEqual(self.read(CardReader(),m)[1]['status'],'no_active_collection')
    def test_invalid_decks_independent_of_counts(self):
        m=fixture();m.ptr(0x28018,0);r=reader(m);self.read(r,m);d,p=self.read(r,m);self.assertIsNone(d['decks']);self.assertEqual(p['status'],'stable_candidate')
    def test_map_loss_clears(self):
        m=fixture();r=reader(m);self.read(r,m);self.assertIsNotNone(self.read(r,m)[0]);m.set_stage('0x21b');self.assertIsNone(self.read(r,m)[0]);self.assertIsNone(r.data)
    def test_overlay_scope_and_catalog_matching(self):
        cards=[{'id':f'card:{i}','source_id':i,'owned':None} for i in range(1,317)];m=fixture();r=reader(m);self.read(r,m);d,p=self.read(r,m);s={'card_collection':d,'card_probe':p}
        rows,meta=apply_collection(cards,s,current=True);self.assertEqual(rows[0]['owned'],7);self.assertEqual(meta['decks'][0]['cards'],['card:1','card:316','card:1']);self.assertIsNone(cards[0]['owned']);self.assertIsNone(apply_collection(cards,s,current=False)[0][0]['owned']);self.assertEqual(apply_collection(cards[:2],s,current=True)[1]['status'],'catalog_id_mismatch')
