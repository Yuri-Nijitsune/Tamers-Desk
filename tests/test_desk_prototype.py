import unittest,tempfile
from pathlib import Path
from tamers_desk.backend import DemoBackend, OfflineBackend, visible_quests, booster_matches
from tamers_desk.state import State
from backend_example import DeskBridge
class Core(unittest.TestCase):
    def test_demo_isolated(self):
        d=DemoBackend();s=d.snapshot();s['team'].clear();self.assertEqual(len(d.snapshot()['team']),3)
    def test_offline(self):self.assertFalse(OfflineBackend().snapshot()['connection']['connected'])
    def test_quest_visibility(self):
        qs=[{'id':'x','visible':False,'state':'Active','name':'Secret'},{'id':'y','visible':True,'state':'Active','name':'Known','objective':'secret','future_steps':['secret'],'reward':'secret','progress':10},{'id':'z','visible':True,'state':'Active','name':'Shown','objective_visible':True,'objective':'Visible'}]
        v=visible_quests(qs);self.assertEqual([x['id'] for x in v],['y','z']);self.assertNotIn('secret',str(v));self.assertEqual(v[1]['objective'],'Visible')
    def test_boosters(self):
        s=DemoBackend().snapshot();m=booster_matches(s['cards'],s['boosters'],{'c3':2,'c4':2,'c5':1},s['inventory']['items']);self.assertEqual(m[0]['id'],'p1');self.assertEqual(len(m[0]['matches']),3);self.assertEqual(m[0]['owned'],8)
    def test_wishlist_complete(self):
        s=DemoBackend().snapshot();self.assertTrue(all(not p['matches'] for p in booster_matches(s['cards'],s['boosters'],{'c1':4},s['inventory']['items'])))
    def test_state_roundtrip(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'state.json';s=State(p);s.data['wishlist']={'c1':5};s.data['windows']['hub']=[1000,600,0,0];self.assertTrue(s.save());t=State(p);self.assertEqual(t.data['wishlist'],{'c1':5});self.assertEqual(t.data['windows']['hub'],[1000,600,0,0])
    def test_bad_json(self):
        with tempfile.TemporaryDirectory() as d:
            p=Path(d)/'state.json';p.write_text('broken');s=State(p);self.assertTrue(s.error);self.assertEqual(s.data['theme'],'Asuka')
    def test_bridge(self):
        b=DeskBridge();self.assertEqual(b.request('reload_battle',{})['state'],'queued');self.assertEqual(b.actions.get_nowait()[0],'reload_battle');b.publish({'mode':'live'});self.assertEqual(b.snapshot()['mode'],'live')
if __name__=='__main__':unittest.main()
