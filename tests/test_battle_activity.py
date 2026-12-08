import struct,threading,unittest
from unittest.mock import patch
from companion.battle import ControllerProbe,activity_snapshot,combat_sample
from test_combat_team_crosscheck import TypedBattle

class ActivityTests(unittest.TestCase):
    def setUp(self):
        self.m=TypedBattle();self.p=ControllerProbe();self.stop=threading.Event()
        self.m.write(0x1ad00,b'SucesoFin\0');self.m.write(0x1ad40,b'Dw3.Pelea\0')
        self.m.ptr(0x11d10,0x1ad00);self.m.ptr(0x11d18,0x1ad40);self.m.ptr(0x1cd00,0x11d00)
        self.m.ptr(0x1ce00,0x11200);self.m.write(0x1ce10,struct.pack('<i',3)+'end'.encode('utf-16-le'))
    def run_steps(self,n):
        for _ in range(n):self.p.step(self.m,self.stop)
    def start(self):self.p.begin(self.m,self.m.root,self.m.klass);self.run_steps(6)
    def test_completed_and_active(self):
        m=self.m;old=0x1c900;m.write(old,m.read(m.ctrl,0x100));m.ptr(old+0xe8,0x1cd00);m.ptr(old+0xe0,0x1ce00)
        self.start();self.assertEqual(self.p.last['name'],'Kunemon');self.assertEqual(self.p.activity,{'active_candidate':1,'completion_evidence':1})
        m.ptr(m.ctrl+0xe8,0x1cd00);self.run_steps(1);self.assertIsNone(self.p.last);self.assertEqual(self.p.reason,'completion_evidence')
    def test_result_before_finish(self):
        m=self.m;self.start();self.assertIsNotNone(self.p.last);m.ptr(m.state+0x80,0x1ce00);self.run_steps(1);self.assertIsNone(self.p.last);self.assertEqual(self.p.reason,'completion_evidence')
    def test_unknown_wrong_finish_or_motor(self):
        m=self.m;m.ptr(m.ctrl+0xe8,m.enemy);self.assertEqual(activity_snapshot(m,m.ctrl)[0],'activity_unknown')
        self.start();self.assertIsNone(self.p.last);m.ptr(m.ctrl+0xe8,0);m.ptr(m.ctrl+0x40,0);self.run_steps(1);self.assertIsNone(self.p.last)
    def test_same_controller_new_state_needs_three_samples(self):
        m=self.m;self.start();self.assertIsNotNone(self.p.last);m.write(0x1b900,m.read(m.state,0x100));m.ptr(m.ctrl+0x58,0x1b900)
        self.run_steps(2);self.assertIsNone(self.p.last);self.run_steps(1);self.assertIsNotNone(self.p.last)
    def test_activity_changes_during_sample(self):
        m=self.m;self.start()
        def changed(*args,**kwargs):
            v=combat_sample(*args,**kwargs);m.ptr(m.ctrl+0xe8,0x1cd00);return v
        with patch('companion.battle.combat_sample',side_effect=changed):
            # Call observe directly so evidence polling does not mutate the fixture first.
            self.p.observe(m)
        self.assertIsNone(self.p.last);self.assertEqual(self.p.rejections,{'activity_changed':1})
    def test_short_read_does_not_mean_null(self):
        m=self.m;original=m.read
        with patch.object(m,'read',side_effect=lambda a,n:b'' if a==m.ctrl+0xe8 else original(a,n)):
            self.assertEqual(activity_snapshot(m,m.ctrl)[0],'activity_unknown')
    def test_completed_controller_can_be_reused(self):
        m=self.m;m.ptr(m.ctrl+0xe8,0x1cd00);self.start();self.assertIsNone(self.p.last)
        m.ptr(m.ctrl+0xe8,0);self.run_steps(2);self.assertIsNone(self.p.last);self.run_steps(1);self.assertIsNotNone(self.p.last)
