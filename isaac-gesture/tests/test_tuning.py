"""Pose regression fixtures are synthetic, not ground-truth camera measurements."""
import copy
import math
import unittest
from controller.core import classify, control_side, Controller
from test_core import CFG, hand


def downward_relaxed():
    # Mimics the reported silhouette: extended index, long proximal segments,
    # other fingers folding back, relaxed/extended thumb. Not extracted landmarks.
    p = hand(rotation=math.pi)
    p[0] = (0,-65,0)
    for m, x in ((5,-60),(9,-20),(13,20),(17,60)):
        p[m] = (x,0,0)
        p[m+1] = (x,80,0)
        p[m+2] = (x+2,140 if m==5 else 65,0)
        p[m+3] = (x+4,180 if m==5 else 35,0)
    p[1],p[2],p[3],p[4] = (-40,-45,0),(-65,-15,0),(-90,15,0),(-115,45,0)
    return p


class TuningTests(unittest.TestCase):
    def test_relaxed_thumb_does_not_block_pointing(self):
        p = hand()
        p[1:5] = hand('open')[1:5]
        self.assertEqual(classify(p),'point')

    def test_downward_relaxed_pose_controls_down(self):
        for side,key in (('Left','S'),('Right','DOWN')):
            c=Controller(copy.deepcopy(CFG))
            p=downward_relaxed()
            self.assertEqual(classify(p),'point')
            c.step({side:p},0)
            self.assertEqual(c.step({side:p},.07),({key},[]))

    def test_mildly_bent_index_still_points(self):
        p=hand()
        p[7],p[8]=(-17,-112,0),(-2,-130,0)
        self.assertEqual(classify(p),'point')

    def test_parallel_two_fingers_are_not_peace_or_point(self):
        p=hand('peace')
        p[5:9]=hand()[5:9]
        p[9:13]=hand('open')[9:13]
        self.assertEqual(classify(p),'none')

    def test_bent_second_finger_is_not_peace(self):
        p=hand('peace')
        p[11],p[12]=(20,-97,0),(25,-80,0)
        self.assertNotEqual(classify(p),'peace')

    def test_extended_ring_finger_blocks_peace(self):
        p=hand('peace')
        p[13:17]=hand('open')[13:17]
        self.assertNotEqual(classify(p),'peace')

    def test_peace_requires_full_confirmation(self):
        c=Controller(copy.deepcopy(CFG))
        h={'Left':hand('peace')}
        c.step(h,0)
        self.assertEqual(c.step(h,.08)[1],[])
        self.assertEqual(c.step(h,.13)[1],['E'])
        self.assertEqual(c.step(h,2)[1],[])

    def test_brief_peace_between_points_never_fires(self):
        c=Controller(copy.deepcopy(CFG))
        c.step({'Left':hand()},0)
        c.step({'Left':hand()},.07)
        c.step({'Left':hand('peace')},.1)
        self.assertEqual(c.step({'Left':hand('peace')},.15)[1],[])
        c.step({'Left':hand()},.32)
        self.assertEqual(c.step({'Left':hand()},.4),({'W'},[]))

    def test_swap_includes_move_shoot_bomb_card(self):
        self.assertTrue(CFG['swap_handedness'])
        for raw,pose,key in [('Left','point','UP'),('Right','point','W'),
                             ('Left','peace','Q'),('Right','peace','E')]:
            c=Controller(copy.deepcopy(CFG))
            h={control_side(raw,CFG['swap_handedness']):hand(pose)}
            c.step(h,0)
            held,pulses=c.step(h,.4)
            self.assertIn(key,held if pose=='point' else pulses)

    def test_fist_remains_stop(self):
        c=Controller(copy.deepcopy(CFG))
        c.step({'Left':downward_relaxed()},0)
        self.assertEqual(c.step({'Left':downward_relaxed()},.07)[0],{'S'})
        self.assertEqual(c.step({'Left':hand('none')},.08),(set(),[]))


if __name__=='__main__':
    unittest.main()
