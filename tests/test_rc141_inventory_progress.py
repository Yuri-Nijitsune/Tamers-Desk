import struct, unittest
from companion.personal_reader import dictionary, PersonalReader, DICT_NAMES, ENTRY_NAMES
from companion.desk_bridge import reader_progress
from test_rc133_personal import personal_fixture,class_at
from test_rc14_inventory import metadata
from test_desk_bridge import sample


def one_based_fixture():
    m=personal_fixture()
    for bucket in (0x24100,0x25100,0x26100):
        heads=struct.unpack('<7i',m.read(bucket+0x20,28))
        m.write(bucket+0x20,struct.pack('<7i',*(x+1 for x in heads)))
    return m

class RC141Dictionary(unittest.TestCase):
    def test_one_based_runtime_descriptors(self):
        m=one_based_fixture();offsets=(16,24,64,68,72,76,32,40,48,56)
        metadata(m,0x20100,0x35000,DICT_NAMES,offsets)
        for p in (0x24000,0x25000,0x26000):
            old=m.read(p+16,32);m.write(p+16,b'\0'*64);m.write(p+16,old[:16]);m.write(p+64,old[16:])
        ek=0x34000;class_at(m,ek,b'Entry',b'',0x34100);m.ptr(0x20300+0x40,ek);m.write(ek+0xf8,struct.pack('<i',40));metadata(m,ek,0x36000,ENTRY_NAMES,(16,20,24,32))
        detail={};values,st=dictionary(m,0x24000,details=detail)
        self.assertEqual(st,'stable_candidate');self.assertEqual(values,{'dw3:obj:0xD':3,'dw3:obj:0x8004':1});self.assertIn('one_based',detail['chain_modes']);self.assertEqual(detail['entry_stride'],24)
        self.assertEqual(dictionary(m,0x25000,True)[0],{'pw:m_demo_aceptada':True,'pw:m_demo_obj1':True})
        r=PersonalReader();args=(m,(m.root,m.klass),('0x200',m.field_root),{'0x200'});r.read(*args);d,report=r.read(*args);self.assertEqual(d['items']['13'],3);self.assertEqual(d['vars'],{'pw:var':2})
    def test_one_based_deleted_entry_classic(self):
        m=one_based_fixture();m.write(0x24124,struct.pack('<i',0));m.write(0x24238,struct.pack('<ii',-1,-1));m.write(0x24024,struct.pack('<ii',1,1));d={};self.assertEqual(dictionary(m,0x24000,details=d)[0],{'dw3:obj:0xD':3});self.assertEqual(d['chain_modes'],['one_based'])
    def test_one_based_encoded_free_and_collision(self):
        m=one_based_fixture();m.write(0x24120,struct.pack('<ii',2,0));m.write(0x24238,struct.pack('<ii',7,0));self.assertEqual(dictionary(m,0x24000)[0],{'dw3:obj:0xD':3,'dw3:obj:0x8004':1})
        m.write(0x24120,struct.pack('<i',1));m.write(0x24238,struct.pack('<ii',7,-2));m.write(0x24024,struct.pack('<ii',1,1));d={};self.assertEqual(dictionary(m,0x24000,details=d)[0],{'dw3:obj:0xD':3});self.assertEqual(d['chain_modes'],['one_based_encoded_free'])
        m.write(0x2423c,struct.pack('<i',-4));self.assertIsNone(dictionary(m,0x24000)[0])
    def test_corruption_still_rejected(self):
        m=one_based_fixture();m.write(0x24120,struct.pack('<i',2));d={};self.assertIsNone(dictionary(m,0x24000,details=d)[0]);self.assertEqual(set(d['chain_failures']),{'zero_based','one_based','one_based_encoded_free'})

class RC141Progress(unittest.TestCase):
    def get(self,s,**kw):return reader_progress(s,**dict({'process':'detected','configured':True,'fresh':True},**kw))
    def test_progress_phase_and_measured_values(self):
        self.assertEqual(self.get(dict(state='scanning',phase='class_names',processed_bytes=25,total_bytes=100)),{'label':'Class names 1/3','percent':25.0,'busy':True})
        self.assertEqual(self.get(dict(state='scanning',phase='class_references',processed_bytes=0,total_bytes=200))['percent'],0)
        self.assertIsNone(self.get(dict(state='scanning',phase='object_references'))['percent'])
        self.assertEqual(self.get(dict(state='validating',samples=2))['percent'],66.7)
        self.assertEqual(self.get(sample(battle_state='controller_search',battle_scanned=50,battle_total=100))['percent'],50)
        self.assertEqual(self.get(sample(battle_state='controller_search',battle_scanned=50,battle_total=100),battle_enabled=False)['percent'],100)
    def test_ready_wait_and_disconnect(self):
        self.assertEqual(self.get(sample(battle_state='idle'))['percent'],100)
        for state in (dict(state='recovering'),dict(state='checking_build'),sample(party_status='stabilizing'),dict(state='scanning',processed_bytes=101,total_bytes=100)):
            self.assertIsNone(self.get(state)['percent']);self.assertTrue(self.get(state)['busy'])
        self.assertEqual(self.get(sample(),process='not_detected')['label'],'Waiting for game')
        self.assertIsNone(self.get(sample(),fresh=False)['percent'])
        self.assertEqual(self.get(dict(state='unavailable'),fresh=False)['label'],'Reader unavailable')
