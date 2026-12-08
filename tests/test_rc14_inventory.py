import json,struct,unittest
from companion.personal_reader import dictionary,PersonalReader,DICT_NAMES,ENTRY_NAMES,item_counts
from companion.item_state import project_inventory,payment_definition,payment_status
from companion.desk_bridge import apply_personal
from companion.desk_knowledge import quest_flag_evidence
from tamers_desk.backend import visible_quests,booster_matches
from test_rc133_personal import personal_fixture,class_at


def metadata(m,klass,table,names,offsets):
    m.ptr(klass+0x80,table);m.write(klass+0x124,struct.pack('<H',len(names)))
    for i,(name,offset) in enumerate(zip(names,offsets)):
        text=table+0x400+i*0x40;m.write(text,name+b'\0');m.write(table+i*32,struct.pack('<QQQiI',text,0,klass,offset,0))


def reorder(m):
    a=m.read(0x24220,24);b=m.read(0x24238,24)
    m.write(0x24220,b);m.write(0x24238,a)
    m.write(0x24120,struct.pack('<ii',1,0))


class RC14(unittest.TestCase):
    def test_runtime_layout_not_fixed_header(self):
        m=personal_fixture()
        # Runtime header uses references-first layout instead of previous packed assumption.
        offsets=(16,24,64,68,72,76,32,40,48,56)
        metadata(m,0x20100,0x35000,DICT_NAMES,offsets)
        old=m.read(0x24010,32);m.write(0x24010,b'\0'*64);m.write(0x24010,old[:16]);m.write(0x24040,old[16:])
        ek=0x34000;class_at(m,ek,b'Entry',b'',0x34100);m.ptr(0x20300+0x40,ek);m.write(ek+0xf8,struct.pack('<i',40));metadata(m,ek,0x36000,ENTRY_NAMES,(16,20,24,32))
        details={};v,st=dictionary(m,0x24000,details=details)
        self.assertEqual(st,'stable_candidate');self.assertEqual(v,{'dw3:obj:0xD':3,'dw3:obj:0x8004':1});self.assertEqual(details['dictionary_layout'],'runtime_fields');self.assertEqual(details['entry_layout'],'runtime_fields')
        reorder(m);self.assertEqual(dictionary(m,0x24000)[0],v)
        m.write(0x35000+0x18,struct.pack('<i',24));self.assertIsNone(dictionary(m,0x24000)[0])
    def test_slot_reorder_does_not_change_item_state(self):
        m=personal_fixture();r=PersonalReader();args=(m,(m.root,m.klass),('0x200',m.field_root),{'0x200'})
        r.read(*args);before,_=r.read(*args);reorder(m);after,report=r.read(*args)
        self.assertEqual(before['items'],after['items']);self.assertNotIn('items',report['changes'])
        m.write(0x24238+16,struct.pack('<i',2));r.read(*args);after,report=r.read(*args)
        self.assertEqual(after['items']['13'],2);self.assertEqual(report['item_change_events']['decreased'],1)
        self.assertNotIn('dw3:obj',json.dumps(report));self.assertNotIn('32772',json.dumps(report))
        m.write(0x24238+16,struct.pack('<i',3));r.read(*args);after,report=r.read(*args);self.assertEqual(report['item_change_events']['increased'],1)
    def test_reject_reason_and_unknown_ids(self):
        m=personal_fixture();m.write(0x24120,struct.pack('<i',7));details={};self.assertIsNone(dictionary(m,0x24000,details=details)[0]);self.assertEqual(details['reason'],'bucket_chain')
        rows,n=project_inventory([{'id':'item:13','source_id':13,'quantity':None},{'id':'item:4','source_id':4,'quantity':None}],{'13':2,'32772':1})
        self.assertEqual(n,1);self.assertIsNone(rows[1]['quantity']);self.assertEqual(rows[2]['source_id'],32772)
        self.assertIsNone(project_inventory([],{'013':2}));self.assertIsNone(item_counts({'dw3:obj:0xD':2,'dw3:obj:0x0D':3})[0])
    def test_exact_quest_requirements_no_reward(self):
        req=payment_definition({'pago':{'objetos':[{'id':2,'cantidad':3}]},'recompensa':{'objetos':[{'id':1,'cantidad':2}]}});self.assertEqual(req,[{'id':'item:2','required':3}]);self.assertIsNone(payment_status(req,[])[0]['missing'])
        q={'id':'demo','name':'Known','payment_items':req,'flag_evidence':{'accepted_flag':'a','claimed_flag':'c','explicit_objective_flags':['g']}}
        ext={'quests_private':{'demo':q}};items=[{'id':'item:2','source_id':2,'name':'Booster','quantity':None}];sample={'personal_data':{'items':{'2':3},'flags':{'a':True}},'personal_report':{'items':'stable_candidate','flags':'stable_candidate'}}
        def snapshot():return {'inventory':{'items':items},'team':[],'quests':[],'boosters':[{'id':'item:2','name':'Pack','card_ids':['card:1']}]}
        s=snapshot();apply_personal(s,sample,ext,True);self.assertNotIn('requirements',s['quests'][0]);self.assertEqual(s['boosters'][0]['owned'],3)
        sample['personal_data']['flags']['g']=True;s=snapshot();apply_personal(s,sample,ext,True);self.assertEqual(visible_quests(s['quests'])[0]['requirements'][0]['missing'],0);self.assertEqual(s['quests'][0]['state'],'Active');self.assertEqual(s['inventory']['items'][0]['quest_requirements'][0]['required'],3)
        self.assertEqual(booster_matches([{'id':'card:1','name':'Card','owned':1}],s['boosters'],{'card:1':2},s['inventory']['items'])[0]['owned'],3)
        self.assertIsNone(items[0]['quantity']);sample['personal_data']['flags']['c']=True;s=snapshot();apply_personal(s,sample,ext,True);self.assertNotIn('requirements',s['quests'][0]);self.assertNotIn('quest_requirements',s['inventory']['items'][0])
    def test_profile_gate_requires_all_flags_and_items(self):
        q={'id':'demo','definition':{'objetivos':[{},{}]},'payment_items':[{'id':'item:13','required':1}]}
        profile={'flags':{'pw:m_demo_aceptada':True,'pw:m_demo_obj1':True,'pw:m_demo_obj2':True},'objetos':{'dw3:obj:0xD':1}}
        self.assertEqual(quest_flag_evidence(q,[profile])['profile_payment_gate_flags'],['pw:m_demo_obj1','pw:m_demo_obj2'])
        profile['objetos'].clear();self.assertEqual(quest_flag_evidence(q,[profile])['profile_payment_gate_flags'],[])
