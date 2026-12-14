"""Pure geometry and deterministic input state; no camera or OS dependencies."""
import math
from .tuning import gesture_profile, sensitivity_values
from .heart import Heart


def distance(a, b):
    return math.dist(a[:2], b[:2])


def control_side(side, swap):
    return ('Right' if side == 'Left' else 'Left') if swap else side


def angle(a, b, c):
    u = [a[i] - b[i] for i in range(3)]
    v = [c[i] - b[i] for i in range(3)]
    den = math.sqrt(sum(x*x for x in u) * sum(x*x for x in v))
    return math.degrees(math.acos(max(-1, min(1, sum(x*y for x, y in zip(u, v))/den)))) if den else 0


GESTURE_DEFAULTS = {
    'point_min_reach': .68, 'point_min_pip_angle': 125,
    'point_other_max_reach': .85,
    'peace_min_reach': .92, 'peace_min_joint_angle': 160,
    'peace_folded_max_reach': .62, 'peace_min_spread_degrees': 15,
    'peace_min_tip_gap_palm_ratio': .45,
}


def finger_shape(p, m):
    # Endpoint/path ratio is local to the finger: independent of wrist pose and rotation.
    path = sum(distance(p[i], p[i+1]) for i in range(m, m+3))
    reach = distance(p[m], p[m+3])/path if path > 1e-6 else 0
    return reach, angle(p[m],p[m+1],p[m+2]), angle(p[m+1],p[m+2],p[m+3])


def classify(p, settings=None, report=None, pinky=False):
    g = {**GESTURE_DEFAULTS, **(settings or {})}
    shapes = [finger_shape(p,m) for m in (5,9,13,17)]
    reach = [s[0] for s in shapes]
    thumb = angle(p[1], p[2], p[4]) > 150 and distance(p[4], p[9]) > distance(p[3], p[9])*1.15
    index = (p[8][0]-p[5][0],p[8][1]-p[5][1],0)
    middle = (p[12][0]-p[9][0],p[12][1]-p[9][1],0)
    spread = angle(index,(0,0,0),middle)
    palm_width = max(1e-6, distance(p[5],p[17]))
    failures=[]
    if reach[0]<g['point_min_reach']: failures.append('食指伸展不足')
    if shapes[0][1]<g['point_min_pip_angle']: failures.append('食指关节过弯')
    # A folded finger can project onto a straight line in the camera plane.
    joints=[min(pip,dip) for _,pip,dip in shapes]
    straight=[r>=g['point_other_max_reach'] and j>=150 for r,j in zip(reach,joints)]
    if straight[1]: failures.append('中指过直')
    if straight[2] and straight[3]: failures.append('无名指和小指同时伸直')
    if report is not None:
        report.update(pip_angles=[v[1] for v in shapes],joints=joints,failures=failures,reach=reach,pip=shapes[0][1],
                      limits=[g['point_min_reach'],g['point_min_pip_angle'],g['point_other_max_reach']])
    # An index curled into the palm can look straight in projection.
    tip=math.dist(p[8],p[0])
    knuckle=math.dist(p[6],p[0])
    path=sum(math.dist(p[i],p[i+1]) for i in (5,6,7))
    extension=math.dist(p[5],p[8])/max(path,1e-6)
    curled=(extension<.72 or (tip<=knuckle and joints[0]<135)
            or (distance(p[5],p[8])<.48*palm_width and joints[0]<145))
    if report is not None:
        report.update(curled=curled,index_extension_3d=extension)
    if curled:
        failures.insert(0,'食指内扣，停止')
        return 'none'
    strict_pair = all(r >= g['peace_min_reach'] and min(pip,dip) >= g['peace_min_joint_angle'] for r,pip,dip in shapes[:2])
    if (strict_pair and all(reach[i]<=g['peace_folded_max_reach'] or joints[i]<115 for i in ((2,) if pinky else (2,3)))
            and g['peace_min_spread_degrees'] <= spread <= 75
            and distance(p[8],p[12])/palm_width >= g['peace_min_tip_gap_palm_ratio'] and not thumb):
        if report is not None:
            gap=distance(p[8],p[12])/palm_width
            quality=min((min(reach[:2])-g['peace_min_reach'])/.05,
                        (min(joints[:2])-g['peace_min_joint_angle'])/8,
                        (spread-g['peace_min_spread_degrees'])/9,
                        (gap-g['peace_min_tip_gap_palm_ratio'])/.25)
            report['peace_quality']='clear' if quality>=1 else 'normal' if quality>=.35 else 'borderline'
        return 'peace'
    # Thumb may rest anywhere for pointing; only the index must clearly extend.
    # Other fingers may be naturally curled, rather than tightly tucked in a fist.
    if all(r >= .88 and min(pip,dip) >= 150 for r,pip,dip in shapes) and thumb:
        return 'open'
    if all(pip<95 for _,pip,_ in shapes):
        if '食指关节过弯' not in failures: failures.append('握拳')
        return 'none'
    if not failures:
        return 'point'
    return 'none'


class Stable:
    def __init__(self):
        self.gap=None
        self.candidate = 'none'
        self.since = 0

    def update(self, value, now, delay):
        if self.gap is not None and (value!='peace' or now-self.gap>.065):
            self.candidate='none'
        self.gap=None
        if value != self.candidate:
            self.candidate, self.since = value, now
        return value if now-self.since >= delay else 'none'


class Direction:
    def __init__(self):
        self.vector = None
        self.sector = None

    def update(self, vector, count, alpha, margin, fast_degrees=None, outward=None):
        length = math.hypot(*vector)
        if length < 1e-6:
            return None
        v = tuple(x/length for x in vector)
        if self.vector is not None and fast_degrees is not None:
            previous=math.atan2(self.vector[1],self.vector[0])
            current=math.atan2(v[1],v[0])
            delta=abs((math.degrees(current-previous)+180)%360-180)
            if delta>=fast_degrees: self.vector=None
        self.vector = v if self.vector is None else tuple(alpha*x+(1-alpha)*y for x, y in zip(v, self.vector))
        deg = math.degrees(math.atan2(self.vector[1], self.vector[0])) % 360
        step = 360/count
        # The outer horizontal wins over the previous diagonal's hysteresis.
        if count==8 and outward is not None:
            off=abs((deg-outward*step+180)%360-180)
            limit=step/2+10
            if self.sector==outward:
                limit+=min(margin,5)
            if off<=limit+1e-9:
                self.sector=outward
                return outward
        if self.sector is not None:
            delta = abs((deg-self.sector*step+180) % 360-180)
            if delta < step/2+margin:
                return self.sector
        self.sector = int((deg+step/2)//step) % count
        return self.sector


class Edge:
    def __init__(self):
        self.latched = False
        self.exit_since = None
        self.last = -1e9

    def update(self, active, now, confirm, cooldown):
        if not active:
            if self.exit_since is None:
                self.exit_since = now
            if now-self.exit_since >= confirm:
                self.latched = False
            return False
        self.exit_since = None
        if not self.latched and now-self.last >= cooldown:
            self.latched, self.last = True, now
            return True
        return False


def finger_heart(p,scale,folded,straight):
    gap=distance(p[4],p[8])/scale
    if gap>.62 or p[5][1]-p[8][1]<.20*scale or distance(p[5],p[8])<.32*scale:
        return False
    if distance(p[8],p[0])<1.10*scale or distance(p[4],p[0])<1.04*scale:
        return False
    if gap<.34 and all(folded[1:]):
        return True
    # With crossed fingers the tips spread apart beyond the intersection.
    # Use the two projected finger segments, independent of mirror direction.
    def opposite(i,j,k,l):
        def side(n):
            return ((p[j][0]-p[i][0])*(p[n][1]-p[i][1])
                    -(p[j][1]-p[i][1])*(p[n][0]-p[i][0]))
        return side(k)*side(l)<0
    crossed=opposite(2,4,5,8) and opposite(5,8,2,4)
    return (not any(straight[1:]) and sum(folded[1:])>=2
            and p[2][1]-p[4][1]>.22*scale
            and abs(p[4][1]-p[8][1])<.42*scale
            and (crossed or gap<.40))


def active_pinky(p, held=False):
    ring,a,b=finger_shape(p,13)
    reach,c,d=finger_shape(p,17)
    scale=max(1,distance(p[0],p[9]),distance(p[5],p[17]))
    gap=distance(p[16],p[20])/scale
    if held:
        return reach>.87 and min(c,d)>140 and (ring<.83 or min(a,b)<130) and gap>.42
    return reach>.92 and min(c,d)>150 and (ring<.73 or min(a,b)<120) and gap>.55


class ActivePinky:
    def __init__(self):
        self.start=None
        self.last=-1
        self.held=False

    def update(self,p,now):
        if now-self.last>.12:
            self.start=None
            self.held=False
        self.last=now
        if p is None or not active_pinky(p,self.held):
            self.start=None
            self.held=False
        elif self.start is None:
            self.start=now
        elif now-self.start>=.08:
            self.held=True
        return self.held


def ctrl_candidate(p,held=False):
    # In a side view the pinky can appear bent even while isolated.
    index,middle,ring,little=[finger_shape(p,m) for m in (5,9,13,17)]
    folded=lambda f: f[0]<.73 or min(f[1:])<112
    if not folded(ring):
        return False
    scale=max(1,distance(p[0],p[9]),distance(p[5],p[17]))
    gap=distance(p[16],p[20])/scale
    reach=little[0]
    bend=min(little[1:])
    if gap<(.40 if held else .50):
        return False
    if reach>.87 and bend>145:
        return True
    if not (folded(index) and folded(middle)):
        return False
    return (reach>=(.70 if held else .76) and bend>=(105 if held else 115)
            and bend-min(ring[1:])>18 and distance(p[17],p[20])/scale>.55)


def extra_pose(p):
    shapes=[finger_shape(p,m) for m in (5,9,13,17)]
    straight=[r>.87 and min(a,b)>145 for r,a,b in shapes]
    folded=[r<.73 or min(a,b)<120 for r,a,b in shapes]
    pinky=straight[3] and not straight[2]
    scale=max(1,distance(p[0],p[9]),distance(p[5],p[17]))
    if all(folded) and angle(p[2],p[3],p[4])>145:
        dx,dy=p[4][0]-p[2][0],p[4][1]-p[2][1]
        if abs(dy)>.48*scale and abs(dy)>1.4*abs(dx) and distance(p[4],p[9])>.72*scale:
            return False,'happy' if dy<0 else 'sad'
    if straight[1] and folded[0] and all(folded[2:]):
        return pinky,'middle'
    if finger_heart(p,scale,folded,straight):
        return pinky,'finger_heart'
    if all(straight) and p[12][1]<p[0][1]-scale and distance(p[4],p[17])>.7*scale:
        return pinky,'palm'
    return pinky,None


def belial_pose(a,b):
    # Opposed paired fingers; either hand can be the upper one.
    if a[8][1]>b[8][1]: a,b=b,a
    scales=[]
    for p,sign in ((a,-1),(b,1)):
        size=max(1,distance(p[0],p[9]),distance(p[5],p[17]))
        scales.append(size)
        for i in (5,9):
            reach,pip,dip=finger_shape(p,i)
            if reach<.86 or min(pip,dip)<135 or sign*(p[i+3][1]-p[i][1])<.52*size:
                return False
        if distance(p[8],p[12])>.52*size: return False
        if any(r>.82 and min(j,k)>135 for r,j,k in (finger_shape(p,i) for i in (13,17))):
            return False
    unit=sum(scales)/2
    return (abs(a[9][0]-b[9][0])<2.05*unit and
            -.25*unit<b[9][1]-a[9][1]<1.45*unit and a[0][1]>b[0][1]
            and a[8][1]<b[0][1] and b[8][1]>a[0][1])


def praying(a,b):
    scale=max(1,(distance(a[0],a[9])+distance(b[0],b[9]))/2)
    return (all(p[12][1]<p[0][1]-scale and
                all(finger_shape(p,m)[0]>.83 for m in (5,9,13)) for p in (a,b))
            and distance(a[12],b[12])<.72*scale and distance(a[0],b[0])<1.55*scale
            and distance(a[8],b[8])<.85*scale)


class ChargeRelease:
    def __init__(self):
        self.locked=False
        self.since=None
        self.last=None
        self.turn=None

    def update(self,p,now,report,pointing):
        # A held thumb must not repeatedly fire. Use separate spread and
        # return thresholds, and never infer a return from missing landmarks.
        if self.last is None or now-self.last>.12:
            self.since=None
        self.last=now
        if p is None or not pointing:
            self.since=None
            return ''
        scale=max(1,distance(p[0],p[9]),distance(p[5],p[17]))
        spread=distance(p[4],p[9])/scale
        gap=distance(p[4],p[5])/scale
        bend=angle(p[2],p[3],p[4])
        base=angle(p[1],p[2],p[4])
        report.update(thumb_spread=round(spread,3),thumb_gap=round(gap,3),
                      thumb_angle=round(bend,1),thumb_base=round(base,1))
        # A thumb can form a wide L while the tip joint remains slightly bent.
        wide=spread>=1.16 and gap>=.85 and bend>=138 and base>=135
        # Distance perpendicular to the index axis, independent of aim.
        # A thumb alongside the pointing finger can still be far from the palm.
        dx,dy=p[8][0]-p[5][0],p[8][1]-p[5][1]
        lateral=abs(dx*(p[4][1]-p[5][1])-dy*(p[4][0]-p[5][0]))/max(1,math.hypot(dx,dy))/scale
        extended=lateral>=.62 and (wide or (spread>=.96 and gap>=.67 and bend>=153 and base>=145))
        tucked=lateral<.53 or spread<.85 or gap<.53 or bend<135 or base<125
        report['thumb_lateral']=round(lateral,3)
        report['thumb_pose']=('wide' if wide else 'straight') if extended else ('rest' if tucked else 'transition')
        changing=tucked if self.locked else extended
        if changing:
            if self.since is None: self.since=now
            if now-self.since>=(.06 if self.locked else .03):
                self.locked=not self.locked
                self.since=None
        else:
            self.since=None
        if self.locked: return '拇指释放，收回拇指重新蓄力'
        if self.since is not None: return '拇指外展，保持原方向'
        return ''

    def hold_turn(self,p,sector,report):
        # Reject a one-frame reversal as the index folds into the palm.
        dx,dy=p[8][0]-p[5][0],p[8][1]-p[5][1]
        target=round(math.atan2(dy,dx)/(math.pi/4))%8
        if target==sector:
            self.turn=None
            return False
        weak=(report['joints'][0]<132 or report['index_extension_3d']<.85 or
              math.hypot(dx,dy)<.52*max(distance(p[0],p[9]),distance(p[5],p[17])))
        wait=weak or ((target-sector)%8==4 and self.turn!=target)
        self.turn=None if weak else target
        return wait


class Controller:
    def __init__(self, cfg):
        self.cfg = cfg
        self.stable = {s: Stable() for s in ('Left', 'Right')}
        self.directions = {s: Direction() for s in self.stable}
        self.edges = {s: Edge() for s in ('bomb', 'card')}
        self.fun=False
        self.toggle=Edge()
        self.double_middle=False
        self.special_edges={k:Edge() for k in ('KP1','KP2','KP3','KP4','KP5','KP6','KP7','KP8','KP9','KPA','KPD')}
        self.display = {}
        self.reports = {}
        self.heart_detector = Heart()
        self.charge=ChargeRelease()
        self.brake=ChargeRelease()
        self.modifier=Stable()
        self.ctrl_held=False
        self.ctrl_guard_until=-1
        self.active_pinky=ActivePinky()
        self.special={role:Stable() for role in ('Left','Right','Both')}
        self.last_point = {s:-1e9 for s in self.stable}

    def reset_tracking(self):
        """Reconfirm after safety transitions, without rearming held one-shot poses."""
        self.stable = {s: Stable() for s in ('Left', 'Right')}
        self.directions = {s: Direction() for s in self.stable}
        self.heart_detector = Heart()
        self.charge=ChargeRelease()
        self.brake=ChargeRelease()
        self.modifier=Stable()
        self.ctrl_held=False
        self.ctrl_guard_until=-1
        self.active_pinky=ActivePinky()
        self.special={role:Stable() for role in ('Left','Right','Both')}
        self.last_point = {s:-1e9 for s in self.stable}

    def step(self, hands, now, allow_triggers=True):
        c, keys, pulses = self.cfg, set(), []
        heart, guard = self.heart_detector.update(hands, now, sensitivity_values(c)['heart'])
        if c.get('controls_only',False): heart,guard=False,False
        available=c.get('game_bridge',False) and not c.get('controls_only')
        if guard and (not heart or not allow_triggers):
            self.toggle.exit_since=None
        elif available and self.toggle.update(heart,now,c['gesture_exit_seconds'],c['trigger_cooldown_seconds']):
            self.fun=not self.fun
            pulses.append("KP7" if self.fun else "KP8")
        bridge=available and self.fun
        active={'bomb':False,'card':False}
        extra={side:extra_pose(p) for side,p in hands.items()}
        right=hands.get('Right')
        pinky=right is not None and ctrl_candidate(right,self.ctrl_held)
        eligible=pinky and not guard and not c.get('controls_only')
        self.ctrl_held=self.modifier.update('ctrl' if eligible else 'none',now,.055)=='ctrl'
        if self.ctrl_held:
            keys.add(c['keys']['switch'])
        left=hands.get('Left') if allow_triggers and not guard and not c.get('controls_only') else None
        if self.active_pinky.update(left,now):
            keys.add(c['keys']['active'])
            if bridge:
                keys.add('KP0')  # Only entertainment mode lets Lua override Space for Telekinesis.
        prayer=bridge and len(hands)==2 and praying(*hands.values())
        middle_count=sum(pose=='middle' for _,pose in extra.values())
        if middle_count==0: self.double_middle=False
        if middle_count==2 and bridge: self.double_middle=True
        both=None
        if bridge and len(hands)==2 and not guard:
            if middle_count==2:
                guard=True
                axes=[(p[12][0]-p[9][0],p[12][1]-p[9][1]) for p in hands.values()]
                if all(y>abs(x) for x,y in axes): both='KP9'
                elif all(-y>abs(x) for x,y in axes): both='KPA'
            elif belial_pose(*hands.values()): both='KPD'
            elif prayer: both='KP5'
        if both:
            keys.clear()
            guard=True
            self.heart_detector.since=None
        special_keys={'Left':{'middle':'KP2','finger_heart':'KP3','palm':'KP6'},
                      'Right':{'middle':'KP1','finger_heart':'KP4'}}
        for mapping in special_keys.values():
            mapping.update(happy='KP7',sad='KP8')
        candidates={'Both':both}
        for side in ('Left','Right'):
            pose=extra.get(side,(False,None))[1]
            if pose=='middle' and self.double_middle: pose=None
            candidates[side]=special_keys[side].get(pose) if bridge and not guard else None
        labels={'KP1':'右中指','KP2':'左中指','KP3':'左指心','KP4':'右指心','KP5':'双手合十',
                'KP6':'左掌','KP7':'点赞','KP8':'倒赞','KPA':'阿撒泻勒的魂石','KP9':'数据破解','KPD':'彼列之书'}
        self.special_status=' / '.join(labels[k] for k in candidates.values() if k)
        confirmed=set()
        for side,k in candidates.items():
            delay=.32 if k in ('KP3','KP4') else .24 if k in ('KP6','KP7','KP8') else .45
            if self.special[side].update(k or 'none',now,delay)==k:
                confirmed.add(k)
        for k,edge in self.special_edges.items():
            if k in candidates.values() and (k not in confirmed or not allow_triggers):
                edge.exit_since=None
            elif edge.update(k in confirmed,now,c['gesture_exit_seconds'],c['trigger_cooldown_seconds']):
                pulses.append(k)
        self.display = {}
        self.reports = {}
        for side in ('Left', 'Right'):
            p = hands.get(side)
            thresholds, delays = gesture_profile(c, side, GESTURE_DEFAULTS)
            report=self.reports[side]={}
            grace=c.get('uncertain_hold_seconds',.1) if p is not None else c.get('lost_hold_seconds',.04)
            prior=bool(hands) and now-self.last_point[side]<=grace and self.directions[side].sector is not None
            if prior:
                thresholds['point_min_reach']=max(.51,thresholds['point_min_reach']-.05)
                thresholds['point_min_pip_angle']=max(95,thresholds['point_min_pip_angle']-10)
                thresholds['point_other_max_reach']=min(.98,thresholds['point_other_max_reach']+.035)
            raw = classify(p, thresholds, report, extra[side][0]) if p is not None else 'none'
            if side=='Right' and p is not None:
                report.update(ctrl_candidate=pinky,ctrl_held=self.ctrl_held)
                if pinky and report['joints'][0]<125:
                    self.ctrl_guard_until=now+.4
                # Suppress folded-index shots even during Ctrl confirmation.
                if pinky or extra[side][0] or now<self.ctrl_guard_until or report['joints'][0]<75:
                    if report['joints'][0]<125 or report['reach'][0]<.80:
                        prior=False
                        if raw=='point':
                            raw='none'
                            report['failures'].insert(0,'食指未伸直，阻止误射')
                            self.stable[side]=Stable()
            if candidates[side]:
                raw='special'
            delay = delays.get(raw, c.get('gesture_confirm_by_name', {}).get(raw, c['gesture_confirm_seconds']))
            if raw=='point' and sensitivity_values(c)['move' if side=='Left' else 'shoot']>=90 and report['reach'][0]>=.88 and report['joints'][0]>=150 and delay<=.03:
                delay=0
            if side=='Right' and raw=='point' and not prior and not pinky and now<self.ctrl_guard_until:
                delay=max(delay,.065)
            stable=self.stable[side]
            if raw=='peace':
                factor={'clear':.34,'normal':.51,'borderline':.76}[report['peace_quality']]
                delay=max(.07,min(.35,delay*factor))
                report['target_ms']=round(delay*1000)
            # Bridge one ambiguous frame only. Never fire during the gap.
            if (not guard and raw=='none' and p is not None and not report['curled']
                    and stable.candidate=='peace' and stable.gap is None
                    and min(report['reach'][:2])>.8 and min(report['joints'][:2])>135):
                stable.gap=now
                gesture='none'
            else:
                gesture=stable.update('none' if guard else raw,now,delay)
            if raw=='peace' and not guard:
                report['elapsed_ms']=round((now-stable.since)*1000)
            direction = None
            fist=p is not None and (report['curled'] or max(report['reach'])<.50 or all(v<95 for v in report['pip_angles']))
            if not guard and not fist and prior:
                if raw=='point': gesture='point'
                elif raw=='none':
                    gesture='point~'
                    direction=self.directions[side].sector
            shot_hint=''
            if side=='Left':
                hint=self.brake.update(p,now,report,raw=='point' and not guard)
                report['thumb_locked']=self.brake.locked
                if self.brake.locked and gesture in ('point','point~'):
                    gesture='released'
                    direction=None
                    shot_hint='左拇指急停，收回恢复移动'
                elif hint and gesture=='point':
                    direction=self.directions[side].sector if prior else None
                    gesture='point~' if direction is not None else 'released'
                    shot_hint='左拇指急停确认中'
            if side=='Right' and c.get('thumb_release',True):
                shot_hint=self.charge.update(p,now,report,raw=='point' and not guard)
                report['thumb_locked']=self.charge.locked
                if self.charge.locked and gesture in ('point','point~'):
                    gesture='released'
                    direction=None
                    shot_hint=shot_hint or '拇指释放，等待收回'
                elif gesture=='point' and shot_hint:
                    direction=self.directions[side].sector if prior else None
                    gesture='point~' if direction is not None else 'released'
                elif gesture=='point' and prior and self.charge.hold_turn(p,self.directions[side].sector,report):
                    direction=self.directions[side].sector
                    gesture='point~'
                    shot_hint='转向复核，保持原方向'
                elif not prior or gesture!='point':
                    self.charge.turn=None
            if gesture == 'point':
                tracker=self.directions[side]
                margin=c['direction']['hysteresis_degrees']
                if side=='Right':
                    margin=min(margin,5)
                direction=tracker.update((p[8][0]-p[5][0], p[8][1]-p[5][1]),8,c['direction']['alpha'],margin,c['direction'].get('fast_turn_degrees',75),
                                         outward=4 if side=='Left' else 0)
                self.last_point[side]=now
            if gesture in ('point','point~'):
                names = [('right',), ('right','down'), ('down',), ('left','down'), ('left',), ('left','up'), ('up',), ('right','up')]
                if direction is not None:
                    keys.update(c['keys']['move' if side == 'Left' else 'shoot'][n] for n in names[direction])
            else:
                self.directions[side] = Direction()
                self.last_point[side]=-1e9
            if not guard:
                active['bomb' if side == 'Left' else 'card'] = gesture == 'peace'

            if both: reason=labels[both]
            elif guard: reason='双中指方向需一致' if middle_count==2 else '爱心候选优先'
            elif raw=='special': reason=labels[candidates[side]]
            elif p is None: reason='未匹配到手'
            elif raw=='peace': reason='比耶已确认' if gesture=='peace' else '等待比耶确认'
            elif raw=='open': reason='识别为张手'
            elif raw!='point': reason='、'.join(report['failures'])
            elif gesture!='point': reason='等待单指确认'
            elif direction is None: reason='方向不明确'
            else: reason='单指通过'
            if gesture=='point~': reason+='（短暂保留方向）'
            if shot_hint: reason=shot_hint
            report.update(reason=reason,raw=raw,gesture=gesture,direction=direction,
                          remaining_ms=round(max(0,delay-now+self.stable[side].since)*1000) if reason in ('等待单指确认','等待比耶确认') else 0)
            self.display[side] = (raw, gesture, direction)
        for name, edge in self.edges.items():
            if c.get('controls_only',False):
                active[name]=False
                continue
            # Raw gestures keep the latch during confirmation jitter.
            side = 'Left' if name == 'bomb' else 'Right'
            raw_active = self.display[side][0] == 'peace'
            if not active[name] and raw_active:
                edge.exit_since = None
                continue
            if active[name] and not allow_triggers:
                edge.exit_since = None
                continue
            if edge.update(active[name], now, c['gesture_exit_seconds'], c['trigger_cooldown_seconds']):
                pulses.append(c['keys'][name])
        return keys, pulses

    def stop_side(self,side):
        """Clear uncertain continuous output without resetting the other role or latches."""
        if side=='Left':
            self.brake.since=None
            self.active_pinky=ActivePinky()
        if side=='Right':
            self.modifier=Stable()
            self.ctrl_held=False
            self.ctrl_guard_until=-1
            self.charge.since=None
            self.charge.turn=None
        self.stable[side]=Stable()
        self.directions[side]=Direction()
        self.last_point[side]=-1e9


class KeyState:
    def __init__(self, backend, shoot_keys=('LEFT','RIGHT','UP','DOWN'), overlap=.020):
        self.shoot_keys=set(shoot_keys)
        self.overlap=overlap
        self.current_shot=None
        self.old_shot=None
        self.turn_until=0
        self.backend, self.held, self.pulses = backend, set(), {}
        self.pending=[]
        self.desired=set()
        self.barrier_until=0
        self.duration=.08

    def apply(self, desired, pulses, now, duration):
        self.desired=set(desired)
        self.duration=duration
        for key in pulses:
            if key not in self.pulses and key not in [k for k,_ in self.pending]:
                self.pending.append((key,now+.4))
        for key,end in list(self.pulses.items()):
            if end<=now:
                del self.pulses[key]
                if key=='LCTRL': self.barrier_until=now+.03
        self.pending=[(key,end) for key,end in self.pending if end>now]
        if not self.pulses and self.pending and now>=self.barrier_until:
            key,_=self.pending.pop(0)
            self.pulses[key]=now+duration
        target = self.desired | self.pulses.keys()
        if 'LCTRL' in self.pulses: target={'LCTRL'}
        elif now<self.barrier_until: target=set()
        # Keep one direction down across a continuous turn. The safety loop
        # expires the previous key even if no camera frame arrives meanwhile.
        shots=target & self.shoot_keys
        shot=frozenset(shots)
        if shot!=self.current_shot:
            self.old_shot=(self.current_shot & self.held) if shot and self.current_shot and shot.isdisjoint(self.current_shot) else None
            self.turn_until=now+self.overlap
            self.current_shot=shot
        if self.old_shot:
            if now<self.turn_until:
                target.update(self.old_shot)
            else:
                self.old_shot=None
        if any(k.startswith('KP') for k in self.pulses):
            target.add('KP0')
        for key in sorted(self.held-target,key=lambda k:k in ('LCTRL','KP0')):
            self.backend.send(key, False)
            self.held.remove(key)
        for key in sorted(target-self.held,key=lambda k:(k not in ('LCTRL','KP0'),k)):
            self.held.add(key)  # Retain for cleanup even if SendInput fails.
            self.backend.send(key, True)

    def release(self):
        self.current_shot=self.old_shot=None
        self.turn_until=0
        self.pulses.clear()
        self.pending.clear()
        self.desired.clear()
        self.barrier_until=0
        errors = []
        for key in list(self.held):
            try:
                self.backend.send(key, False)
                self.held.remove(key)
            except Exception as exc:
                errors.append(exc)
        if errors:
            raise errors[0]
