import tempfile,unittest
from datetime import datetime,timezone
from companion.activity_intelligence import ActivityIntelligence,classify

ROWS=[dict(id='leader:3',name='Seiryu Leader',type='Leader',stage='0x22e',active=True,group=3,enemy_names=['Minotarumon','Tyrannomon','Apemon'],cooldown_hours=24),
dict(id='raid:pharaohmon',name='Pharaohmon',type='Raid',stage='0x226',active=True),
dict(id='NPC Boss:pharaohmon',name='Pharaohmon',type='NPC Boss',stage='0x226',active=True)]
SESSION=(1,'scope','build',1)
def sample(bits=100,exp=20,active=False,stage='0x22e',name='Minotarumon',token='a',hp=100):
    s=dict(state='live_candidate',validation='campo_root_crosscheck',map_id=stage,build='build',battle_state='candidate' if active else 'idle',battle_reason='structural_candidate' if active else 'completion_evidence',personal_bits=bits,personal_probe={'bits_status':'stable_candidate'},party_status='candidate',party=[dict(index=1,species=2,exp=exp)],personal_report={'items':'stable_candidate'},personal_data={'items':{'42':1}})
    if active:s['battle_enemy']=dict(name=name,slot=1,species=8,level=13,hp=hp)
    s['activity_evidence_live']=dict(token=token,completion=not active,outcome_candidate=None if active else 'victory')
    return s
class ActivityTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory();self.addCleanup(self.temp.cleanup);self.t=0
        self.a=ActivityIntelligence(self.temp.name,clock=lambda:self.t)
    def feed(self,s,session=SESSION):
        self.a.observe(s,session,ROWS)
    def test_auto_and_cooldown(self):
        self.feed(sample());self.t=1;self.feed(sample(active=True));self.t=2;self.feed(sample(active=True,hp=10))
        self.t=3;self.feed(sample());self.t=17;self.feed(sample(608,196));self.t=34;self.feed(sample(608,196))
        r=self.a.records[0];self.assertEqual(r['bits_delta'],508);self.assertEqual(r['exp_delta'],{'1:2':176});self.assertEqual(r['observed_enemy_hp_drop'],90)
        self.assertEqual(r['outcome'],'unknown');self.assertEqual(r['outcome_candidate'],'victory');self.assertEqual(r['candidates'][0]['group'],3)
        self.assertEqual(self.a.public(ROWS)['cooldowns'],{})
        self.a.confirm(r['id'],'leader:3','victory',True,ROWS);self.assertGreater(self.a.public(ROWS)['cooldowns']['leader:3']['remaining_seconds'],86000)
        b=ActivityIntelligence(self.temp.name);b.observe(sample(),SESSION,ROWS);self.assertEqual(b.records[0]['outcome'],'victory')
        self.assertEqual(b.export('other')['reports'],[]);self.assertNotIn('scope',b.export('scope')['reports'][0])
    def test_ambiguity(self):
        self.assertEqual(len(classify(ROWS,'0x226',[{'name':'Pharaohmon'}])),2)
        self.assertEqual(classify(ROWS,'0x227',[{'name':'Pharaohmon'}]),[])
    def test_interruption(self):
        self.feed(sample());self.feed(sample(active=True));self.feed(sample(active=True,token='b'))
        self.assertEqual(self.a.records[0]['status'],'interrupted');self.assertEqual(len(self.a.records),1)
        self.feed(sample(),(2,'other','build',1));self.assertEqual(self.a.records,[])
    def test_no_reward_no_cooldown(self):
        report=dict(status='completed',finished=datetime.now(timezone.utc).isoformat(),activity={'id':'leader:3'},result={'victory_user_reported':True,'reward_user_reported':False})
        self.assertEqual(self.a.public(ROWS,[report])['cooldowns'],{})
    def test_dedup(self):
        self.a.observe(sample(),SESSION,ROWS,sample_id=0);self.a.observe(sample(active=True),SESSION,ROWS,sample_id=1)
        r=self.a.current['id'];self.a.observe(sample(active=True),SESSION,ROWS,sample_id=1)
        self.assertEqual(self.a.current['id'],r)
    def test_no_baseline(self):
        self.feed(sample(active=True));self.t=1;self.feed(sample(999));self.t=32;self.feed(sample(999))
        self.assertIsNone(self.a.records[0]['bits_delta'])
