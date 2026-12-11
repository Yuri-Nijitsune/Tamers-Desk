import tempfile,time,tkinter as tk,unittest,zipfile
from pathlib import Path
from unittest.mock import patch,Mock
from tkinter import ttk
from companion.core import default_config,atomic_json
from companion.desk_bridge import DeskBackend
from tamers_desk.ui import Desk
from test_desk_bridge import sample


class DeskIntegrationGUI(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();base=Path(self.tmp.name);self.home=base/'home';game=base/'game';(game/'datos').mkdir(parents=True);(game/'PranexWorld-DW3.exe').write_bytes(b'test')
        cfg=default_config();cfg.update(configured=True,game_dir=str(game),data_dir=str(game),nickname='Test',language='en',auto_update=False,battle_enabled=True);atomic_json(self.home/'config.json',cfg)
        self.root=tk.Tk();self.backend=DeskBackend(self.root,self.home,start=False);self.app=self.backend.app;self.desk=Desk(self.root,self.backend,base/'desk.json');self.errors=[];self.root.report_callback_exception=lambda *args:self.errors.append(args);self.root.update()
    def tearDown(self):
        self.desk.close();self.tmp.cleanup()
    def publish(self,s):
        self.app.process='detected';self.app.apply_reader(s);self.backend.refresh();self.desk.poll(initial=True);self.root.update_idletasks()
    def test_detected_unsupported_reader_keeps_offline_desk(self):
        from companion.reader_build import UNSUPPORTED_027
        self.publish(sample())
        self.app.last_process={'state':'detected','pid':42,'name':'PranexWorld-DW3.exe',
                               'path':str(Path(self.app.cfg['game_dir'])/'PranexWorld-DW3.exe'),'session_id':3}
        self.publish(dict(state='unavailable',reason='unsupported_assembly',
                          build='fixture-build',reader_build=UNSUPPORTED_027.name,reader_components=UNSUPPORTED_027.report(),
                          display_map_id='0x200',display_map_stale=True,
                          battle_enemy={'name':'Stale enemy'},player_position={'x':10}))
        snapshot=self.desk.snapshot
        self.assertTrue(snapshot['reader']['process_detected'])
        self.assertFalse(snapshot['reader']['connection_validated'])
        self.assertEqual(snapshot['reader']['process_discovery']['pid'],42)
        self.assertEqual(snapshot['reader']['build_fingerprint'],'fixture-build')
        self.assertEqual(snapshot['reader']['build_compatibility'],'unsupported')
        self.assertEqual(snapshot['mode'],'offline')
        self.assertIsNone(snapshot['map']['current_id'])
        self.assertIsNone(snapshot['battle']['enemy'])
        self.assertEqual(snapshot['team'],[])
        canvas=self.desk.canvas
        text=[canvas.itemcget(i,'text') for i in canvas.find_all() if canvas.type(i)=='text']
        self.assertIn('GAME DETECTED',text)
        self.assertTrue(any('Static data remains available' in t for t in text))
        self.assertFalse(self.errors,self.errors)

    def test_local_log_projection_does_not_enable_native_reader(self):
        from companion.reader_build import PRANEXWORLD_027
        from companion.log_reader import LogReader
        from test_log_monitor import VERSION,ARRIVAL,FIELD,START,ENEMY,END,CREDIT,POST,NORMAL,SAVE
        log=LogReader();baseline=LogReader(historical=True)
        for line in (VERSION,ARRIVAL,FIELD):baseline.feed(line)
        log.state['version']='0.2.7'
        monitor=Mock();monitor.snapshot.return_value={'status':'following','events':0,'baseline':baseline.snapshot(),'current':log.snapshot()}
        self.app.last_process={'state':'detected','pid':42,'created':123,'path':str(Path(self.app.cfg['game_dir'])/'PranexWorld-DW3.exe')}
        native=dict(state='unavailable',reason='unsupported_assembly',build=PRANEXWORLD_027.identity.build,reader_build=PRANEXWORLD_027.name,reader_components=PRANEXWORLD_027.report())
        with patch('companion.desk_bridge.LogMonitor',return_value=monitor):
            self.publish(native);snap=self.desk.snapshot
            self.assertEqual(snap['mode'],'log_history');self.assertEqual(snap['team'][0]['name'],'Testmon');self.assertFalse(snap['reader']['connection_validated']);self.assertIsNone(snap['battle']['enemy'])
            log.feed(START);monitor.snapshot.return_value={'status':'following','events':1,'baseline':baseline.snapshot(),'current':log.snapshot()}
            self.backend.refresh();self.desk.poll(initial=True);snap=self.desk.snapshot
            self.assertEqual(snap['map']['current_id'],'0x201');self.assertEqual(snap['map']['report_status'],'historical');self.assertEqual(snap['inventory']['bits_status'],'historical')
            self.assertEqual(snap['reader']['component_health']['current_map']['status'],'historical');self.assertEqual(snap['reader']['component_health']['battle_detection']['status'],'active_reported')
            self.assertEqual(snap['reader']['component_health']['card_collection']['status'],'unavailable')
            for line in (ARRIVAL,FIELD,START,ENEMY):log.feed(line)
            monitor.snapshot.return_value={'status':'following','events':4,'baseline':baseline.snapshot(),'current':log.snapshot()}
            self.backend.refresh();self.desk.poll(initial=True);self.root.update_idletasks();snap=self.desk.snapshot
            self.assertEqual(snap['mode'],'log');self.assertEqual(snap['map']['current_id'],'0x201');self.assertEqual(snap['inventory']['bits'],100);self.assertEqual(snap['battle']['enemy']['model'],'MODEL');self.assertFalse(snap['reader']['connection_validated'])
            scanner=self.desk.open('Live Battle');self.root.update();labels=[scanner.c.itemcget(i,'text') for i in scanner.c.find_all() if scanner.c.type(i)=='text'];self.assertIn('LOG BATTLE',labels);self.assertIn('LOG · initial HP/MP, not live',labels)
            log.feed('[pelea] 73 {"lado":1,"slot":0,"especie":457,"nombre":"Testmon","tipo":"entra"}')
            log.feed('[pelea] 171 {"lado":1,"slot":0,"danio":3516,"hp":12,"tipo":"golpe"}')
            log.feed('[pelea] salvajes a la zona (NZ): nivel 40, premios 286 EXP / 851 bits')
            log.feed('[pelea] 172 {"lado":1,"slot":0,"stat":"def","mod":-49,"aplicado":true,"tipo":"stat"}')
            monitor.snapshot.return_value={'status':'following','events':6,'baseline':baseline.snapshot(),'current':log.snapshot()}
            self.backend.refresh();self.desk.poll(initial=True);self.root.update_idletasks();snap=self.desk.snapshot
            self.assertEqual(snap['battle']['enemy']['species_id'],'457');self.assertEqual(snap['battle']['enemy']['hp'],12)
            labels=[scanner.c.itemcget(i,'text') for i in scanner.c.find_all() if scanner.c.type(i)=='text'];self.assertIn('LOG · event HP, not continuous',labels);self.assertIn('Zone Lv.40',labels);self.assertIn('STAT MODIFIERS · REPORTED',labels)
            log.feed('[pelea] 596 {"resultado":"victoria","bits":70,"exp":[{"slot":0,"exp":3}],"tipo":"fin"}')
            for line in (END,CREDIT,POST,NORMAL,SAVE):log.feed(line)
            monitor.snapshot.return_value={'status':'following','events':9,'baseline':baseline.snapshot(),'current':log.snapshot()}
            self.backend.refresh();self.desk.poll(initial=True);self.assertEqual(self.desk.snapshot['inventory']['bits'],186);self.assertEqual(self.desk.snapshot['log_battle_statistics']['bits'],70);self.assertEqual(self.desk.snapshot['log_battle_statistics']['completed'],1);self.assertIsNone(self.desk.snapshot['battle']['enemy']);self.assertFalse(self.desk.snapshot['activity_ready'])
            log.feed('[campo] equipo cambiado en el menú (Othermon, Testmon): se guarda')
            log.feed('[menu] equipo Testmon hueco 4: poner 292 → OK')
            log.feed('[menu] usar (online) ExampleItem sobre Testmon: efecto (500 HP geheilt.)')
            monitor.snapshot.return_value={'status':'following','events':12,'baseline':baseline.snapshot(),'current':log.snapshot()}
            self.backend.refresh();self.desk.poll(initial=True);self.root.update_idletasks()
            snap=self.desk.snapshot;self.assertEqual([r['name'] for r in snap['team']],['Othermon','Testmon']);self.assertEqual(snap['team'][1]['equipment_reports'][0]['item_id'],292)
            self.assertEqual(snap['inventory']['last_item_use']['item_name'],'ExampleItem');self.assertFalse(snap['inventory'].get('ownership_candidate',False))
            self.desk.open('Team:party:1');self.root.update_idletasks();team_view=self.desk.views['Team:party:1']
            self.assertIn('Slot 4: Item ID 292',team_view.team_widgets['stats'].get('1.0','end'))
            log.feed('[campo] cambio de mapa pedido: 0x201 → 0x200 (20,30) dir 4')
            monitor.snapshot.return_value={'status':'following','events':10,'baseline':baseline.snapshot(),'current':log.snapshot()}
            self.backend.refresh();self.desk.poll(initial=True);self.assertEqual(len(self.desk.snapshot['team']),2);self.assertEqual(self.desk.snapshot['local_log']['team_status'],'awaiting_report');self.assertIsNone(self.desk.snapshot['map']['current_id'])
            log.feed(ARRIVAL.replace('0x201','0x200'));monitor.snapshot.return_value={'status':'following','events':11,'baseline':baseline.snapshot(),'current':log.snapshot()}
            self.backend.refresh();self.desk.poll(initial=True);self.assertEqual(len(self.desk.snapshot['team']),2)
            self.app.process='waiting';self.backend.refresh();self.desk.poll(initial=True);self.assertEqual(self.desk.snapshot['mode'],'offline');self.assertEqual(self.desk.snapshot['team'],[]);monitor.close.assert_called_once()
        self.assertFalse(self.errors,self.errors)

    def test_scanner_clears_when_only_its_compatibility_changes(self):
        from companion.reader_build import HISTORICAL
        live_sample=sample(reader_components=HISTORICAL.report())
        self.publish(live_sample)
        scanner=self.desk.open('Live Battle')
        self.root.update()
        def labels():
            return [scanner.c.itemcget(i,'text') for i in scanner.c.find_all() if scanner.c.type(i)=='text']
        self.assertIn('ACTIVE',labels())
        self.publish(dict(live_sample,reader_components=HISTORICAL.report()|{'tech_scanner':'untested'}))
        self.assertEqual(self.desk.snapshot['battle']['state'],'active')
        self.assertIn('OFFLINE',labels())
        self.assertNotIn('ACTIVE',labels())
    def test_activity_calendar_catalog_and_status(self):
        snap=self.backend.snapshot();snap.update(activity_catalog_ready=True,activity_ready=True,activities=[{'id':'Leader:3:0x200','name':'Leader','type':'Leader','stage':'0x200','reset':'24 h','active':True}],activity_test={'status':'idle','message':'Ready','events':0})
        self.backend.publish(snap);self.desk.poll(initial=True)
        v=self.desk.open('Activity Calendar');self.root.update()
        v.selected='Leader:3:0x200';v.update_activity_status()
        self.assertNotIn('disabled',v.activity_start_button.state())
        old=v.activity_start_button
        snap=dict(snap,activity_test={'status':'running','message':'Baseline saved','events':1})
        self.backend.publish(snap);self.desk.poll(initial=True)
        self.assertIs(v.activity_start_button,old)
        self.assertIn('disabled',old.state());self.assertNotIn('disabled',v.activity_finish_button.state())
        self.assertFalse(self.errors,self.errors)

    def test_activity_history_view(self):
        snap=self.backend.snapshot();snap.update(activity_catalog_ready=True,activity_ready=True,activities=[{'id':'Leader:3:0x200','name':'Leader','type':'Leader','stage':'0x200','reset':'24 h','active':True}],activity_intelligence={'status':'Last battle saved','total':1,'history':[{'id':'test','started':'2026-12-07T12:00:00+00:00','stage':'0x200','status':'observed','bits_delta':508,'candidates':[]}],'cooldowns':{'Leader:3:0x200':{'remaining_seconds':3600}},'statistics':{'observed':1,'bits_net':508}})
        self.backend.publish(snap);self.desk.poll(initial=True)
        v=self.desk.open('Activity Calendar');self.root.update()
        v.selected='Leader:3:0x200';v.update_activity_status()
        self.assertIn('1h 0m',v.activity_auto_label.cget('text'))
        v.activity_history_window();self.root.update()
        w=next(w for w in v.window.winfo_children() if isinstance(w,tk.Toplevel) and 'Battle history' in w.title())
        def walk(w):
            yield w
            for child in w.winfo_children():yield from walk(child)
        tree=next(w for w in walk(w) if isinstance(w,ttk.Treeview))
        self.assertTrue(tree.exists('test'));self.assertEqual(str(tree.item('test','values')[3]),'508')
        w.destroy();self.assertFalse(self.errors,self.errors)

    def test_rc15_map_and_digipedia(self):
        from PIL import Image
        from companion import world_knowledge as w
        from test_rc15_world import fixture
        a=self.app;root=Path(a.cfg['data_dir']);fp='world-test';a.asset_fingerprint=fp
        world=w.project(fixture(),'en',{});self.backend.extended={'world':world};self.backend.extended_key=(fp,'en',(a.cfg['game_dir'],a.cfg['data_dir']))
        folder=root/'datos/mapas/0x200';folder.mkdir(parents=True);Image.new('RGB',(8,6),'blue').save(folder/'fondo.png')
        snap=self.backend.snapshot();snap.update(world_knowledge=True,digimon=world['summaries'],mode='live',map={'current_id':'0x200','areas':[dict(id='0x200',name='Test',visible=True,geometry=w.public_geometry(world['maps']['0x200'],{},True),connections=[],encounters=[],static_encounters=world['encounters']['0x200'])], 'position':{'stage':'0x200','x':2,'z':3}})
        self.backend.publish(snap);self.desk.poll(initial=True);v=self.desk.open('World Map');self.root.update();self.assertIsNotNone(v.live_map_image);canvas=v.live_map_canvas;self.assertTrue(canvas.find_withtag('player_marker'));photo=v.live_map_image
        snap=dict(snap,map=dict(snap['map'],position={'stage':'0x200','x':4,'z':1}));self.backend.publish(snap);self.desk.poll(initial=True);self.assertIs(v.live_map_canvas,canvas);self.assertIs(v.live_map_image,photo)
        d=self.desk.open('Digipedia');d.selected='enemy:def:999';d.render();self.root.update_idletasks();self.assertEqual(self.backend.digipedia_detail(d.selected)['name'],'Enemy');self.assertFalse(self.errors,self.errors)

    def test_field_animation_live_team(self):
        from test_field_sprites import fixture
        fixture(Path(self.app.cfg['data_dir']));self.app.asset_fingerprint='sprite-fixture'
        s=sample();s['party'][0].update(species=1146,name='Wormmon');self.publish(s)
        r=self.desk.snapshot['team'][0];self.assertEqual(r['species_id'],'1146')
        first=self.backend.team_animation(r,'Walk',2,64,0);second=self.backend.team_animation(r,'Walk',2,64,.13)
        self.assertIsNotNone(first);self.assertIsNot(first,second);self.assertIs(first,self.backend.team_animation(r,'Walk',2,64,0))
        self.assertIsNone(self.backend.team_animation(dict(r,species_id='145'),'Idle',6,64,0))
        v=self.desk.open('Team:'+r['id']);zone=self.desk.open('Team Zone');self.root.update()
        self.assertIsNotNone(v.team_widgets['sprite'].image);self.assertIsNotNone(zone.team_zone_sprites[r['id']].image)
        v.team_widgets['action'].set('Walk');v.team_widgets['direction'].set('NW');v.reset_team_animation();self.assertIsNotNone(v.team_widgets['sprite'].image)
        self.desk.state.data['animations']=False;v.update_team_sprite();a=v.team_widgets['sprite'].image;v.team_widgets['clock']-=1;v.update_team_sprite();self.assertIs(a,v.team_widgets['sprite'].image)
        self.publish(dict(state='recovering',reason='sample_expired'));self.assertIsNone(v.team_widgets['sprite'].image);self.assertIsNone(self.backend.team_animation(r,'Idle',6,64,0));self.assertFalse(self.errors,self.errors)

    def test_same_service_team_and_battle_updates(self):
        self.publish(sample());self.assertEqual(self.desk.snapshot['mode'],'live');self.assertEqual(self.desk.snapshot['battle']['state'],'active')
        view=self.desk.open('Team:party:1');self.desk.open('Live Battle');self.root.update();label=view.team_widgets['name_label'];bar=view.team_widgets['gauges']['HP'][3];art=self.desk.photo
        s=sample();s['party'][0]['hp']=3;self.publish(s);self.assertIs(view.team_widgets['name_label'],label);self.assertIs(self.desk.photo,art);self.assertEqual(float(bar.cget('value')),3)
        self.publish(dict(state='recovering',reason='sample_expired'));self.assertEqual(self.desk.snapshot['mode'],'offline');self.assertIsNone(self.desk.snapshot['battle']['enemy']);self.assertEqual(float(bar.cget('value')),0);self.assertIn('OFFLINE',view.mode_banner.cget('text'));self.assertFalse(self.errors,self.errors)
    def test_actions_are_queued_and_same_owner(self):
        self.assertEqual(self.backend.request('send_logs',{})['state'],'error');self.assertEqual(self.backend.request('import_database',{})['state'],'error')
        with patch.object(self.app,'update') as update:
            self.assertEqual(self.backend.request('update_database',{})['state'],'queued');update.assert_not_called();action,payload=self.backend.actions.get_nowait();self.backend._action(action,payload);update.assert_called_once()
        worker=Mock();worker.thread.is_alive.return_value=True;self.app.worker=worker
        try:self.backend._action('reload_battle',{});worker.battle_request.set.assert_called_once();self.assertIs(self.app.worker,worker)
        finally:self.app.worker=None
    def test_diagnostics_options_and_no_unbound_data(self):
        self.publish(sample());inventory=self.desk.open('Inventory');self.assertIn('NOT CONNECTED',inventory.mode_banner.cget('text'))
        self.backend._action('export_diagnostics',{'include_encounters':False,'include_system':False});win=next(w for w in self.backend.window.winfo_children() if isinstance(w,tk.Toplevel));buttons=[w for frame in win.winfo_children() if isinstance(frame,ttk.Frame) for w in frame.winfo_children() if isinstance(w,ttk.Button)];buttons[0].invoke();dest=Path(self.tmp.name)/'report.zip'
        with patch('companion.app.filedialog.asksaveasfilename',return_value=str(dest)),patch('companion.app.messagebox.showinfo'):buttons[1].invoke()
        with zipfile.ZipFile(dest) as z:self.assertNotIn('system_info.json',z.namelist());self.assertNotIn('desk_integration_report.json',z.namelist());self.assertNotIn('observed_encounters.json',z.namelist());self.assertIn('diagnostic_summary.json',z.namelist())
        win.destroy();self.assertFalse(self.errors,self.errors)

    def test_digipedia_portrait_and_module_diagnostics(self):
        import json
        from companion import digi_api as d
        from gui_digi_api import fake_get
        a=self.app;root=Path(a.cfg['data_dir'])
        with a.db.connect() as c:
            c.execute('INSERT OR REPLACE INTO meta VALUES (?,?)',('fingerprint','a'))
            c.execute('INSERT INTO entities VALUES (?,?,?)',('digimon','1',json.dumps({'raw':{'nombre':'Agumon','modelo':'m001agum'}})))
        a.asset_fingerprint='a';a.sprites.sync(root,'a')
        d.import_portraits(a.home,a.sprites.index,d.targets(a.db,a.sprites.index),get=fake_get);a.sprites.invalidate();a.sprites.sync(root,'a')
        snap=self.backend.snapshot();snap['digimon']=[dict(id='digimon:1',name='Agumon')];self.backend.publish(snap);self.desk.poll(initial=True)
        self.assertIsNone(a.sprites.image(root,'a','digimon','Agumon',128));self.assertIsNone(self.backend.image('digimon','Agumon'));self.assertIsNone(self.backend.image('enemy','Agumon'))
        v=self.desk.open('Digipedia');v.selected='digimon:1';v.render();self.root.update_idletasks();self.assertIsNotNone(v.digipedia_portrait.image);self.assertEqual(v.digipedia_portrait.cget('text'),'Digi-API')
        self.assertIsNone(self.backend.digipedia_image('observed:1','Agumon'))
        self.assertEqual(self.backend.integration_report()['portrait_policy'],'digipedia_only')
        snap['digimon'].append(dict(id='digimon:2',name='Agumon'));self.backend.publish(snap);self.assertIsNone(self.backend.digipedia_image('digimon:1','Agumon'))
        self.backend._action('export_diagnostics',{'include_encounters':True,'include_system':True});win=next(w for w in self.backend.window.winfo_children() if isinstance(w,tk.Toplevel));buttons=[w for frame in win.winfo_children() if isinstance(frame,ttk.Frame) for w in frame.winfo_children() if isinstance(w,ttk.Button)];buttons[0].invoke();dest=Path(self.tmp.name)/'report.zip'
        with patch('companion.app.filedialog.asksaveasfilename',return_value=str(dest)),patch('companion.app.messagebox.showinfo'):buttons[1].invoke()
        with zipfile.ZipFile(dest) as z:
            report=json.loads(z.read('desk_integration_report.json'));self.assertEqual(report['portrait_policy'],'digipedia_only');self.assertEqual(report['external_images'],1);self.assertEqual(report['live_image_count'],0)
        win.destroy();self.assertFalse(self.errors,self.errors)

    def test_extended_catalog_popouts_local_art_and_bit_privacy(self):
        import json
        from PIL import Image
        from companion.core import dump,installation_identity
        from test_desk_knowledge import sources
        a=self.app;root=Path(a.cfg['data_dir']);fp='test-extended';build='a'*64
        with a.db.connect() as c:
            c.executemany('INSERT OR REPLACE INTO meta VALUES (?,?)',[('fingerprint',fp),('game_build',build),('catalog_mode','native_partial')])
            c.executemany('INSERT INTO files VALUES (?,?,?,?)',[('root/'+p,'hash',0,dump(o)) for p,o in sources().items()])
        atomic_json(a.db.index_path,{'fingerprint':fp,'installation':installation_identity(root,root)})
        for path in ('datos/cartas/arte/hd/001.png','datos/menu-campo/sprites_cmfont/id095.png'):
            p=root/path;p.parent.mkdir(parents=True,exist_ok=True);Image.new('RGBA',(16,16),'blue').save(p)
        a.asset_fingerprint=fp;a.cfg['language']='de';a.updating=False
        s=sample(map_id='0x200',build=build,personal_bits=9876543,personal_probe={'bits_status':'stable_candidate','history':'typed'})
        self.publish(s)
        deadline=time.monotonic()+5
        while time.monotonic()<deadline and not self.backend.snapshot().get('cards'):
            self.root.update();self.backend.refresh();time.sleep(.02)
        self.desk.poll(initial=True);snap=self.desk.snapshot
        self.assertEqual(len(snap['cards']),2);self.assertEqual(len(snap['inventory']['items']),2);self.assertEqual(snap['inventory']['bits'],9876543);self.assertEqual(snap['connection']['area'],'Testgebiet');self.assertNotIn('PRIVATE',json.dumps(snap));self.assertEqual(snap['quests'],[])
        self.assertEqual(len(snap['map']['areas'][0]['field_reference']['fishing_candidates']),2)
        inv=self.desk.open('Inventory');card=self.desk.open('Deckbox');quest=self.desk.open('Quest Journal');self.desk.open('World Map');self.root.update_idletasks()
        self.assertIn('Ownership unknown',inv.mode_banner.cget('text'));self.assertEqual(card.tab,'Card Library');self.assertIn('Manually recorded',quest.mode_banner.cget('text'));self.assertIsNotNone(self.backend.local_catalog_image('items','item:1'));self.assertIsNotNone(self.backend.local_catalog_image('cards','card:1'));self.assertIsNone(self.backend.local_catalog_image('cards','unknown'))
        old_label=inv.bits_label;s['personal_bits']=9876544;self.publish(s);self.assertIs(inv.bits_label,old_label);self.assertIn('9876544',old_label.cget('text'))
        card.switch('Deck Builder');card.switch('My Decks');card.switch('Booster Packs');card.switch('Card Library')
        with patch('tamers_desk.views.messagebox.askyesno',return_value=True),patch('tamers_desk.views.simpledialog.askstring',side_effect=['demo-mission','Known quest','My current objective']):quest.add_known_quest()
        self.assertEqual(len(quest.manual_journal()),1);self.assertEqual(next(iter(quest.manual_journal().values()))['objective'],'My current objective');self.assertNotIn('PRIVATE',json.dumps(quest.manual_journal()));self.assertIsNone(self.backend.revealed_quest('unknown'))
        old_scope=self.backend.journal_scope();a.cfg['nickname']='Other';self.assertNotEqual(self.backend.journal_scope(),old_scope);self.assertEqual(quest.manual_journal(),{});a.cfg['nickname']='Test'
        s.update(personal_data={'items':{'1':7,'2':3},'flags':{'pw:m_demo-mission_aceptada':True,'pw:m_demo-mission_obj1':True,'PRIVATE_FLAG':True},'bag':{'used':2,'capacity':20,'expansions':0},'equipment':{'1':[1]}},personal_report={'items':'stable_candidate','flags':'stable_candidate','bag':'stable_candidate','equipment':'stable_candidate','changes':{'items':1}})
        self.publish(s);self.assertEqual(self.desk.snapshot['inventory']['items'][0]['quantity'],7);self.assertEqual(self.desk.snapshot['inventory']['bag']['used'],2);self.assertIn('EXPERIMENTAL LIVE INVENTORY',inv.mode_banner.cget('text'));self.assertEqual(self.desk.snapshot['quests'][0]['state'],'Active');self.assertIn('EXPERIMENTAL LIVE QUEST',quest.mode_banner.cget('text'));self.assertEqual(self.desk.snapshot['team'][0]['equipment'],['Powerladung']);self.assertNotIn('PRIVATE_FLAG',json.dumps(self.app.live_history))
        card.switch('Booster Packs')
        self.publish(dict(state='recovering',reason='map_chain_wait',display_map_id='0x200',display_map_stale=True,build=build));self.assertEqual(self.desk.snapshot['map']['current_id'],'0x200');self.assertTrue(self.desk.snapshot['map']['stale']);self.assertIsNone(self.desk.snapshot['connection']['map_id']);self.assertIsNone(self.desk.snapshot['inventory']['items'][0]['quantity']);self.assertEqual(self.desk.snapshot['quests'],[])
        self.publish(s)
        self.backend._action('export_diagnostics',{'include_encounters':True,'include_system':True});win=next(w for w in self.backend.window.winfo_children() if isinstance(w,tk.Toplevel));buttons=[w for frame in win.winfo_children() if isinstance(frame,ttk.Frame) for w in frame.winfo_children() if isinstance(w,ttk.Button)];buttons[0].invoke();dest=Path(self.tmp.name)/'extended-report.zip'
        with patch('companion.app.filedialog.asksaveasfilename',return_value=str(dest)),patch('companion.app.messagebox.showinfo'):buttons[1].invoke()
        with zipfile.ZipFile(dest) as z:
            report=json.loads(z.read('desk_integration_report.json'));self.assertEqual(report['extended_catalog']['cards'],2);self.assertEqual(report['personal_reader']['bits_status'],'stable_candidate');self.assertNotIn('987654',z.read('reader_report.json').decode());self.assertNotIn('987654',json.dumps(report));self.assertNotIn('My current objective',json.dumps(report));self.assertNotIn('PRIVATE',json.dumps(report));self.assertNotIn('PRIVATE_FLAG',z.read('reader_report.json').decode());self.assertNotIn('personal_data',z.read('reader_report.json').decode())
        win.destroy();self.publish(dict(state='recovering',reason='map_transition'));self.assertIsNone(self.desk.snapshot['inventory']['bits']);self.assertEqual(len(self.desk.snapshot['cards']),2);self.assertFalse(self.errors,self.errors)

    def test_deckbox_wishlist_visible_and_local_png(self):
        from PIL import Image
        from tamers_desk.state import State
        a=self.app;root=Path(a.cfg['data_dir']);fp='test-card-art';a.asset_fingerprint=fp;a.updating=False
        key=(fp,'en',(a.cfg['game_dir'],a.cfg['data_dir']));self.backend.base_key=key;self.backend.extended_key=key
        cards=[dict(id='card:1',source_id=1,name='Example',owned=None,type='Digimon',art_hd='datos/cartas/arte/hd/001.png',art='datos/cartas/arte/001.png')]
        self.backend.extended={'cards':cards}
        p=root/'datos/cartas/arte/hd/001.png';p.parent.mkdir(parents=True,exist_ok=True);Image.new('RGB',(140,160),'red').save(p)
        q=root/'datos/cartas/arte/001.png';Image.new('RGB',(80,90),'blue').save(q)
        snap=self.backend.snapshot();snap.update(cards=cards,boosters=[dict(id='item:1',name='Test pack',card_ids=['card:1'],rates={})]);self.backend.publish(snap);self.desk.poll(initial=True)
        view=self.desk.open('Deckbox');view.window.geometry('600x570');self.root.update()
        def widgets(w):
            yield w
            for child in w.winfo_children():yield from widgets(child)
        def click(text):
            w=next(w for w in widgets(view.body) if isinstance(w,ttk.Button) and w.cget('text')==text);self.assertTrue(w.winfo_ismapped(),text);w.invoke();self.root.update_idletasks()
        self.assertIsNotNone(view.card_art.image);self.assertEqual(self.backend.card_art_status['card:1'],'hd');self.assertEqual(view.card_tree.selection(),('card:1',))
        spin=next(w for w in widgets(view.body) if isinstance(w,ttk.Spinbox));spin.delete(0,'end');spin.insert(0,'3');click('Add to Wishlist');self.assertEqual(self.desk.state.data['wishlist'],{'card:1':3});self.assertEqual(State(self.desk.state.path).data['wishlist'],{'card:1':3})
        click('Open Wishlist');self.assertEqual(view.tab,'Wishlist');self.assertIn('Test pack',view.card_details.get('1.0','end'));spin=next(w for w in widgets(view.body) if isinstance(w,ttk.Spinbox));spin.delete(0,'end');spin.insert(0,'2');click('Set target');self.assertEqual(self.desk.state.data['wishlist']['card:1'],2)
        click('Remove');self.assertEqual(self.desk.state.data['wishlist'],{});self.assertEqual(State(self.desk.state.path).data['wishlist'],{})
        self.backend.art_cache.clear();p.unlink();self.assertIsNotNone(self.backend.local_catalog_image('cards','card:1'));self.assertEqual(self.backend.card_art_status['card:1'],'standard')
        self.backend.art_cache.clear();q.unlink();self.assertIsNone(self.backend.local_catalog_image('cards','card:1'));self.assertEqual(self.backend.card_art_status['card:1'],'unavailable')
        snap['cards']=[];self.backend.publish(snap);self.desk.poll(initial=True);self.root.update_idletasks();click('Wishlist');self.assertEqual(view.tab,'Wishlist');self.assertFalse(self.errors,self.errors)

    def test_collection_overlay_and_privacy(self):
        import json
        from test_card_reader import fixture, reader
        from companion.desk_bridge import apply_collection
        import threading
        m=fixture();r=reader(m);args=(m,(m.root,m.klass),('0x200',m.field_root),{'0x200'},threading.Event())
        r.read(*args);data,report=r.read(*args)
        data['decks'][0]['name']='PRIVATE_GAME_DECK'
        self.publish(sample(card_collection=data,card_probe=report))
        self.assertNotIn('PRIVATE_GAME_DECK',json.dumps(self.app.live_history));self.assertNotIn('card_collection',json.dumps(self.app.live_history))
        cards=[dict(id=f'card:{i}',source_id=i,name=f'Card {i}',owned=None,type='Digimon') for i in range(1,317)]
        snap=self.backend.snapshot();snap['cards'],snap['card_collection']=apply_collection(cards,{'card_collection':data,'card_probe':report},current=True)
        self.backend.publish(snap);self.desk.poll(initial=True);view=self.desk.open('Deckbox');view.switch('My Collection');self.root.update_idletasks()
        self.assertEqual(set(view.card_tree.get_children()),{'card:1','card:316'});self.assertIn('EXPERIMENTAL LIVE COLLECTION',view.mode_banner.cget('text'));self.assertIn('Owned: 7',view.card_details.get('1.0','end'))
        view.switch('My Decks');self.root.update_idletasks()
        def widgets(w):
            yield w
            for child in w.winfo_children():yield from widgets(child)
        self.assertTrue(any(isinstance(w,ttk.Treeview) and w.exists('0') and w.item('0','values')[0]=='PRIVATE_GAME_DECK' for w in widgets(view.body)))
        self.assertNotIn('PRIVATE_GAME_DECK',json.dumps(self.backend.integration_report()))
        self.publish(dict(state='recovering',reason='map_transition'));self.assertNotEqual(self.desk.snapshot.get('card_collection',{}).get('status'),'stable_candidate');self.assertFalse(self.errors,self.errors)

    def test_wishlist_fulfilment_check_updates_with_live_counts(self):
        from copy import deepcopy
        cards=[dict(id=f'card:{i}',name=f'Card {i}',owned=q,type='Digimon') for i,q in enumerate([3,5,1],1)]
        self.desk.state.data['wishlist']={'card:1':3,'card:2':4,'card:3':2,'card:999':1}
        self.desk.state.save()
        snap=self.backend.snapshot();snap.update(mode='live',cards=cards,card_collection={'status':'stable_candidate'})
        def refresh():
            self.backend.publish(deepcopy(snap));self.desk.poll(initial=True);self.root.update_idletasks()
        refresh();view=self.desk.open('Deckbox');view.switch('Wishlist');self.root.update()
        def checked(key):return bool(view.card_tree.item(key,'image'))
        self.assertTrue(checked('card:1'));self.assertTrue(checked('card:2'));self.assertFalse(checked('card:3'));self.assertFalse(checked('card:999'))
        self.assertIn('Wishlist: Fulfilled',view.card_details.get('1.0','end'))
        # Search filter must retain images and wish targets.
        def widgets(w):
            yield w
            for child in w.winfo_children():yield from widgets(child)
        entry=next(w for w in widgets(view.body) if isinstance(w,ttk.Entry) and str(w.cget('textvariable'))==str(view.query))
        view.query.set('Card 2');self.root.update();self.assertEqual(view.card_tree.get_children(),('card:2',));self.assertTrue(checked('card:2'))
        view.query.set('');self.root.update()
        snap['cards'][2]['owned']=2;refresh();self.assertTrue(checked('card:3'))
        snap['cards'][0]['owned']=2;refresh();self.assertFalse(checked('card:1'))
        snap['card_collection']['status']='unavailable';refresh();self.assertFalse(checked('card:2'))
        snap['card_collection']['status']='stable_candidate';refresh();self.assertTrue(checked('card:2'))
        snap['mode']='offline';refresh();self.assertFalse(checked('card:2'))
        self.assertEqual(self.desk.state.data['wishlist'],{'card:1':3,'card:2':4,'card:3':2,'card:999':1});self.assertFalse(self.errors,self.errors)

    def test_inventory_quantity_updates_booster_view_and_quest_marker(self):
        from companion.desk_bridge import apply_personal
        from copy import deepcopy
        items=[dict(id='item:2',source_id=2,name='Pack',category='Items',subcategory='Booster Packs',quantity=None)]
        q=dict(id='quest',name='Known quest',payment_items=[{'id':'item:2','required':3}],flag_evidence={'accepted_flag':'a','explicit_objective_flags':['g']})
        base=self.backend.snapshot();base.update(mode='live',integration='rc10_single_owner',inventory={'items':items,'catalog_ready':True},cards=[{'id':'card:1','name':'Card','owned':1,'type':'Digimon'}],boosters=[{'id':'item:2','name':'Pack','card_ids':['card:1']}],card_collection={'status':'stable_candidate'},quests=[],team=[])
        self.desk.state.data['wishlist']={'card:1':2}
        def publish(amount):
            s=deepcopy(base);apply_personal(s,{'personal_data':{'items':{'2':amount},'flags':{'a':True,'g':True}},'personal_report':{'items':'stable_candidate','flags':'stable_candidate'}},{'quests_private':{'quest':q}},True);self.backend.publish(s);self.desk.poll(initial=True);self.root.update_idletasks()
        def widgets(w):
            yield w
            for child in w.winfo_children():yield from widgets(child)
        def item_tree(view):return next(w for w in widgets(view.body) if isinstance(w,ttk.Treeview) and w.exists('item:2'))
        publish(3);inv=self.desk.open('Inventory');card=self.desk.open('Deckbox');quest=self.desk.open('Quest Journal');card.switch('Booster Packs');self.root.update()
        self.assertIn('◆',item_tree(inv).item('item:2','values')[0]);self.assertEqual(str(item_tree(card).item('item:2','values')[1]),'3')
        self.assertTrue(any(isinstance(w,tk.Label) and '3/3' in w.cget('text') for w in widgets(quest.body)))
        publish(1);self.assertEqual(str(item_tree(card).item('item:2','values')[1]),'1');self.assertEqual(str(item_tree(inv).item('item:2','values')[2]),'1');self.assertTrue(any(isinstance(w,tk.Label) and '1/3' in w.cget('text') for w in widgets(quest.body)))
        self.assertFalse(self.errors,self.errors)

    def test_inventory_owned_only_and_reader_progress(self):
        base=self.backend.snapshot();base.update(mode='live',integration='rc10_single_owner',inventory={'catalog_ready':True,'bits':10,'items':[{'id':'item:1','name':'Owned','source_id':1,'category':'Items','subcategory':'Consumables','quantity':3},{'id':'item:2','name':'Unknown','source_id':2,'category':'Items','subcategory':'Consumables','quantity':None},{'id':'item:3','name':'Zero','source_id':3,'category':'Items','subcategory':'Booster Packs','quantity':0}]})
        def widgets(w):
            yield w
            for child in w.winfo_children():yield from widgets(child)
        def update(snapshot):self.backend.publish(snapshot);self.desk.poll(initial=True);self.root.update_idletasks()
        update(base);v=self.desk.open('Inventory');self.root.update_idletasks()
        def tree():return next(w for w in widgets(v.body) if isinstance(w,ttk.Treeview))
        self.assertEqual(tree().get_children(),());self.assertIn('Ownership unknown',v.mode_banner.cget('text'))
        base['inventory']['ownership_candidate']=True;update(base);self.assertEqual(tree().get_children(),('item:1',));self.assertEqual(str(tree().item('item:1','values')[2]),'3');self.assertEqual(tree().heading('2','text'),'Quantity')
        base['inventory']['items'][0]['quantity']=0;update(base);self.assertEqual(tree().get_children(),())
        base['inventory']['ownership_candidate']=False;update(base);self.assertEqual(tree().get_children(),())
        self.publish(dict(state='scanning',phase='class_names',processed_bytes=25,total_bytes=100));self.assertEqual(self.desk.snapshot['reader_progress']['percent'],25);art=self.desk.photo;c=self.desk.canvas
        self.assertIn('25%',c.itemcget(c.find_withtag('reader-label')[0],'text'));coords=c.coords(c.find_withtag('reader-fill')[0]);self.assertAlmostEqual(coords[2]-coords[0],412*self.desk.scale*.25,places=3)
        self.publish(dict(state='scanning',phase='class_names',processed_bytes=75,total_bytes=100));self.assertIs(self.desk.photo,art);self.assertIn('75%',c.itemcget(c.find_withtag('reader-label')[0],'text'))
        self.publish(dict(state='scanning',phase='object_references'));self.assertNotIn('%',c.itemcget(c.find_withtag('reader-label')[0],'text'));self.assertIsNone(self.desk.snapshot['reader_progress']['percent'])
        self.publish(sample(battle_state='idle'));self.assertIn('100%',c.itemcget(c.find_withtag('reader-label')[0],'text'));self.assertFalse(self.errors,self.errors)
