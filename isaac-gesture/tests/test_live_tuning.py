import copy
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from controller.core import Controller, GESTURE_DEFAULTS
from controller.tuning import gesture_profile, sensitivity_values, save_sensitivity
from test_core import CFG, hand


class LiveTuningTests(unittest.TestCase):
    def test_midpoint_preserves_previous_thresholds(self):
        g, d = gesture_profile(CFG,'Left',GESTURE_DEFAULTS)
        self.assertEqual(g,{**GESTURE_DEFAULTS,**CFG['gesture_thresholds']})
        self.assertEqual(d,{'point':.06,'peace':.35})

    def test_move_shoot_are_independent(self):
        cfg=copy.deepcopy(CFG)
        before=gesture_profile(cfg,'Right',GESTURE_DEFAULTS)
        cfg['sensitivity']['move']=100
        self.assertEqual(gesture_profile(cfg,'Right',GESTURE_DEFAULTS),before)
        self.assertLess(gesture_profile(cfg,'Left',GESTURE_DEFAULTS)[0]['point_min_reach'],before[0]['point_min_reach'])

    def test_changes_apply_to_existing_controller_next_frame(self):
        cfg=copy.deepcopy(CFG)
        cfg['sensitivity']={'move':0,'shoot':0,'peace':50}
        c=Controller(cfg)
        hands={'Left':hand(offset=-300),'Right':hand(offset=300)}
        c.step(hands,0)
        self.assertEqual(c.step(hands,.07)[0],set())
        cfg['sensitivity']['move']=100
        c.reset_tracking()
        c.step(hands,.08)
        self.assertEqual(c.step(hands,.12)[0],{'W'})

    def test_peace_slider_changes_both_hands_only(self):
        cfg=copy.deepcopy(CFG)
        cfg['sensitivity']['peace']=0
        strict=gesture_profile(cfg,'Left',GESTURE_DEFAULTS)
        cfg['sensitivity']['peace']=100
        easy=gesture_profile(cfg,'Right',GESTURE_DEFAULTS)
        self.assertGreater(strict[0]['peace_min_spread_degrees'],easy[0]['peace_min_spread_degrees'])
        self.assertGreater(strict[1]['peace'],easy[1]['peace'])
        self.assertEqual(strict[0]['point_min_reach'],easy[0]['point_min_reach'])

    def test_tuning_does_not_rearm_held_one_shot(self):
        cfg=copy.deepcopy(CFG)
        c=Controller(cfg)
        h={'Left':hand('peace')}
        c.step(h,0)
        self.assertEqual(c.step(h,.4)[1],['E'])
        cfg['sensitivity']['peace']=100
        c.reset_tracking()
        c.step(h,1)
        self.assertEqual(c.step(h,1.4)[1],[])

    def test_save_reload_preserves_other_file_settings(self):
        with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as tmp:
            p=Path(tmp)/'config.json'
            data=copy.deepcopy(CFG)
            data['camera_index']=7
            p.write_text(json.dumps(data),encoding='utf-8')
            save_sensitivity(p,{'move':70,'shoot':80,'peace':25})
            loaded=json.loads(p.read_text())
            self.assertEqual(loaded['camera_index'],7)
            self.assertEqual(sensitivity_values(loaded),{'move':70,'shoot':80,'peace':25,'heart':50})

    def test_failed_replace_keeps_original_config(self):
        with tempfile.TemporaryDirectory(dir=Path(__file__).parent) as tmp:
            p=Path(tmp)/'config.json'
            original=json.dumps(CFG)
            p.write_text(original)
            with patch('controller.tuning.os.replace',side_effect=PermissionError('locked')):
                with self.assertRaises(PermissionError):
                    save_sensitivity(p,{'move':70,'shoot':80,'peace':25})
            self.assertEqual(p.read_text(),original)
            self.assertEqual(list(Path(tmp).glob('*.tmp')),[])

    def test_invalid_slider_values_rejected(self):
        for value in (-1,101,True,2.5,'50'):
            with self.assertRaises(ValueError):
                sensitivity_values({'sensitivity':{'move':value}})


if __name__=='__main__':
    unittest.main()
