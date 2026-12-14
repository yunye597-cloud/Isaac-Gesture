"""Exercise the actual safety loop with fake OS APIs; never inject keys."""
import ctypes
import json
from pathlib import Path
import sys
import time
import unittest
from unittest.mock import patch

from controller.windows import INPUT, KEYBDINPUT, Backend, Safety, hotkey_key, hotkey_vk

CFG = json.loads((Path(__file__).resolve().parents[1]/'config.json').read_text())


class FakeUser:
    def __init__(self):
        self.hotkey = False
        self.registration = True
    def RegisterHotKey(self, *args):
        return self.registration
    def UnregisterHotKey(self, *args):
        pass
    def PeekMessageW(self, msg, *args):
        if self.hotkey:
            msg._obj.message = 0x0312
            msg._obj.wParam = 1
            self.hotkey = False
            return 1
        return 0


class FakeBackend:
    def __init__(self, dry_run):
        self.user = FakeUser()
        self.events = []
        self.focus = True
        self.modifiers=[]
        self.ime_native=False
    def send(self, key, down):
        self.events.append((key,down))
    def focused(self, allowed):
        return self.focus
    def modifiers_down(self, held):
        return [key for key in self.modifiers if key not in held]
    def input_state(self, allowed):
        return {'game':self.focus,'ime_native':self.ime_native}


@unittest.skipUnless(sys.platform == 'win32', 'Windows ABI and safety loop')
class SafetyTests(unittest.TestCase):
    def wait_for(self, predicate):
        until = time.perf_counter()+1
        while time.perf_counter() < until:
            if predicate():
                return
            time.sleep(.005)
        self.fail('Safety transition timed out')

    def setUp(self):
        self.patch = patch('controller.windows.Backend', FakeBackend)
        self.patch.start()
        self.addCleanup(self.patch.stop)
        cfg = dict(CFG, watchdog_seconds=.15)
        self.s = Safety(cfg, False)
        self.addCleanup(self.s.close)

    def arm(self):
        with self.s.lock:
            self.s.last_frame = time.perf_counter()
            self.s.backend.user.hotkey = True
        self.wait_for(lambda: self.s.snapshot()[0])
        self.s.submit({'W'},[],self.s.snapshot()[2],time.perf_counter())
        self.assertIn('W',self.s.snapshot()[3])

    def test_exit_animation_survives_following_frame(self):
        self.arm()
        with self.s.lock:
            def send(keys,mode):
                self.s.submit(set(),keys,self.s.epoch,time.perf_counter(),fun=mode)
            send(['KP1','KP2'],True)
            send(['KP8'],False)
            send([],False)
            self.assertEqual(self.s.keys.held,{'KP0','KP8'})
            self.assertFalse(self.s.keys.pending)

    def test_starts_paused(self):
        self.s.submit({'W'},['E'],0,time.perf_counter())
        self.assertFalse(self.s.backend.events)

    def test_physical_modifier_releases_and_requires_key_up(self):
        self.arm()
        self.s.backend.modifiers=['LALT']
        self.wait_for(lambda:not self.s.snapshot()[3])
        self.assertEqual(self.s.reason,'RELEASE_MODIFIERS')
        self.s.backend.modifiers=[]
        self.s.submit({'W'},[],self.s.snapshot()[2],time.perf_counter())
        self.assertFalse(self.s.snapshot()[3])

    def test_confirmed_native_ime_blocks_real_mode(self):
        self.arm()
        self.s.input_state={'ime_native':True}
        self.wait_for(lambda:not self.s.snapshot()[3])
        self.assertEqual(self.s.reason,'IME_CHINESE')

    def test_uncalibrated_or_ambiguous_tracking_releases(self):
        self.arm()
        self.s.submit({'W'},[],self.s.snapshot()[2],time.perf_counter(),tracking_ok=False)
        self.assertFalse(self.s.snapshot()[3])

    def test_safety_timer_releases_ctrl_before_next_pulse(self):
        self.arm()
        self.s.submit({'W'},['LCTRL','SPACE'],self.s.snapshot()[2],time.perf_counter())
        self.assertEqual(self.s.snapshot()[3],['LCTRL'])
        self.wait_for(lambda:'SPACE' in self.s.snapshot()[3])
        self.assertNotIn('LCTRL',self.s.snapshot()[3])

    def test_letter_hotkey_and_legacy_config(self):
        self.assertEqual(hotkey_vk(hotkey_key(CFG)), ord('P'))
        self.assertEqual(hotkey_vk(hotkey_key({'hotkey_function_key':'F9'})),0x78)
        with self.assertRaises(ValueError):
            hotkey_vk('INVALID')

    def test_button_enable_waits_for_game_focus(self):
        self.s.backend.focus = False
        self.s.toggle()
        self.s.submit({'W'},[],self.s.snapshot()[2],time.perf_counter())
        self.assertFalse(self.s.snapshot()[1])
        self.assertFalse(self.s.backend.events)
        self.s.backend.focus = True
        self.wait_for(lambda: self.s.snapshot()[0])
        self.s.submit({'W'},[],self.s.snapshot()[2],time.perf_counter())
        self.assertIn('W',self.s.snapshot()[3])
        self.s.toggle()
        self.assertTrue(self.s.snapshot()[1])
        self.assertFalse(self.s.snapshot()[3])

    def test_focus_loss_releases_without_frame(self):
        self.arm()
        self.s.backend.focus = False
        self.wait_for(lambda: not self.s.snapshot()[3])
        self.assertIn(('W',False),self.s.backend.events)

    def test_stalled_camera_releases(self):
        self.arm()
        self.wait_for(lambda: not self.s.snapshot()[3])
        self.assertFalse(self.s.snapshot()[0])

    def test_global_hotkey_releases_without_frame(self):
        self.arm()
        self.s.backend.user.hotkey = True
        self.wait_for(lambda: self.s.snapshot()[1])
        self.assertFalse(self.s.snapshot()[3])

    def test_stale_epoch_cannot_press(self):
        self.arm()
        epoch = self.s.snapshot()[2]
        self.s.submit({'D'},['E'],epoch-1,time.perf_counter())
        self.assertFalse(self.s.snapshot()[3])
        self.assertNotIn(('D',True),self.s.backend.events)

    def test_close_releases_all(self):
        self.arm()
        self.s.close()
        self.assertFalse(self.s.snapshot()[3])
        self.assertFalse(self.s.thread.is_alive())

    def test_dry_backend_never_calls_sendinput(self):
        backend = Backend.__new__(Backend)
        backend.dry_run = True
        # No user32 member: any attempt to use SendInput would fail.
        backend.send('W',True)
        backend.send('W',False)

    def test_windows_input_struct_size(self):
        self.assertEqual(ctypes.sizeof(INPUT), 40 if ctypes.sizeof(ctypes.c_void_p)==8 else 28)
        self.assertEqual(ctypes.sizeof(KEYBDINPUT), 24 if ctypes.sizeof(ctypes.c_void_p)==8 else 16)


if __name__ == '__main__':
    unittest.main()
