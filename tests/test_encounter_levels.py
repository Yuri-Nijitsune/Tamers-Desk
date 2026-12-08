import tempfile,unittest
from pathlib import Path
from companion.core import Catalog,dump
from companion.encounter_seed import SEED
from companion import knowledge,observations

BUILD=next(iter(SEED))

class EncounterLevels(unittest.TestCase):
    def test_seed_and_local_build_scope(self):
        with tempfile.TemporaryDirectory() as td:
            db=Catalog(Path(td))
            with db.connect() as c:c.execute('INSERT INTO meta VALUES (?,?)',('game_build',BUILD))
            self.assertEqual(len(db.combined_observed(BUILD)),60)
            self.assertEqual(db.observation_export()['count'],0)
            self.assertEqual(db.combined_observed('b'*64),[])
            self.assertTrue(db.record_observation((BUILD,'0x242',413,'Numemon',40)))
            self.assertTrue(db.record_observation((BUILD,'0x242',413,'Numemon',43)))
            rows=db.combined_observed(BUILD,'0x242')
            self.assertEqual(next(r['sources'] for r in rows if r['name']=='Numemon' and r['level']==40),['shared','local'])
            num=next(g for g in observations.level_groups(rows) if g['species_id']==413)
            self.assertEqual(num['levels'],[40,43]);self.assertEqual(db.observation_export()['count'],2)
            self.assertEqual(Catalog(Path(td)).combined_observed(BUILD,'0x242'),rows)
    def test_merge_and_ambiguity(self):
        with tempfile.TemporaryDirectory() as td:
            db=Catalog(Path(td));b='a'*64
            with db.connect() as c:
                c.execute('INSERT INTO meta VALUES (?,?)',('game_build',b))
                c.execute('INSERT INTO entities VALUES (?,?,?)',('enemy','source:123',dump({'raw':{'nombre':'Numemon','enemy_id':123}})))
                c.execute('INSERT INTO translations VALUES (?,?,?,?,?)',('enemy','source:123','name','en','Numemon'))
                c.execute('INSERT INTO translations VALUES (?,?,?,?,?)',('enemy','source:123','name','de','Numemon DE'))
            for stage,sp,name,lv in [('0x242',413,'Numemon',40),('0x242',413,'Numemon DE',43),('0x243',413,'Numemon',70),('0x242',99,'Other',12)]:
                db.record_observation((b,stage,sp,name,lv))
            candidate={'id':'source:123','name':'Numemon','knowledge':{'levels':[35,38],'groups':[]}}
            merged,unknown,groups=knowledge.merge_area_levels(db,'0x242',b,[candidate]);k=merged[0]['knowledge']
            self.assertEqual(k['levels'],[35,38,40,43]);self.assertEqual(k['level_span'],'35–43');self.assertEqual(k['static_levels'],[35,38]);self.assertEqual(k['observed_levels'],[40,43]);self.assertEqual(k['observed_species_id'],413)
            self.assertEqual([g['species_id'] for g in unknown],[99]);self.assertEqual(candidate['knowledge']['levels'],[35,38])
            with db.connect() as c:c.execute('INSERT INTO entities VALUES (?,?,?)',('encounter_map','0x242',dump({'candidate_enemy_definitions':['source:123'],'handbook':{'enemies':{'source:123':{'levels':[35,38],'groups':[]}}}})))
            self.assertEqual(knowledge.enemy_map_ranges(db,'source:123',b)[0]['level_span'],'35–43')
            db.record_observation((b,'0x242',414,'Numemon',50))
            merged,unknown,_=knowledge.merge_area_levels(db,'0x242',b,[candidate]);self.assertEqual(merged[0]['knowledge']['levels'],[35,38]);self.assertEqual(len(unknown),3)
            with db.connect() as c:c.execute('INSERT INTO entities VALUES (?,?,?)',('enemy','second',dump({'raw':{'nombre':'Numemon'}})))
            merged,unknown,_=knowledge.merge_area_levels(db,'0x242',b,[candidate,dict(candidate,id='second')]);self.assertEqual(len(unknown),3);self.assertTrue(all(not c['knowledge']['observed_levels'] for c in merged))
    def test_level_span_and_real_seed(self):
        self.assertEqual(knowledge.level_span([6,13]),'6–13');self.assertEqual(knowledge.level_span([5,5]),'5');self.assertEqual(knowledge.level_span([]),'')
        with tempfile.TemporaryDirectory() as td:
            db=Catalog(Path(td));groups=observations.level_groups(db.combined_observed(BUILD,'0x2b3'))
            eb=next(g for g in groups if g['name']=='Ebidramon');self.assertEqual(eb['levels'],[48,49,50,51])
