"""Local bounded asynchronous log: own simulated keys and input state, no typed text."""
from datetime import datetime,timezone
import json
import logging
from logging.handlers import RotatingFileHandler
import queue
import threading
import time


class Diagnostics:
    def __init__(self,path):
        self.queue=queue.Queue(maxsize=2048)
        self.peace_starts={}
        self.dropped=0
        self.error=None
        self.path=path
        self.stop=threading.Event()
        self.thread=threading.Thread(target=self._run,daemon=True,name='diagnostics-writer')
        self.thread.start()

    def emit(self,event,**fields):
        row={'time':datetime.now(timezone.utc).isoformat(),'monotonic':time.perf_counter(),'event':event,**fields}
        if event=='peace_trigger':
            self.peace_starts[fields['key']]=fields['started']
        elif event=='key' and fields.get('down'):
            start=self.peace_starts.pop(fields['key'],None)
            if start is not None:
                row['peace_to_key_ms']=round((row['monotonic']-start)*1000,1)
        try: self.queue.put_nowait(row)
        except queue.Full: self.dropped+=1

    def _run(self):
        handler=None
        try:
            self.path.parent.mkdir(exist_ok=True,parents=True)
            handler=RotatingFileHandler(self.path,maxBytes=2_000_000,backupCount=2,encoding='utf-8')
            while not self.stop.is_set() or not self.queue.empty():
                try: row=self.queue.get(timeout=.1)
                except queue.Empty: continue
                handler.emit(logging.LogRecord('controller',logging.INFO,'',0,json.dumps(row,ensure_ascii=False),(),None))
        except Exception as exc:
            self.error=str(exc)
        finally:
            if handler: handler.close()

    def close(self):
        self.stop.set()
        self.thread.join(timeout=2)
