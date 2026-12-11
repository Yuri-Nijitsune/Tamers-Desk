import json
import tempfile
import unittest
from pathlib import Path

from companion import catalog_source, core, desk_knowledge, world_knowledge
from companion.activity_intelligence import classify
from companion.beta_features import cached_start_allowed
from companion.desk_bridge import apply_personal, normalize


OLD = 'ff6e3b45b125c54e'
CURRENT = '2472567224cbf2c7'


def catalog(version, fingerprint, **tables):
    tables['recursos'] = [{'datos_version': fingerprint}]
    path = f'datos/contenido-servidor/contenido-v{version}.json'
    return path, {'contenido_version': version, 'contenido': {'esquema': 1, 'modulos': {
        name: {'registros': rows} for name, rows in tables.items()
    }}}


def snapshots(fingerprint):
    return dict([('kit.json', {'version': '0.2.6' if fingerprint == OLD else '0.2.7',
                               'datos_version': fingerprint}),
                 catalog(15, OLD, enemigos=[{'id': 8, 'nombre': 'Historical enemy'}],
                         grupos=[{'id': 3, 'enemigos': [{'enemigo': 8}]}],
                         peleas_stage=[{'stage': '0x26E', 'grupo': 3}], objetos=[], misiones=[]),
                 catalog(62, '8a8bbba787fd4c88'), catalog(70, '52a82dd2991e9af4')])


def installation():
    return {
        'datos/pelea/datos/grupos.json': {'stages': {'0x26E': {'guion': None}}},
        'contenido/pelea/enemigos-custom.json': {
            'enemigos': [{'enemy_id': 2140, 'nombre': 'Local enemy', 'def': 40,
                          'res_elementales': [101] * 7, 'tecnica_a': 693}],
            'grupos': [{'id': 10093, 'enemigos': [{'enemigo': 2140, 'nivel': 76}]}],
            'encuentros': {'0x26E': [{'grupo': 10093, 'zona': 1, 'casilleros': [0]}]}},
        'contenido/pelea/perfiles-custom.json': {'perfiles': [
            {'id': 'dorumon', 'indice': 154, 'nombre': 'Dorumon', 'tecnica_basica': 693}]},
        'contenido/pelea/tecnicas-custom.json': {'tecnicas': [{'id': 693, 'nombre': 'Local technique'}]},
        'contenido/campo/objetos-custom.json': {'objetos': [{'id': 428, 'nombre': 'Local item', 'tiendas': [22]}]},
        'contenido/campo/lideres-revancha.json': {
            '_comentario': '24 h; cuenta + stage + grupo',
            'lideres': [{'id': 'lider-genbu', 'nombre': 'Genbu', 'stage': '0x26E', 'grupo': 10093}]},
        'contenido/servidor/ajustes-catalogo.json': {
            'fuentes': [{'fuente': 'dw3:0x26E:0x30D:0', 'stage': '0x26E', 'requiere_pelea': 10093, 'una_vez': True}]},
        'contenido/misiones/dorumon/mision.json': {
            'id': 'dorumon', 'nombre': 'Dorumon', 'requisitos': {'escenario_min': 30},
            'objetivos': [{'tipo': 'acertijo'}, {'tipo': 'combate'}],
            'recompensa': {'alternativas': [{'bits': 20000}]}},
        'contenido/estados/demo.json': {'flags': {'pw:m_dorumon_aceptada': True, 'pw:m_dorumon_obj1': True}},
        'datos/mapas/0x26E/mapa.json': {
            'id': 'dw3:0x26e', 'fondo': {'ancho': 20, 'alto': 20, 'png': 'map.png'},
            'puertas': [{'hacer': [{'ir_a_mapa': 'dw3:0x0'}, {'ir_a_mapa': 'dw3:0x26D'}]}]},
        'contenido/mapa-mundo/amaterasu-norte.json': {
            'titulo': 'Sector Norte', 'zonas': [{'nombre': 'North zone', 'stages': ['0x26E']}]},
    }


class GameDataIntelligence(unittest.TestCase):
    def test_historical_v15_beats_incompatible_higher_versions(self):
        source = snapshots(OLD)
        evidence, _ = catalog_source.select(source)
        self.assertEqual(evidence['catalog_version'], 15)
        self.assertEqual(evidence['compatibility'], 'verified')
        self.assertFalse(evidence['signature_verified'])
        self.assertFalse(evidence['server_authority_verified'])
        self.assertEqual([r['compatibility'] for r in evidence['candidates']],
                         ['verified', 'incompatible', 'incompatible'])

    def test_highest_structurally_supported_candidate(self):
        source = snapshots(OLD)
        source.update([catalog(16, OLD), catalog(17, OLD)])
        source['datos/contenido-servidor/contenido-v17.json']['contenido']['esquema'] = 2
        self.assertEqual(world_knowledge.latest(source)[0], 16)

    def test_027_has_no_compatible_catalog(self):
        evidence, modules = catalog_source.select(snapshots(CURRENT))
        self.assertEqual(evidence['compatibility'], 'incompatible')
        self.assertEqual(evidence['fallback'], 'local_and_original_only')
        self.assertIsNone(evidence['catalog_version'])
        self.assertEqual(modules, {})

    def test_027_selects_compatible_v18_over_v62_and_v70(self):
        source = snapshots(CURRENT)
        source.update([catalog(18, CURRENT, objetos=[])])
        report, modules = catalog_source.select(source)
        self.assertEqual(report['catalog_version'], 18)
        self.assertEqual(report['compatibility'], 'verified')
        self.assertEqual(modules['objetos']['registros'], [])
        self.assertFalse(report['signature_verified'])

    def test_missing_invalid_and_conflicting_fingerprints(self):
        s = snapshots(OLD)
        del s['kit.json']
        self.assertEqual(catalog_source.select(s)[0]['fingerprint_status'], 'missing')
        s['datos/preparacion.json'] = {'datos_version_esencial': OLD.upper()}
        self.assertEqual(catalog_source.select(s)[0]['catalog_version'], 15)
        s['kit.json'] = {'datos_version': CURRENT}
        self.assertEqual(catalog_source.select(s)[0]['fingerprint_status'], 'conflicting')
        s['kit.json'] = None
        self.assertEqual(catalog_source.select(s)[0]['compatibility'], 'unknown')
        self.assertEqual(catalog_source.select({'kit.json': {'datos_version': OLD}})[0]['compatibility'], 'missing')

    def test_catalog_multiple_resource_fingerprints(self):
        s = snapshots(OLD)
        resources = s['datos/contenido-servidor/contenido-v15.json']['contenido']['modulos']['recursos']['registros']
        resources.append({'datos_version': OLD.upper()})
        self.assertEqual(world_knowledge.latest(s)[0], 15)
        resources.append({'datos_version': CURRENT})
        e, m = catalog_source.select(s)
        self.assertEqual(e['candidates'][0]['fingerprint_status'], 'conflicting')
        self.assertEqual(m, {})

    def test_static_projections_share_selection_and_empty_tables(self):
        s = snapshots(OLD) | installation()
        desk = desk_knowledge.project(s, 'en')
        world = world_knowledge.project(s, 'en', {})
        self.assertEqual(desk['report']['source_version'], world['report']['source_version'])
        self.assertEqual(desk['items'], [])
        self.assertEqual(desk['quests_private'], {})
        self.assertIn('enemy:def:8', world['by_id'])
        self.assertNotIn('enemy:def:2140', world['by_id'])

    def test_new_local_profiles_items_enemies_and_encounters(self):
        s = snapshots(CURRENT) | installation()
        desk = desk_knowledge.project(s, 'en')
        world = world_knowledge.project(s, 'en', {})
        self.assertIn('Dorumon', [r['name'] for r in world['entries']])
        self.assertEqual(desk['items'][0]['shop_ids'], [22])
        self.assertIsNone(desk['items'][0]['quantity'])
        self.assertEqual(world['encounters']['0x26e'][0]['enemy_definition_id'], 2140)
        self.assertEqual(world['enemy_details'][2140]['resistances']['Fire'], 101)
        self.assertNotIn('enemy:def:8', world['by_id'])

    def test_genbu_and_one_time_source_publish_different_rules(self):
        rows = desk_knowledge.project(snapshots(CURRENT) | installation(), 'en')['activities']
        leader = next(r for r in rows if r['type'] == 'Leader')
        once = next(r for r in rows if r['type'] == 'One-time reward')
        self.assertEqual((leader['stage'], leader['group'], leader['cooldown_hours']), ('0x26e', 10093, 24))
        self.assertEqual([x['id'] for x in classify(rows, '0x26e', [{'name': 'Local enemy'}])], [leader['id']])
        self.assertEqual(once['group'], leader['group'])
        self.assertIsNone(once['cooldown_hours'])
        self.assertIsNone(once['reward_eligibility'])

    def test_dorumon_prerequisites_and_missing_objective_flags(self):
        desk = desk_knowledge.project(snapshots(CURRENT) | installation(), 'en')
        quest = desk['quests_private']['dorumon']
        self.assertEqual(quest['definition']['requisitos']['escenario_min'], 30)
        self.assertEqual(quest['flag_evidence']['explicit_objective_flags'], [None, None])
        sample = {'state': 'live_candidate', 'map_id': '0x26e', 'validation': 'campo_root_crosscheck',
                  'personal_report': {'flags': 'stable_candidate'},
                  'personal_data': {'flags': {'pw:m_dorumon_aceptada': True, 'pw:m_dorumon_obj1': True}}}
        snap = normalize(sample, process='detected', fresh=True, configured=True)
        apply_personal(snap, sample, desk, True)
        self.assertEqual(snap['quests'][0]['state'], 'Active')
        self.assertNotIn('progress', snap['quests'][0])
        self.assertNotIn('20000', json.dumps(snap['quests']))

    def test_unresolved_destinations_never_become_connections(self):
        s = installation()
        geo = world_knowledge.geometry(s, {}, {})['0x26e']
        self.assertEqual(geo['connections'], [])
        self.assertEqual(geo['unresolved_destinations'], ['dw3:0x0', 'dw3:0x26D'])
        self.assertEqual(geo['regions'], [('Sector Norte', 'North zone')])
        self.assertEqual(geo['art'], 'datos/mapas/0x26E/map.png')

    def test_manifest_refresh_replaces_catalog_and_preserves_user_files(self):
        with tempfile.TemporaryDirectory() as temp:
            root = Path(temp).resolve()
            game, home = root / 'game', root / 'home'
            game.mkdir()
            (game / 'PranexWorld-DW3.exe').write_bytes(b'fixture')
            s = snapshots(OLD) | installation() | {'datos/preparacion.json': {'datos_version': OLD}}
            for name, obj in s.items():
                p = game / name
                p.parent.mkdir(parents=True, exist_ok=True)
                core.atomic_json(p, obj)
            db = core.Catalog(home)
            before = db.update(game, game)
            self.assertTrue(cached_start_allowed(db, game, game))
            self.assertEqual(world_knowledge.stage_hints(db, '0x26e'), {'Historical enemy'})
            paths = [home / p for p in ('ui/settings.json', 'activity_history/record.json', 'activity_tests/result.json')]
            for p in paths:
                p.parent.mkdir()
                p.write_text('{}')
            with core.connection(db.user_path) as c:
                c.execute('INSERT INTO corrections VALUES (?,?,?,?,?)', ('item', '428', 'name', 'en', 'Local correction'))
            core.atomic_json(game / 'kit.json', snapshots(CURRENT)['kit.json'])
            core.atomic_json(game / 'datos/preparacion.json', {'datos_version': CURRENT, 'pasos': {}})
            index=core.load_json(db.index_path)
            for name in ('kit.json', 'datos/preparacion.json'):
                index['files']['root/'+name]['stamp']=list(core.stamp(game / name))
            core.atomic_json(db.index_path,index)
            self.assertFalse(cached_start_allowed(db, game, game))
            after = db.update(game, game, force_full=False)
            self.assertNotEqual(before['fingerprint'], after['fingerprint'])
            self.assertIsNone(world_knowledge.stage_hints(db, '0x26e'))
            self.assertEqual(json.loads(db.info()['catalog_selection'])['compatibility'], 'incompatible')
            self.assertEqual(db.info()['catalog_sha256'], '')
            with db.connect() as c:
                self.assertEqual(c.execute("SELECT COUNT(*) FROM files WHERE path LIKE '%/contenido-v15.json'").fetchone()[0], 1)
            with core.connection(db.user_path) as c:
                self.assertEqual(c.execute('SELECT value FROM corrections').fetchone()[0], 'Local correction')
            self.assertTrue(all(p.read_text() == '{}' for p in paths))
