"""Chinese sliders drawn with a Windows font; avoids ANSI HighGUI trackbar labels."""
from pathlib import Path

LABELS=(('move','移动灵敏度'),('shoot','射击灵敏度'),('peace','比耶灵敏度'),('heart','爱心灵敏度'))


class SliderPanel:
    width=340
    def __init__(self, values, change):
        self.values,self.change=values,change
        self.offset=640
        self.drag=None
        self.cached=None
        self.cache_key=None
        self.font=None
        self.thumb=True


    def mouse(self,event,x,y,flags):
        x-=self.offset
        if event==4 and self.drag is None and 20<=x<=320 and 600<=y<=644:
            if hasattr(self,'toggle_thumb'): self.toggle_thumb()
            return True
        if event==4 and self.drag is None and 20<=x<=320 and 440<=y<=480:
            if hasattr(self,'swap'): self.swap()
            return True
        if event==1 and 20 <= x <= 320:
            for i,(key,label) in enumerate(LABELS):
                if abs(y-(75+i*70)) <= 18:
                    self.drag=key
                    break
        if self.drag is not None:
            if event in (0,1,4):
                self.change(self.drag,max(0,min(100,round((x-25)*100/290))))
            if event==4 or (event==0 and not flags & 1):
                self.drag=None
            return True
        return x >= 0

    def render(self, height, heart_status, dry_run, role_status='',input_status='',timing='',controls_only=False):
        import numpy as np
        from PIL import Image, ImageDraw, ImageFont
        if self.font is None:
            fonts=[Path('C:/Windows/Fonts/msyh.ttc'),Path('C:/Windows/Fonts/simhei.ttf')]
            self.font=ImageFont.truetype(str(next(p for p in fonts if p.exists())),18)
        key=(height,self.thumb,tuple(self.values.items()),heart_status,dry_run,role_status,input_status,timing,controls_only)
        if key != self.cache_key:
            img=Image.new('RGB',(self.width,height),(28,33,43))
            d=ImageDraw.Draw(img)
            d.text((20,9),'实时调节：向右更灵敏',font=self.font,fill='white')
            for i,(name,label) in enumerate(LABELS):
                y=75+i*70
                d.text((20,y-37),f'{label}：{self.values[name]}',font=self.font,fill='white')
                d.line((25,y,315,y),fill=(90,100,118),width=6)
                x=25+round(290*self.values[name]/100)
                d.line((25,y,x,y),fill=(50,175,235),width=6)
                d.ellipse((x-8,y-8,x+8,y+8),fill=(100,210,255))
            for y,text in [(310,'左小指主动 / 双手心切换模式'),(340,heart_status),
                           (380,'手部身份：'),(410,role_status),
                           (495,input_status),(530,'调试模式：不会控制游戏' if dry_run else '游戏模式：仅游戏前台发送按键'),
                           (565,'仅移动射击  '+timing if controls_only else timing)]:
                d.text((20,y),text,font=self.font,fill=(220,225,235))
            d.rectangle((20,440,320,480),fill=(45,95,145))
            d.text((65,449),'左右反了？互换并暂停',font=self.font,fill='white')
            d.rectangle((20,600,320,644),fill=(24,106,90) if self.thumb else (62,71,87))
            d.text((44,610),'拇指释放：'+('开' if self.thumb else '关')+'    点击切换',font=self.font,fill='white')
            self.cached=np.asarray(img)[:,:,::-1].copy()
            self.cache_key=key
        return self.cached

    def report_image(self,width,reports,now):
        from PIL import Image,ImageDraw
        import numpy as np
        if now<getattr(self,'refresh',0) and self.strip.shape[1]==width:
            return self.strip
        self.refresh=now+.09
        img=Image.new('RGB',(640,142),(18,24,32))
        draw=ImageDraw.Draw(img)
        font=self.font.font_variant(size=16)
        for side,label,y in [('Left','移动',3),('Right','射击',73)]:
            r=reports[side]
            message=r['reason']
            if r['remaining_ms']: message+=f"  还需 {r['remaining_ms']} ms"
            draw.text((10,y),label+'  '+message,font=font,fill='#6be4ac' if r['direction'] is not None else '#ffcb77')
            if 'reach' in r:
                a,b,c,d=r['reach']
                low,angle,high=r['limits']
                draw.text((10,y+21),f"食指伸展 {a:.3f} ≥ {low:.3f} 才通过    关节角 {r['pip']:.1f}°  要求 ≥ {angle:.1f}°",font=font,fill='white')
                draw.text((10,y+42),f"中指 {b:.3f}    无名指 {c:.3f}    小指 {d:.3f}    直指门限 {high:.3f} 且双关节 ≥150°",font=font,fill='#bcd0e6')
        if width!=640: img=img.resize((width,142))
        self.strip=np.asarray(img)[:,:,::-1].copy()
        return self.strip
