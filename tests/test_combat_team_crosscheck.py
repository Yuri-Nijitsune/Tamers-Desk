import json,struct,threading,unittest
from companion.battle import combat_sample,controller_evidence,ControllerProbe,cross_team
from test_battle import BattleMemory

class TypedBattle(BattleMemory):
    def __init__(self):
        super().__init__()
        k=0x11b00;p=0x1a500
        self.write(p,b'DigimonPartida\0');self.write(p+64,b'Dw3.Pelea\0');self.ptr(k+16,p);self.ptr(k+24,p+64)
        self.playerlist=0x1d000;self.requestlist=0x1d100
        for container,arr,start,combat in [(self.team,0x1d200,0x1e000,False),(self.playerlist,0x1d300,0x1e300,True),(self.requestlist,0x1d400,0x1e600,True)]:
            self.ptr(container,0x11a00);self.write(container+16,struct.pack('<Qii',arr,3,1));self.ptr(arr+24,3)
            for i,name in enumerate(('Agumon','Renamon','Kotemon')):
                obj=start+i*0x100;nameptr=0x1f000+i*0x100
                self.ptr(nameptr,0x11200);self.write(nameptr+16,struct.pack('<i',len(name))+name.encode('utf-16-le'))
                self.ptr(arr+32+i*8,obj);self.ptr(obj,0x11900 if combat else k)
                if combat:
                    self.write(obj+16,struct.pack('<iii',0,i,10+i));self.ptr(obj+32,nameptr)
                else:self.write(obj+16,struct.pack('<iiQ',100+i,10+i,nameptr))
                self.write(obj+48,struct.pack('<i',20+i))
        self.ptr(self.req+32,self.requestlist);self.ptr(self.state+32,self.playerlist)

class CrosscheckTests(unittest.TestCase):
    def test_typed_copy(self):
        m=TypedBattle();enemy,reason=combat_sample(m,m.ctrl,m.root,m.klass,allow_copy=True)
        self.assertEqual(reason,'structural_candidate');self.assertEqual(enemy['ownership_evidence'],'combat_team_crosscheck');self.assertEqual(enemy['name'],'Kunemon')
    def test_null_request(self):
        m=TypedBattle();m.ptr(m.ctrl+32,0);enemy,reason=combat_sample(m,m.ctrl,m.root,m.klass,allow_copy=True)
        self.assertEqual(reason,'structural_candidate');self.assertEqual(enemy['ownership_evidence'],'state_team_crosscheck')
    def test_mismatch_request(self):
        m=TypedBattle();m.write(0x1e618,struct.pack('<i',99));self.assertEqual(combat_sample(m,m.ctrl,m.root,m.klass,allow_copy=True)[1],'request_team_link')
    def test_mismatch_state_without_request(self):
        m=TypedBattle();m.ptr(m.ctrl+32,0);m.write(0x1e318,struct.pack('<i',99));self.assertIsNone(combat_sample(m,m.ctrl,m.root,m.klass,allow_copy=True)[0])
    def test_same_side_rejected(self):
        m=TypedBattle();m.write(m.enemy+16,struct.pack('<i',0));self.assertEqual(combat_sample(m,m.ctrl,m.root,m.klass,allow_copy=True)[1],'combatant_side_overlap')
    def test_non_null_wrong_request_rejected(self):
        m=TypedBattle();m.ptr(m.ctrl+32,m.enemy);self.assertEqual(combat_sample(m,m.ctrl,m.root,m.klass,allow_copy=True)[1],'request_class')
    def test_comparison_privacy(self):
        m=TypedBattle();d=controller_evidence(m,m.ctrl,m.root,m.klass)
        self.assertTrue(d['request_combat_comparison']['identity_match']);self.assertTrue(d['state_combat_comparison']['identity_match']);self.assertNotIn('Agumon',json.dumps(d));self.assertNotIn('Kunemon',json.dumps(d));self.assertNotIn(str(m.ctrl),json.dumps(d))
    def test_transition_null_request_and_invalid_enemy(self):
        m=TypedBattle();p=ControllerProbe();p.begin(m,m.root,m.klass);stop=threading.Event()
        for _ in range(6):p.step(m,stop)
        self.assertEqual(p.last['name'],'Kunemon');m.ptr(m.ctrl+32,0);p.step(m,stop);self.assertEqual(p.last['ownership_evidence'],'state_team_crosscheck')
        m.ptr(m.state+40,0);self.assertIsNone(p.step(m,stop));self.assertIsNone(p.last)
