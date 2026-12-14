import math
import unittest
from controller.core import Controller, KeyState
from test_bridge import pinky
from test_core import hand, CFG, Recorder
from test_v2 import heart_hands


class ModeTests(unittest.TestCase):
    def setUp(self):
        self.c=Controller(dict(CFG,game_bridge=True))

    def test_active(self):
        for gesture,keys,pulses in [('none',{'SPACE'},[]),('point',{'SPACE','W'},[]),('peace',{'SPACE'},['E'])]:
            c=Controller(CFG)
            h={'Left':pinky(hand(gesture))}
            self.assertNotIn('SPACE',c.step(h,0)[0])
            actions=[]
            for i in range(1,11):
                held,fired=c.step(h,i*.05)
                actions.extend(fired)
            self.assertEqual((held,actions),(keys,pulses))
            self.assertNotIn('SPACE',c.step({},.51)[0])

    def test_active_jitter(self):
        h={'Left':pinky(hand())}
        for t in (0,.04,.07,.3,.34):
            self.assertNotIn('SPACE',self.c.step(h,t)[0])
        self.c.stop_side('Left')
        self.assertNotIn('SPACE',self.c.step(h,.39)[0])
        self.assertIn('SPACE',self.c.step(h,.49)[0])
        self.assertNotIn('SPACE',self.c.step({'Left':hand()},.51)[0])

    def test_active_ring(self):
        p=pinky(hand())
        p[13:17]=hand('open')[13:17]
        p[15]=(27,-112,0)
        p[16]=(45,-134,0)
        from controller.core import extra_pose
        self.assertTrue(extra_pose(p)[0])
        for t in (0,.05,.1,.15):
            self.assertNotIn('SPACE',self.c.step({'Left':p},t)[0])

    def test_mode(self):
        palm={'Left':hand('open')}
        c=self.c
        for t in [0,.6]:
            self.assertEqual(c.step(palm,t),(set(),[]))
        for t in [1,1.5,2.5]:
            self.assertEqual(c.step(heart_hands(),t),(set(),['KP7'] if t==1.5 else []))
        c.reset_tracking()
        self.assertTrue(c.fun)
        c.step(palm,3)
        self.assertEqual(c.step(palm,3.5)[1],['KP6'])
        c.step({'Left':pinky(hand('none'))},3.91)
        self.assertEqual(c.step({'Left':pinky(hand('none'))},4)[0],{'KP0','SPACE'})
        c.step(heart_hands(),5)
        self.assertEqual(c.step(heart_hands(),5.5),(set(),['KP8']))
        self.assertEqual(c.step(heart_hands(),6)[1],[])
        self.assertFalse(c.fun)
        for t in [6,7]:
            self.assertEqual(c.step(palm,t),(set(),[]))

    def test_double(self):
        for a,b,keys in [(1,1,['KPA']),(-1,-1,['KP9']),(-1,1,[])]:
            c=Controller(CFG)
            p=hand('none')
            p[9:13]=hand('open')[9:13]
            h={side:[(x,y*sign,z) for x,y,z in p] for side,sign in [('Left',a),('Right',b)]}
            for t in [0,.6]:
                self.assertEqual(c.step(h,t)[1],[])
            c.fun=True
            c.step(h,1)
            self.assertEqual(c.step(h,1.6)[1],keys)
            self.assertEqual(c.step(h,2.5)[1],[])

    def test_angles(self):
        for i,keys in enumerate(['UP','UP RIGHT','RIGHT','RIGHT DOWN','DOWN','DOWN LEFT','LEFT','LEFT UP']):
            c=Controller(CFG)
            h={'Right':hand(rotation=i*math.pi/4)}
            c.step(h,0)
            self.assertEqual(c.step(h,.25)[0],set(keys.split()))

    def test_charge(self):
        b=Recorder()
        k=KeyState(b)
        for i,keys in enumerate(['UP','UP RIGHT','DOWN LEFT','DOWN','LEFT']):
            k.apply(set(keys.split()),[],i,.08)
        held=set()
        for key,down in b.events:
            if down: held.add(key)
            else: held.remove(key)
            self.assertTrue(held)
        k.apply(set(),[],6,.08)
        self.assertFalse(k.held)
