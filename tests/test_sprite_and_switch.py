import json, tempfile, struct, unittest
from pathlib import Path
from unittest.mock import patch
from companion.sprites import frame_spec
from companion import live
from companion.battle import ControllerProbe
from companion.battle_observer import BattleObserver
from test_live import Memory

class SpriteSpecs(unittest.TestCase):
    def setUp(self):
        self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup);self.root=Path(self.tmp.name)
        self.path=self.root/'contenido/digimons/gabumon/sprites';self.path.mkdir(parents=True)
        self.ref=dict(source_file='root/contenido/digimons/gabumon/sprites/BT030.json',model_key='bt030',sheet='BT030.png')
        self.manifest=dict(sheet='BT030.png',frames=[dict(x=10,y=20,w=30,h=40,cell=0)])
        self.save();(self.path/'BT030.png').write_bytes(b'\x89PNG\r\n\x1a\n'+struct.pack('>I',13)+b'IHDR'+struct.pack('>II',100,100))
    def save(self):(self.path/'BT030.json').write_text(json.dumps(self.manifest))
    def test_exact_frame(self):self.assertEqual(frame_spec(self.root,self.ref),(self.path/'BT030.png',(10,20,30,40)))
    def test_outside_frame_rejected(self):
        self.manifest['frames'][0]['x']=90;self.save();self.assertIsNone(frame_spec(self.root,self.ref))
    def test_path_escape_rejected(self):
        self.ref['sheet']='../BT030.png';self.manifest['sheet']=self.ref['sheet'];self.save();self.assertIsNone(frame_spec(self.root,self.ref))
    def test_no_manifest_frame_no_image(self):
        self.manifest.pop('frames');self.save();self.assertIsNone(frame_spec(self.root,self.ref))
    def test_bad_image_header(self):
        (self.path/'BT030.png').write_bytes(b'bad');self.assertIsNone(frame_spec(self.root,self.ref))
    def test_changed_sheet_not_silently_adopted(self):
        self.manifest['sheet']='new/BT030.png';self.save();self.assertIsNone(frame_spec(self.root,self.ref))

class SwitchWorker(unittest.TestCase):
    def test_disabled_then_enabled_then_disabled_same_reader(self):
        with tempfile.TemporaryDirectory() as d:
            game=Path(d);(game/'PranexWorld-DW3.exe').write_bytes(b'test');fp,_=live.build_fingerprint(game);m=Memory();snapshots=[];calls=[]
            def emit(s):
                if s.get('state')!='live_candidate':return
                snapshots.append(s)
                if len(snapshots)==1:w.set_battle_enabled(True,1)
                elif len(snapshots)==2:w.set_battle_enabled(False,2)
                elif len(snapshots)==3:m.active=False
            def prepare(self,*args):calls.append('prepare');self.attempted=True
            def step(self,*args):calls.append('step');return None
            def sample(self,*args):calls.append('sample');return False
            w=live.LiveWorker(1,game,{'0x200'},fp,emit,backend=lambda *_:m,battle_enabled=False)
            with patch.object(ControllerProbe,'prepare',prepare),patch.object(ControllerProbe,'step',step),patch.object(BattleObserver,'sample',sample):w.run()
            self.assertEqual(calls,['prepare','sample','step']);self.assertEqual([x['battle_revision'] for x in snapshots],[0,1,2]);self.assertEqual([x['map_id'] for x in snapshots],['0x200']*3);self.assertFalse(snapshots[0]['battle_passive']);self.assertFalse(snapshots[2]['battle_passive'])
