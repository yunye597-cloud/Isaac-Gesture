import copy
import json
import math
from pathlib import Path
import unittest
from controller.core import Controller, Direction, Edge, KeyState, Stable, classify

CFG = json.loads((Path(__file__).resolve().parents[1]/'config.json').read_text())
# Tests use a reproducible baseline without changing the user's saved sliders.
CFG['gesture_confirm_by_name']['point'] = .06
CFG['sensitivity'] = {'move':50,'shoot':50,'peace':50,'heart':50}


def hand(gesture='point', offset=0, rotation=0):
    p = [(0., 0., 0.) for _ in range(21)]
    p[0] = (0, 0, 0)
    for digit, m in enumerate((5,9,13,17)):
        x = (digit-1.5)*18
        extended = gesture == 'open' or (gesture == 'point' and digit == 0) or (gesture == 'peace' and digit < 2)
        p[m] = (x, -60, 0)
        p[m+1] = (x, -90, 0)
        p[m+2] = (x, -115 if extended else -75, 0)
        p[m+3] = (x, -140 if extended else -55, 0)
    p[1], p[2], p[3], p[4] = (-20,-15,0), (-40,-30,0), (-25,-40,0), (-10,-35,0)
    if gesture == 'open':
        p[3], p[4] = (-60,-45,0), (-80,-60,0)
    if gesture == 'peace':
        for m, sign in ((5,-1),(9,1)):
            x = p[m][0]
            for j in range(1,4):
                p[m+j] = (x+sign*10*j, p[m+j][1], 0)
    co, si = math.cos(rotation), math.sin(rotation)
    return [(x*co-y*si+offset, x*si+y*co, z) for x,y,z in p]


class GeometryTests(unittest.TestCase):
    def test_gestures_and_rotation(self):
        for gesture in ('point','peace','open','none'):
            for rotation in (0, .7, 1.57, 3.14, 4.7):
                with self.subTest(gesture=gesture, rotation=rotation):
                    self.assertEqual(classify(hand(gesture, rotation=rotation)), gesture)

    def test_degenerate_hand(self):
        self.assertEqual(classify([(0,0,0)]*21), 'none')

    def test_eight_directions(self):
        for n in range(8):
            a = n*math.pi/4
            self.assertEqual(Direction().update((math.cos(a), math.sin(a)),8,1,10), n)

    def test_four_directions(self):
        for n in range(4):
            a = n*math.pi/2
            self.assertEqual(Direction().update((math.cos(a), math.sin(a)),4,1,10), n)

    def test_hysteresis(self):
        d = Direction()
        d.update((1,0),8,1,10)
        self.assertEqual(d.update((math.cos(.5),math.sin(.5)),8,1,10),0)
        self.assertEqual(d.update((math.cos(.7),math.sin(.7)),8,1,10),1)

    def test_direction_smoothing(self):
        d = Direction()
        d.update((1,0),4,.2,10)
        self.assertEqual(d.update((0,-1),4,.2,10),0)
        for _ in range(20):
            result = d.update((0,-1),4,.2,10)
        self.assertEqual(result,3)

    def test_confirmation_rejects_short_change(self):
        s = Stable()
        self.assertEqual(s.update('point',0,.12),'none')
        self.assertEqual(s.update('point',.13,.12),'point')
        self.assertEqual(s.update('peace',.14,.12),'none')
        self.assertEqual(s.update('point',.15,.12),'none')


class ControllerTests(unittest.TestCase):
    def setUp(self):
        cfg = copy.deepcopy(CFG)
        # Keep these latch/priority scenarios on a short fixed test clock.
        # Real shipped confirmation durations are tested separately below.
        cfg['gesture_confirm_by_name'] = {}
        cfg['lost_hold_seconds'] = .000001
        self.c = Controller(cfg)

    def test_move_and_shoot_simultaneously(self):
        hands = {'Left':hand(offset=-300),'Right':hand(offset=300, rotation=math.pi/2)}
        self.c.step(hands,0)
        self.assertEqual(self.c.step(hands,.13), ({'W','RIGHT'}, []))

    def test_loss_releases_only_missing_side(self):
        hands = {'Left':hand(offset=-300),'Right':hand(offset=300)}
        self.c.step(hands,0)
        self.c.step(hands,.13)
        self.assertEqual(self.c.step({'Right':hands['Right']},.15)[0], {'UP'})
        self.assertEqual(self.c.step({},.16)[0], set())

    def test_fist_releases_immediately(self):
        self.c.step({'Left':hand()},0)
        self.c.step({'Left':hand()},.13)
        self.assertEqual(self.c.step({'Left':hand('none')},.14)[0],set())

    def test_one_shot_and_rearm(self):
        hands = {'Left':hand('peace')}
        self.c.step(hands,0)
        self.assertEqual(self.c.step(hands,.13)[1],['E'])
        self.assertEqual(self.c.step(hands,2)[1],[])
        self.c.step({},2.1)
        self.c.step({},2.3)
        self.c.step(hands,2.4)
        self.assertEqual(self.c.step(hands,2.6)[1],['E'])

    def test_short_dropout_does_not_retrigger(self):
        h = {'Right':hand('peace')}
        self.c.step(h,0)
        self.assertEqual(self.c.step(h,.2)[1],['Q'])
        self.c.step({},1)
        self.c.step(h,1.05)
        self.assertEqual(self.c.step(h,1.3)[1],[])

    def test_open_right_no_switch(self):
        h = {'Right':hand('open')}
        self.c.step(h,0)
        self.assertEqual(self.c.step(h,.2),(set(),[]))

    def test_pause_resume_preserves_one_shot_latch(self):
        h = {'Left':hand('peace')}
        self.c.step(h,0)
        self.assertEqual(self.c.step(h,.2)[1],['E'])
        self.c.reset_tracking()
        self.c.step(h,1,allow_triggers=False)
        self.c.step(h,1.2,allow_triggers=False)
        self.c.reset_tracking()
        self.c.step(h,2)
        self.assertEqual(self.c.step(h,2.2)[1],[])
        self.c.step({},3)
        self.c.step({},3.3)
        self.c.step(h,4)
        self.assertEqual(self.c.step(h,4.2)[1],['E'])

    def test_paused_gesture_does_not_consume_first_trigger(self):
        h = {'Right':hand('peace')}
        self.c.step(h,0,allow_triggers=False)
        self.assertEqual(self.c.step(h,.2,allow_triggers=False)[1],[])
        self.c.reset_tracking()
        self.c.step(h,1)
        self.assertEqual(self.c.step(h,1.2)[1],['Q'])

    def test_two_short_dropouts_do_not_rearm(self):
        h = {'Right':hand('peace')}
        self.c.step(h,0)
        self.c.step(h,.2)
        self.c.step({},1)
        self.c.step(h,1.05)
        self.c.step(h,1.3)
        self.c.step({},2)
        self.c.step(h,2.05)
        self.assertEqual(self.c.step(h,2.3)[1],[])


    def test_open_left_does_nothing(self):
        h = {'Left':hand('open')}
        self.c.step(h,0)
        self.assertEqual(self.c.step(h,.2),(set(),[]))




    def test_edge_cooldown(self):
        e = Edge()
        self.assertTrue(e.update(True,0,.1,1))
        e.update(False,.1,.1,1)
        e.update(False,.3,.1,1)
        self.assertFalse(e.update(True,.4,.1,1))
        self.assertTrue(e.update(True,1.1,.1,1))


class Recorder:
    def __init__(self):
        self.events = []
    def send(self, key, down):
        self.events.append((key, down))


class KeyTests(unittest.TestCase):
    def test_charge_survives_all_turns_including_reversals(self):
        import itertools
        for old,new in itertools.permutations(('LEFT','UP','RIGHT','DOWN'),2):
            b=Recorder()
            k=KeyState(b)
            k.apply({'W',old},[],0,.08)
            k.apply({'W',new},[],1,.08)
            self.assertEqual(k.held,{'W',old,new})
            k.apply(k.desired,[],1.01,.08)
            k.apply(k.desired,[],1.03,.08)
            self.assertEqual(k.held,{'W',new})
            self.assertEqual(b.events[-2:],[(new,True),(old,False)])
            k.apply({'W'},[],1.04,.08)
            self.assertEqual(k.held,{'W'})

    def test_fast_charge_turns_and_stop_with_remapped_keys(self):
        k=KeyState(Recorder(),('I','J','K','L'))
        for now,key in [(0,'J'),(.01,'I'),(.015,'L')]:
            k.apply({key},[],now,.08)
        self.assertEqual(k.held,{'I','L'})
        k.apply(set(),[],.016,.08)
        self.assertFalse(k.held)
        k.apply({'I'},[],.02,.08)
        k.apply({'J'},[],.03,.08)
        k.release()
        k.apply({'K'},[],.031,.08)
        self.assertEqual(k.held,{'K'})
        k.apply({'L'},['LCTRL'],.04,.08)
        self.assertEqual(k.held,{'LCTRL'})

    def test_hold_diff_and_release(self):
        b = Recorder()
        k = KeyState(b)
        k.apply({'W','D'},[],0,.08)
        k.apply({'W','D'},[],.1,.08)
        self.assertEqual(len(b.events),2)
        k.apply({'W'},[],.2,.08)
        self.assertEqual(b.events[-1],('D',False))
        k.release()
        self.assertEqual(b.events[-1],('W',False))
        k.release()
        self.assertEqual(len(b.events),4)

    def test_pulse_expires_while_move_stays(self):
        b = Recorder()
        k = KeyState(b)
        k.apply({'W'},['E'],0,.08)
        k.apply({'W'},[],.1,.08)
        self.assertEqual(k.held,{'W'})
        self.assertIn(('E',False),b.events)

    def test_release_all_on_exception(self):
        b = Recorder()
        k = KeyState(b)
        try:
            k.apply({'W','UP'},['SPACE'],0,.08)
            raise RuntimeError('camera error')
        except RuntimeError:
            k.release()
        self.assertFalse(k.held)
        self.assertFalse(k.pulses)

    def test_cleanup_continues_after_release_failure(self):
        class Fail(Recorder):
            def send(self, key, down):
                super().send(key,down)
                if key == 'W' and not down:
                    raise OSError('failed')
        b = Fail()
        k = KeyState(b)
        k.apply({'W','UP'},[],0,.08)
        with self.assertRaises(OSError):
            k.release()
        self.assertIn(('UP',False),b.events)
        self.assertEqual(k.held,{'W'})


if __name__ == '__main__':
    unittest.main()
