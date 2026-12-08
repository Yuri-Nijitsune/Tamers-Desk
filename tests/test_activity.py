import tempfile,unittest
from companion.activity import ActivityProbe,project,capture
class Tests(unittest.TestCase):
    def sample(self,n=1):
        return dict(state='live_candidate',validation='campo_root_crosscheck',map_id='0x226',build='test',battle_state='idle',personal_report={'flags':'stable_candidate','vars':'stable_candidate','items':'stable_candidate'},personal_data={'flags':{'pw:boss':bool(n-1),'private':'secret'},'vars':{'pw:count':n},'items':{'42':n}})
    def test_capture(self):
        s=self.sample();self.assertNotIn('private',capture(s)['fields']['flags'])
        s['personal_report']['vars']='stabilizing';self.assertNotIn('vars',capture(s)['fields'])
        s['validation']='bad';self.assertIsNone(capture(s))
    def test_probe(self):
        with tempfile.TemporaryDirectory() as t:
            p=ActivityProbe(t);p.start({'id':'raid:test','name':'Test','type':'Raid'},self.sample(),1)
            p.observe(self.sample(2),1);p.finish(self.sample(2),1,True,None)
            r=p.export()['reports'][0]
            self.assertEqual(r['status'],'completed');self.assertEqual(r['result']['changes']['items'][0]['after'],2)
            self.assertFalse(r['result']['automatic_verification']);self.assertIsNone(r['result']['reward_user_reported'])
    def test_session_change(self):
        with tempfile.TemporaryDirectory() as t:
            p=ActivityProbe(t);p.start({'id':'x'},self.sample(),1);p.observe(self.sample(),2)
            self.assertEqual(p.public()['status'],'interrupted')
    def test_catalog(self):
        src={'contenido/campo/lideres-revancha.json':{'_comentario':'24 h cuenta + stage + grupo','lideres':[{'grupo':3,'stage':'0x200','nombre':'Leader'}]}}
        m={'constantes':{'registros':[{'clave':'cartas_premios_npc','valor':[{'rival':1,'stage':'0x200','enfriamiento_h':20},{'rival':2,'stage':'0x200','una_vez':True}]}]}}
        rows=project(src,m,15);self.assertEqual(len(rows),3);self.assertEqual(next(r for r in rows if r['type']=='Leader')['cooldown_hours'],24)
        self.assertIsNone(next(r for r in rows if r['id'].startswith('Card Duel:2'))['cooldown_hours'])
