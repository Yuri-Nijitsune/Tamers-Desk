import struct, tempfile, threading, unittest
from pathlib import Path
from unittest.mock import patch
from companion.core import Catalog,dump,atomic_json
from companion.map_battle import MapProfile,MapAnchors,profile_for
from companion.battle import ControllerProbe
from companion.battle_cache import BattleCache
from companion.encounter_seed import SEED
from test_battle import BattleMemory

BUILD=next(iter(SEED))

class MapProfileTests(unittest.TestCase):
    def test_build_map_and_id_domains(self):
        with tempfile.TemporaryDirectory() as td:
            db=Catalog(Path(td))
            with db.connect() as c:
                c.execute('INSERT INTO meta VALUES (?,?)',('game_build',BUILD))
                c.execute('INSERT INTO entities VALUES (?,?,?)',('encounter_map','0x23c',dump({'candidate_enemy_definitions':['static:99']})))
                c.execute('INSERT INTO entities VALUES (?,?,?)',('enemy','static:99',dump({'raw':{'nombre':'Other','enemy_id':99}})))
                c.execute('INSERT INTO translations VALUES (?,?,?,?,?)',('enemy','static:99','name','de','Andere'))
            db.record_observation((BUILD,'0x23c',207,'Apemon',21))
            p=profile_for(db,BUILD,'0x23C')
            self.assertEqual(p.stage,'0x23c')
            self.assertIn((207,(20,21)),p.observed)
            self.assertEqual(p.match({'species':207,'level':99,'name':'different'}),'observed_species_new_level')
            self.assertEqual(p.match({'species':700,'name':'Andere'}),'known_name')
            self.assertEqual(p.match({'species':99,'name':'unrelated'}),'unknown_enemy')
            self.assertIsNone(profile_for(db,'wrong','0x23c'))
            self.assertNotIn((207,(20,21)),profile_for(db,BUILD,'0x21d').observed)
    def test_anchor_preference_and_rotation(self):
        a=MapAnchors();p=MapProfile('0x23c',frozenset({'apemon'}),((207,(20,)),))
        a.remember('0x23c',{'species':207,'name':'Apemon'},0x20000,(0x30000,0x40000))
        for i in range(5):a.remember('0x200',{'species':12},0x100000+i*0x10000,())
        first=a.preferred(p,0x50000,(0x60000,0x10000),set())
        self.assertEqual(first,(0x20000,0x50000,0x30000,0x40000))
        second=a.preferred(p,0x50000,(0x60000,0x10000),set(),1)
        self.assertIn(0x140000,second);self.assertNotEqual(first,second)
        self.assertEqual(a.preferred(None,0x50000,None,set()),())

class MapSearchTests(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
        self.m=BattleMemory();self.m.process_token=lambda:1234;self.m.module_range=lambda:(0x1e000,0x1000);self.m.ptr(0x1e010,0x11600)
        self.cache=BattleCache(self.tmp.name,'build',17);self.base=(self.m.root,self.m.klass);self.stop=threading.Event()
        self.profile=MapProfile('0x200',frozenset({'kunemon'}),((12,(5,)),))
    def step(self,p,n=1):
        for _ in range(n):p.step(self.m,self.stop)
    def warm(self):
        self.cache.save(self.m,self.base,{0x11600},{self.m.ctrl});p=ControllerProbe(self.cache,passive=True);p.prepare(self.m,*self.base);p.set_map_profile(self.profile,self.m.field_root);return p
    def test_profile_only_cold_target_before_full_scan(self):
        atomic_json(self.cache.profile,dict(schema=1,build='build',slots=[16]))
        p=ControllerProbe(self.cache,passive=True);p.prepare(self.m,*self.base);p.set_map_profile(self.profile,self.m.field_root);p.request_hint();self.step(p,3)
        self.assertEqual(p.last['name'],'Kunemon');self.assertEqual(p.scan_starts,0);self.assertEqual(p.source,'map_targeted');self.assertEqual(p.map_match,'observed_species_new_level');self.assertEqual(p.map_search_runs,1)
        self.assertGreater(p.map_search_hits,0)
        p.remember_map_candidate(self.m,p.last);self.assertEqual(len(p.map_anchors.entries),1)
        self.assertNotIn(str(self.m.ctrl),str(p.status()))
    def test_unknown_enemy_accepted(self):
        p=self.warm();p.set_map_profile(MapProfile('0x200',frozenset({'apemon'}),((207,(20,)),)),self.m.field_root);self.step(p,3)
        self.assertEqual(p.last['name'],'Kunemon');self.assertEqual(p.map_match,'unknown_enemy')
    def test_ambiguity_not_resolved_by_map(self):
        self.m.write(0x1d000,self.m.read(self.m.ctrl,0x100));self.cache.save(self.m,self.base,{0x11600},{self.m.ctrl,0x1d000})
        p=ControllerProbe(self.cache,passive=True);p.prepare(self.m,*self.base);p.set_map_profile(self.profile,self.m.field_root);self.step(p,3)
        self.assertIsNone(p.last);self.assertEqual(p.reason,'ambiguous_controllers')
    def test_map_partial_results_and_fallback(self):
        atomic_json(self.cache.profile,dict(schema=1,build='build',slots=[16]))
        p=ControllerProbe(self.cache,passive=True);p.prepare(self.m,*self.base);p.set_map_profile(self.profile,self.m.field_root);p.request_hint()
        with patch('companion.battle_cache.nearby',return_value=({self.m.ctrl},1024,False)) as search:
            self.step(p);self.assertIn(self.m.field_root,search.call_args.kwargs['preferred'])
        self.assertFalse(p.scan_complete);self.assertIsNone(p.last);self.assertFalse(p.controllers)
        p.hint_due=0;self.step(p);self.assertEqual(p.scan_starts,1)
    def test_reload_uses_cached_controller(self):
        p=self.warm();self.step(p,3);self.assertIsNotNone(p.last)
        p.reload(self.m,*self.base);self.assertIsNone(p.last);self.step(p,2);self.assertIsNone(p.last);self.step(p)
        self.assertEqual(p.last['name'],'Kunemon');self.assertEqual(p.scan_starts,0);self.assertEqual(p.search_trigger,'reload')
    def test_map_link_evidence_is_advisory(self):
        p=self.warm();self.m.write(self.m.req+0x60,struct.pack('<i',0x200));director=0x1cc00;self.m.ptr(director+0x40,self.m.enemy)
        self.step(p,3);p.remember_map_candidate(self.m,p.last)
        self.assertEqual(p.map_direct_evidence['request_stage_numeric_match'],True)
        self.assertEqual(p.map_direct_evidence['director_enemy_in_list'],True)
        self.assertEqual(p.map_direct_evidence['director_enemy_type'],'Dw3.Pelea.Combatiente')
        p.set_map_profile(None);self.assertEqual(p.map_direct_evidence,{})
    def test_completed_not_fully_resampled(self):
        p=self.warm();self.m.ptr(self.m.ctrl+0xe0,self.m.name)
        with patch('companion.battle.combat_sample',side_effect=AssertionError('completed battle resampled')):
            self.assertIsNone(p.observe(self.m))
        self.assertEqual(p.reason,'completion_evidence')
