import tempfile
import unittest
from pathlib import Path
from datetime import datetime, timedelta, timezone
from companion.log_monitor import FileFollower
from companion.log_projection import project, activity_candidates
from companion.reader_health import report
from companion.reader_profiles import COMPONENTS
from test_log_monitor import VERSION, ARRIVAL, FIELD, START, ENEMY, END, CREDIT, NORMAL, SAVE, POST


class StabilityTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.path=Path(self.tmp.name)/'Player.log';self.f=FileFollower(self.path)
        self.append(VERSION,ARRIVAL,FIELD)
    def tearDown(self):self.f.close();self.tmp.cleanup()
    def append(self,*lines):
        with self.path.open('a',encoding='utf-8') as f:f.write('\n'.join(lines)+'\n')
        self.f.poll()
    def view(self):return project(self.f.snapshot())
    def test_battle_does_not_remove_bootstrap_fields(self):
        self.append(START,ENEMY);v=self.view()
        self.assertEqual(v['stage'],'0x201');self.assertEqual(v['bits'],100);self.assertEqual(v['team'][0]['name'],'Testmon')
        self.assertEqual(v['evidence']['fields']['map'],{'status':'historical','observed_at':None})
        self.assertEqual(v['evidence']['fields']['position']['status'],'historical');self.assertEqual(v['battle']['state'],'active')
    def test_post_battle_team_replaces_only_team_and_bits(self):
        self.append(START,ENEMY,END,CREDIT,POST,NORMAL);v=self.view()
        self.assertEqual(v['bits'],186);self.assertEqual(v['evidence']['fields']['bits']['status'],'reported');self.assertEqual(v['evidence']['fields']['map']['status'],'historical')
        self.assertEqual(v['evidence']['last_completed_battle']['stage_source'],'historical_context')
        self.append(SAVE);v=self.view();self.assertEqual(v['evidence']['fields']['map']['status'],'event_report');self.assertEqual(v['position']['x'],21)
    def test_transition_hides_old_map_and_preserves_bits(self):
        self.append(ARRIVAL,FIELD);stamp=self.view()['evidence']['fields']['bits']['observed_at']
        self.append('[campo] cambio de mapa pedido: 0x201 → 0x200 (20,30) dir 4');v=self.view()
        self.assertIsNone(v['stage']);self.assertIsNone(v['position']);self.assertEqual(v['bits'],100)
        self.assertEqual(v['evidence']['fields']['bits'],{'status':'awaiting_report','observed_at':stamp})
        self.append(ARRIVAL.replace('0x201','0x200'));self.assertEqual(self.view()['stage'],'0x200');self.assertEqual(self.view()['evidence']['fields']['bits']['observed_at'],stamp)
    def test_conflict_clears_fields(self):
        self.append('[campo] cambio de mapa pedido: 0x201 → 0x200 (20,30) dir 4',ARRIVAL);v=self.view()
        self.assertIsNone(v['stage']);self.assertIsNone(v['bits']);self.assertEqual(v['team'],[])
    def test_invalid_team_clears_bits_without_clearing_map(self):
        self.append(ARRIVAL,'[campo] partida: pack D, bits 200, equipo invalid');v=self.view()
        self.assertEqual(v['stage'],'0x201');self.assertIsNone(v['bits']);self.assertEqual(v['team'],[])
    def test_character_change_clears_bootstrap_and_battle_context(self):
        self.append('[online] jugando con Example',START,ENEMY,END,NORMAL);v=self.view()
        self.assertIsNone(v['stage']);self.assertIsNone(v['bits']);self.assertEqual(v['team'],[]);self.assertIsNone(v['evidence']['last_completed_battle']['stage'])
    def test_version_switch_clears_old_data(self):
        self.append(ARRIVAL,FIELD,VERSION.replace('0.2.7','0.2.6'));self.assertIsNone(self.view())
        self.append(VERSION);v=self.view();self.assertIsNone(v['stage']);self.assertEqual(v['team'],[]);self.assertIsNone(v['bits'])
    def test_historical_context_not_used_for_activity_matching(self):
        self.assertEqual(activity_candidates({'stage':'0x201','stage_source':'historical_context','activity_context':{'kind':'lider','group':1}},[{'id':'leader','active':True,'stage':'0x201','type':'Leader','group':1,'name':'Leader'}]),[])
    def test_statuses_independent(self):
        self.append(START,ENEMY);v=self.view();v['local_log']=v['evidence'];v['reader']={'reader_components':dict.fromkeys(COMPONENTS,'untested')}
        r=report(v,{})
        self.assertEqual(set(r),set(COMPONENTS));self.assertEqual(r['current_map']['status'],'historical');self.assertEqual(r['battle_detection']['status'],'active_reported');self.assertEqual(r['tech_scanner']['status'],'partial_report');self.assertEqual(r['card_collection']['status'],'unavailable')
        self.assertTrue(all(x['native_status']=='untested' for x in r.values()))
    def test_offline_and_disabled(self):
        self.assertTrue(all(x['status']=='unavailable' for x in report({'mode':'offline'},{}).values()))
        self.append(START,ENEMY);v=project(self.f.snapshot(),battle_enabled=False);v['local_log']=v['evidence'];v['battle']['enabled']=False
        self.assertEqual(report(v,{})['battle_detection']['status'],'disabled');self.assertEqual(report(v,{})['current_map']['status'],'historical')
    def test_expired_enemy_does_not_expire_map(self):
        self.append(START,ENEMY);v=project(self.f.snapshot(),now=datetime.now(timezone.utc)+timedelta(seconds=121));v['local_log']=v['evidence'];r=report(v,{})
        self.assertEqual(r['tech_scanner']['status'],'stale_report');self.assertEqual(r['current_map']['status'],'historical');self.assertIsNone(v['battle']['enemy'])

    def test_previous_process_log_is_not_replayed(self):
        import os,time
        self.f.close();old=time.time()-100;os.utime(self.path,(old,old))
        self.f=FileFollower(self.path,min_mtime=old+50);self.f.poll()
        self.assertEqual(self.f.snapshot()['status'],'waiting_for_session');self.assertIsNone(self.view())
        self.path.write_text(VERSION+'\n'+ARRIVAL+'\n'+FIELD+'\n',encoding='utf-8');self.f.poll()
        self.assertEqual(self.view()['stage'],'0x201')

    def test_field_team_update_without_new_map(self):
        self.append(FIELD.replace('bits 100','bits 80'));v=self.view()
        self.assertEqual(v['bits'],80);self.assertEqual(v['evidence']['fields']['map']['status'],'historical')
        self.assertEqual(v['evidence']['fields']['team']['status'],'reported')
    def test_monitor_recovers_from_unexpected_failure(self):
        from unittest.mock import Mock
        from threading import Lock
        from companion.log_monitor import LogMonitor
        m=LogMonitor.__new__(LogMonitor);m.follower=Mock();m.follower.poll.side_effect=[ValueError('private'),None]
        m.follower.snapshot.side_effect=[{'status':'error','events':0},{'status':'following','events':1}]
        m.stop=Mock();m.stop.is_set.side_effect=[False,False,True];m.lock=Lock();m.failures=0;m.poll_ms=None;m.last_health_key=None
        m.run();self.assertEqual(m.data['status'],'following');self.assertEqual(m.data['monitor_health']['failures'],1)
        m.follower.reset.assert_called_once();m.follower.close.assert_called_once();self.assertNotIn('private',str(m.data))
