import unittest,json
from test_encounters import sample,run,BASE,CUSTOM

class BaseEncounters(unittest.TestCase):
    def data(self):
        files=sample()
        for path,obj in files:
            if path==BASE+'grupos.json':
                obj['stages']['0x200']['zonas']=[[{'grupo':3,'arena':1,'musica':'a'}, {'grupo':999}], [{'grupo':4}]]
                obj['grupos'].append({'id':4,'enemigos':[]})
                obj['stages']['0x21B']['zonas']=[[{'grupo':3}]]
        files.append((CUSTOM+'mezcla-salvajes.json',{'grupos':{'3':[4]},'zonas':{'0x200':[[1,2]]},'casos':[{'nombre':'secret_fixture','esperado':{'enemigos':[7]}}]}))
        return run(files)
    def test_base_slots_and_no_script(self):
        d,links,r=self.data();m=d['encounter_map','0x200'];self.assertEqual(len(m['base_slots']),3);self.assertEqual(m['base_slots'][0]['members'][0]['enemy_id'],'7');self.assertEqual(m['base_slots'][1]['reference_status'],'missing');self.assertEqual(m['base_slots'][2]['members'],[]);self.assertEqual(len(m['candidate_enemy_definitions']),1);self.assertEqual(links,[])
    def test_overlay_not_assumed(self):
        d,_,r=self.data();m=d['encounter_map','0x21b'];self.assertEqual(len(m['base_slots']),1);self.assertEqual(len(m['custom_slots']),3);self.assertEqual(m['custom_priority'],'unverified');self.assertEqual(len(m['candidate_enemy_definitions']),2);self.assertEqual(r['reference_counts']['candidate_maps'],2)
    def test_mix_indexed_not_applied(self):
        d,_,r=self.data();self.assertEqual(r['reference_counts']['wild_cases_indexed'],1);self.assertEqual(r['reference_counts']['wild_grupos_indexed'],1);self.assertEqual(r['reference_counts']['wild_zonas_indexed'],1);self.assertEqual(d['wild_case','contenido/pelea/mezcla-salvajes.json:casos:0']['status'],'test_fixture_not_live_evidence');self.assertNotIn('secret_fixture',json.dumps(r));self.assertFalse(r['encounter_links_verified'])
    def test_custom_group_applies_to_base_slots(self):
        files=sample(extra_group=True)
        for path,obj in files:
            if path==BASE+'grupos.json':obj['stages']['0x200']['zonas']=[[{'grupo':3}]]
        d,_,r=run(files);m=d['encounter_map','0x200'];self.assertEqual(m['base_slots'][0]['reference_status'],'unique');self.assertEqual(m['candidate_enemy_definitions'],[])
