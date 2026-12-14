import math
import unittest
from controller.core import Controller, KeyState, Direction
from test_core import CFG, hand, Recorder


class KeyboardAimTests(unittest.TestCase):
    def test_diagonal_and_loss(self):
        for bridge in (True,False):
            c=Controller(dict(CFG,game_bridge=bridge))
            h={'Right':hand(rotation=math.radians(58),offset=160),
               'Left':hand(rotation=math.radians(122),offset=-160)}
            c.step(h,0)
            out,pulses=c.step(h,.2)
            self.assertEqual(out,{'D','S','RIGHT'})
            self.assertEqual(c.step({},.201),(set(),[]))

    def test_circle(self):
        names=['RIGHT','RIGHT UP','UP','UP LEFT','LEFT','LEFT DOWN','DOWN','DOWN RIGHT']
        for deg in range(360):
            c=Controller(CFG)
            h={'Right':hand(rotation=math.radians(90-deg))}
            c.step(h,0)
            out,_=c.step(h,.2)
            index=0 if min(deg,360-deg)<=32.5 else round(deg/45)%8
            self.assertEqual(out,set(names[index].split()),deg)
            c=Controller(CFG)
            h={'Left':h['Right']}
            c.step(h,0)
            out,_=c.step(h,.2)
            index=4 if abs(deg-180)<=32.5 else round(deg/45)%8
            mapping=dict(RIGHT='D',LEFT='A',UP='W',DOWN='S')
            self.assertEqual(out,{mapping[k] for k in names[index].split()},deg)

    def test_outward_turns(self):
        for outer in (0,4):
            for sign in (-1,1):
                tracker=Direction()
                diag=(outer+sign)%8
                for offset,expected in [(45,diag),(33,diag),(32.5,outer),(35,outer),(38,diag)]:
                    a=math.radians(outer*45+sign*offset)
                    self.assertEqual(tracker.update((math.cos(a),math.sin(a)),8,1,10,outward=outer),expected)

    def test_preserve_held_key(self):
        recorder=Recorder()
        k=KeyState(recorder)
        for i,out in enumerate([{'UP'},{'UP','LEFT'},{'UP','LEFT'},{'LEFT'},set()]):
            k.apply(out,[],i*.04,.08)
        self.assertEqual(recorder.events,[('UP',True),('LEFT',True),('UP',False),('LEFT',False)])
