import json,unittest
from companion.native import adapt

BASE='root/datos/pelea/datos/'
CUSTOM='root/contenido/pelea/'

def sample(extra_enemy=False,extra_group=False):
    return [(BASE+'enemigos.json',{'enemigos':[{'indice':2,'enemy_id':7,'nombre':'Base','stats':{'str':20},'res_elementales':[1,2]}]}),
            (BASE+'digimon.json',{'orden_res_elementales':['a','b'],'perfiles':[]}),
            (BASE+'grupos.json',{'grupos':[{'id':3,'enemigos':[{'enemy_id':7,'hp':100,'nivel':4}]}], 'stages':{'0x200':{'guion':[{'grupo':3}],'zonas':[[{'x':1}]]},'0x21B':{'zonas':[]}}}),
            (CUSTOM+'enemigos-custom.json',{'enemigos':[{'enemy_id':100,'nombre':'Custom','stats':{'str':30}}]+([{'enemy_id':7}] if extra_enemy else []),'grupos':[{'id':1000,'enemigos':[{'enemy_id':100,'hp':200},{'enemy_id':7,'hp':90}],'premios':{'exp':20}}]+([{'id':3,'enemigos':[]}] if extra_group else []),'encuentros':{'0x21B':[{'grupo':1000,'zona':2,'casilleros':[1,2]},{'grupo':3,'zona':1},{'grupo':999,'zona':0}]}}),
            (CUSTOM+'perfiles-custom.json',{'perfiles':[{'id':'custom_a','indice':900,'nombre':'Profile'}]})]

def run(files):
    (entities,texts,links),report=adapt(files)
    return {(k,i):json.loads(v) for k,i,v in entities},links,report

class EncounterTests(unittest.TestCase):
    def test_native_custom_ids(self):
        data,links,r=run(sample());self.assertEqual(r['reference_counts']['enemy_definitions'],2)
        self.assertIn(('digimon','contenido/pelea/perfiles-custom.json:perfiles:900'),data)
        self.assertIn(('enemy','contenido/pelea/enemigos-custom.json:enemigos:100'),data)
    def test_group_and_map_candidates(self):
        data,links,r=run(sample());e=data['encounter_definition','contenido/pelea/enemigos-custom.json:encuentros:0x21b']
        self.assertEqual(e['encounter_candidates'][0]['members'][0]['group_values']['hp'],200)
        self.assertEqual(e['encounter_candidates'][0]['members'][0]['reference_status'],'unique')
        self.assertEqual(e['encounter_candidates'][2]['reference_status'],'missing')
        self.assertEqual(r['reference_counts']['custom_encounter_rows'],3);self.assertEqual(links,[])
        self.assertFalse(r['encounter_links_verified'])
        self.assertNotIn('custom_encounter_candidates',data['stage_definition','datos/pelea/datos/grupos.json:stages:0x200'])
        self.assertTrue(r['base_zone_shapes'])
    def test_custom_enemy_and_group_priority(self):
        data,links,r=run(sample(True,True));e=data['encounter_definition','contenido/pelea/enemigos-custom.json:encuentros:0x21b']['encounter_candidates']
        self.assertEqual(e[0]['members'][1]['reference_status'],'unique');self.assertEqual(e[0]['members'][1]['definition'],'contenido/pelea/enemigos-custom.json:enemigos:7')
        self.assertEqual(e[1]['reference_status'],'unique');self.assertEqual(e[1]['group_definition'],'contenido/pelea/enemigos-custom.json:grupos:3')
    def test_resistance_raw(self):
        data,_,_=run(sample());e=data['enemy','datos/pelea/datos/enemigos.json:enemigos:2']['enemy_details']
        self.assertEqual(e['res_elementales']['unit'],'unverified');self.assertEqual(e['res_elementales']['raw_values'],[1,2]);self.assertEqual(e['res_elementales']['candidate_order'],['a','b'])
        self.assertTrue(e['not_live'])
    def test_diagnostics_no_leaf_values(self):
        _,_,r=run(sample());self.assertNotIn('Profile',json.dumps(r));self.assertNotIn('Custom',json.dumps(r))
