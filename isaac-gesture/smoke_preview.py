"""Whole preview/inference-result/role/core/safety pipeline; fake camera and OS only."""
from pathlib import Path
import sys,time
from types import SimpleNamespace
from unittest.mock import patch
root=Path(__file__).resolve().parent
sys.path[:0]=[str(root/'.deps'),str(root),str(root/'tests')]
import cv2,numpy as np,mediapipe as mp
from controller.app import main
from test_safety import FakeBackend
from test_core import hand
from test_v2 import heart_hands
from test_visibility import tee
import json
swapped=json.loads((root/'config.json').read_text(encoding='utf8'))['swap_handedness']
backends=[]
class Backend(FakeBackend):
    def __init__(self,dry):
        super().__init__(dry); backends.append(self)
class Camera:
    def set(self,*args):pass
    def isOpened(self):return True
    def read(self):
        time.sleep(.035)
        return True,np.zeros((480,640,3),dtype=np.uint8)
    def release(self):pass
class Detector:
    def __init__(self):self.n=0
    def __enter__(self):return self
    def __exit__(self,*args):pass
    def detect_for_video(self,*args):
        self.n+=1
        if self.n<20: poses=[hand(offset=-150)]
        elif self.n<30:poses=[]
        elif self.n<50:poses=[hand(offset=150)]
        elif self.n<70:poses=[hand(offset=-150),hand(offset=150)]
        elif self.n<100:poses=tee()
        elif self.n<165:poses=[]
        elif self.n<190:poses=[hand(offset=-150),hand(offset=150)]
        elif self.n<220:poses=tee()
        elif self.n<230:poses=[]
        elif self.n<243:
            p=hand(offset=-150)
            p[17:]=hand('open',offset=-150)[17:]
            poses=[p]
        else:poses=list(heart_hands().values())
        hands=[[SimpleNamespace(x=(x+320)/640,y=(y+260)/480,z=z/640) for x,y,z in p] for p in poses]
        # Simulate mirrored handedness for acquisition.
        return SimpleNamespace(hand_landmarks=hands,handedness=[[SimpleNamespace(category_name='Right' if (h[0].x<.5)==swapped else 'Left',score=.99)] for h in hands])
mouse={};n=0; oldmouse=cv2.setMouseCallback;oldwait=cv2.waitKey
registrations=[]
def register(window,callback):
    registrations.append(window)
    mouse['callback']=callback;oldmouse(window,callback)
def wait(delay):
    global n
    n+=1
    if n==2:cv2.resizeWindow(registrations[-1],720,420)
    if n in (6,10):
        _,_,w,h=cv2.getWindowImageRect(registrations[-1])
        scale=min(w/980,h/660)
        def click(event,x,y):
            mouse['callback'](event,round(w/2+(x-490)*scale),round(h/2+(y-330)*scale),0,None)
        if n==6:
            click(cv2.EVENT_LBUTTONDOWN,810,75)
            click(cv2.EVENT_LBUTTONUP,810,75)
        else:
            assert backends
    return oldwait(delay)
with patch('controller.windows.Backend',Backend),patch.object(cv2,'VideoCapture',return_value=Camera()),patch.object(mp.tasks.vision.HandLandmarker,'create_from_options',return_value=Detector()),patch.object(cv2,'setMouseCallback',side_effect=register),patch.object(cv2,'waitKey',side_effect=wait),patch.object(sys,'argv',['run.py','--live','--max-frames','265']):
    main()
assert len(registrations)==2,registrations
events=backends[0].events
for key in ('W','UP','SPACE'):
    assert (key,True) in events,(key,events)
assert sum(e==('SPACE',True) for e in events)==1,events
assert sum(e==('W',True) for e in events)>=2,events
assert sum(e==('UP',True) for e in events)>=2,events
active=set()
for key,down in events:
    if down:active.add(key)
    else:active.discard(key)
assert not active,active
print('PASS: automatic roles -> W/UP -> both hands absent >2s -> automatic W/UP recovery -> left pinky Space then heart -> clean exit; NO REAL INPUT')
