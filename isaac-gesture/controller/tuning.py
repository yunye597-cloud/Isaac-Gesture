"""Live sensitivity relative to the user's configured gesture thresholds."""
import json
import os
from pathlib import Path
import tempfile

DEFAULT_SENSITIVITY = {'move': 50, 'shoot': 50, 'peace': 50, 'heart': 50}


def sensitivity_values(cfg):
    stored=dict(cfg.get('sensitivity', {}))
    stored.pop('clap',None)  # Retired gesture has no corresponding heart calibration.
    values = {**DEFAULT_SENSITIVITY, **stored}
    if set(values) != set(DEFAULT_SENSITIVITY) or any(type(v) is not int or not 0 <= v <= 100 for v in values.values()):
        raise ValueError('sensitivity must contain move/shoot/peace/heart integers in [0, 100]')
    return values


def clamp(value, low, high):
    return max(low, min(high, value))



def gesture_profile(cfg, side, defaults):
    values = sensitivity_values(cfg)
    point = (values['move' if side == 'Left' else 'shoot']-50)/50
    peace = (values['peace']-50)/50
    g = {**defaults, **cfg.get('gesture_thresholds', {})}
    g['point_min_reach'] = clamp(g['point_min_reach']-.12*point, .50, .98)
    g['point_min_pip_angle'] = clamp(g['point_min_pip_angle']-20*point, 90, 175)
    g['point_other_max_reach'] = clamp(g['point_other_max_reach']+.06*point, .50, .96)
    g['peace_min_reach'] = clamp(g['peace_min_reach']-.05*peace, .82, .99)
    g['peace_min_joint_angle'] = clamp(g['peace_min_joint_angle']-10*peace, 140, 175)
    g['peace_folded_max_reach'] = clamp(g['peace_folded_max_reach']+.10*peace, .35, .78)
    g['peace_min_spread_degrees'] = clamp(g['peace_min_spread_degrees']-5*peace, 8, 40)
    g['peace_min_tip_gap_palm_ratio'] = clamp(g['peace_min_tip_gap_palm_ratio']-.10*peace, .25, .80)
    delays = cfg.get('gesture_confirm_by_name', {})
    fallback = cfg['gesture_confirm_seconds']
    point_delay = clamp(delays.get('point',fallback)*(1-.5*point), .02, 1)
    peace_delay = clamp(delays.get('peace',fallback)*(1-.45*peace-min(.20,max(0,peace)*.75)), .10, 2)
    return g, {'point':point_delay, 'peace':peace_delay}


def save_sensitivity(path, values, swap=None, thumb=None):
    """Merge sliders and optional mirror correction into the current file; atomically replace on success."""
    values = sensitivity_values({'sensitivity':values})
    path = Path(path)
    data = json.loads(path.read_text(encoding='utf-8-sig'))
    data['sensitivity'] = values
    if thumb is not None: data['thumb_release']=thumb
    if swap is not None: data['swap_handedness']=swap
    temp = None
    try:
        with tempfile.NamedTemporaryFile(mode='w', encoding='utf-8', dir=path.parent,
                                         prefix=path.name+'.', suffix='.tmp', delete=False) as f:
            temp = Path(f.name)
            json.dump(data,f,ensure_ascii=False,indent=2)
            f.write('\n')
        os.replace(temp,path)
    finally:
        if temp is not None and temp.exists():
            temp.unlink()
