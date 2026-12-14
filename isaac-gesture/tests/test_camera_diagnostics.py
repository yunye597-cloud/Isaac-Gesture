import json
from pathlib import Path
import tempfile
import threading
import time
import unittest
from controller.camera import LatestCamera
from controller.diagnostics import Diagnostics


class FakeCV:
    CAP_DSHOW=0
    CAP_PROP_FRAME_WIDTH=1; CAP_PROP_FRAME_HEIGHT=2; CAP_PROP_FPS=3; CAP_PROP_BUFFERSIZE=4
    def __init__(self): self.cap=self.Cap()
    def VideoCapture(self,*args): return self.cap
    class Cap:
        def __init__(self): self.n=0; self.released=False; self.reads=threading.Event()
        def isOpened(self): return True
        def set(self,*args): pass
        def read(self):
            time.sleep(.004); self.n+=1
            if self.n>=8: self.reads.set()
            return True,self.n
        def release(self): self.released=True


class CameraDiagnosticsTests(unittest.TestCase):
    def test_capture_skips_old_frames_and_closes(self):
        cv=FakeCV()
        cam=LatestCamera({'camera_index':0,'camera_width':640,'camera_height':480},cv)
        try:
            first=cam.read(timeout=1)
            self.assertTrue(cv.cap.reads.wait(1))
            latest=cam.read(first[0])
            self.assertGreater(latest[0],first[0]+1)
            self.assertEqual(latest[0],latest[2])
        finally: cam.close()
        self.assertTrue(cv.cap.released)
        self.assertFalse(cam.thread.is_alive())

    def test_diagnostic_file_records_events_without_frames(self):
        with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as tmp:
            path=Path(tmp)/'events.jsonl'
            log=Diagnostics(path)
            log.emit('key',key='W',down=True,dry_run=True)
            log.emit('input_state',layout='0x409',ime_native=False)
            log.close()
            rows=[json.loads(x) for x in path.read_text(encoding='utf-8').splitlines()]
            self.assertEqual([x['event'] for x in rows],['key','input_state'])
            self.assertNotIn('frame',rows[0])
