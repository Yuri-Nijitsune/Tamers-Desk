import unittest
from companion.log_reader import LogReader, parse_team

ARRIVAL='[campo] llegada a 0x201: jugador (12,34) dir 3, protagonista actor 2 (jugador (TEST)); escenario 30; recorrido 0x200 → 0x201'
TEAM='Testmon Nv 10 EXP 200 HP 40/50 PM 12/20, Othermon Nv 12 EXP 300 HP 80/80 PM 0/0'
class LogTests(unittest.TestCase):
    def setUp(self):self.r=LogReader();self.r.feed(ARRIVAL,observed_at='t1')
    def test_map_arrival(self):
        s=self.r.snapshot();self.assertEqual(s['map_id'],'0x201');self.assertEqual(s['position']['x'],12);self.assertEqual(s['observed_at']['position'],'t1')
    def test_transition(self):
        for arrow in ('→','â†’','->'):
            self.r.feed(f'[campo] cambio de mapa pedido: 0x201 {arrow} 0x200 (20,30) dir 4 (en puerta:0)')
            self.assertIsNone(self.r.state['map_id']);self.assertIsNone(self.r.state['position']);self.assertEqual(self.r.state['pending_map'],'0x200')
    def test_mismatch(self):
        self.r.feed('[campo] cambio de mapa pedido: 0x201 → 0x200 (20,30) dir 4')
        self.r.feed(ARRIVAL);self.assertEqual(self.r.state['map_status'],'ambiguous')
    def test_team(self):
        self.r.feed('[campo] partida: pack D, bits 100, equipo '+TEAM)
        self.assertEqual(self.r.state['team'][1]['mp_max'],0);self.assertEqual(self.r.state['bits'],100);self.assertIsNone(self.r.state['team'][0]['species'])
    def test_invalid_team(self):
        self.assertIsNone(parse_team(TEAM.replace('40/50','60/50')))
        self.r.feed('[campo] partida: pack D, bits 100, equipo invalid');self.assertIsNone(self.r.state['team'])
    def test_save(self):
        self.assertFalse(self.r.feed('[campo] guardado (mapa): 0x200 (10,20) dir 1'))
        self.r.feed('[campo] guardado (pelea): 0x201 (10,20) dir 1');self.assertEqual(self.r.state['position']['kind'],'save')
    def test_remote_ignored(self):
        before=self.r.snapshot();self.assertFalse(self.r.feed('[d-terminal] estado Combate (remoto:Someone)'));self.assertEqual(self.r.snapshot(),before)
    def test_battle(self):
        self.r.feed('[d-terminal] estado Combate');self.r.feed('[pelea]   enemigo 0: Testmon (MODEL) HP 251/251 PM 9999/9999')
        self.assertEqual(self.r.state['enemies'][0]['hp'],251);self.assertIsNone(self.r.state['enemies'][0]['level'])
        self.r.feed('[puente] fin de la pelea: victoria');self.assertEqual(self.r.state['enemies'],[])
        self.r.feed('[puente] cierre online: acreditada');self.r.feed('[puente] partida: bits 186, EXP DV 10; '+TEAM);self.r.feed('[d-terminal] estado Normal')
        self.assertEqual(self.r.state['last_completed_battle']['reward_confirmation'],'credited_reported');self.assertEqual(self.r.state['bits'],186)
    def test_no_false_reward(self):
        self.r.feed('[puente] cierre online: acreditada');self.assertIsNone(self.r.state['reward_confirmation'])
    def test_shutdown(self):
        self.r.feed('CodeReloadManager destroyed');self.assertIsNone(self.r.state['map_id']);self.assertEqual(self.r.state['map_status'],'session_ended')
    def test_historical(self):
        r=LogReader(historical=True);r.feed(ARRIVAL);self.assertEqual(r.state['observation_mode'],'historical');self.assertIsNone(r.state['observed_at']['map'])
    def test_private_ignored(self):
        before=self.r.snapshot();self.assertFalse(self.r.feed('[red] renovar (latido): token SECRET'));self.assertEqual(before,self.r.snapshot())
    def test_new_character(self):
        self.r.feed('[online] jugando con Example (cuenta Example, rol jugador)');self.assertIsNone(self.r.state['map_id']);self.assertNotIn('Example',str(self.r.snapshot()))
    def test_snapshot_isolated(self):
        s=self.r.snapshot();s['position']['x']=99;self.assertEqual(self.r.state['position']['x'],12)
    def test_no_refresh_for_unrelated_event(self):
        self.r.feed('[audio] irrelevant',observed_at='t2');self.assertEqual(self.r.state['observed_at']['position'],'t1')
    def test_version(self):
        self.r.feed('[online] API https://example.invalid, relay wss://example.invalid, versión 0.2.7, datos abcdef')
        self.assertEqual(self.r.state['version'],'0.2.7');self.assertNotIn('example.invalid',str(self.r.snapshot()))

    def test_team_survives_map_transition_without_refreshing_timestamp(self):
        self.r.feed('[campo] partida: pack D, bits 100, equipo '+TEAM,observed_at='t2')
        self.r.feed('[campo] cambio de mapa pedido: 0x201 → 0x200 (20,30) dir 4',observed_at='t3')
        self.assertEqual(self.r.state['team'][0]['name'],'Testmon')
        self.assertEqual(self.r.state['team_status'],'awaiting_report')
        self.assertEqual(self.r.state['observed_at']['team'],'t2')
        self.assertIsNone(self.r.state['position'])
        self.r.feed(ARRIVAL.replace('0x201','0x200'),observed_at='t4')
        self.assertEqual(self.r.state['team_status'],'awaiting_report')
        self.assertEqual(self.r.state['observed_at']['team'],'t2')
        self.r.feed('[campo] partida: pack D, bits 80, equipo '+TEAM.replace('40/50','50/50'),observed_at='t5')
        self.assertEqual(self.r.state['team_status'],'reported')
        self.assertEqual(self.r.state['team'][0]['hp'],50)
        self.assertEqual(self.r.state['observed_at']['team'],'t5')
    def test_conflicting_arrival_clears_team(self):
        self.r.feed('[campo] partida: pack D, bits 100, equipo '+TEAM)
        self.r.feed('[campo] cambio de mapa pedido: 0x201 → 0x200 (20,30) dir 4')
        self.r.feed(ARRIVAL)
        self.assertIsNone(self.r.state['team'])
        self.assertEqual(self.r.state['team_status'],'invalid')
