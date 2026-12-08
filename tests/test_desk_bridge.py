import json
import tempfile
import unittest
from pathlib import Path
from companion.core import Catalog,dump
from companion.desk_bridge import normalize,project_catalog
from test_knowledge_expansion import snapshot


def sample(**changes):
    s=snapshot(party_status='candidate',party=[dict(index=1,species=12,name='Testmon',level=10,hp=8,hp_max=10,mp=0,mp_max=5,exp=222)])
    s.update(changes);return s


class DeskBridgeTests(unittest.TestCase):
    def adapt(self,s=None,**changes):
        opts=dict(process='detected',fresh=True,configured=True,demo=False,battle_enabled=True);opts.update(changes)
        return normalize(s if s is not None else sample(),**opts)
    def test_normalization_and_unknown_fields(self):
        r=self.adapt();self.assertEqual(r['mode'],'live');self.assertEqual(r['connection']['map_id'],'0x21d')
        p=r['team'][0];self.assertEqual((p['id'],p['hp'],p['max_hp'],p['mp'],p['exp']),('party:1',8,10,0,222));self.assertIsNone(p['exp_pct']);self.assertIsNone(p['type'])
        self.assertEqual(r['battle']['enemy']['name'],'Kunemon');self.assertEqual(r['battle']['enemy']['stats']['STR'],20);self.assertEqual(r['battle']['evidence'],'validated_reader_candidate')
        self.assertEqual(r['quests'],[]);self.assertIsNone(r['inventory']['bits']);json.dumps(r,allow_nan=False)
    def test_no_live_data_when_not_fresh_or_not_configured(self):
        for opts in (dict(fresh=False),dict(configured=False),dict(process='waiting'),dict(demo=True)):
            r=self.adapt(**opts);self.assertEqual(r['mode'],'offline');self.assertEqual(r['team'],[]);self.assertIsNone(r['battle']['enemy'])
    def test_battle_end_and_disabled(self):
        for r in (self.adapt(sample(battle_state='idle')),self.adapt(battle_enabled=False),self.adapt(sample(battle_reason='completion_evidence'))):
            self.assertEqual(r['battle']['state'],'idle');self.assertIsNone(r['battle']['enemy'])
    def test_only_reader_validated_map(self):
        r=self.adapt(sample(validation='unknown'));self.assertEqual(r['mode'],'offline');self.assertIsNone(r['connection']['map_id'])
        r=self.adapt(sample(state='recovering',reason='battle_probe'));self.assertEqual(r['battle']['state'],'active');self.assertEqual(r['team'],[]);self.assertIsNone(r['connection']['map_id'])
    def test_projection_filters_unseen_areas_and_superseded_records(self):
        with tempfile.TemporaryDirectory() as t:
            db=Catalog(Path(t));build='a'*64
            with db.connect() as c:
                c.executemany('INSERT INTO meta VALUES (?,?)',[('fingerprint','test'),('game_build',build),('catalog_mode','native_partial')])
                c.executemany('INSERT INTO entities VALUES (?,?,?)',[
                    ('digimon','old',dump({'raw':{'nombre':'Old'},'superseded_by':'new'})),
                    ('digimon','new',dump({'raw':{'nombre':'Kunemon','stats':{'hp':10},'quest':'SECRET'},'handbook':{'future_steps':['SECRET']}})),
                    ('digimon','text:alias',dump({})),('map','0x21d',dump({'quest':'SECRET'}))])
                c.execute('INSERT INTO translations VALUES (?,?,?,?,?)',('map','0x21d','name','en','Known area'))
            db.record_observation((build,'0x21d',5,'Kunemon',5));db.record_observation((build,'0x21d',5,'Kunemon',8));db.record_observation((build,'0x222',6,'SECRET',50))
            r=project_catalog(db,'test',build,'0x21d','en');self.assertEqual(len(r['digimon']),1);self.assertEqual(r['area'],'Known area');self.assertEqual(r['digimon'][0]['locations'][0]['levels'],[5,8]);self.assertNotIn('SECRET',json.dumps(r));self.assertEqual(r['base'][0]['locations'],[])
            r2=project_catalog(db,'test',build,None,'en',r['base']);self.assertEqual(r2['digimon'][0]['locations'],[]);self.assertEqual(r2['encounters'],[]);self.assertIsNone(project_catalog(db,'invalid',build,None,'en'))
