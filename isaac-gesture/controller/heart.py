"""Broad two-hand heart geometry; no contact, motion, or exact silhouette required."""
import math


def dist(a,b):
    return math.dist(a[:2],b[:2])


def heart_pose(hands, sensitivity=50):
    if len(hands)!=2:
        return False, '双手都需入镜'
    a,b=sorted(hands,key=lambda p:p[0][0])
    scale=max(1,(max(dist(a[0],a[9]),dist(a[5],a[17]))+
                 max(dist(b[0],b[9]),dist(b[5],b[17])))/2)
    t=sensitivity/100
    pair_limit=.35+.70*t
    if dist(a[8],b[8])/scale>pair_limit:
        return False,'让两侧食指尖靠近'
    if dist(a[4],b[4])/scale>pair_limit:
        return False,'让两侧拇指尖靠近'
    ix,iy=(a[8][0]+b[8][0])/2,(a[8][1]+b[8][1])/2
    tx,ty=(a[4][0]+b[4][0])/2,(a[4][1]+b[4][1])/2
    height=(ty-iy)/scale
    if not .30 <= height <= 2.8 or abs(ix-tx)/scale > .65+.65*t:
        return False,'食指在上、拇指在下'
    if not (a[0][0] < min(ix,tx)-scale*.25 and b[0][0] > max(ix,tx)+scale*.25):
        return False,'两侧手掌向外展开'
    for p,sign in ((a,1),(b,-1)):
        if not .4 <= dist(p[8],p[4])/scale <= 3:
            return False,'拇指与食指之间留空'
        # Both index and thumb must point inward; rejects neighboring point/fist poses.
        if sign*(p[8][0]-p[5][0])/scale < .10 or sign*(p[4][0]-p[2][0])/scale < .10:
            return False,'两手拇指、食指向中间围拢'
    return True,'爱心形状已识别'


class Heart:
    def __init__(self):
        self.since=None
        self.status='双手围成大致爱心即可'
        self.progress=0

    def update(self,hands,now,sensitivity):
        candidate,hint=heart_pose(list(hands.values()),sensitivity)
        delay=.38-.20*sensitivity/100
        if not candidate:
            self.since=None
            self.progress=0
            self.status=hint
            return False,False
        if self.since is None:
            self.since=now
        self.progress=min(1,(now-self.since)/delay)
        self.status='爱心确认中 %d%%'%round(self.progress*100) if self.progress<1 else '爱心已确认，松开后再触发'
        return self.progress>=1,True
