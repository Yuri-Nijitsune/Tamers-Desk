import json,struct,threading,unittest
from companion.battle import ControllerProbe,controller_evidence,matching_teams,combat_sample
from test_battle import BattleMemory

class EvidenceTests(unittest.TestCase):
    def test_request_mismatch_diagnostic_without_private_values(self):
        m=BattleMemory();m.ptr(m.req+32,0);d=controller_evidence(m,m.ctrl,m.root,m.klass)
        self.assertEqual(d['request_team']['type'],'null')
        self.assertEqual(d['state_enemies']['member_types'],{'Dw3.Pelea.Combatiente':1})
        self.assertEqual(d['validation'],'request_team_link')
        self.assertNotIn('Kunemon',json.dumps(d));self.assertNotIn(str(m.ctrl),json.dumps(d))
    def test_capture_before_end_and_retain_after_disappearance(self):
        m=BattleMemory();p=ControllerProbe();p.begin(m,m.root,m.klass)
        for _ in range(3):p.step(m,threading.Event())
        self.assertEqual(p.evidence[-1]['validation'],'structural_candidate');self.assertIsNone(p.last)
        m.ptr(m.ctrl+32,0);p.capture_evidence(m,m.ctrl)
        self.assertEqual(p.evidence[-1]['validation'],'request_class')
        self.assertEqual(len(p.evidence),2);p.begin(m,m.root,m.klass)
        self.assertEqual(len(p.evidence),2);self.assertIsNone(p.last)
        m.ptr(m.ctrl,0);p.capture_evidence(m,m.ctrl)
        self.assertEqual(p.evidence[-1]['controller_status'],'invalid')
        self.assertEqual(p.evidence[-1]['controller'],1)
    def test_typed_array_copy_not_just_any_array(self):
        m=BattleMemory();k=0x11b00;p=0x1a500;m.write(p,b'DigimonPartida\0');m.write(p+64,b'Dw3.Pelea\0');m.ptr(k+16,p);m.ptr(k+24,p+64)
        ak=0x11c00;ap=0x1a600;m.write(ap,b'DigimonPartida[]\0');m.write(ap+64,b'Dw3.Pelea\0');m.ptr(ak+16,ap);m.ptr(ak+24,ap+64)
        arr=0x1d000;obj=0x1d200;copy=0x1e000
        m.ptr(m.team,0x11a00);m.write(m.team+16,struct.pack('<Qii',arr,1,1));m.ptr(arr+24,1);m.ptr(arr+32,obj);m.ptr(obj,k);m.write(obj+16,struct.pack('<iiQ',0,12,m.name))
        m.ptr(copy,ak);m.ptr(copy+24,1);m.ptr(copy+32,obj);m.ptr(m.req+32,copy)
        self.assertTrue(matching_teams(m,m.team,copy));self.assertIsNotNone(combat_sample(m,m.ctrl,m.root,m.klass,allow_copy=True)[0])
        m.write(ap,b'Other[]\0');self.assertFalse(matching_teams(m,m.team,copy));self.assertIsNone(combat_sample(m,m.ctrl,m.root,m.klass,allow_copy=True)[0])
    def test_deduplicate_and_bound(self):
        m=BattleMemory();p=ControllerProbe();p.begin(m,m.root,m.klass)
        p.capture_evidence(m,m.ctrl);p.capture_evidence(m,m.ctrl);self.assertEqual(len(p.evidence),1)
        for i in range(40):m.ptr(m.ctrl+32,0 if i%2==0 else m.req);p.capture_evidence(m,m.ctrl)
        self.assertEqual(len(p.evidence),32)
        p.reset();self.assertEqual(p.evidence,[])
