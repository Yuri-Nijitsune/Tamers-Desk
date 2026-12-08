import json,struct,unittest
from companion.battle import base_form_team,combat_sample,controller_evidence
from test_combat_team_crosscheck import TypedBattle

class BaseFormTests(unittest.TestCase):
    def evolved(self):
        m=TypedBattle()
        for start in (0x1e300,0x1e600):
            m.write(start+0x18,struct.pack('<i',99))
            m.write(start+0x9c,struct.pack('<i',10))
        return m
    def test_base_form_candidate(self):
        m=self.evolved();e,r=combat_sample(m,m.ctrl,m.root,m.klass,allow_copy=True)
        self.assertEqual(r,'structural_candidate');self.assertEqual(e['ownership_evidence'],'base_form_crosscheck')
    def test_state_only_base_form(self):
        m=self.evolved();m.ptr(m.ctrl+32,0);e,r=combat_sample(m,m.ctrl,m.root,m.klass,allow_copy=True)
        self.assertEqual(r,'structural_candidate');self.assertEqual(e['ownership_evidence'],'state_base_form_crosscheck')
    def test_missing_base_form(self):
        m=self.evolved();m.write(0x1e39c,struct.pack('<i',0));self.assertIsNone(combat_sample(m,m.ctrl,m.root,m.klass,allow_copy=True)[0])
    def test_wrong_level(self):
        m=self.evolved();m.write(0x1e330,struct.pack('<i',99));self.assertIsNone(base_form_team(m,m.team,m.playerlist))
    def test_wrong_name(self):
        m=self.evolved();m.ptr(0x1e320,0x1f100);self.assertIsNone(base_form_team(m,m.team,m.playerlist))
    def test_wrong_request(self):
        m=self.evolved();m.write(0x1e69c,struct.pack('<i',42));self.assertIsNone(combat_sample(m,m.ctrl,m.root,m.klass,allow_copy=True)[0])
    def test_diagnostics(self):
        m=self.evolved();d=controller_evidence(m,m.ctrl,m.root,m.klass);c=d['state_combat_comparison']
        self.assertFalse(c['species_match']);self.assertTrue(c['name_level_match']);self.assertTrue(c['base_form_match']);self.assertIn('base_data_types',c['base_data']);self.assertNotIn('Agumon',json.dumps(d));self.assertNotIn('Kunemon',json.dumps(d))
