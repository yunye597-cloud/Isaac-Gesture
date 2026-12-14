import copy
import math
import unittest
from controller.core import Controller,Direction,KeyState
from controller.heart import heart_pose
from controller.tracking import Roles
from controller.tuning import sensitivity_values
from controller.panel import SliderPanel
from test_core import CFG,hand,Recorder


def heart_hands(gap=0):
    left=hand('none')
    left[0]=(-130,10,0)
    left[2]=(-80,20,0)
    left[4]=(-8-gap,30,0)
    left[5]=(-85,-45,0)
    left[8]=(-10-gap,-70,0)
    left[9]=(-90,-10,0)
    left[17]=(-95,50,0)
    right=[(-x,y,z) for x,y,z in left]
    return {'Left':left,'Right':right}


class HeartTests(unittest.TestCase):
    def test_broad_shape_and_mirror(self):
        p=list(heart_hands().values())
        self.assertTrue(heart_pose(p)[0])
        self.assertTrue(heart_pose(p[::-1])[0])

    def test_sensitivity_allows_incomplete_contact(self):
        p=list(heart_hands(20).values())
        self.assertFalse(heart_pose(p,0)[0])
        self.assertTrue(heart_pose(p,100)[0])

    def test_close_fists_or_points_not_heart(self):
        for pose in ('none','point','peace','open'):
            self.assertFalse(heart_pose([hand(pose,-25),hand(pose,25)])[0])

    def test_requires_two_hands_and_open_center(self):
        h=heart_hands()
        self.assertFalse(heart_pose([h['Left']])[0])
        h['Left'][4]=h['Left'][8]
        h['Right'][4]=h['Right'][8]
        self.assertFalse(heart_pose(list(h.values()))[0])

    def test_confirm_once_rearm_after_exit(self):
        c=Controller(copy.deepcopy(CFG)); h=heart_hands()
        self.assertEqual(c.step(h,0),(set(),[]))
        self.assertEqual(c.step(h,.1)[1],[])
        self.assertEqual(c.step(h,.3),(set(),['KP7']))
        self.assertTrue(c.fun)
        self.assertEqual(c.step(h,2)[1],[])
        c.step({},2.1); c.step({},2.4)
        c.step(h,3)
        self.assertEqual(c.step(h,3.3)[1],['KP8'])
        self.assertFalse(c.fun)

    def test_no_proximity_guard_for_move_and_shoot(self):
        c=Controller(copy.deepcopy(CFG))
        h={'Left':hand(offset=-25),'Right':hand(offset=25)}
        c.step(h,0)
        self.assertEqual(c.step(h,.1),({'W','UP'},[]))

    def test_pause_and_slider_change_do_not_retrigger_heart(self):
        c=Controller(copy.deepcopy(CFG)); h=heart_hands()
        c.step(h,0); c.step(h,.3)
        c.reset_tracking(); c.cfg['sensitivity']['heart']=100
        c.step(h,1)
        self.assertEqual(c.step(h,1.5)[1],[])

    def test_controls_only_disables_active_and_consumables(self):
        cfg=copy.deepcopy(CFG); cfg['controls_only']=True
        for h in [heart_hands(),{'Left':hand('peace')},{'Right':hand('open')}]:
            c=Controller(cfg); c.step(h,0)
            self.assertEqual(c.step(h,.5)[1],[])


class ContinuityTests(unittest.TestCase):
    def setUp(self):
        self.c=Controller(copy.deepcopy(CFG))
        self.c.step({'Left':hand()},0)
        self.assertEqual(self.c.step({'Left':hand()},.1)[0],{'W'})

    def test_both_hands_absent_releases_immediately(self):
        self.assertEqual(self.c.step({},.12)[0],set())
        self.assertEqual(self.c.step({},.16)[0],set())

    def test_explicit_fist_releases_immediately(self):
        self.assertEqual(self.c.step({'Left':hand('none')},.11)[0],set())

    def test_transient_uncertainty_does_not_restart_confirmation(self):
        uncertain=hand('peace')
        uncertain[5:9]=hand()[5:9]; uncertain[9:13]=hand('open')[9:13]
        self.assertEqual(self.c.step({'Left':uncertain},.12)[0],{'W'})
        self.assertEqual(self.c.step({'Left':hand()},.13)[0],{'W'})

    def test_large_turn_is_immediate_small_jitter_still_smoothed(self):
        d=Direction()
        d.update((1,0),8,.45,10,70)
        self.assertEqual(d.update((0,-1),8,.45,10,70),6)
        self.assertEqual(d.update((.1,-1),8,.45,10,70),6)


def detection(p,label=None,confidence=.99):
    if label is None: label='Right' if p[0][0]<0 else 'Left'
    return {'points':p,'label':label,'confidence':confidence}


class RoleTests(unittest.TestCase):
    def setUp(self):
        self.r=Roles(dict(CFG,swap_handedness=True))
        self.move=hand(offset=-200)
        self.shoot=hand(offset=200)

    def start(self):
        h=self.r.update([detection(self.shoot),detection(self.move)],1.5)
        self.assertIs(h['Left'],self.move)
        self.assertIs(h['Right'],self.shoot)

    def test_start_either_hand_alone(self):
        for x,role in [(200,'Left'),(800,'Right')]:
            roles=Roles(dict(CFG,swap_handedness=False))
            self.assertEqual(set(roles.update([detection(hand(offset=x),role)],0)),{role})

    def test_both_on_same_side_and_cross_midline(self):
        roles=Roles(dict(CFG,swap_handedness=False))
        for n in range(14):
            a,b=hand(offset=80+30*n),hand(offset=200+30*n)
            h=roles.update([detection(b,'Right'),detection(a,'Left')],n*.04)
            self.assertIs(h['Left'],a)
            self.assertIs(h['Right'],b)

    def test_returning_right_moves_with_wrong_or_weak_label(self):
        self.start()
        for n in range(12):
            self.r.update([detection(self.move)],1.55+n*.05)
        for n in range(6):
            right=hand(offset=200+25*n)
            h=self.r.update([detection(self.move),detection(right,'Right',.95 if n%2 else .52)],2.15+n*.035)
            self.assertIs(h['Left'],self.move)
        self.assertIs(h['Right'],right)

    def test_fast_jump_can_rejoin_before_expiry(self):
        self.start()
        right=hand(offset=440)
        for n in range(5):
            h=self.r.update([detection(self.move),detection(right)],1.54+n*.04)
        self.assertIs(h['Right'],right)

    def test_duplicate_palm_cannot_create_second_role(self):
        self.start()
        for n in range(10):
            h=self.r.update([detection(self.move),detection(self.move)],5+n*.04)
            self.assertNotIn('Right',h)

    def test_two_to_one_corrects_without_both_leaving(self):
        self.start()
        for n in range(4):
            h=self.r.update([detection(self.shoot,'Right')],1.54+n*.035)
            if n<3: self.assertIn('Right',h)
        self.assertIs(h['Left'],self.shoot)
        self.assertEqual(self.r.correction['reason'],'two_to_one')

    def test_pair_reversal_and_single_bad_frame(self):
        self.start()
        wrong=[detection(self.move,'Left'),detection(self.shoot,'Right')]
        self.r.update(wrong,1.54)
        self.r.update([detection(self.move),detection(self.shoot)],1.57)
        for n in range(3):
            h=self.r.update(wrong,1.6+n*.035)
            if n<2: self.assertIs(h['Left'],self.move)
        self.assertIs(h['Left'],self.shoot)
        self.assertIs(h['Right'],self.move)

    def test_wrong_anchor_does_not_force_returning_hand_into_wrong_role(self):
        self.r.update([detection(self.move,'Left')],0)
        for n in range(3):
            h=self.r.update([detection(self.move,'Right'),detection(self.shoot,'Left')],.035*(n+1))
            if n<2: self.assertNotIn('Left',h)
        self.assertIs(h['Left'],self.move)
        self.assertIs(h['Right'],self.shoot)

    def test_persistent_single_conflict_requires_five_frames(self):
        self.r.update([detection(self.move,'Left')],0)
        for n in range(5):
            h=self.r.update([detection(self.move,'Right')],.035*(n+1))
            if n<4: self.assertIn('Right',h)
        self.assertIs(h['Left'],self.move)

    def test_labels_can_flip_or_have_low_confidence_without_swap(self):
        self.start()
        h=self.r.update([detection(self.shoot,'Left',.1),detection(self.move,'Right',.1)],1.6)
        self.assertIs(h['Left'],self.move)
        self.assertIs(h['Right'],self.shoot)

    def test_ambiguous_crossing_stops_instead_of_guessing(self):
        self.start()
        self.assertEqual(self.r.update([detection(hand()),detection(hand())],1.6),{})
        self.assertTrue(self.r.ambiguous)

    def test_short_loss_reacquires_original_role(self):
        self.start()
        h=self.r.update([detection(self.shoot)],1.6)
        self.assertEqual(set(h),{'Right'})
        h=self.r.update([detection(self.move),detection(self.shoot)],1.7)
        self.assertEqual(set(h),{'Left','Right'})

    def test_long_loss_keeps_roles_and_reacquires(self):
        self.start()
        self.assertEqual(self.r.update([detection(self.shoot)],5),{})
        self.assertTrue(self.r.ready)
        h=self.r.update([detection(self.shoot)],5.14)
        self.assertIs(h['Right'],self.shoot)

    def test_both_hands_return_after_minutes_without_calibration(self):
        self.start()
        self.r.update([],100)
        self.assertTrue(self.r.ready)
        self.r.update([detection(self.shoot,'Left'),detection(self.move,'Right')],200)
        h=self.r.update([detection(self.shoot,'Left'),detection(self.move,'Right')],200.14)
        self.assertIs(h['Left'],self.move)
        self.assertIs(h['Right'],self.shoot)

    def test_one_hand_absent_does_not_block_present_hand(self):
        self.start()
        for n in range(1,100):
            h=self.r.update([detection(self.shoot)],1.5+n*.05)
            self.assertIs(h['Right'],self.shoot)
            self.assertTrue(self.r.ready)
        self.r.update([detection(self.shoot),detection(self.move)],7)
        h=self.r.update([detection(self.shoot),detection(self.move)],7.14)
        self.assertIs(h['Left'],self.move)

    def test_stale_return_at_center_waits_without_erasing_roles(self):
        self.start()
        self.r.update([],10)
        self.assertEqual(self.r.update([detection(hand())],11),{})
        self.assertTrue(self.r.ready)


    def test_return_with_changed_height_uses_home_side(self):
        self.start()
        moved=[(x,y+150,z) for x,y,z in self.move]
        self.r.update([detection(moved)],5)
        h=self.r.update([detection(moved)],5.14)
        self.assertIs(h['Left'],moved)

    def test_uncertain_extra_hand_does_not_discard_good_track(self):
        self.start()
        h=self.r.update([detection(self.shoot),detection(hand(offset=-900))],1.6)
        self.assertIs(h['Right'],self.shoot)
        self.assertNotIn('Left',h)


class InputIsolationTests(unittest.TestCase):
    def test_ctrl_never_overlaps_space_or_movement(self):
        b=Recorder(); k=KeyState(b)
        k.apply({'W'},['LCTRL','SPACE'],0,.08)
        self.assertEqual(k.held,{'LCTRL'})
        k.apply({'W'},[],.09,.08)
        self.assertEqual(k.held,set())
        k.apply({'W'},[],.13,.08)
        self.assertEqual(k.held,{'W','SPACE'})
        active=set()
        for key,down in b.events:
            if down: active.add(key)
            else: active.discard(key)
            self.assertFalse('LCTRL' in active and len(active)>1)

    def test_queued_actions_cleared_on_pause(self):
        b=Recorder(); k=KeyState(b)
        k.apply(set(),['LCTRL','E'],0,.08)
        k.release(); k.apply(set(),[],1,.08)
        self.assertNotIn(('E',True),b.events)


class PanelMigrationTests(unittest.TestCase):
    def test_old_clap_setting_does_not_change_heart(self):
        self.assertEqual(sensitivity_values({'sensitivity':{'move':100,'clap':29}}),
                         {'move':100,'shoot':50,'peace':50,'heart':50})

    def test_heart_slider_without_calibration(self):
        v=sensitivity_values({})
        p=SliderPanel(v,lambda k,x:v.__setitem__(k,x))
        p.mouse(1,955,285,1); p.mouse(4,955,285,0)
        self.assertEqual(v['heart'],100)
        p.mouse(4,700,460,0)
        self.assertIsNone(p.drag)
