import tempfile,unittest
from pathlib import Path
from types import SimpleNamespace
from companion.log_reader import LogReader
from companion.log_monitor import FileFollower
from companion.log_projection import project,session_key
from companion.reader_build import PRANEXWORLD_027
from test_log_reader import ARRIVAL, TEAM

VERSION='[online] API https://example.invalid, relay wss://example.invalid, versión 0.2.7, datos abcdef'
FIELD='[campo] partida: pack D, bits 100, equipo '+TEAM
START='[d-terminal] estado Combate'
ENEMY='[pelea]   enemigo 0: Testmon (MODEL) HP 251/251 PM 9999/9999'
END='[puente] fin de la pelea: victoria'
CREDIT='[puente] cierre online: acreditada'
POST='[puente] partida: bits 186, EXP DV 10; '+TEAM
NORMAL='[d-terminal] estado Normal'
SAVE='[campo] guardado (pelea): 0x201 (21,34) dir 3'

class MonitorTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.path=Path(self.tmp.name)/'Player.log';self.f=FileFollower(self.path)
    def tearDown(self):self.f.close();self.tmp.cleanup()
    def write(self,*lines,mode='a'):
        with self.path.open(mode,encoding='utf-8',newline='\n') as f:f.write('\n'.join(lines)+'\n')
    def test_bootstrap_no_new_history(self):
        self.write(VERSION,ARRIVAL,FIELD,START,ENEMY,END,CREDIT,POST,NORMAL,mode='w');self.f.poll();s=self.f.snapshot()
        self.assertEqual(s['events'],0);self.assertEqual(s['baseline']['bits'],186);self.assertEqual(s['current']['version'],'0.2.7');self.assertIsNone(s['current']['map_id']);self.assertIsNone(s['current']['last_completed_battle']);self.assertEqual(s['baseline']['observed_at']['map'],None)
        v=project(s);self.assertEqual(v['mode'],'log_history');self.assertEqual(v['stage'],'0x201');self.assertIsNone(v['battle']['enemy']);self.assertIsNone(v['evidence']['last_completed_battle'])
    def test_midgame_battle_then_save(self):
        self.write(VERSION,ARRIVAL,FIELD,mode='w');self.f.poll();self.write(START,ENEMY,END,CREDIT,POST,NORMAL,SAVE);updates=self.f.poll();s=self.f.snapshot()
        self.assertEqual(len(updates),7);self.assertEqual(s['current']['map_status'],'reported_save');self.assertEqual(s['current']['bits'],186);self.assertEqual(s['current']['position']['x'],21);self.assertEqual(project(s)['mode'],'log')
    def test_bootstrap_team_survives_first_transition_but_not_character_change(self):
        self.write(VERSION,ARRIVAL,FIELD,mode='w');self.f.poll()
        self.write('[campo] cambio de mapa pedido: 0x201 → 0x200 (20,30) dir 4');self.f.poll()
        v=project(self.f.snapshot());self.assertEqual(v['team'][0]['name'],'Testmon');self.assertEqual(v['evidence']['team_status'],'historical');self.assertIsNone(v['stage']);self.assertNotIn('team',v['evidence']['observed_at'])
        self.write(ARRIVAL.replace('0x201','0x200'),FIELD);self.f.poll()
        v=project(self.f.snapshot());self.assertEqual(v['evidence']['team_status'],'reported')
        self.write('[online] jugando con Example');self.f.poll()
        self.assertEqual(project(self.f.snapshot())['team'],[])
    def test_invalid_team_does_not_restore_history(self):
        self.write(VERSION,ARRIVAL,FIELD,mode='w');self.f.poll()
        self.write(ARRIVAL,'[campo] partida: pack D, bits 100, equipo invalid');self.f.poll()
        self.assertEqual(project(self.f.snapshot())['team'],[])
    def test_partial_record(self):
        self.write(VERSION,mode='w');self.f.poll();with_bytes=ARRIVAL.encode('utf-8')
        with self.path.open('ab') as f:f.write(with_bytes[:50])
        self.assertEqual(self.f.poll(),[])
        with self.path.open('ab') as f:f.write(with_bytes[50:]+b'\n')
        self.assertEqual(self.f.poll()[-1]['map_id'],'0x201')
    def test_no_preexisting_partial_promoted(self):
        self.path.write_bytes(VERSION.encode()+b'\n'+ARRIVAL.encode()[:20]);self.f.poll()
        with self.path.open('ab') as f:f.write(ARRIVAL.encode()[20:]+b'\n')
        self.assertEqual(self.f.poll(),[])
    def test_replace_and_regrow(self):
        self.write(VERSION,mode='w');self.f.poll();self.write(ARRIVAL,FIELD);self.f.poll();self.assertEqual(self.f.snapshot()['current']['map_id'],'0x201')
        self.write(VERSION,*(['[audio] unused']*100),mode='w');self.f.poll();s=self.f.snapshot();self.assertEqual(s['events'],0);self.assertIsNone(s['current']['map_id']);self.assertIsNone(s['baseline']['map_id'])
    def test_session_reset_clears_baseline(self):
        self.write(VERSION,ARRIVAL,FIELD,mode='w');self.f.poll();self.write('[online] jugando con Example');self.f.poll();self.assertIsNone(self.f.snapshot()['baseline']);self.assertIsNone(self.f.snapshot()['current']['map_id'])
    def test_shutdown_not_projected(self):
        self.write(VERSION,ARRIVAL,FIELD,mode='w');self.f.poll();self.write('CodeReloadManager destroyed');self.f.poll();self.assertIsNone(project(self.f.snapshot()))
    def test_missing_file_clears(self):
        self.write(VERSION,ARRIVAL,FIELD,mode='w');self.f.poll();self.f.close();self.path.unlink();self.f.poll();self.assertIsNone(project(self.f.snapshot()))
    def test_no_heartbeat_refresh(self):
        self.write(VERSION,mode='w');self.f.poll();self.write(ARRIVAL);self.f.poll();s=self.f.snapshot();self.assertEqual(self.f.poll(),[]);self.assertEqual(self.f.snapshot(),s)
    def test_wrong_version_rejected(self):
        self.write(VERSION.replace('0.2.7','0.2.6'),ARRIVAL,FIELD,mode='w');self.f.poll();self.assertIsNone(project(self.f.snapshot()));self.write(START,ENEMY);self.f.poll();self.assertIsNone(project(self.f.snapshot()))
    def test_battle_disable_and_multiple(self):
        self.write(VERSION,mode='w');self.f.poll();self.write(START,ENEMY);self.f.poll();s=self.f.snapshot();self.assertEqual(project(s)['battle']['enemy']['model'],'MODEL');self.assertIsNone(project(s,battle_enabled=False)['battle']['enemy']);self.write(ENEMY.replace('enemigo 0','enemigo 1'));self.f.poll();self.assertIsNone(project(self.f.snapshot())['battle']['enemy'])
    def test_silent_battle_expires(self):
        from datetime import datetime,timedelta
        self.write(VERSION,mode='w');self.f.poll();self.write(START,ENEMY);self.f.poll();s=self.f.snapshot()
        at=datetime.fromisoformat(s['current']['observed_at']['battle'])
        self.assertIsNotNone(project(s,now=at+timedelta(seconds=30))['battle']['enemy'])
        v=project(s,now=at+timedelta(seconds=121));self.assertIsNone(v['battle']['enemy']);self.assertEqual(v['evidence']['battle_state'],'stale_report')


class GateTests(unittest.TestCase):
    def test_exact_native_profile_required(self):
        a=SimpleNamespace(last_process={'pid':1,'created':2},cfg={'configured':True,'game_dir':'g','data_dir':'d'},desk_auto_connect=True,demo=False,process='detected',live_generation=1,live_state={'reason':'unsupported_assembly','reader_build':PRANEXWORLD_027.name,'build':PRANEXWORLD_027.identity.build})
        self.assertIsNotNone(session_key(a));a.live_state['build']='unrecognized';self.assertIsNone(session_key(a));a.live_state['build']=PRANEXWORLD_027.identity.build;a.desk_auto_connect=False;self.assertIsNone(session_key(a));a.desk_auto_connect=True;a.process='waiting';self.assertIsNone(session_key(a))
