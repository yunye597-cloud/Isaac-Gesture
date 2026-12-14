"""Control roles persist across handedness flips. Ambiguity produces no guesses."""
import math
from .core import control_side


def center(p):
    return tuple(sum(p[i][axis] for i in (0,5,9,13,17))/5 for axis in (0,1))


def size(p):
    return max(15,math.dist(p[0][:2],p[9][:2]),math.dist(p[5][:2],p[17][:2]))


class Roles:
    def __init__(self,cfg):
        self.cfg=cfg
        self.tracks={}
        self.pending={}
        self.last_count=0
        self.review_until=-1
        self.votes=0
        self.conflict=None
        self.last_vote=-1
        self.correction=None
        self.blocked_roles=set()
        self.ready=True
        self.ambiguous=False
        self.status='左手移动 / 右手射击'

    def _remember(self,role,p,now):
        pos=center(p)
        old=self.tracks.get(role)
        velocity=(0,0)
        if old and 0<now-old['time']<.2:
            velocity=tuple(.4*(pos[i]-old['pos'][i])/(now-old['time'])+.6*old['velocity'][i] for i in (0,1))
        self.tracks[role]={'pos':pos,'size':size(p),'time':now,'velocity':velocity}

    def _verify(self,detections,pts,result,used,now):
        # Require independent, persistent evidence. A duplicate label never
        # justifies exchanging two roles.
        evidence={}
        for i,d in enumerate(detections):
            if d.get('confidence',0)>=max(.92,self.cfg.get('handedness_confidence',.7)) and d.get('label') in ('Left','Right'):
                evidence[control_side(d['label'],self.cfg.get('swap_handedness',False))]=i
        if len(evidence)!=len(pts):
            self.votes=0
            return
        if len(pts)==2 and math.dist(center(pts[0]),center(pts[1]))<.65*max(map(size,pts)):
            self.votes=0
            return
        wrong=tuple(sorted(role for role,p in result.items() if role not in evidence or pts[evidence[role]] is not p))
        if not wrong:
            self.votes=0
            return
        pair=len(pts)==2
        conflict=(pair,wrong if not pair else None)
        if conflict!=self.conflict or now-self.last_vote>.12:
            self.votes=0
        self.conflict=conflict
        self.last_vote=now
        self.votes+=1
        fast=now<=self.review_until
        if self.votes<(3 if pair else 4 if fast else 5):
            return
        self.correction=dict(reason='dual_conflict' if pair else 'two_to_one' if fast else 'single_conflict',
                             frames=self.votes,old=list(wrong),scores=[d['confidence'] for d in detections])
        self.tracks.clear()
        self.pending.clear()
        self.blocked_roles.clear()
        self.reasons.clear()
        self.votes=0
        result.clear()
        for role,i in evidence.items():
            self._remember(role,pts[i],now)
            result[role]=pts[i]
            used.add(i)

    def update(self,detections,now):
        # Each detection is {points, label, confidence}; use labels to acquire, motion to maintain.
        pts=[d['points'] for d in detections]
        self.ambiguous=False
        self.blocked_roles=set()
        self.reasons={}
        self.correction=None
        if self.last_count==2 and len(pts)==1:
            self.review_until=now+.5
        self.last_count=len(pts)
        if not pts:
            self.votes=0
            self.pending.clear()
            self.status='等待手入镜，单手也可操作'
            return {}
        def cost(role,p):
            tr=self.tracks[role]
            dt=min(.08,max(0,now-tr['time']))
            predicted=tuple(tr['pos'][i]+tr['velocity'][i]*dt for i in (0,1))
            return math.dist(predicted,center(p))/max(size(p),tr['size']) + .3*abs(math.log(size(p)/tr['size']))
        result={}
        used=set()
        recent=[role for role,t in self.tracks.items() if now-t['time']<=self.cfg.get('role_recent_seconds',.35)]
        costs={(role,i):cost(role,p) for role in recent for i,p in enumerate(pts)}
        # Preserve confident ongoing tracks first. One uncertain hand must not stop the other.
        for role,i in sorted(costs,key=lambda key:costs[key]):
            if role in result or i in used: continue
            value=costs[role,i]
            if value>self.cfg.get('role_match_distance',1.8): continue
            alternatives=[v for (r,j),v in costs.items() if (r==role and j!=i and j not in used) or (j==i and r!=role and r not in result)]
            if alternatives and min(alternatives)-value<.35:
                self.blocked_roles.add(role)
                continue
            p=pts[i]
            self._remember(role,p,now)
            result[role]=p; used.add(i)
            self.blocked_roles.discard(role)
        # New hands bind immediately. Lost tracks require a brief stable return.
        stale=[role for role in ('Left','Right') if role not in result]
        # A recent track can jump outside the motion radius. Don't wait for it
        # to expire before starting a new, independently confirmed match.
        inferred=set()
        choices={role:[] for role in stale}
        for i,p in enumerate(pts):
            if i in used: continue
            d=detections[i]
            label=d.get('label')
            confident=label in ('Left','Right') and d.get('confidence',0)>=self.cfg.get('handedness_confidence',.7)
            role=control_side(label,self.cfg.get('swap_handedness',False)) if confident else None
            if role in choices and role not in self.blocked_roles:
                choices[role].append(i)
            elif len(result)==1 and len(pts)==2 and not self.blocked_roles:
                # One firmly tracked hand and a distinct second palm. Label
                # flips on the returning hand must not strand it indefinitely.
                other=next(iter(result.values()))
                anchor=detections[next(iter(used))]
                if (anchor.get('confidence',0)>=.92 and anchor.get('label') in ('Left','Right')
                    and control_side(anchor['label'],self.cfg.get('swap_handedness',False)) not in result):
                    self.reasons[i]='正在复核双手身份'
                    continue
                if math.dist(center(p),center(other))>.8*max(size(p),size(other)):
                    choices[stale[0]].append(i)
                    inferred.add(i)
                else:
                    self.reasons[i]='手掌重叠'
            else:
                self.reasons[i]='轨迹重叠' if self.blocked_roles else '左右置信度低' if not confident else '标签冲突'
        for role in stale:
            indices=choices[role]
            if len(indices)!=1:
                self.pending.pop(role,None)
                if indices:
                    self.blocked_roles.add(role)
                    for j in indices: self.reasons[j]='双手标签相同'
                continue
            i=indices[0]; p=pts[i]; pos=center(p)
            pending=self.pending.get(role)
            if role in self.tracks or i in inferred:
                # Compare consecutive frames, not the starting position:
                # the hand may be moving throughout the confirmation period.
                if pending is None or now-pending['last']>.25 or math.dist(pending['pos'],pos)>size(p)*1.2:
                    pending=self.pending[role]={'since':now}
                pending.update(pos=pos,last=now)
                if now-pending['since']<self.cfg.get('role_reacquire_seconds',.12):
                    self.reasons[i]='确认另一只手' if i in inferred else '重新追踪中'
                    continue
            self._remember(role,p,now)
            result[role]=p; used.add(i)
        self._verify(detections,pts,result,used,now)
        for role in result: self.pending.pop(role,None)
        for role in result: self.blocked_roles.discard(role)
        self.ambiguous=bool(self.blocked_roles) or (len(used)<len(pts))
        if len(result)==2: self.status='角色已恢复：移动 / 射击'
        elif 'Left' in result: self.status='移动手已匹配；射击手等待返回'
        elif 'Right' in result: self.status='射击手已匹配；移动手等待返回'
        else: self.status='身份不清，请稍微分开或转腕'
        if self.reasons:
            self.status='灰色：'+next(iter(self.reasons.values()))
        return result
