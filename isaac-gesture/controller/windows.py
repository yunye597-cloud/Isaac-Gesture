"""Windows scan-code input and independently pumped global hotkey/safety gate."""
import ctypes as C
from ctypes import wintypes as W
import os
import threading
import time
from .core import KeyState

SCAN = {'W':0x11, 'A':0x1e, 'S':0x1f, 'D':0x20, 'Q':0x10, 'E':0x12,
        'SPACE':0x39, 'LCTRL':0x1d, 'UP':0x48, 'DOWN':0x50, 'LEFT':0x4b, 'RIGHT':0x4d}
SCAN.update({'R':0x13,'T':0x14,'Y':0x15,'U':0x16,'I':0x17,'O':0x18,'P':0x19,
             'F':0x21,'G':0x22,'H':0x23,'J':0x24,'K':0x25,'L':0x26,
             'Z':0x2c,'X':0x2d,'C':0x2e,'V':0x2f,'B':0x30,'N':0x31,'M':0x32})
SCAN.update({'KP0':0x52,'KP1':0x4f,'KP2':0x50,'KP3':0x51,'KP4':0x4b,'KP5':0x4c,'KP6':0x4d,'KP7':0x47,'KP8':0x48,'KP9':0x49,'KPD':0x53,'KPA':0x4e})
EXTENDED = {'UP', 'DOWN', 'LEFT', 'RIGHT'}


def hotkey_key(cfg):
    return cfg.get('hotkey_key', cfg.get('hotkey_function_key', 'P')).upper()


def hotkey_vk(key):
    if len(key) == 1 and 'A' <= key <= 'Z':
        return ord(key)
    if key in ('F5','F6','F7','F8','F9','F10','F11'):
        return 0x6f+int(key[1:])
    raise ValueError('hotkey_key must be A-Z or F5-F11')


class KEYBDINPUT(C.Structure):
    _fields_ = [('wVk', W.WORD), ('wScan', W.WORD), ('dwFlags', W.DWORD),
                ('time', W.DWORD), ('dwExtraInfo', C.c_size_t)]


class MOUSEINPUT(C.Structure):
    _fields_ = [('dx', W.LONG), ('dy', W.LONG), ('mouseData', W.DWORD),
                ('dwFlags', W.DWORD), ('time', W.DWORD), ('dwExtraInfo', C.c_size_t)]


class INPUTUNION(C.Union):
    _fields_ = [('ki', KEYBDINPUT), ('mi', MOUSEINPUT)]


class INPUT(C.Structure):
    _fields_ = [('type', W.DWORD), ('u', INPUTUNION)]


def api():
    user = C.WinDLL('user32', use_last_error=True)
    kernel = C.WinDLL('kernel32', use_last_error=True)
    user.SendInput.argtypes = [W.UINT, C.POINTER(INPUT), C.c_int]
    user.SendInput.restype = W.UINT
    user.GetForegroundWindow.restype = W.HWND
    user.GetWindowThreadProcessId.argtypes = [W.HWND, C.POINTER(W.DWORD)]
    kernel.OpenProcess.argtypes = [W.DWORD, W.BOOL, W.DWORD]
    kernel.OpenProcess.restype = W.HANDLE
    kernel.QueryFullProcessImageNameW.argtypes = [W.HANDLE, W.DWORD, W.LPWSTR, C.POINTER(W.DWORD)]
    kernel.CloseHandle.argtypes = [W.HANDLE]
    user.RegisterHotKey.argtypes = [W.HWND, C.c_int, W.UINT, W.UINT]
    user.UnregisterHotKey.argtypes = [W.HWND, C.c_int]
    user.PeekMessageW.argtypes = [C.POINTER(W.MSG), W.HWND, W.UINT, W.UINT, W.UINT]
    user.GetAsyncKeyState.argtypes=[C.c_int]
    user.GetAsyncKeyState.restype=C.c_short
    user.GetKeyboardLayout.argtypes=[W.DWORD]
    user.GetKeyboardLayout.restype=W.HANDLE
    user.SendMessageTimeoutW.argtypes=[W.HWND,W.UINT,W.WPARAM,W.LPARAM,W.UINT,W.UINT,C.POINTER(C.c_size_t)]
    user.SendMessageTimeoutW.restype=C.c_ssize_t
    return user, kernel


class Backend:
    def __init__(self, dry_run):
        self.dry_run = dry_run
        self.user, self.kernel = api()
        self.diagnostics=None

    def send(self, key, down):
        if self.dry_run:
            if getattr(self,'diagnostics',None): self.diagnostics.emit('key',key=key,down=down,dry_run=True)
            return
        flags = 0x0008 | (0 if down else 0x0002) | (1 if key in EXTENDED else 0)
        event = INPUT(type=1, u=INPUTUNION(ki=KEYBDINPUT(0, SCAN[key], flags, 0, 0)))
        if self.user.SendInput(1, C.byref(event), C.sizeof(INPUT)) != 1:
            raise OSError(C.get_last_error(), 'SendInput failed (check game privilege level)')
        if self.diagnostics: self.diagnostics.emit('key',key=key,down=down,dry_run=False)

    def modifiers_down(self,held):
        codes={'LSHIFT':0xa0,'RSHIFT':0xa1,'LCTRL':0xa2,'RCTRL':0xa3,
               'LALT':0xa4,'RALT':0xa5,'LWIN':0x5b,'RWIN':0x5c}
        # Own Ctrl pulse must not block its own release/expiry.
        return [name for name,vk in codes.items() if name not in held and self.user.GetAsyncKeyState(vk)&0x8000]

    def input_state(self,allowed):
        # Read-only; never changes keyboard layout or IME state. Run outside input thread.
        hwnd=self.user.GetForegroundWindow()
        if not self.focused(allowed) or hwnd!=self.user.GetForegroundWindow(): return {'game':False}
        thread=self.user.GetWindowThreadProcessId(hwnd,None)
        layout=self.user.GetKeyboardLayout(thread)
        state={'game':True,'hwnd':hwnd,'layout':hex(layout or 0),'ime_open':None,'ime_native':None}
        imm=C.WinDLL('imm32',use_last_error=True)
        imm.ImmGetDefaultIMEWnd.argtypes=[W.HWND]
        imm.ImmGetDefaultIMEWnd.restype=W.HWND
        ime=imm.ImmGetDefaultIMEWnd(hwnd)
        if ime:
            state['ime']=ime
            def query(command):
                result=C.c_size_t()
                ok=self.user.SendMessageTimeoutW(ime,0x283,command,0,0x2|0x1,20,C.byref(result))
                return result.value if ok else None
            opened=query(5)  # IMC_GETOPENSTATUS
            conversion=query(1)  # IMC_GETCONVERSIONMODE; unsupported TSF returns unknown/zero.
            state['ime_open']=None if opened is None else bool(opened)
            state['conversion']=conversion
            if opened==0: state['ime_native']=False
            if opened is not None and conversion is not None:
                state['ime_native']=bool(opened and conversion&1)
        return state

    def request_english(self,state,allowed,attempt):
        hwnd=state['hwnd']
        if self.dry_run or not self.focused(allowed) or hwnd!=self.user.GetForegroundWindow():
            return False
        if self.user.GetKeyboardLayout(self.user.GetWindowThreadProcessId(hwnd,None))!=int(state['layout'],16):
            return False
        # Preserve other conversion flags. Fall back to closing IME for this window.
        cmd,value=(2,state['conversion'] & ~1) if attempt==1 else (6,0)
        result=C.c_size_t()
        return bool(self.user.SendMessageTimeoutW(state['ime'],0x283,cmd,value,3,20,C.byref(result)))

    def focused(self, allowed):
        pid = W.DWORD()
        hwnd = self.user.GetForegroundWindow()
        if not hwnd:
            return False
        self.user.GetWindowThreadProcessId(hwnd, C.byref(pid))
        process = self.kernel.OpenProcess(0x1000, False, pid.value)
        if not process:
            return False
        try:
            size = W.DWORD(32768)
            name = C.create_unicode_buffer(size.value)
            return bool(self.kernel.QueryFullProcessImageNameW(process, 0, name, C.byref(size))) and os.path.basename(name.value).lower() in allowed
        finally:
            self.kernel.CloseHandle(process)


class Safety:
    def __init__(self, cfg, dry_run, diagnostics=None):
        self.cfg, self.dry_run = cfg, dry_run
        self.backend = Backend(dry_run)
        self.diagnostics=diagnostics
        self.backend.diagnostics=diagnostics
        self.was_fun=False
        self.keys = KeyState(self.backend, cfg['keys']['shoot'].values(),
                             cfg.get('shoot_overlap_seconds',.020))
        self.lock = threading.RLock()
        self.stop = threading.Event()
        self.preview_toggle=threading.Event()
        self.preview_hotkey=False
        self.ready = threading.Event()
        self.paused = True
        self.allowed = False
        self.last_frame = 0
        self.epoch = 0
        self.error = None
        self.reason='PAUSED'
        self.tracking_ready=True
        self.input_state={}
        self.modifier_clear_at=0
        self.last_modifiers=[]
        self.attempts=0
        self.retry_at=0
        self.monitor=threading.Thread(target=self.monitor_input,daemon=True,name='input-state-monitor')
        self.monitor.start()
        self.thread = threading.Thread(target=self.run, name='input-safety', daemon=True)
        self.thread.start()
        if not self.ready.wait(3):
            self.close()
            raise RuntimeError('Safety thread startup timed out')
        if self.error:
            self.close()
            raise RuntimeError(self.error)

    def repair_input(self,state,now):
        with self.lock:
            if self.dry_run or self.paused or not self.tracking_ready or not state.get('game') or state.get('ime_native') is False:
                self.attempts=0
                return
            if not (self.cfg.get('auto_english_ime',True) and self.cfg.get('block_chinese_ime',True)
                    and state.get('ime_native') and state.get('ime') and self.attempts<3
                    and now>=self.retry_at and not self.last_modifiers and not self.stop.is_set()
                    and now-self.last_frame<self.cfg['watchdog_seconds']):
                return
            self.keys.release()
            if self.allowed: self.epoch+=1
            self.allowed=False
            self.attempts+=1
            self.retry_at=now+.5
            sent=self.backend.request_english(state,self.cfg['game_executables'],self.attempts)
            if self.diagnostics: self.diagnostics.emit('ime_request',attempt=self.attempts,sent=sent)

    def remember_mode(self,state,now):
        identity=(state.get('hwnd'),state.get('layout'),state.get('ime'))
        if not state.get('game') or state.get('ime_native') is True:
            self.english=None
        elif state.get('ime_native') is False:
            self.english=(identity,now)
        elif self.english and self.english[0]==identity and identity[0]:
            state['english_until']=self.english[1]+self.cfg.get('ime_grace_seconds',.55)
        else:
            self.english=None

    def monitor_input(self):
        self.english=None
        previous=None
        while not self.stop.is_set():
            try:
                state=self.backend.input_state(self.cfg['game_executables']) if hasattr(self.backend,'input_state') else {}
                self.remember_mode(state,time.perf_counter())
                self.input_state=state
                if state!=previous and self.diagnostics:
                    self.diagnostics.emit('input_state',**state)
                previous=state
                self.repair_input(state,time.perf_counter())
            except Exception as exc:
                self.english=None
                self.input_state={'probe_error':str(exc)}
            self.stop.wait(.1)

    def gate_reason(self):
        now=time.perf_counter()
        if self.paused: return 'PAUSED'
        if not self.tracking_ready: return 'CALIBRATE_HANDS'
        modifiers=self.backend.modifiers_down(self.keys.held) if hasattr(self.backend,'modifiers_down') else []
        if modifiers!=self.last_modifiers:
            if self.diagnostics: self.diagnostics.emit('modifiers',keys=modifiers)
            self.last_modifiers=modifiers
        if modifiers:
            self.modifier_clear_at=now+self.cfg.get('modifier_release_seconds',.08)
            return 'RELEASE_MODIFIERS'
        if now<self.modifier_clear_at: return 'RELEASE_MODIFIERS'
        if now-self.last_frame>=self.cfg['watchdog_seconds']: return 'WAIT_FRAME'
        if not self.dry_run and not self.backend.focused(self.cfg['game_executables']): return 'WAIT_GAME'
        if not self.dry_run and self.cfg.get('block_chinese_ime',True):
            state=self.input_state
            if state.get('ime_native') is True:
                return 'IME_REPAIR' if 0<self.attempts<3 else 'IME_CHINESE'
            if hasattr(self.backend,'request_english'):
                if state.get('hwnd')!=self.backend.user.GetForegroundWindow() or not state.get('game'):
                    return 'IME_UNKNOWN'
                layout=int(state['layout'],16)
                if not layout or (layout & 1023 == 4 and state.get('ime_native') is None
                                  and now>=state.get('english_until',0)):
                    return 'IME_UNKNOWN'
        return 'READY'

    def run(self):
        registered = False
        try:
            # Ctrl+Alt+key, MOD_NOREPEAT. Fail closed if registration fails.
            key = hotkey_key(self.cfg)
            registered = bool(self.backend.user.RegisterHotKey(None, 1, 0x4003, hotkey_vk(key)))
            if not registered:
                raise RuntimeError(f'Cannot register Ctrl+Alt+{key}; WinError {C.get_last_error()}. Change hotkey_key in config.json (1409 means already in use).')
            self.preview_hotkey=bool(self.backend.user.RegisterHotKey(None,2,0x4003,ord('H')))
            self.ready.set()
            msg = W.MSG()
            while not self.stop.is_set():
                with self.lock:
                    while self.backend.user.PeekMessageW(C.byref(msg), None, 0, 0, 1):
                        if msg.message == 0x0312 and msg.wParam == 1:
                            self.toggle()
                        elif msg.message==0x0312 and msg.wParam==2:
                            self.preview_toggle.set()
                    reason=self.gate_reason()
                    if reason!=self.reason and self.diagnostics: self.diagnostics.emit('gate',reason=reason)
                    self.reason=reason
                    allowed = reason=='READY'
                    if self.allowed != allowed:
                        self.epoch += 1
                    self.allowed = allowed
                    if not allowed:
                        self.keys.release()
                    else:
                        self.keys.apply(self.keys.desired,[],time.perf_counter(),self.keys.duration)
                self.stop.wait(0.01)
        except BaseException as exc:
            self.error = str(exc)
            self.paused = True
            self.allowed = False
        finally:
            self.ready.set()
            with self.lock:
                try:
                    self.keys.release()
                except Exception as exc:
                    self.error = str(exc)
            if self.preview_hotkey:
                self.backend.user.UnregisterHotKey(None,2)
            if registered:
                self.backend.user.UnregisterHotKey(None, 1)

    def toggle(self):
        """Shared by the global hotkey and preview button; never inject on enable."""
        with self.lock:
            if self.error or self.stop.is_set():
                return
            self.paused = not self.paused
            self.allowed = False
            self.epoch += 1
            if self.diagnostics: self.diagnostics.emit('toggle',paused=self.paused)
            try:
                self.keys.release()
            except Exception as exc:
                self.error = str(exc)
                self.paused = True

    def pause(self):
        with self.lock:
            self.paused=True
            self.allowed=False
            self.epoch+=1
            self.keys.release()

    def submit(self, desired, pulses, epoch, captured_at, tracking_ok=True, fun=False):
        with self.lock:
            if self.error:
                raise RuntimeError(self.error)
            self.last_frame = captured_at
            self.tracking_ready=tracking_ok
            # Recheck focus at the point of injection, not just in the watchdog.
            if self.allowed and self.gate_reason()=='READY' and epoch == self.epoch:
                # Clear old mode actions once, before queuing the exit animation.
                if self.was_fun and not fun:
                    self.keys.pending=[item for item in self.keys.pending if not item[0].startswith('KP')]
                    for key in list(self.keys.pulses):
                        if key.startswith('KP'):
                            del self.keys.pulses[key]
                self.was_fun=fun
                self.keys.apply(desired, pulses, time.perf_counter(), self.cfg['pulse_seconds'])
            else:
                self.keys.release()

    def snapshot(self):
        with self.lock:
            return self.allowed, self.paused, self.epoch, sorted(self.keys.held)

    def close(self):
        self.stop.set()
        self.thread.join(timeout=2)
        self.monitor.join(timeout=1)
        with self.lock:
            self.keys.release()


def watcher_stopped(pid):
    kernel=C.WinDLL('kernel32',use_last_error=True)
    kernel.OpenProcess.argtypes=[W.DWORD,W.BOOL,W.DWORD]
    kernel.OpenProcess.restype=W.HANDLE
    kernel.OpenEventW.argtypes=[W.DWORD,W.BOOL,W.LPCWSTR]
    kernel.OpenEventW.restype=W.HANDLE
    kernel.WaitForSingleObject.argtypes=[W.HANDLE,W.DWORD]
    kernel.CloseHandle.argtypes=[W.HANDLE]
    sync=0x100000
    for handle in (lambda:kernel.OpenProcess(sync,False,pid),
                   lambda:kernel.OpenEventW(sync,False,r'Local\IsaacGestureStop')):
        h=handle()
        if not h: return True
        try:
            if kernel.WaitForSingleObject(h,0)!=258: return True
        finally:
            kernel.CloseHandle(h)
    return False
