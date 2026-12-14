"""Single latest-frame slot. Never let inference queue old camera frames."""
import threading
import time


class LatestCamera:
    def __init__(self,cfg,cv2):
        self.cfg,self.cv2=cfg,cv2
        self.condition=threading.Condition()
        self.stop=threading.Event()
        self.ready=threading.Event()
        self.packet=None
        self.sequence=0
        self.error=None
        self.capture_fps=0
        self.thread=threading.Thread(target=self._run,daemon=True,name='latest-camera')
        self.thread.start()
        if not self.ready.wait(5):
            self.close(); raise RuntimeError('Camera startup timed out')
        if self.error: raise RuntimeError(self.error)

    def _run(self):
        cap=None
        try:
            cap=self.cv2.VideoCapture(self.cfg['camera_index'],self.cv2.CAP_DSHOW)
            if not cap.isOpened(): raise RuntimeError('Cannot open camera')
            cap.set(self.cv2.CAP_PROP_FRAME_WIDTH,self.cfg['camera_width'])
            cap.set(self.cv2.CAP_PROP_FRAME_HEIGHT,self.cfg['camera_height'])
            cap.set(self.cv2.CAP_PROP_FPS,self.cfg.get('camera_fps',60))
            cap.set(self.cv2.CAP_PROP_BUFFERSIZE,1)
            self.ready.set()
            last=time.perf_counter()
            while not self.stop.is_set():
                ok,frame=cap.read()
                now=time.perf_counter()
                if not ok: raise RuntimeError('Camera frame read failed')
                self.capture_fps=.9*self.capture_fps+.1/max(now-last,1e-6)
                last=now
                with self.condition:
                    self.sequence+=1
                    self.packet=(self.sequence,now,frame)
                    self.condition.notify_all()
        except Exception as exc:
            self.error=str(exc)
            self.ready.set()
            with self.condition: self.condition.notify_all()
        finally:
            if cap is not None: cap.release()

    def read(self,previous=0,timeout=.03):
        with self.condition:
            self.condition.wait_for(lambda:self.error or (self.packet and self.packet[0]>previous),timeout)
            if self.error: raise RuntimeError(self.error)
            if self.packet and self.packet[0]>previous: return self.packet
            return None

    def close(self):
        self.stop.set()
        self.thread.join(timeout=1)
