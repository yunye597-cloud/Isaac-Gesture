import math
import unittest
from controller.visibility import PreviewToggle,timeout_pose
from test_core import hand
from test_v2 import heart_hands


def tee():
    bar=hand('open',offset=-70,rotation=math.pi/2)
    stem=[(x,y+150,z) for x,y,z in hand('open')]
    return [bar,stem]


class Visibility(unittest.TestCase):
    def test_repeat_after_release(self):
        t=PreviewToggle()
        hits=[i for i in range(25) if t.update(tee(),i*.1)[0]]
        self.assertEqual(hits,[8])
        self.assertFalse(t.update([],2.8)[1])
        self.assertEqual(sum(t.update(tee()[::-1],3.1+i*.1)[0] for i in range(10)),1)

    def test_other_actions(self):
        self.assertFalse(timeout_pose(list(heart_hands().values())))
        self.assertFalse(timeout_pose([hand('open'),hand('open',offset=20)]))
        self.assertFalse(timeout_pose([hand(),hand(rotation=math.pi/2)]))
        self.assertFalse(timeout_pose(tee()[:1]))
        self.assertTrue(timeout_pose([[(-x,y,z) for x,y,z in p] for p in tee()]))
