import unittest,math
from controller.core import Controller,belial_pose
from test_core import hand,CFG

class NewPoses(unittest.TestCase):
    def setUp(self):
        self.c=Controller(dict(CFG,game_bridge=True))
        self.c.fun=True

    def test_thumb(self):
        for dy,key in [(-1,'KP7'),(1,'KP8')]:
            p=hand('none')
            for i in range(1,5): p[i]=(-65,-60+dy*(i-2)*27,0)
            h={'Left':p}
            self.c=Controller(dict(CFG,game_bridge=True))
            self.c.fun=True
            self.c.step(h,0)
            self.assertEqual(self.c.step(h,.3),(set(),[key]))
            self.assertFalse(self.c.step(h,.9)[1])
            self.c.step({},1);self.c.step({},1.25)
            self.c.step(h,1.4)
            self.assertEqual(self.c.step(h,1.7)[1],[key])

    def test_double_middle(self):
        p=hand('none')
        p[9:13]=hand('open')[9:13]
        h={'Left':p,'Right':p}
        self.c.step(h,0)
        self.assertEqual(self.c.step(h,.5),(set(),['KPA']))
        for t in (.6,1.2): self.assertEqual(self.c.step({'Left':p},t)[1],[])

    def test_belial(self):
        a=hand()
        a[9:13]=hand('open')[9:13]
        b=[(x+80,-y-100,z) for x,y,z in a]
        self.assertTrue(belial_pose(a,b))
        self.assertFalse(belial_pose(a,a))
        h={'Left':b,'Right':a}
        self.c.step(h,0)
        self.assertEqual(self.c.step(h,.5),(set(),['KPD']))
