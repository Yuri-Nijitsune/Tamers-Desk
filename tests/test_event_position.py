import unittest
from companion.log_reader import LogReader
from companion.log_projection import project
from test_log_reader import ARRIVAL

BEFORE='[puente] campo antes: jugador (203,9,260,1) dir 5'
AFTER='[puente] campo después: jugador (203,9,260,1) dir 5'
class EventPositionTests(unittest.TestCase):
    def setUp(self):
        self.r=LogReader();self.r.feed(ARRIVAL,observed_at='map')
    def test_decimal_before(self):
        self.assertTrue(self.r.feed(BEFORE,observed_at='before'));s=self.r.snapshot()
        self.assertEqual((s['position']['x'],s['position']['z'],s['position']['kind']),(203.9,260.1,'before_battle'))
        self.assertEqual(s['observed_at']['map'],'map');self.assertEqual(s['observed_at']['position'],'before')
    def test_after_and_save(self):
        self.r.feed(BEFORE);self.r.feed(AFTER);self.assertEqual(self.r.state['position']['kind'],'after_battle')
        self.r.feed('[campo] guardado (pelea): 0x201 (204,260) dir 5');self.assertEqual(self.r.state['position']['x'],204)
    def test_ambiguous_format(self):
        for v in ['(203,9,260)','(203,99,260,1)','(203,9,260,1,0)']:
            before=self.r.snapshot();self.assertFalse(self.r.feed(BEFORE.replace('(203,9,260,1)',v)));self.assertEqual(before,self.r.snapshot())
    def test_transition_blocks(self):
        self.r.feed('[campo] cambio de mapa pedido: 0x201 → 0x200 (20,30) dir 4')
        self.assertFalse(self.r.feed(AFTER));self.assertIsNone(self.r.state['position'])
    def test_no_map_blocks(self):
        self.assertFalse(LogReader().feed(BEFORE))
    def test_historical_map_context(self):
        h=LogReader(historical=True);h.feed(ARRIVAL);h.state['version']='0.2.7'
        self.r.reset();self.r.state['version']='0.2.7';self.r.historical_stage='0x201'
        self.r.feed(BEFORE,observed_at='new');v=project({'status':'following','events':1,'baseline':h.snapshot(),'current':self.r.snapshot()})
        self.assertEqual(v['position']['x'],203.9);self.assertEqual(v['evidence']['fields']['map']['status'],'historical');self.assertEqual(v['evidence']['fields']['position'],{'status':'event_report_historical_context','observed_at':'new'})
    def test_manual_save_bootstrap(self):
        self.r.reset();self.r.historical_stage='0x201'
        self.assertFalse(self.r.feed('[campo] guardado ya (manual): 0x200 (204,260) dir 5'))
        self.assertTrue(self.r.feed('[campo] guardado ya (manual): 0x201 (204,260) dir 5'))
        self.assertEqual(self.r.state['map_status'],'reported_save')
    def test_npc_interaction(self):
        self.assertTrue(self.r.feed('[campo] hablar: nadie enfrente (más cercano actor:0x3C a 17 px; jugador (368,232) dir 1, punto (357,243))'))
        self.assertEqual(self.r.state['position']['kind'],'npc_interaction')
    def test_session_reset(self):
        self.r.feed(BEFORE);self.r.feed('CodeReloadManager destroyed');self.assertFalse(self.r.feed(AFTER));self.assertIsNone(self.r.state['position'])
