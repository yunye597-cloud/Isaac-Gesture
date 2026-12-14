import math
import unittest
from controller.core import Controller, KeyState
from test_core import CFG, hand, Recorder


def shot(raised=False,rotation=0):
    p=hand()
    if raised:
        p[1:5]=[(-20,-15,0),(-42,-22,0),(-65,-28,0),(-90,-33,0)]
    c,s=math.cos(rotation),math.sin(rotation)
    return [(x*c-y*s+200,x*s+y*c,z) for x,y,z in p]


class ThumbRelease(unittest.TestCase):
    def setUp(self):
        self.c=Controller(dict(CFG,thumb_release=True,sensitivity=dict(CFG['sensitivity'],shoot=100)))
        self.b=Recorder()
        self.k=KeyState(self.b)

    def frame(self,t,p):
        hands={'Left':hand(offset=-200)}
        if p: hands['Right']=p
        keys,pulses=self.c.step(hands,t)
        self.k.apply(keys,pulses,t,.08)
        return set(self.k.held)

    def test_brake_independent(self):
        def step(t,raised,rot=0):
            left=[(x-400,y,z) for x,y,z in shot(raised,rot)]
            return self.c.step({'Left':left,'Right':shot()},t)[0]
        step(0,False)
        self.assertEqual(step(.1,False),{'W','UP'})
        step(.13,True)
        self.assertEqual(step(.17,True),{'UP'})
        self.assertEqual(step(.22,True,math.pi/2),{'UP'})
        self.assertEqual(step(.25,False,math.pi/2),{'UP'})
        self.assertEqual(step(.33,False,math.pi/2),{'D','UP'})

    def test_both_thumbs(self):
        h={'Left':[(x-400,y,z) for x,y,z in shot(True)],'Right':shot(True)}
        self.c.step(h,0)
        self.assertEqual(self.c.step(h,.1),(set(),[]))
        self.assertTrue(self.c.charge.locked and self.c.brake.locked)

    def test_release_and_recharge(self):
        self.frame(0,shot())
        self.assertEqual(self.frame(.1,shot()),{'W','UP'})
        self.assertEqual(self.frame(.13,shot(True,math.pi)),{'W','UP'})
        self.assertEqual(self.frame(.17,shot(True,math.pi)),{'W'})
        self.assertEqual(self.frame(.21,shot(True)),{'W'})
        self.assertEqual(self.frame(.24,None),{'W'})
        self.assertEqual(self.frame(.27,shot()),{'W'})
        self.assertEqual(self.frame(.30,shot(True)),{'W'})
        self.assertEqual(self.frame(.34,shot()),{'W'})
        self.assertEqual(self.frame(.41,shot()),{'W','UP'})
        self.assertEqual([e for e in self.b.events if e[0]!='W'],
                         [('UP',True),('UP',False),('UP',True)])

    def test_folding_reversal_then_fist(self):
        self.frame(0,shot())
        self.frame(.04,shot(rotation=math.pi))
        self.frame(.08,hand('none',offset=200))
        self.assertNotIn(('DOWN',True),self.b.events)
        self.assertNotIn('UP',self.k.held)

    def test_real_turn_and_release(self):
        self.frame(0,shot())
        self.frame(.03,shot(rotation=math.pi))
        self.frame(.07,shot(rotation=math.pi))
        self.assertEqual(self.frame(.11,shot(True,math.pi)),{'W','DOWN'})
        self.assertEqual(self.frame(.15,shot(True,math.pi)),{'W'})

    def test_downward_wide_thumb_with_bent_tip(self):
        # Rounded wrist-relative landmarks from the downward release case.
        p=shot(rotation=math.pi)
        for i,(x,y,z) in zip((1,2,3,4,5,9,17),[
            (-77,35,-18),(-140,96,-41),(-202,133,-57),(-257,131,-77),
            (-90,150,-76),(-31,155,-74),(67,141,-63)]):
            p[i]=(200+x,y,z)
        for i in (6,7,8):
            p[i]=(110,150+55*(i-5),-76)
        self.frame(0,shot(rotation=math.pi))
        self.assertIn('DOWN',self.frame(.04,p))
        self.assertNotIn('DOWN',self.frame(.08,p))
        self.assertTrue(self.c.charge.locked)
        self.assertNotIn('DOWN',self.frame(.15,p))
        self.assertNotIn('DOWN',self.frame(.25,shot(rotation=math.pi)))
        self.assertIn('DOWN',self.frame(.32,shot(rotation=math.pi)))

    def test_parallel_thumb_rearms_downward_shot(self):
        p=shot(rotation=math.pi)
        for i,pt in zip((0,1,2,3,4,5,8,9,17),[
            (916,176,0),(865,207,-2),(837,276,-16),(841,341,-29),
            (856,386,-45),(806,266,-48),(789,445,-83),(846,263,-60),(933,257,-77)]):
            p[i]=pt
        charge=self.c.charge
        for t in (0,.04):
            charge.update(p,t,{},True)
        self.assertFalse(charge.locked)
        charge.locked=True
        for t in (.08,.15):
            charge.update(p,t,{},True)
        self.assertFalse(charge.locked)

    def test_off(self):
        self.c.cfg['thumb_release']=False
        self.frame(0,shot())
        self.frame(.05,shot(True))
        self.assertIn('UP',self.frame(.1,shot(True)))
