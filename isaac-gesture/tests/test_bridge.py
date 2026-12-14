import unittest
from controller.core import Controller,KeyState
from test_core import CFG,hand,Recorder
from test_v2 import heart_hands

def pinky(p):
    p[17:21]=hand('open')[17:21]
    return p

class Bridge(unittest.TestCase):
    def run_pose(self,h):
        c=Controller(dict(CFG,game_bridge=True))
        c.step(h,0)
        result=c.step(h,.55)
        self.assertFalse(c.step(h,1.6)[1])
        return result

    def test_ctrl(self):
        for pose,expected in [('none',({'LCTRL'},[])),('point',({'LCTRL','UP'},[])),('peace',({'LCTRL'},['Q']))]:
            self.assertEqual(self.run_pose({'Right':pinky(hand(pose))}),expected)
        h=heart_hands()
        p=h['Right']
        for j in range(1,4):
            p[17+j]=(p[17][0],p[17][1]-25*j,0)
        self.assertEqual(self.run_pose(h),({'LCTRL'},['SPACE']))

    def test_key_order(self):
        b=Recorder()
        k=KeyState(b)
        k.bridge_active='SPACE'
        k.apply({'LCTRL','UP'},['SPACE'],0,.08)
        self.assertEqual(k.held,{'LCTRL','UP','SPACE','KP0'})
        self.assertLess(b.events.index(('LCTRL',True)),b.events.index(('SPACE',True)))
        k.apply({'UP'},[],.1,.08)
        self.assertEqual(k.held,{'UP'})

    def test_crossed_finger_hearts_both_sides(self):
        p=hand('none')
        p[2:5]=[(-3,-52,0),(-18,-72,0),(-32,-90,0)]
        p[6:9]=[(-26,-74,0),(-13,-86,0),(-3,-90,0)]
        for side,key,sign in [('Left','KP3',1),('Right','KP4',-1)]:
            h={side:[(sign*x,y,z) for x,y,z in p]}
            self.assertEqual(self.run_pose(h),(set(),[key]))
            self.assertEqual(self.run_pose({side:hand()})[1],[])

    def test_special(self):
        p=hand('none')
        p[9:13]=hand('open')[9:13]
        heart=hand('none')
        heart[4]=(-18,-102,0)
        heart[8]=(-23,-113,0)
        for side,m,h in [('Left','KP2','KP3'),('Right','KP1','KP4')]:
            self.assertEqual(self.run_pose({side:p}),(set(),[m]))
            self.assertEqual(self.run_pose({side:heart}),(set(),[h]))
        self.assertEqual(self.run_pose({'Left':hand('open')}),(set(),['KP6']))
        self.assertEqual(self.run_pose({'Left':hand('open'),'Right':hand('open',offset=25)}),(set(),['KP5']))
