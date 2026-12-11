import json
import unittest
from companion.log_reader import LogReader
from companion.log_projection import project, enrich_team, battle_statistics, activity_candidates
from test_log_monitor import ARRIVAL,FIELD,START,END,CREDIT,NORMAL

# Synthetic redacted fixture reflecting the actual 0.2.7 event contract.
ENEMY='[pelea]   enemigo 0: Examplemon (M001EXAM) HP 288/288 PM 9999/9999'
PLAYER='[pelea]   jugador 0: ExampleForm (M002FORM) HP 3335/3335 PM 2125/2125'

def event(kind,**fields):return '[pelea]     73 '+json.dumps(dict(tipo=kind,**fields))

class StructuredBattle(unittest.TestCase):
    def setUp(self):
        self.r=LogReader()
        for line in (ARRIVAL,FIELD,START,PLAYER,ENEMY):self.r.feed(line)
    def view(self,**kw):return project(dict(status='following',events=1,current=self.r.snapshot()),**kw)
    def enemy(self):return self.view()['battle']['enemy']
    def test_exact_identity(self):
        self.r.feed(event('entra',lado=1,slot=0,especie=457,nombre='Examplemon'))
        self.assertEqual(self.enemy()['species_id'],'457');self.assertEqual(self.enemy()['hp'],288)
    def test_damage_is_not_hp_delta(self):
        self.r.feed(event('golpe',lado=1,slot=0,danio=3516,hp=0))
        self.assertEqual(self.enemy()['hp'],0);self.assertEqual(self.enemy()['log_kind'],'event_report')
        self.assertEqual(self.r.state['reported_damage_to_enemies'],3516)
        self.assertEqual(self.view()['battle']['evidence'],'local_log_event_report')
    def test_own_battle_form_separate(self):
        self.r.feed(event('entra',lado=0,slot=0,especie=1151,nombre='ExampleForm'))
        self.assertEqual(self.r.state['battle_party'][0]['species'],1151)
        self.assertNotEqual(self.view()['team'][0]['name'],'ExampleForm')
    def test_selection_not_guess(self):
        self.r.feed(ENEMY.replace('enemigo 0','enemigo 1').replace('Examplemon','Othermon'))
        self.assertIsNone(self.enemy());self.r.feed(event('entra',lado=1,slot=0,especie=457,nombre='Examplemon'))
        self.assertEqual(self.enemy()['id'],'log-enemy:0')
        self.r.feed(event('cambio',lado=1,sale=0,entra=1));self.assertEqual(self.enemy()['name'],'Othermon')
        self.r.feed(event('cambio',lado=1,sale=1,entra=2));self.assertIsNone(self.enemy())
    def test_new_form_clears_initial_values(self):
        self.r.feed(event('entra',lado=1,slot=0,especie=99,nombre='NewForm'))
        self.assertIsNone(self.enemy()['hp']);self.assertIsNone(self.enemy()['model'])
    def test_heal_absolute_and_ko(self):
        self.r.feed(event('golpe',lado=1,slot=0,danio=100,hp=188));self.r.feed(event('cura',lado=1,slot=0,hp=30,hp_actual=218,mp=0))
        self.assertEqual(self.enemy()['hp'],218);self.assertEqual(self.enemy()['mp'],9999)
        self.r.feed(event('ko',lado=1,slot=0));self.assertEqual(self.enemy()['hp'],0)
    def test_invalid_or_outside_battle(self):
        for fields in (dict(lado=True,slot=0,danio=4,hp=0),dict(lado=1,slot=0,danio=4,hp=999),dict(lado=1,slot=9,danio=4,hp=0)):
            self.assertFalse(self.r.feed(event('golpe',**fields)))
        self.r.feed(NORMAL);self.assertFalse(self.r.feed(event('golpe',lado=1,slot=0,danio=4,hp=0)))
    def test_rewards_only_after_credit(self):
        self.r.feed(event('fin',resultado='victoria',bits=70,exp_dv=7,objeto=375,exp=[{'slot':0,'exp':3,'milesimas':100}],private='discard'))
        self.assertEqual(self.view()['evidence']['completed_battles'],[])
        for l in (END,CREDIT,NORMAL,NORMAL):self.r.feed(l)
        rows=self.view()['evidence']['completed_battles'];self.assertEqual(len(rows),1);self.assertNotIn('private',str(rows))
        self.assertEqual(rows[0]['reported_result']['objeto'],375);self.assertEqual(battle_statistics(rows)['bits'],70);self.assertEqual(battle_statistics(rows)['exp'],3)
    def test_result_without_credit(self):
        self.r.feed(event('fin',resultado='victoria',bits=70));self.r.feed(END);self.r.feed(NORMAL)
        self.assertEqual(battle_statistics(self.r.state['completed_battles'])['bits_samples'],0)
    def test_conflicting_result(self):
        self.r.feed(event('fin',resultado='derrota',bits=70));self.r.feed(END);self.r.feed(CREDIT);self.r.feed(NORMAL)
        self.assertIsNone(self.r.state['completed_battles'][0]['reported_result'])
    def test_history_and_disable(self):
        for l in (END,CREDIT,NORMAL):self.r.feed(l)
        self.assertEqual(self.view(battle_enabled=False)['evidence']['completed_battles'],[])
        baseline=self.r.snapshot();baseline.update(observation_mode='historical',version='0.2.7')
        self.assertEqual(project(dict(status='following',events=0,baseline=baseline,current={}))['evidence']['completed_battles'],[])
        self.r.feed('CodeReloadManager destroyed');self.assertEqual(self.r.state['completed_battles'],[])
    def test_catalog_match_ambiguous(self):
        team=[dict(name='Alpha',species_id=None),dict(name='Beta',species_id=None)]
        rows=[dict(name='ALPHA',type='Partner / form',species_id=2),dict(name='Beta',type='Partner / form',species_id=3),dict(name='Beta',type='Partner / form',species_id=4)]
        enrich_team(team,dict(summaries=rows));self.assertEqual(team[0]['species_id'],'2');self.assertIsNone(team[1]['species_id'])

    def test_activity_explicit_leader_context(self):
        self.r.feed('[puente] Pelea lider:lider-example: grupo 0x03, arena 0x12, música 0x608C0000; equipo Example')
        for l in (END,CREDIT,NORMAL):self.r.feed(l)
        row=self.r.state['completed_battles'][0]
        rows=[dict(id='Leader:3:0x201',name='Example Leader',type='Leader',stage='0x201',group=3,active=True),dict(id='Leader:3:0x200',name='Other',type='Leader',stage='0x200',group=3,active=True)]
        self.assertEqual(activity_candidates(row,rows),[dict(id='Leader:3:0x201',name='Example Leader',type='Leader',evidence='reported_leader_group_and_stage')])
        self.assertEqual(row['enemies'][0]['name'],'Examplemon')
    def test_activity_npc_and_raid_not_conflated(self):
        self.r.feed('[puente] Pelea jefe:examplemon: grupo 0x2711, arena 0x08, música 0x60880000; equipo Example')
        for l in (END,CREDIT,NORMAL):self.r.feed(l)
        row=self.r.state['completed_battles'][0]
        rows=[dict(id='NPC Boss:examplemon',name='Examplemon',type='NPC Boss',stage='0x201',active=True),dict(id='Raid:examplemon',name='Examplemon',type='Raid',stage='0x201',active=True)]
        self.assertEqual([r['id'] for r in activity_candidates(row,rows)],['NPC Boss:examplemon'])
        self.assertEqual(activity_candidates(row,rows[1:]),[])
    def test_activity_name_only_candidate(self):
        for l in (END,CREDIT,NORMAL):self.r.feed(l)
        row=self.r.state['completed_battles'][0]
        rows=[dict(id='Raid:examplemon',name='Examplemon',type='Raid',stage='0x201',active=True)]
        self.assertEqual(activity_candidates(row,rows)[0]['evidence'],'catalog_name_and_stage_candidate')
        row['stage']=None;self.assertEqual(activity_candidates(row,rows),[])
    def test_activity_context_conflict(self):
        for group in ('0x03','0x04'):self.r.feed(f'[puente] Pelea lider:lider-example: grupo {group}, arena 0x12, música 0x608C0000; equipo Example')
        for l in (END,CREDIT,NORMAL):self.r.feed(l)
        row=self.r.state['completed_battles'][0]
        rows=[dict(id='NPC Boss:examplemon',name='Examplemon',type='NPC Boss',stage='0x201',active=True)]
        self.assertEqual(activity_candidates(row,rows),[])
