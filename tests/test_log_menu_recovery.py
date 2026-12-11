import unittest
import tempfile
from pathlib import Path
from companion.log_reader import LogReader
from companion.log_monitor import FileFollower
from companion.log_projection import project
from test_log_monitor import VERSION,ARRIVAL,FIELD,START,ENEMY,NORMAL
from test_log_battle import PLAYER,event

ORDER='[campo] equipo cambiado en el menú (Othermon, Testmon): se guarda'
EQUIP='[menu] equipo Testmon hueco 4: poner 333 → OK'
USE='[menu] usar (online) ExampleItem sobre Testmon: efecto (500 HP geheilt.)'
LEVEL='[pelea] salvajes a la zona (NZ): nivel 40, premios 286 EXP / 851 bits'

class MenuRecovery(unittest.TestCase):
    def setUp(self):
        self.r=LogReader()
        for l in (VERSION,ARRIVAL,FIELD):self.r.feed(l,observed_at='old')
    def view(self):return project(dict(status='following',events=1,current=self.r.snapshot()))
    def test_order_preserves_values(self):
        self.assertTrue(self.r.feed(ORDER,observed_at='new'))
        rows=self.view()['team'];self.assertEqual([(r['name'],r['hp']) for r in rows],[('Othermon',80),('Testmon',40)])
        self.assertEqual(self.r.state['observed_at']['team'],'old');self.assertEqual(self.r.state['observed_at']['team_order'],'new')
    def test_equipment_replacement_and_order(self):
        self.r.feed(EQUIP);self.r.feed(EQUIP.replace('333','292'));self.r.feed(ORDER)
        rows=self.view()['team'];self.assertEqual(rows[1]['equipment_reports'][0]['item_id'],292);self.assertEqual(rows[0]['equipment_reports'],[])
        self.assertEqual(rows[1]['equipment'],[])
    def test_item_use_not_inferred_hp_or_stock(self):
        self.r.feed(USE);v=self.view();self.assertEqual(v['evidence']['last_item_use']['reported_heal_hp'],500);self.assertEqual(v['team'][0]['hp'],40);self.assertEqual(v['bits'],100)
    def test_invalid_or_ambiguous(self):
        for l in (ORDER.replace('Othermon','Testmon'),EQUIP.replace('Testmon','Unknown'),EQUIP.replace('OK','FAIL'),EQUIP.replace('hueco 4','hueco 99'),USE.replace('Testmon','Unknown')):
            self.assertFalse(self.r.feed(l))
        self.assertIsNone(self.r.state['team_order']);self.assertEqual(self.r.state['equipment_reports'],[])
    def test_duplicate_team_names(self):
        self.r.feed(FIELD.replace('Othermon','Testmon'));self.assertFalse(self.r.feed(EQUIP));self.assertFalse(self.r.feed(ORDER))
    def test_field_report_supersedes_order(self):
        self.r.feed(ORDER);self.r.feed(FIELD);self.assertEqual(self.view()['team'][0]['name'],'Testmon');self.assertIsNone(self.r.state['team_order'])
    def test_changed_members_and_session_reset(self):
        self.r.feed(EQUIP);self.r.feed(USE);self.r.feed(FIELD.replace('Othermon','Newmon'));self.assertEqual(self.r.state['equipment_reports'],[]);self.assertIsNone(self.r.state['last_item_use'])
        self.r.feed(EQUIP);self.r.feed('[online] jugando con Example');self.assertEqual(self.r.state['equipment_reports'],[])
    def test_map_transition_keeps_slot_report(self):
        self.r.feed(EQUIP);self.r.feed('[campo] cambio de mapa pedido: 0x201 → 0x200 (20,30) dir 4');self.r.feed(ARRIVAL.replace('0x201','0x200'));self.r.feed(FIELD)
        self.assertEqual(self.view()['team'][0]['equipment_reports'][0]['item_id'],333)
    def test_bootstrap_reorder_and_equipment(self):
        with tempfile.TemporaryDirectory() as tmp:
            path=Path(tmp)/'Player.log';path.write_text('\n'.join((VERSION,ARRIVAL,FIELD,EQUIP))+'\n',encoding='utf-8');f=FileFollower(path)
            try:
                f.poll();self.assertEqual(project(f.snapshot())['team'][0]['equipment_reports'][0]['source'],'historical')
                with path.open('a',encoding='utf-8') as file:file.write(ORDER+'\n'+EQUIP.replace('333','292')+'\n')
                f.poll();v=project(f.snapshot());self.assertEqual(v['team'][1]['name'],'Testmon');self.assertEqual(v['team'][1]['equipment_reports'][0]['item_id'],292);self.assertEqual(v['evidence']['fields']['team']['status'],'historical')
            finally:f.close()
    def test_encounter_level_is_not_species_level(self):
        self.r.feed(START);self.r.feed(LEVEL);self.r.feed(ENEMY);e=self.view()['battle']['enemy'];self.assertEqual(e['encounter_level'],40);self.assertIsNone(e['level']);self.r.feed(NORMAL);self.r.feed(START);self.r.feed(ENEMY);self.assertIsNone(self.view()['battle']['enemy']['encounter_level'])
    def test_nonlethal_and_stat_modifier(self):
        for l in (START,PLAYER,ENEMY,event('golpe',lado=1,slot=0,danio=145,hp=106),event('stat',lado=0,slot=0,stat='def',cantidad=-49,mod=-49,aplicado=True)):
            self.r.feed(l)
        v=self.view();self.assertEqual(v['battle']['enemy']['hp'],106);self.assertEqual(v['team'][0]['battle_form']['stat_modifiers'],{'def':-49});self.assertEqual(v['team'][0]['hp'],40)
        self.assertFalse(self.r.feed(event('stat',lado=0,slot=0,stat='def',mod=-99,aplicado=False)))
        self.r.feed(event('entra',lado=0,slot=0,nombre='NewForm',especie=5));self.assertNotIn('stat_modifiers',self.view()['team'][0]['battle_form'])
