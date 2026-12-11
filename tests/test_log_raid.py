"""Sanitized fixtures reflecting the observed 0.2.7 raid record order."""
import unittest
from companion.log_reader import LogReader
from companion.log_projection import activity_candidates,battle_statistics,project
from test_log_monitor import ARRIVAL,FIELD,START,END,CREDIT,NORMAL
from test_log_battle import event

GROUP='[puente] Pelea grupo:example-opaque: grupo 0x0B, arena 0x13, música 0x60880000; equipo Example'
BOSS='[pelea]   enemigo 0: Zanbamon (M337ZAMB) HP 70000/70000 PM 9999/9999'
FORMATION=event('formacion',encuentro='raid',combatientes=[
    dict(lado=0,slot=0,posicion=0,especie=1151,nombre='BanchoStingmon',jugador='private-one'),
    dict(lado=0,slot=3,posicion=3,especie=369,nombre='Gallantmon',jugador='private-two'),
    dict(lado=1,slot=0,posicion=0,especie=337,nombre='Zanbamon',jugador=''),
    dict(lado=1,slot=1,posicion=-1,especie=173,nombre='Musyamon',jugador='')])
DEFEAT='[puente] fin de la pelea: derrota_grupo'
FIN=event('fin',resultado='derrota_grupo',exp=[],bits=0,exp_dv=0,objeto=0,premios=[])
RAID=dict(id='Raid:zanbamon',name='Zanbamon',type='Raid',stage='0x244',active=True)
NPC=dict(RAID,id='NPC Boss:zanbamon',type='NPC Boss')

class RaidTests(unittest.TestCase):
    def setUp(self):
        self.r=LogReader()
        for l in (ARRIVAL.replace('0x201','0x244'),FIELD,GROUP,START,BOSS,FORMATION):self.r.feed(l)
    def finish(self,*lines):
        for l in (FIN,DEFEAT,*lines):self.r.feed(l)
        return self.r.state['completed_battles'][-1]
    def test_group_before_terminal_preserved(self):
        self.assertEqual(self.r.state['battle_context'],dict(kind='raid',group=11))
        self.assertEqual(self.r.state['raid_boss']['species'],337)
        self.assertEqual(self.r.state['raid_formation'],dict(allied_slots=2,enemy_slots=2))
        self.assertNotIn('private-one',str(self.r.snapshot()));self.assertNotIn('example-opaque',str(self.r.snapshot()))
    def test_group_defeat_not_flee_or_reward(self):
        row=self.finish('[eventos] fin de la pelea: huida',NORMAL,NORMAL)
        self.assertEqual(row['outcome'],'derrota_grupo');self.assertEqual(row['reported_result']['reported_reward_entries'],0)
        self.assertIsNone(row['reward_confirmation']);self.assertEqual(len(self.r.state['completed_battles']),1)
        stats=battle_statistics([row]);self.assertEqual(stats['defeats'],1);self.assertEqual(stats['raid_defeats'],1);self.assertEqual(stats['raid_credit_unknown'],1);self.assertEqual(stats['bits_samples'],0)
    def test_raid_calendar_distinct_from_npc(self):
        row=self.finish(NORMAL)
        self.assertEqual([x['id'] for x in activity_candidates(row,[RAID,NPC])],['Raid:zanbamon'])
        self.assertEqual(activity_candidates(row,[dict(RAID,stage='0x200'),NPC]),[])
        self.assertEqual(activity_candidates(row,[RAID,dict(RAID,id='Raid:duplicate')]),[])
    def test_end_saved_before_map_request(self):
        row=self.finish('[campo] cambio de mapa pedido: 0x244 → 0x245 (1,2) dir 3',NORMAL)
        self.assertEqual(row['stage'],'0x244');self.assertEqual(len(self.r.state['completed_battles']),1)
    def test_end_saved_before_next_start(self):
        row=self.finish(START)
        self.assertEqual(row['outcome'],'derrota_grupo');self.assertEqual(self.r.state['battle_state'],'active_reported')
    def test_credited_group_totals_not_personal(self):
        self.r.feed(event('fin',resultado='derrota_grupo',bits=100,exp=[dict(slot=0,exp=2)],premios=[{'private':'discard'}]))
        for l in (DEFEAT,CREDIT,NORMAL):self.r.feed(l)
        row=self.r.state['completed_battles'][0];stats=battle_statistics([row]);self.assertEqual(stats['credited'],1);self.assertEqual(stats['bits_samples'],0);self.assertEqual(row['reported_result']['reported_reward_entries'],1);self.assertNotIn('discard',str(row))
    def test_group_form_not_assigned_to_personal_team(self):
        self.r.feed(event('entra',lado=0,slot=0,especie=369,nombre='Gallantmon'))
        v=project(dict(status='following',events=1,current=self.r.snapshot()));self.assertNotIn('battle_form',v['team'][0])
    def test_formation_ambiguity_no_match(self):
        self.r.feed(FORMATION.replace('"posicion": -1','"posicion": 1'))
        # A conflicting subsequent formation must not retain an old boss claim.
        self.assertIsNone(self.r.state['raid_boss'])
    def test_nonraid_group_not_classified_by_name(self):
        self.r.state['battle_context']=dict(kind='group',group=11)
        row=self.finish(NORMAL);self.assertEqual(activity_candidates(row,[RAID,NPC]),[])
