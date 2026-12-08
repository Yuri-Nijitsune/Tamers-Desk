import json,struct,unittest
from companion.battle import base_data_comparison,base_data_team,combat_sample,controller_evidence
from test_combat_team_crosscheck import TypedBattle

class BaseDataBattle(TypedBattle):
    def __init__(self):
        super().__init__();self.data.extend(b'\0'*0x10000)
        self.base_class=0x20000;self.write(0x20100,b'DatosFormaBase\0');self.write(0x20140,b'Dw3.Pelea\0');self.ptr(self.base_class+16,0x20100);self.ptr(self.base_class+24,0x20140)
        self.fighter_groups=[]
        for group,arr in enumerate((0x1d300,0x1d400)):
            objects=[]
            for i in range(3):
                p=0x21000+group*0x1000+i*0x200;bd=0x24000+group*0x400+i*0x100
                objects.append(p);self.ptr(arr+32+i*8,p);self.ptr(p,0x11900)
                self.write(p+16,struct.pack('<iii',0,i,90+i));self.ptr(p+32,self.string_at(0x25000+i*0x100,'Evolved '+str(i)))
                self.write(p+48,struct.pack('<i',20+i));self.ptr(p+0x120,bd);self.ptr(bd,self.base_class);self.write(bd+16,struct.pack('<i',10+i));self.ptr(bd+24,0x1f000+i*0x100)
            self.fighter_groups.append(objects)
    def string_at(self,p,name):
        self.ptr(p,0x11200);self.write(p+16,struct.pack('<i',len(name))+name.encode('utf-16-le'));return p

class TypedBaseDataTests(unittest.TestCase):
    def test_base_data_crosscheck(self):
        m=BaseDataBattle();e,r=combat_sample(m,m.ctrl,m.root,m.klass,allow_copy=True)
        self.assertEqual(r,'structural_candidate');self.assertEqual(e['ownership_evidence'],'base_data_crosscheck');self.assertEqual(e['name'],'Kunemon')
    def test_no_request(self):
        m=BaseDataBattle();m.ptr(m.ctrl+32,0);e,r=combat_sample(m,m.ctrl,m.root,m.klass,allow_copy=True);self.assertEqual(e['ownership_evidence'],'state_base_data_crosscheck')
    def test_alias_via_nickname(self):
        m=BaseDataBattle();m.ptr(0x24018,m.string_at(0x26000,'Other name'));m.ptr(0x21028,0x1f000)
        self.assertIsNotNone(base_data_team(m,m.team,m.playerlist))
    def test_wrong_base_species_rejected(self):
        m=BaseDataBattle();m.write(0x24010,struct.pack('<i',99));self.assertIsNone(base_data_team(m,m.team,m.playerlist));self.assertIsNone(combat_sample(m,m.ctrl,m.root,m.klass,allow_copy=True)[0])
    def test_wrong_alias_rejected(self):
        m=BaseDataBattle();m.ptr(0x24018,m.string_at(0x26000,'Other name'));d,r=base_data_comparison(m,m.team,m.playerlist);self.assertTrue(d['base_species_match']);self.assertFalse(d['alias_match']);self.assertIsNone(r)
    def test_wrong_level_rejected(self):
        m=BaseDataBattle();m.write(0x21030,struct.pack('<i',99));self.assertIsNone(base_data_team(m,m.team,m.playerlist))
    def test_wrong_base_type_rejected(self):
        m=BaseDataBattle();m.ptr(0x24000,0x11900);d,r=base_data_comparison(m,m.team,m.playerlist);self.assertFalse(d['readable']);self.assertIsNone(r)
    def test_ambiguous_rejected(self):
        m=BaseDataBattle()
        for i in (0,1):
            p=0x1e000+i*0x100;m.write(p+20,struct.pack('<i',10));m.ptr(p+24,0x1f000);m.write(p+48,struct.pack('<i',20))
            p=0x21000+i*0x200;m.write(p+48,struct.pack('<i',20));bd=0x24000+i*0x100;m.write(bd+16,struct.pack('<i',10));m.ptr(bd+24,0x1f000)
        d,r=base_data_comparison(m,m.team,m.playerlist);self.assertEqual(d['full_match_count'],2);self.assertIsNone(r)
    def test_diagnostics_and_string_types(self):
        m=BaseDataBattle();m.ptr(m.ctrl+0xe0,m.string_at(0x26000,'test result'));m.ptr(m.state+0x70,m.string_at(0x26100,'test phase'))
        d=controller_evidence(m,m.ctrl,m.root,m.klass);c=d['state_combat_comparison']['base_data_comparison'];self.assertEqual(c['full_match_count'],1);self.assertEqual(d['controller_result_string'],'nonempty');self.assertEqual(d['state_phase_string'],'nonempty');self.assertEqual(d['state_result_string'],'null');self.assertNotIn('Agumon',json.dumps(d));self.assertNotIn('test result',json.dumps(d));self.assertNotIn('Kunemon',json.dumps(d))
