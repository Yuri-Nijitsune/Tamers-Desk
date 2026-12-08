import json,struct,threading,unittest
from companion import live
from companion.personal_reader import dictionary,PersonalReader,item_counts,bag_sample
from companion.desk_bridge import apply_personal
from companion.battle import ControllerProbe
from companion.static_roots import StaticRoots,SLOTS
from companion.battle_observer import EncounterMethodEvidence
from test_live import Memory
from test_combat_team_crosscheck import TypedBattle
from test_card_reader import fixture,reader


def class_at(m,addr,name,ns,strings):
    m.ptr(addr+0x10,strings);m.ptr(addr+0x18,strings+0x40);m.ptr(addr+0x78,addr)
    m.write(strings,name+b'\0');m.write(strings+0x40,ns+b'\0')


def personal_fixture():
    m=Memory();m.data.extend(b'\0'*0x40000)
    for i,(name,ns) in enumerate([(b'EstadoHistoria',b'Dw3.Nucleo'),(b'Dictionary`2',b'System.Collections.Generic'),(b'Int32[]',b'System'),(b'Entry[]',b''),(b'EstadoMochila',b'Dw3.Nucleo')]):class_at(m,0x20000+i*0x100,name,ns,0x21000+i*0x100)
    m.ptr(m.root+0x20,0x22000);m.ptr(0x22000,0x20000);m.write(0x22010,struct.pack('<i',5));m.ptr(m.root+0x60,0x23000);m.ptr(0x23000,0x20400);m.write(0x23010,struct.pack('<iiB3xiB3xB3xi',1,25,1,7,1,1,400))
    def make_dict(obj,buckets,entries,keys,flag=False):
        m.ptr(obj,0x20100);m.ptr(buckets,0x20200);m.ptr(entries,0x20300);m.ptr(buckets+0x18,7);m.ptr(entries+0x18,7)
        m.write(obj+0x10,struct.pack('<QQiiii',buckets,entries,len(keys),-1,0,1));heads=[-1]*7
        for i,(key,value) in enumerate(keys):
            ptr=entries+0x200+i*0x100;m.ptr(ptr,0x11200);m.write(ptr+0x10,struct.pack('<i',len(key))+key.encode('utf-16-le'));heads[i]=i
            m.write(entries+0x20+24*i,struct.pack('<iiQi4x',i,-1,ptr,value))
        m.write(buckets+0x20,struct.pack('<7i',*heads))
    make_dict(0x24000,0x24100,0x24200,[('dw3:obj:0xD',3),('dw3:obj:0x8004',1)])
    make_dict(0x25000,0x25100,0x25200,[('pw:m_demo_aceptada',1),('pw:m_demo_obj1',1)],True)
    make_dict(0x26000,0x26100,0x26200,[('pw:var',2)])
    m.ptr(0x22030,0x24000);m.ptr(0x22018,0x25000);m.ptr(0x22020,0x26000)
    return m

class RC133(unittest.TestCase):
    def test_dictionary_exact_keys_and_reject_corruption(self):
        m=personal_fixture();v,status=dictionary(m,0x24000);self.assertEqual(status,'stable_candidate');self.assertEqual(v['dw3:obj:0xD'],3);self.assertEqual(item_counts(v)[0],{'13':3,'32772':1})
        m.write(0x24120,struct.pack('<i',1));self.assertEqual(dictionary(m,0x24000)[1],'layout_unconfirmed')
    def test_dictionary_free_entry(self):
        m=personal_fixture();m.write(0x24124,struct.pack('<i',-1));m.write(0x24220+24,struct.pack('<ii',-1,-1));m.write(0x24024,struct.pack('<ii',1,1));self.assertEqual(dictionary(m,0x24000)[0],{'dw3:obj:0xD':3})
    def test_personal_two_samples_and_change_privacy(self):
        m=personal_fixture();r=PersonalReader();args=(m,(m.root,m.klass),('0x200',m.field_root),{'0x200'})
        self.assertEqual(r.read(*args)[0],{});d,p=r.read(*args);self.assertEqual(d['items']['13'],3);self.assertEqual(d['bag']['capacity'],25);self.assertTrue(d['flags']['pw:m_demo_aceptada']);self.assertNotIn('pw:m_demo',json.dumps(p));self.assertNotIn('32772',json.dumps(p));m.write(0x24230,struct.pack('<i',2));self.assertNotIn('items',r.read(*args)[0]);d,p=r.read(*args);self.assertEqual(d['items']['13'],2);self.assertEqual(p['changes']['items'],1)
    def test_overlay_no_spoilers_or_alias_guess(self):
        m=personal_fixture();r=PersonalReader();args=(m,(m.root,m.klass),('0x200',m.field_root),{'0x200'});r.read(*args);d,p=r.read(*args)
        items=[{'id':'item:13','source_id':13,'name':'Item','category':'Items','quantity':None},{'id':'item:4','source_id':4,'name':'Boots','category':'Special Items','quantity':None}];ext={'quests_private':{'demo':{'id':'demo','name':'Known','definition':{'reward':'PRIVATE'},'flag_evidence':{'accepted_flag':'pw:m_demo_aceptada','claimed_flag':None,'explicit_objective_flags':['pw:m_demo_obj1']}},'future':{'id':'future','name':'PRIVATE_FUTURE','flag_evidence':{'accepted_flag':'pw:m_future_aceptada'}}}}
        snap={'inventory':{'items':items},'team':[],'quests':[]};apply_personal(snap,{'personal_data':d,'personal_report':p},ext,True);self.assertEqual(snap['inventory']['items'][0]['quantity'],3);self.assertIsNone(snap['inventory']['items'][1]['quantity']);self.assertEqual([x['id'] for x in snap['quests']],['demo']);self.assertNotIn('PRIVATE',json.dumps(snap));self.assertIsNone(items[0]['quantity'])
    def test_static_slot_uninitialized_and_wrong_type(self):
        m=fixture();r=reader(m);loc=r.locator;addr=0x10000000+SLOTS['ClienteOnline'][0];self.assertEqual(loc.klass(m,'ClienteOnline')[1],'typed_class');m.slots[addr]=SLOTS['ClienteOnline'][1];self.assertEqual(loc.klass(m,'ClienteOnline')[1],'not_initialized');m.slots[addr]=0x20800;self.assertEqual(loc.klass(m,'ClienteOnline')[1],'class_unconfirmed')
    def test_direct_controller_requires_original_validation(self):
        m=TypedBattle();p=ControllerProbe(passive=True);p.prepare(m,m.root,m.klass);self.assertTrue(p.offer_direct(m,m.ctrl));self.assertEqual(p.source,'typed_hud_reference');self.assertEqual(p.scan_starts,0);self.assertIsNone(p.step(m,threading.Event()));self.assertIsNone(p.step(m,threading.Event()));self.assertEqual(p.step(m,threading.Event())['name'],'Kunemon');m.ptr(m.ctrl+0x40,0);self.assertFalse(p.offer_direct(m,m.ctrl))
    def test_map_display_grace_not_live_binding(self):
        m=Memory();root=(m.root,m.klass);known={'0x200','0x21b'};m.ptr(m.field_root+0x78,0)
        self.assertIsNone(live.active_binding(m,*root,[m.field_root],known));self.assertEqual(live.display_hold(m,root,known,'0x200',10,10,11),{'display_map_id':'0x200','display_map_stale':True});self.assertFalse(live.display_hold(m,root,known,'0x200',10,10,13));m.set_stage('0x21b');self.assertFalse(live.display_hold(m,root,known,'0x200',10,10,11))
    def test_fishing_temporal_hint_only(self):
        m=personal_fixture();class_at(m,0x20500,b'PescaCampo',b'Dw3.Campo',0x21500);p=0x27000;m.ptr(p,0x20500);m.ptr(p+0x20,m.field_root);m.ptr(m.field_root+0x288,p);m.write(p+0x88,b'\1');obs=EncounterMethodEvidence();root=(m.root,m.klass);obs.sample(m,root,m.field_root);m.write(p+0x88,b'\0');obs.sample(m,root,m.field_root,True);self.assertEqual(obs.status()['encounter_method_hint'],'recent_fishing_activity');self.assertFalse(obs.status()['encounter_method_verified'])
