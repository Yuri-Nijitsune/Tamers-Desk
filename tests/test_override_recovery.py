import threading, tempfile, unittest
from pathlib import Path
from unittest.mock import patch
from companion import live, observations
from companion.battle import ControllerProbe
from companion.priority import apply
from test_live import Memory
from test_encounters import sample, run, BASE, CUSTOM
from test_knowledge_expansion import snapshot

class Overrides(unittest.TestCase):
    def test_source_rows_preserved_and_no_guessed_field_merge(self):
        data,_,report=run(sample(True,True))
        original='datos/pelea/datos/enemigos.json:enemigos:2'; custom='contenido/pelea/enemigos-custom.json:enemigos:7'
        self.assertEqual(data['enemy',original]['superseded_by'],custom)
        self.assertEqual(data['enemy',custom]['overrides'],original)
        self.assertIn('stats',data['enemy',original]['raw'])
        self.assertNotIn('stats',data['enemy',custom]['raw'])
        self.assertEqual(report['override_counts'],{'enemy':1,'group':1})
    def test_duplicate_original_id_stays_ambiguous(self):
        files=sample(True)
        for p,obj in files:
            if p==BASE+'enemigos.json':obj['enemigos'].append({'indice':8,'enemy_id':7})
        data,_,report=run(files)
        self.assertEqual(report['override_counts']['ambiguous_enemy'],1)
        self.assertEqual(data['group','contenido/pelea/enemigos-custom.json:grupos:1000']['group_details']['members'][1]['reference_status'],'ambiguous')
    def test_profile_precedence_explicit_index(self):
        files=sample()
        for p,obj in files:
            if p==BASE+'digimon.json':obj['perfiles']=[{'indice':900,'nombre':'Original'}]
        d,_,r=run(files)
        self.assertEqual(d['digimon','datos/pelea/datos/digimon.json:perfiles:900']['superseded_by'],'contenido/pelea/perfiles-custom.json:perfiles:900')
        self.assertEqual(r['override_counts']['digimon'],1)

class Recovery(unittest.TestCase):
    def test_expanded_window_finds_moved_root(self):
        m=Memory();m.data.extend(bytes(0x100000));old=m.field_root;new=0xa0000
        m.write(new,m.read(old,0x100));m.ptr(old+0x50,0);m.set_stage('0x21B')
        self.assertEqual(live.nearby_roots(m,m.root,old,threading.Event()),[])
        roots=live.nearby_roots(m,m.root,old,threading.Event(),radius=8*1024**2)
        self.assertEqual(roots,[new]);self.assertEqual(live.active_binding(m,m.root,m.klass,roots,{'0x200','0x21b'}),('0x21b',new))
    def test_transition_during_battle_read_does_not_publish_stale_map(self):
        with tempfile.TemporaryDirectory() as d:
            game=Path(d);(game/'PranexWorld-DW3.exe').write_bytes(b'test');fp,_=live.build_fingerprint(game);m=Memory();events=[];changed=False
            def step(probe,mem,stop):
                nonlocal changed
                if not changed:m.set_stage('0x21b');changed=True
                return None
            def emit(s):
                events.append(s)
                if s.get('map_id')=='0x21b':m.active=False
            with patch.object(ControllerProbe,'step',step):
                live.LiveWorker(1,game,{'0x200','0x21b'},fp,emit,backend=lambda *_:m).run()
            self.assertTrue(any(x.get('reason')=='binding_changed_during_battle_read' for x in events))
            self.assertEqual([x['map_id'] for x in events if 'map_id' in x],['0x21b'])
    def test_unverified_map_not_learned(self):
        self.assertIsNone(observations.sample_key(snapshot(observation_map_valid=False)))
        self.assertIsNotNone(observations.sample_key(snapshot(observation_map_valid=True)))
