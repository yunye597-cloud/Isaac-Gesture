import argparse
import json
import math
from pathlib import Path
import sys
import time
from .core import Controller, GESTURE_DEFAULTS, control_side
from .tuning import sensitivity_values, save_sensitivity
from .panel import SliderPanel
from .tracking import Roles
from .camera import LatestCamera
from .visibility import PreviewToggle
from .diagnostics import Diagnostics

ROOT = Path(__file__).resolve().parents[1]
CONNECTIONS = [(0,1),(1,2),(2,3),(3,4),(0,5),(5,6),(6,7),(7,8),(5,9),(9,10),(10,11),(11,12),(9,13),(13,14),(14,15),(15,16),(13,17),(0,17),(17,18),(18,19),(19,20)]


def load_config(path):
    from .windows import SCAN, hotkey_key, hotkey_vk
    cfg = json.loads(Path(path).read_text(encoding='utf-8-sig'))
    cfg['sensitivity'] = sensitivity_values(cfg)
    hotkey_vk(hotkey_key(cfg))
    for name, value in cfg.get('gesture_confirm_by_name', {}).items():
        if name not in ('point','peace','open') or not isinstance(value,(int,float)) or not math.isfinite(value) or not 0 < value <= 2:
            raise ValueError('Invalid gesture_confirm_by_name')
    for name, value in cfg.get('gesture_thresholds', {}).items():
        if name not in GESTURE_DEFAULTS or not isinstance(value,(int,float)) or not math.isfinite(value):
            raise ValueError('Invalid gesture_thresholds')
        maximum = 180 if 'angle' in name or 'degrees' in name else 2 if 'gap' in name else 1
        if not 0 < value <= maximum:
            raise ValueError('Invalid gesture threshold: '+name)
    names = []
    for action in ('move', 'shoot'):
        names += [cfg['keys'][action][d] for d in ('up','down','left','right')]
    names += [cfg['keys'][k] for k in ('active','card','bomb','switch')]
    if any(k not in SCAN or k.startswith('KP') for k in names):
        raise ValueError('Supported keys: '+', '.join(SCAN))
    if len(names) != len(set(names)):
        raise ValueError('Key mappings must be unique to avoid pulse/held conflicts')
    for k in ('gesture_confirm_seconds','gesture_exit_seconds','trigger_cooldown_seconds','pulse_seconds','watchdog_seconds'):
        if not isinstance(cfg[k], (int,float)) or not math.isfinite(cfg[k]) or cfg[k] <= 0:
            raise ValueError(k+' must be finite and > 0')
    if not 0 < cfg['direction']['alpha'] <= 1 or not 0 <= cfg['direction']['hysteresis_degrees'] < 22.5:
        raise ValueError('Invalid direction parameters')
    for name, default, maximum in [('shoot_overlap_seconds',.020,.06),('ime_grace_seconds',.55,1),('uncertain_hold_seconds',.1,.1),('lost_hold_seconds',.04,.1),
                                  ('role_recent_seconds',.35,2),('role_reacquire_seconds',.12,1),
                                  ('modifier_release_seconds',.08,.5)]:
        cfg.setdefault(name,default)
        if not isinstance(cfg[name],(int,float)) or not math.isfinite(cfg[name]) or not 0<cfg[name]<=maximum:
            raise ValueError('Invalid '+name)
    if not 0 <= cfg['handedness_confidence'] <= 1:
        raise ValueError('Invalid handedness confidence')
    if not isinstance(cfg['camera_index'], int) or cfg['camera_index'] < 0:
        raise ValueError('Invalid camera index')
    if any(not isinstance(cfg[k], int) or cfg[k] < 160 for k in ('camera_width','camera_height')):
        raise ValueError('Invalid camera dimensions')
    if not isinstance(cfg.setdefault('thumb_release',True),bool):
        raise ValueError('thumb_release must be boolean')
    if not isinstance(cfg['swap_handedness'], bool):
        raise ValueError('swap_handedness must be a boolean')
    if not cfg['game_executables'] or any(not isinstance(x, str) or not x.lower().endswith('.exe') for x in cfg['game_executables']):
        raise ValueError('game_executables must contain exe file names')
    cfg['game_executables'] = [x.lower() for x in cfg['game_executables']]
    return cfg


def main():
    parser = argparse.ArgumentParser(description='Local Isaac gesture controller (safe mode by default)')
    parser.add_argument('--live', action='store_true', help='Send real keyboard input only to the configured game')
    parser.add_argument('--config', default=str(ROOT/'config.json'))
    parser.add_argument('--check', action='store_true', help='Load model and process a synthetic frame, no camera/input')
    parser.add_argument('--camera-check', action='store_true', help='Read 10 camera frames and infer, no window or keyboard input')
    parser.add_argument('--max-frames', type=int, default=0, help='Exit after N preview frames (0 = unlimited), useful for smoke testing')
    parser.add_argument('--controls-only', action='store_true', help='Test movement/shooting with all one-shot gestures disabled')
    parser.add_argument('--watcher',type=int)
    args = parser.parse_args()
    if sys.platform != 'win32':
        raise RuntimeError('This application requires Windows')
    if args.watcher:
        from .windows import watcher_stopped
        if watcher_stopped(args.watcher): return
    import cv2
    import mediapipe as mp
    import numpy as np
    from .windows import Safety, hotkey_key
    cfg = load_config(args.config)
    cfg['controls_only']=args.controls_only
    model = ROOT/'models'/'hand_landmarker.task'
    if not model.exists():
        raise FileNotFoundError('Model missing. Run install.bat or download_model.py')
    opts = mp.tasks.vision.HandLandmarkerOptions(
        base_options=mp.tasks.BaseOptions(model_asset_path=str(model)),
        running_mode=mp.tasks.vision.RunningMode.VIDEO, num_hands=2,
        min_hand_detection_confidence=0.45, min_hand_presence_confidence=0.45,
        min_tracking_confidence=0.6)
    with mp.tasks.vision.HandLandmarker.create_from_options(opts) as detector:
        if args.check:
            detector.detect_for_video(mp.Image(image_format=mp.ImageFormat.SRGB, data=np.zeros((480,640,3), dtype=np.uint8)), 1)
            print('PASS: configuration, OpenCV, MediaPipe, model, VIDEO inference')
            return
        if args.camera_check:
            cap = cv2.VideoCapture(cfg['camera_index'], cv2.CAP_DSHOW)
            try:
                if not cap.isOpened():
                    raise RuntimeError('Cannot open camera')
                start = time.perf_counter()
                count = 0
                for i in range(10):
                    ok, frame = cap.read()
                    if not ok:
                        raise RuntimeError('Camera frame read failed')
                    rgb = cv2.cvtColor(cv2.flip(frame, 1), cv2.COLOR_BGR2RGB)
                    result = detector.detect_for_video(mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb), i*100)
                    count = max(count,len(result.hand_landmarks))
                print(f'PASS: camera {frame.shape[1]}x{frame.shape[0]}, 10 inference frames, {10/(time.perf_counter()-start):.1f} FPS, max hands {count}; no input or images saved')
            finally:
                cap.release()
            return
        diagnostics=Diagnostics(ROOT/'logs'/'controller.jsonl')
        diagnostics.emit('session',dry_run=not args.live,controls_only=args.controls_only,sensitivity=cfg['sensitivity'])
        safety = None
        cap = None
        try:
            safety=Safety(cfg,not args.live,diagnostics)
            if args.live: safety.toggle()
            cap=LatestCamera(cfg,cv2)
            controller = Controller(cfg)
            roles=Roles(cfg)
            previous_epoch = -1
            last_stamp = 0
            last_frame = time.perf_counter()
            fps = 0
            sequence=0
            last_metrics=0
            samples={}
            next_panel=0
            last_roles=None
            next_identity=0
            visible=True
            toggle_pose=PreviewToggle()
            shown=False
            hotkey = 'Ctrl+Alt+'+hotkey_key(cfg)
            window = 'Isaac Gesture | '+hotkey+' toggle | Esc exit'
            window_size=(900,606)
            viewport=(0,0,1,1)
            def open_preview():
                cv2.namedWindow(window,cv2.WINDOW_NORMAL | cv2.WINDOW_FREERATIO)
                cv2.resizeWindow(window,*window_size)
            open_preview()
            saved_values = dict(cfg['sensitivity'])
            tuning_status = 'Sensitivity: lower=stricter, higher=easier'

            def adjust(name, value):
                nonlocal tuning_status
                if cfg['sensitivity'][name] != value:
                    cfg['sensitivity'][name] = value
                    controller.reset_tracking()  # Preserve one-shot latches.
                    tuning_status = 'Applied live - click SAVE to keep settings'

            panel = SliderPanel(cfg['sensitivity'], adjust)

            saved_swap=cfg['swap_handedness']
            def swap():
                nonlocal roles,tuning_status
                safety.pause()
                cfg['swap_handedness']=not cfg['swap_handedness']
                roles=Roles(cfg)
                controller.reset_tracking()
                tuning_status='Hands swapped - SAVE to keep, then enable'
                diagnostics.emit('mirror_swap',swap=cfg['swap_handedness'])
            panel.swap=swap
            saved_thumb=panel.thumb=cfg['thumb_release']
            def toggle_thumb():
                nonlocal tuning_status
                panel.thumb=cfg['thumb_release']=not panel.thumb
                controller.stop_side('Right')
                controller.charge.locked=False
                diagnostics.emit('thumb_mode',enabled=panel.thumb)
                tuning_status='Applied live - click SAVE to keep settings'
            panel.toggle_thumb=toggle_thumb

            def on_mouse(event, x, y, flags, userdata):
                nonlocal tuning_status, saved_values, saved_swap, saved_thumb
                left,top,sx,sy=viewport
                x,y=math.floor((x-left)/sx),math.floor((y-top)/sy)
                if panel.mouse(event,x,y,flags):
                    return
                if event == cv2.EVENT_LBUTTONUP and 10 <= x <= 370 and 135 <= y <= 175:
                    safety.toggle()
                elif event == cv2.EVENT_LBUTTONUP and 390 <= x <= 620 and 135 <= y <= 175:
                    try:
                        save_sensitivity(args.config,cfg['sensitivity'],cfg['swap_handedness'],panel.thumb)
                        saved_thumb=panel.thumb
                        saved_swap=cfg['swap_handedness']
                        saved_values = dict(cfg['sensitivity'])
                        tuning_status = 'Saved - settings will load next time'
                    except (OSError, ValueError) as exc:
                        tuning_status = 'SAVE FAILED - live settings still active'
                        print(f'Cannot save sensitivity: {exc}',file=sys.stderr)
            cv2.setMouseCallback(window, on_mouse)

            def toggle_preview():
                nonlocal visible,shown
                visible=not visible
                shown=False
                panel.drag=None
                if visible:
                    open_preview()
                    cv2.setMouseCallback(window,on_mouse)
                else:
                    cv2.destroyWindow(window)
                    cv2.waitKey(1)
                diagnostics.emit('preview',visible=visible)
            frame_count = 0
            while True:
                if args.watcher and watcher_stopped(args.watcher): break
                if safety.preview_toggle.is_set():
                    safety.preview_toggle.clear()
                    toggle_preview()
                packet=cap.read(sequence)
                if packet is None:
                    if safety.error: raise RuntimeError(safety.error)
                    if not visible: continue
                    if cv2.waitKey(1)&0xff==27 or (shown and cv2.getWindowProperty(window,cv2.WND_PROP_VISIBLE)<1): break
                    continue
                sequence,captured_at,frame=packet
                process_started=time.perf_counter()
                # Feed the SAME mirrored image into inference and display.
                frame = cv2.flip(frame, 1)
                rgb = cv2.cvtColor(frame, cv2.COLOR_BGR2RGB)
                stamp = max(last_stamp+1, int(captured_at*1000))
                last_stamp = stamp
                infer_started=time.perf_counter()
                result = detector.detect_for_video(mp.Image(image_format=mp.ImageFormat.SRGB, data=rgb), stamp)
                infer_ms=(time.perf_counter()-infer_started)*1000
                h, w = frame.shape[:2]
                detections=[]
                for landmarks, handedness in zip(result.hand_landmarks, result.handedness):
                    category = handedness[0]
                    p = [(v.x*w, v.y*h, v.z*w) for v in landmarks]
                    if not all(math.isfinite(v) for pt in p for v in pt): continue
                    detections.append({'points':p,'label':category.category_name,'confidence':category.score})
                flip,block=toggle_pose.update([d['points'] for d in detections],time.perf_counter())
                if flip: toggle_preview()
                hands=roles.update(detections,time.perf_counter())
                if roles.correction:
                    controller.reset_tracking()
                    diagnostics.emit('identity_correction',frame=sequence,**roles.correction)
                if roles.correction or roles.status!=last_roles or (roles.ambiguous and process_started>=next_identity):
                    diagnostics.emit('identity',frame=sequence,swap=cfg['swap_handedness'],
                        detections=[dict(label=d['label'],score=round(d['confidence'],3),
                            wrist=[round(x,1) for x in d['points'][0][:2]],
                            role=next((k for k,v in hands.items() if v is d['points']),None),
                            reason=roles.reasons.get(i)) for i,d in enumerate(detections)])
                    next_identity=process_started+.25
                if roles.status!=last_roles:
                    diagnostics.emit('roles',status=roles.status)
                    last_roles=roles.status
                for detection in (detections if visible else []):
                    p=detection['points']
                    side=next((side for side,points in hands.items() if points is p),None)
                    color = (80,220,80) if side == 'Left' else (255,180,60) if side else (180,180,180)
                    for a,b in CONNECTIONS:
                        cv2.line(frame, tuple(map(int,p[a][:2])), tuple(map(int,p[b][:2])), color, 2)
                    for x,y,z in p:
                        cv2.circle(frame, (int(x),int(y)), 3, color, -1)
                    role = 'L MOVE/E' if side == 'Left' else 'R SHOOT/Q' if side else 'UNCERTAIN'
                    cv2.putText(frame,role,tuple(map(int,p[0][:2])),cv2.FONT_HERSHEY_SIMPLEX,.5,color,1)
                enabled, paused, epoch, held = safety.snapshot()
                tracking_ok=roles.ready
                for side in roles.blocked_roles:
                    controller.stop_side(side)
                if epoch != previous_epoch or not tracking_ok:
                    controller.reset_tracking()
                    previous_epoch = epoch
                now = time.perf_counter()
                if block:
                    hands={}
                    controller.reset_tracking()
                desired, pulses = controller.step(hands, now, allow_triggers=enabled and tracking_ok and roles.votes<2)
                for action,side in [('bomb','Left'),('card','Right')]:
                    key=cfg['keys'][action]
                    if key in pulses:
                        report=controller.reports[side]
                        diagnostics.emit('peace_trigger',key=key,side=side,quality=report['peace_quality'],
                            target_ms=report['target_ms'],confirm_ms=report['elapsed_ms'],
                            started=controller.stable[side].since)
                safety.submit(desired, pulses, epoch, captured_at,tracking_ok=tracking_ok,fun=controller.fun)
                pipeline_ms=(time.perf_counter()-captured_at)*1000
                if now-last_metrics>=1:
                    diagnostics.emit('timing',capture_fps=round(cap.capture_fps,1),processing_fps=round(fps,1),
                                     infer_ms=round(infer_ms,1),arrival_to_submit_ms=round(pipeline_ms,1),
                                     frame_wait_ms=round((process_started-captured_at)*1000,1),
                                     roles_ready=tracking_ok,gestures=controller.display,held=safety.snapshot()[3])
                    last_metrics=now
                enabled, paused, _, held = safety.snapshot()
                for side,r in controller.reports.items():
                    signature=(r['reason'],r['direction'],safety.reason)
                    old,t=samples.get(side,(None,0))
                    if old!=signature or (side in hands and now-t>=.25):
                        diagnostics.emit('point',side=side,frame=sequence,gate=safety.reason,
                            held=held,desired=sorted(desired),submit_ms=round(pipeline_ms,1),
                            gap_ms=round((now-last_frame)*1000,1),roles=roles.status,
                            xyz=[[round(v,2) for v in pt] for pt in hands.get(side,[])],**r)
                        samples[side]=(signature,now)
                fps = .9*fps+.1/max(1e-6, now-last_frame)
                last_frame = now
                frame_count+=1
                if not visible:
                    if args.max_frames>0 and frame_count>=args.max_frames: break
                    continue
                # Keep the panel readable even with a 1080p camera. Inference
                # and skeleton drawing above still use the original frame.
                view_width=max(640,min(920,round(480*w/h)))
                if w!=view_width:
                    frame=cv2.resize(frame,(view_width,round(h*view_width/w)))
                    h,w=frame.shape[:2]
                lines = [f'{"LIVE" if args.live else "SAFE / NO INPUT"} | {"ENABLED" if enabled else safety.reason} | FPS {fps:.1f}',
                         hotkey+': pause | '+('Ctrl+Alt+H / ' if safety.preview_hotkey else '')+'T: hide | Esc: exit', f'Keys: {", ".join(held) or "-"}']
                labels = { 'Left': ['R','DR','D','DL','L','UL','U','UR'], 'Right': ['R','DR','D','DL','L','UL','U','UR'] }
                for side, (raw, stable, direction) in controller.display.items():
                    hint=labels[side][direction] if direction is not None else '-'
                    if side=='Right':
                        hint+=' [8-way keys]'
                    lines.append(f'{side}: {raw} -> {stable} | {hint}')
                for i, line in enumerate(lines):
                    cv2.putText(frame, line, (10,22+i*23), cv2.FONT_HERSHEY_SIMPLEX, .48, (0,0,0), 3)
                    cv2.putText(frame, line, (10,22+i*23), cv2.FONT_HERSHEY_SIMPLEX, .48, (255,255,255), 1)
                cv2.rectangle(frame, (10,135), (370,175), (50,140,50) if paused else (40,70,180), -1)
                cv2.putText(frame, 'CLICK TO ENABLE' if paused else 'CLICK TO PAUSE', (20,161), cv2.FONT_HERSHEY_SIMPLEX, .65, (255,255,255), 2)
                dirty = saved_thumb!=panel.thumb or cfg['sensitivity'] != saved_values or saved_swap!=cfg['swap_handedness']
                cv2.rectangle(frame,(390,135),(620,175),(160,100,40),-1)
                cv2.putText(frame,'SAVE *' if dirty else 'SAVE',(415,161),cv2.FONT_HERSHEY_SIMPLEX,.65,(255,255,255),2)
                cv2.putText(frame,tuning_status,(10,198),cv2.FONT_HERSHEY_SIMPLEX,.46,(0,0,0),3)
                cv2.putText(frame,tuning_status,(10,198),cv2.FONT_HERSHEY_SIMPLEX,.46,(255,255,255),1)
                if safety.reason=='WAIT_GAME':
                    cv2.putText(frame, 'Now click the game and resume play', (10,220), cv2.FONT_HERSHEY_SIMPLEX, .5, (255,255,255), 2)
                if block:
                    cv2.putText(frame,'T - release hands' if toggle_pose.latched else 'T - hold to hide preview',(10,245),cv2.FONT_HERSHEY_SIMPLEX,.65,(70,235,255),2)
                panel.offset=w
                height=max(h+142,660)
                preview=np.zeros((height,w+panel.width,3),dtype=np.uint8)
                preview[:h,:w]=frame
                status={'PAUSED':'点击启用或按 Ctrl+Alt+'+hotkey_key(cfg),'WAIT_GAME':'请切回游戏并恢复游戏',
                        'WAIT_FRAME':'等待新鲜画面，已释放按键','RELEASE_MODIFIERS':'请松开 Ctrl / Alt / Shift / Win',
                        'IME_UNKNOWN':'输入法状态未知，等待确认',
                        'IME_REPAIR':'正在恢复英文输入，等待确认',
                        'IME_CHINESE':'中文仍开启，请切英文后重试',
                        'CALIBRATE_HANDS':'等待手部追踪','READY':'控制已就绪'}.get(safety.reason,safety.reason)
                if diagnostics.error: status='诊断日志不可写：'+diagnostics.error[:12]
                # Refresh variable timing text at 4 Hz so Pillow can reuse the panel.
                if now>=next_panel:
                    timing_text=f'推理 {infer_ms:.0f}ms / 处理 {pipeline_ms:.0f}ms'
                    next_panel=now+.25
                preview[:,w:]=panel.render(height,('娱乐开 ' if controller.fun else '普通模式 ')+('小指 Ctrl  ' if 'LCTRL' in held else '')+(controller.special_status or controller.heart_detector.status),not args.live,
                                          roles.status,status,timing_text,cfg['controls_only'])
                preview[h:h+142,:w]=panel.report_image(w,controller.reports,now)
                # Win32 HighGUI maps mouse events to the submitted bitmap.
                # Letterbox it ourselves so non-proportional drags don't stretch it.
                _,_,cw,ch=cv2.getWindowImageRect(window)
                if cw>0 and ch>0:
                    window_size=(cw,ch)
                cw,ch=window_size
                pw=preview.shape[1]
                scale=min(cw/pw,ch/height)
                dw,dh=max(1,round(pw*scale)),max(1,round(height*scale))
                left,top=(cw-dw)//2,(ch-dh)//2
                viewport=(left,top,dw/pw,dh/height)
                canvas=np.zeros((ch,cw,3),dtype=np.uint8)
                cv2.resize(preview,(dw,dh),dst=canvas[top:top+dh,left:left+dw])
                cv2.imshow(window, canvas)
                shown=True
                if cv2.waitKey(1) & 0xff == 27 or cv2.getWindowProperty(window, cv2.WND_PROP_VISIBLE) < 1:
                    break
                if args.max_frames > 0 and frame_count >= args.max_frames:
                    print(f'PASS: preview smoke test, {frame_count} frames, orderly shutdown')
                    break
        finally:
            try:
                if safety is not None: safety.close()
            finally:
                if cap is not None: cap.close()
                cv2.destroyAllWindows()
                diagnostics.emit('exit')
                diagnostics.close()


if __name__ == '__main__':
    try:
        main()
    except KeyboardInterrupt:
        pass
    except Exception as exc:
        print(f'ERROR: {exc}', file=sys.stderr)
        sys.exit(1)
