import unittest
from unittest.mock import Mock
import threading
from test_core import hand,CFG
from controller.core import Controller
from controller.windows import Safety

class Feedback(unittest.TestCase):
    def test_bent_and_open_fingers(self):
        c=Controller(CFG)
        p=hand()
        p[13:17]=hand('open')[13:17]
        c.step({'Left':p},1)
        self.assertEqual(c.reports['Left']['raw'],'point')
        c.step({},1.5)
        c.step({'Left':hand()},2)
        self.assertEqual(c.reports['Left']['reason'],'等待单指确认')
        c.step({'Left':hand()},2.1)
        self.assertEqual(c.reports['Left']['reason'],'单指通过')

    def test_repair(self):
        s=Safety.__new__(Safety)
        s.lock=threading.RLock()
        s.cfg=CFG
        s.backend=Mock()
        s.stop=threading.Event()
        s.keys=Mock()
        s.last_frame=10
        s.tracking_ready=True
        s.paused=s.allowed=False
        s.dry_run=True
        s.last_modifiers=[]
        s.diagnostics=None
        s.retry_at=0
        state=dict(game=True,ime_native=True,ime=1)
        s.repair_input(state,10)
        s.dry_run=False
        s.paused=True
        s.repair_input(state,10)
        s.paused=False
        s.repair_input(dict(state,game=False),10)
        s.backend.request_english.assert_not_called()
        for now in (10,10.1,11,12,13):
            s.last_frame=now
            s.repair_input(state,now)
        self.assertEqual(s.backend.request_english.call_count,3)
        s.repair_input(dict(state,ime_native=False),13)
        self.assertEqual(s.attempts,0)

    def test_unknown_chinese_mode_blocks(self):
        s=Safety.__new__(Safety)
        s.cfg=CFG
        s.dry_run=s.paused=False
        s.tracking_ready=True
        s.backend=Mock()
        s.backend.modifiers_down.return_value=[]
        s.backend.user.GetForegroundWindow.return_value=1
        s.last_modifiers=[]
        s.modifier_clear_at=0
        s.last_frame=float('inf')
        s.keys=Mock()
        s.input_state=dict(game=True,hwnd=1,layout='0x8040804',ime_native=None)
        self.assertEqual(s.gate_reason(),'IME_UNKNOWN')
        s.input_state['ime_native']=False
        self.assertEqual(s.gate_reason(),'READY')

    def test_ime_timeout_never_extends_or_crosses_windows(self):
        s=Safety.__new__(Safety)
        s.cfg=CFG
        state=dict(game=True,hwnd=1,layout='0x8040804',ime=2,ime_native=None)
        s.remember_mode(dict(state,ime_native=False),10)
        for now in (10.1,10.4,11):
            sample=state.copy()
            s.remember_mode(sample,now)
            self.assertAlmostEqual(sample['english_until'],10.55)
        changed=dict(state,hwnd=3)
        s.remember_mode(changed,11)
        self.assertNotIn('english_until',changed)
        s.remember_mode(dict(state,ime_native=False),12)
        s.remember_mode(dict(state,ime_native=True),12.1)
        s.remember_mode(state,12.2)
        self.assertNotIn('english_until',state)

    def test_high_sensitivity_start_hold_stop(self):
        cfg=dict(CFG,sensitivity=dict(CFG['sensitivity'],move=100),uncertain_hold_seconds=.1)
        c=Controller(cfg)
        self.assertEqual(c.step({'Left':hand()},1)[0],{'W'})
        ambiguous=hand()
        ambiguous[9:13]=hand('open')[9:13]
        self.assertEqual(c.step({'Left':ambiguous},1.08)[0],{'W'})
        self.assertFalse(c.step({'Left':ambiguous},1.11)[0])
        self.assertEqual(c.step({'Left':hand()},2)[0],{'W'})
        self.assertFalse(c.step({'Left':hand('none')},2.01)[0])

    def test_reversed_detection_order_and_return(self):
        from controller.tracking import Roles
        roles=Roles(dict(CFG,swap_handedness=True))
        left,right=hand(offset=120),hand(offset=520)
        both=[dict(points=right,label='Left',confidence=.99),dict(points=left,label='Right',confidence=.99)]
        for t in (1.8,5.2):
            found=roles.update(both,t)
            if not found: found=roles.update(both,t+.2)
            self.assertIs(found['Left'],left)
            self.assertIs(found['Right'],right)

    def test_projected_straight_but_folded_in_depth(self):
        import math
        c=Controller(dict(CFG,sensitivity=dict(CFG['sensitivity'],move=100)))
        p=hand(rotation=math.pi)
        self.assertEqual(c.step({'Left':p},0)[0],{'S'})
        p[6]=(*p[6][:2],55)
        self.assertFalse(c.step({'Left':p},.03)[0])
        self.assertTrue(c.reports['Left']['curled'])

    def test_v_at_saved_sensitivity(self):
        for side,key in [('Left','E'),('Right','Q')]:
            c=Controller(dict(CFG,sensitivity=dict(CFG['sensitivity'],peace=64)))
            h={side:hand('peace')}
            self.assertFalse(c.step(h,0)[1])
            self.assertFalse(c.step(h,.05)[1])
            self.assertEqual(c.step(h,.10)[1],[key])
            self.assertFalse(c.step(h,1)[1])

    def test_v_one_frame_gap_never_triggers_on_missing_frame(self):
        c=Controller(dict(CFG,sensitivity=dict(CFG['sensitivity'],peace=64)))
        h={'Left':hand('peace')}
        parallel=hand()
        parallel[9:13]=hand('open')[9:13]
        c.step(h,0)
        c.step(h,.04)
        self.assertFalse(c.step({'Left':parallel},.082)[1])
        self.assertEqual(c.step(h,.115)[1],['E'])
        self.assertFalse(c.step(h,.3)[1])

    def test_v_two_bad_frames_restart_confirmation(self):
        c=Controller(dict(CFG,sensitivity=dict(CFG['sensitivity'],peace=64)))
        h={'Right':hand('peace')}
        parallel=hand()
        parallel[9:13]=hand('open')[9:13]
        c.step(h,0)
        for t in (.035,.07): c.step({'Right':parallel},t)
        self.assertFalse(c.step(h,.11)[1])
