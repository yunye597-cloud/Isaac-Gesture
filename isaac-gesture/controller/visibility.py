import math


def timeout_pose(hands):
    if len(hands)!=2:
        return False
    for bar,stem in (hands,hands[::-1]):
        def axis(p):
            return tuple(sum(p[j][i] for j in (8,12,16))/3-p[0][i] for i in (0,1))
        x,y=axis(bar)
        u,v=axis(stem)
        if abs(x)<2*abs(y) or -v<2*abs(u) or min(abs(x),-v)<20:
            continue
        if not .4<abs(x)/-v<2.5:
            continue
        # Three aligned fingers on each hand, with upright tips near the bar.
        if any((bar[j][0]-bar[0][0])/x<.68 or
               (stem[j][1]-stem[0][1])/v<.68 for j in (8,12,16)):
            continue
        if any(math.dist(p[9][:2],p[12][:2])<.55*math.dist(p[0][:2],p[9][:2])
               for p in (bar,stem)):
            continue
        t=(stem[0][0]+u-bar[0][0])/x
        gap=(stem[0][1]+v-bar[0][1]-t*y)/-v
        if .12<t<.91 and -.18<gap<.42 and stem[0][1]>bar[0][1]:
            return True
    return False


class PreviewToggle:
    def __init__(self):
        self.start=self.last=None
        self.latched=False

    def update(self,hands,now):
        if self.last is None or now-self.last>.20:
            self.start=None
        if not timeout_pose(hands):
            return False,self.last is not None and now-self.last<=.20
        if self.last is None or now-self.last>.55:
            self.latched=False
        self.last=now
        if self.start is None:
            self.start=now
        if not self.latched and now-self.start>=.75:
            self.latched=True
            return True,True
        return False,True
