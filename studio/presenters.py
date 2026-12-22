"""Original illustrated hosts. Render a frame at a time with bounded memory."""
from array import array
from bisect import bisect_right
from functools import lru_cache
import io
import math
import random
import subprocess
import tempfile

from PIL import Image, ImageDraw, ImageFont, ImageOps

from . import exports

# Character design is chosen by the voice, direction by the host's seat.
MALE = {'rms','awb','kal16','kal','am_michael','am_puck','am_fenrir','am_adam','bm_george'}
FEMALE = {'slt','af_heart','af_bella','af_sarah','bf_emma'}


def gender(voice):
    if voice in MALE:
        return 'Male'
    if voice in FEMALE:
        return 'Female'
    raise ValueError('No presenter for this voice.')


def cast(cfg):
    voices = [cfg.get('voiceA','slt'),cfg.get('voiceB','rms')]
    return tuple(gender(v)=='Male' for v in voices)


INK = '#10132a'
MINT = '#80f2ce'
GOLD = '#ffbb65'
WHITE = '#fff7ec'
ACCENT = [GOLD, MINT]


@lru_cache(maxsize=32)
def font(n):
    return ImageFont.truetype('DejaVuSans-Bold.ttf', n)


class Pen:
    """Draw in local coordinates at double resolution for smooth edges."""
    def __init__(self, w, h, x, y):
        self.im = Image.new('RGBA',(w*2,h*2))
        self.d = ImageDraw.Draw(self.im)
        self.x, self.y = x, y

    def pt(self,x,y):
        return (round(2*(x+self.x)),round(2*(y+self.y)))

    def oval(self,x,y,w,h,c,outline=None,width=1):
        self.d.ellipse([self.pt(x-w,y-h),self.pt(x+w,y+h)], c, outline, width*2)

    def line(self,points,c,w):
        self.d.line([self.pt(*p) for p in points],c,w*2,joint='curve')

    def poly(self,points,c):
        self.d.polygon([self.pt(*p) for p in points],c)

    def box(self,x,y,w,h,r,c):
        self.d.rounded_rectangle([self.pt(x,y),self.pt(x+w,y+h)],r*2,c)

    def finish(self):
        return self.im.resize((self.im.width//2,self.im.height//2),Image.Resampling.LANCZOS)


def arc(cx,cy,rx,ry,start,end):
    return [(cx+rx*math.cos(t),cy+ry*math.sin(t))
            for t in [math.radians(start+i*(end-start)/32) for i in range(33)]]


@lru_cache(maxsize=4)
def head_base(b, seat):
    p = Pen(296,350,148,203)
    skin,light,shadow = ('#935133','#b46742','#622f2b') if b else ('#b66445','#d68255','#783631')
    hair = '#211929' if b==seat else '#422537'
    if b!=seat:
        skin,light,shadow=('#ad5739','#cc744f','#76372d') if b else ('#85472f','#a85d40','#572c2b')
    if not b and seat:
        for x,y,r in [(-68,-84,57),(-15,-112,59),(42,-91,49),(-73,23,61),(-70,76,43)]:
            p.oval(x,y,r,r,hair)
    if not b and not seat:
        # High braided bun, copper edge light and hairline.
        for x,y,r in [(-58,-146,43),(-22,-145,49),(-84,-121,32),(-40,-171,24),(0,-151,28)]:
            p.oval(x,y,r,r,hair,'#532d38',2)
        for i in range(6):
            p.line(arc(-43,-145,18+i*5,30+i*2,135,295),'#66353a',2)
        p.line([(-91,-101),(-47,-118),(-13,-123)],GOLD,8)
    p.oval(-8,-17,100,119,hair)
    p.oval(-3,-5,91,110,shadow)
    p.oval(7,0,85,103,skin)
    p.oval(24,3,68,94,light)
    p.oval(-80,17,20,30,skin)
    p.oval(-80,17,10,17,shadow)
    p.oval(54,30,24,10,'#ac573d' if b else '#c56349')
    p.oval(-26,31,18,8,'#995239' if b else '#bb5842')
    if b:
        p.poly([(-88,-12),(-94,-78),(-65,-115),(48,-97),(83,-72),(63,-62),
                (-30,-69),(-57,-45),(-60,-5)],hair)
        for i in range(9):
            x=-79+i*18
            p.oval(x,-86-16*math.cos(x/55),19,19,hair)
        p.line([(-72,-74),(-51,-91),(0,-96)],'#433145',4)
        p.poly([(-70,-6),(-52,32),(-25,51),(4,50),(24,43),(53,47),
                (73,42),(89,20),(82,73),(59,103),(26,116),(-9,109),
                (-42,87),(-65,50)],hair)
        p.oval(26,66,36,19,skin)
        p.line([(-46,71),(-22,95),(1,103)],'#513143',3)
    else:
        p.poly([(-85,2),(-99,-64),(-73,-97),(-5,-122),(51,-107),(85,-62),
                (49,-84),(5,-64),(-42,-49),(-65,-19),(-66,0)],hair)
        for i in range(6):
            p.line(arc(-11,-41,55+i*6,35+i*7,185,294),'#4a2a36',3)
        p.oval(-81,54,15,23,None,GOLD,4)
        p.oval(-81,31,5,5,'#ffe5ac')
    # Sculpted nose, cheek and rim light.
    p.poly([(29,-2),(42,28),(31,33),(21,30)],skin)
    p.line([(22,31),(34,34),(41,31)],shadow,3)
    p.line([(83,-37),(90,-13),(90,12)],'#e69968',3)
    # Over-ear headphones.
    p.line(arc(-5,-26,102,109,177,344),INK,17)
    p.line(arc(-5,-26,106,114,190,330),'#55627a',4)
    p.box(-121,-41,52,91,21,INK)
    p.box(-116,-34,38,78,17,'#38435f')
    p.box(-111,-26,28,63,13,'#181e34')
    p.line([(-104,-11),(-104,20)],ACCENT[seat],4)
    return p.im


@lru_cache(maxsize=128)
def head(b, seat, mouth, blink, raised, glance):
    p = Pen(296,350,148,203)
    p.im = head_base(b,seat).copy()
    p.d = ImageDraw.Draw(p.im)
    for x,rx in [(-14,16),(59,13)]:
        lift = 5 if raised else 0
        p.line([(x-rx-1,-20-lift),(x-5,-25-lift),(x+rx,-21-lift)],'#351c29',5)
        if blink:
            p.line(arc(x,1,rx,4,6,174),INK,3)
        else:
            p.oval(x,2,rx,9,'#fff3d9')
            p.oval(x+glance,2,7,9,'#35212b')
            p.oval(x+glance,2,4,6,INK)
            p.oval(x+glance+2,-1,2,2,WHITE)
            p.line(arc(x,2,rx+1,9,180,360),INK,3)
        if seat:
            p.oval(x,4,rx+10,22,None,'#222336',4)
            p.line([(x-rx,-9),(x-rx+8,-11)],'#f5c29d',2)
    if seat:
        p.line([(-71,-5),(-40,0)],INK,5)
        p.line([(11,0),(22,-2),(36,0)],INK,4)
    if not mouth:
        p.line(arc(26,52,20,9,10,165),'#52202b',4)
    else:
        width = [0,18,22,19,12][mouth]
        height = [0,5,9,14,11][mouth]
        p.oval(26,59,width+2,height+2,'#772839')
        p.oval(26,59,width,height,'#39192a')
        if mouth != 4:
            p.box(26-width+4,59-height+1,width*2-8,4,2,WHITE)
        if mouth > 1:
            p.oval(26,59+height-4,width*.58,3,'#e87871')
    result = p.finish()
    return ImageOps.mirror(result) if seat else result


@lru_cache(maxsize=4)
def torso(b,seat):
    p = Pen(480,302,240,-50)
    coat,shade,edge = ('#287275','#164650',MINT) if seat else ('#da623d','#a03c34',GOLD)
    p.box(-177,81,303,255,72,'#16192e')
    p.poly([(-197,310),(-166,180),(-135,151),(-54,119),(40,112),
            (121,151),(153,184),(198,309)],coat)
    p.poly([(-197,310),(-166,180),(-131,151),(-99,172),(-85,266),(-16,307)],shade)
    p.poly([(43,116),(111,158),(99,253),(149,310),(64,309)],shade)
    p.poly([(-62,114),(46,111),(85,155),(56,312),(-19,312)],'#efe3ca' if b else '#252336')
    p.box(-43,53,87,100,21,'#77392e')
    p.oval(1,148,43,18,'#77392e')
    p.poly([(-42,59),(47,56),(43,119),(-43,141)],'#4c2630')
    if b:
        p.poly([(-45,103),(-96,139),(-63,202),(-29,163)],'#379195')
        p.poly([(43,105),(75,144),(66,194),(36,163)],'#379195')
        p.line([(-32,169),(-9,277)],edge,3)
        p.line([(-134,216),(-72,206)],'#103a46',5)
    else:
        p.line([(-41,124),(-79,134),(-63,169),(-22,204),(0,310)],'#f18c50',15)
        p.line([(45,123),(75,147),(64,186),(47,225),(36,307)],'#f18c50',12)
        p.line([(-22,187),(-12,262)],'#ffe4bc',4)
        p.line([(55,181),(43,249)],'#ffe4bc',4)
        p.line([(-26,168),(2,194),(41,166)],GOLD,3)
        p.oval(2,195,6,6,GOLD)
    p.line([(-182,231),(-164,180),(-132,151),(-90,137)],edge,4)
    # Sleeves and resting hands.
    p.oval(-78,284,112,38,shade)
    p.box(-155,247,168,62,29,coat)
    p.box(-16,257,87,50,22,'#985135' if seat else '#c16a48')
    for j in range(3):
        p.line([(32+j*10,276),(39+j*10,291)],'#743933',2)
    result=p.finish()
    return ImageOps.mirror(result) if seat else result


@lru_cache(maxsize=2)
def microphone(b):
    p=Pen(280,235,0,0)
    for a,z in [((234,215),(174,128)),((174,128),(108,88))]:
        p.line([a,z],INK,21)
        p.line([a,z],'#555b74',4)
    p.oval(174,128,16,16,'#20243a')
    p.oval(174,128,7,7,'#9094a8')
    p.poly([(35,55),(63,14),(158,63),(130,116)],INK)
    p.line([(63,20),(149,65)],'#525975',5)
    p.line([(114,47),(88,92)],ACCENT[b],5)
    p.line([(126,54),(101,98)],'#343e5d',4)
    p.oval(55,37,37,37,'#25293e')
    p.line(arc(55,37,33,33,185,307),'#4b5066',3)
    for row in range(4):
        for col in range(6):
            p.oval(35+col*7,25+row*7,1,1,'#55566c')
    p.box(197,206,77,20,8,INK)
    im=p.finish()
    return ImageOps.mirror(im) if b else im


def room(w,h,desk,title,vertical,solo):
    im=Image.new('RGB',(w,h),INK)
    d=ImageDraw.Draw(im)
    rng=random.Random(73)
    # The city sits behind the sound booth's window.
    for y in range(desk):
        f=y/desk
        d.line((0,y,w,y),fill=(int(22+132*f*f),int(22+48*f),int(54+77*f)))
    for _ in range(100):
        x,y=rng.randrange(w),rng.randrange(desk//2)
        d.ellipse((x,y,x+1,y+1),fill='#b5bbdd')
    for i,tone in enumerate(['#483365','#302752','#1c1d39']):
        for x in range(-20,w,48):
            top=desk-rng.randint(70,230)-110+66*i
            d.rectangle((x,top,x+46,desk),fill=tone)
            if rng.random()<.4:
                d.line((x+17,top-20,x+17,top),fill=tone,width=2)
                d.ellipse((x+15,top-22,x+19,top-18),fill='#ff8e75')
            for yy in range(top+10,desk,15):
                for xx in range(x+6,x+40,11):
                    if rng.random()<.34:
                        d.rectangle((xx,yy,xx+5,yy+4),fill=rng.choice(['#df9c76','#726399','#5289a4']))
    for side in (0,1):
        width = 70 if vertical else 180
        x = w-width if side else 0
        d.rectangle((x,0,x+width,desk), fill='#16172f')
        for a in range(x+7,x+width-10,18):
            d.rectangle((a,0,a+10,desk),fill='#313048')
            d.line((a+1,0,a+1,desk),fill='#54425c',width=2)
        edge=x+4 if side else x+width-4
        d.line((edge,0,edge,desk),fill=ACCENT[side],width=4)
    if not vertical:
        for x in (w//2-174,w//2+174):
            d.rectangle((x-4,0,x+4,desk),fill=INK)
    if title is None:
        return im
    cx=260 if solo and not vertical else w//2
    y=73 if vertical else 39
    d.rounded_rectangle((cx-106,y,cx+106,y+40),20,'#15162e',outline='#51516d',width=2)
    d.ellipse((cx-86,y+14,cx-74,y+26),fill='#ff7358')
    d.text((cx+10,y+20),'N E X T B O T I C S',font=font(15),anchor='mm',fill=WHITE)
    if vertical:
        for size in range(43,15,-1):
            face=font(size)
            words=title.split()
            lines=['']
            for word in words:
                s=(lines[-1]+' '+word).strip()
                if d.textlength(s,font=face)>w-124:
                    lines.append(word)
                else:
                    lines[-1]=s
            if len(lines)<=3 and max(d.textlength(s,font=face) for s in lines)<=w-124:
                break
        for i,s in enumerate(lines[:3]):
            if d.textlength(s,font=face)>w-124:
                s=s[:45]+'…'
            d.text((cx,191+(i-(min(3,len(lines))-1)/2)*(size+5)),s,font=face,fill=WHITE,anchor='mm')
    else:
        label=title
        while d.textlength(label,font=font(23))> (430 if solo else 322):
            label=label[:-2]+'…'
        d.text((cx,106),label,font=font(23),anchor='mm',fill=WHITE)
    return im


def paste(im,layer,x,y):
    im.paste(layer,(round(x),round(y)),layer)


def pose(t,b,active,energy):
    phase=t+1.71*b
    blink = (phase+.13*math.sin(phase*2))%3.37<.15
    lift = active and (phase%1.7<.42 or energy>.78)
    glance=4 if phase%6.2<5.0 else 0
    mouth=0
    if active and energy>.06:
        mouth=4 if .24<energy<.72 and math.sin(t*27)>0 else min(3,1+int(energy*2.7))
    nod = math.sin(phase*2.2)*2.4
    if active:
        nod += energy*4+2.3*math.sin(t*9.3)
    else:
        nod += 5*max(0,math.sin(phase*2.6))**6
    return mouth,blink,lift,glance,round(4*math.sin(phase*1.5)),round(nod)


@lru_cache(maxsize=4)
def portrait(male,seat):
    image=Image.new('RGB',(300,340),INK)
    paste(image,torso(male,seat),-90,225)
    paste(image,head(male,seat,0,False,False,2),2,-6)
    out=io.BytesIO()
    image.resize((150,170),Image.Resampling.LANCZOS).save(out,'PNG')
    return out.getvalue()


class Scene:
    def __init__(self,cfg,vertical):
        self.male=cast(cfg)
        self.vertical=vertical
        self.solo=cfg['mode']=='book'
        self.w,self.h=(720,1280) if vertical else (1280,720)
        self.desk=830 if vertical else 530
        self.bg=room(self.w,self.h,self.desk,cfg['title'],vertical,self.solo)
        self.base={}
        self.front={}
        for b in (0,1):
            self.base[b]=self.bg.copy()
            self.front[b]=Image.new('RGBA',(self.w,self.h))
            for actor,x in self.positions(b):
                paste(self.base[b],torso(self.male[actor],actor),x-240,self.desk-237)
                paste(self.front[b],microphone(actor),x-345 if actor else x+65,self.desk-215)
            d=ImageDraw.Draw(self.front[b])
            y=self.desk
            d.rectangle((0,y,self.w,self.h),fill=INK)
            d.rectangle((0,y,self.w,y+47),fill='#543548')
            d.line((0,y,self.w,y),fill='#ce805d',width=4)
            d.line((0,y+41,self.w,y+41),fill='#85504d',width=3)
            if not vertical and not self.solo:
                for x in [560,628,700]:
                    d.rounded_rectangle((x-44,y-19,x+45,y+3),5,fill='#29283d')
                for i in range(15):
                    d.rectangle((520+i*17,y-14,530+i*17,y-10),fill=MINT if i%3 else GOLD)
            for actor,x in self.positions(b):
                x=x+(132 if actor else -132)
                d.ellipse((x-35,y+12,x+35,y+21),fill='#342136')
                d.ellipse((x-42,y-28,x-10,y+7),fill=None,outline=ACCENT[actor],width=7)
                d.rounded_rectangle((x-25,y-41,x+25,y+15),9,fill=ACCENT[actor])
                d.ellipse((x-24,y-42,x+24,y-33),fill='#4d3130',outline=WHITE,width=2)
                d.text((x,y-11),'N',font=font(22),fill=INK,anchor='mm')
        self.labels=[('NARRATOR' if self.solo else 'HOST '+k) for k in 'AB']

    def positions(self,b):
        if self.vertical or self.solo:
            return [(b,360 if self.vertical else 640)]
        return [(0,336),(1,944)]

    def frame(self,t,speaker,energy):
        b=int(speaker=='B')
        im=self.base[b].copy()
        d=ImageDraw.Draw(im)
        for actor,x in self.positions(b):
            active=actor==b
            m,blink,lift,gaze,dx,dy=pose(t,actor,active,energy)
            paste(im,head(self.male[actor],actor,m,blink,lift,gaze),x-148+dx,self.desk-287-203+dy)
        # Composite boom arms after the hosts, then light the speaking position.
        paste(im,self.front[b],0,0)
        for actor,x in self.positions(b):
            y=self.desk+23
            color=ACCENT[actor] if b==actor else '#aca1ae'
            d.rounded_rectangle((x-93,y-17,x+93,y+17),9,fill=INK)
            d.text((x-15,y),self.labels[actor],font=font(16),fill=color,anchor='mm')
            for j in range(5):
                v=energy if actor==b else 0
                a=1+round(v*(4+7*abs(math.cos(21*t+j))))
                d.line((x+46+j*7,y-a,x+46+j*7,y+a),fill=color,width=4)
        return im


def level(samples):
    pcm=array('h',samples)
    if not pcm:
        return 0.
    rms=math.sqrt(sum(x*x for x in pcm)/len(pcm))
    return min(1.,max(0.,(rms-135)/4700)**.62)


def render(root,cfg,turns,start,length,name,vertical,check,update):
    """Decode the final MP3 at 8 kHz. One 80 ms audio window drives each pose."""
    scene=Scene(cfg,vertical)
    count=math.ceil(length*12.5)
    ends=[s['end'] for s in turns]
    panel='640x235' if vertical else '1160x126'
    pos='40:895' if vertical else '60:584'
    size=57 if vertical else 74
    style=(f'FontName=DejaVu Sans,FontSize={size},PrimaryColour=&H00F1FAFF,'
           'Bold=1,Outline=0,Shadow=0,Alignment=10,MarginV=0,MarginL=8,MarginR=8')
    scale=exports.scale(vertical)
    graph=(f"color=c=0x11142b:s={panel}:r=25,subtitles={name}.srt:force_style='{style}'[sub];"
           f'[0:v]fps=25,format=yuv420p[scene];[scene][sub]overlay={pos}:shortest=1,'
           f'{scale}[out]')
    audio=['-ss',str(start),'-t',str(length),'-i','episode.mp3']
    decoder=['ffmpeg','-v','error','-nostdin',*audio,'-ar','8000','-ac','1','-f','s16le','-']
    encoder=['ffmpeg','-y','-v','error','-f','rawvideo','-pix_fmt','rgb24',
             '-s',f'{scene.w}x{scene.h}','-r','25/2','-i','pipe:0',*audio,
             '-filter_complex_threads','2','-filter_complex',graph,'-map','[out]','-map','1:a',
             *exports.encoder(length,vertical),name+'.tmp.mp4']
    with tempfile.TemporaryFile() as log, \
            subprocess.Popen(decoder,cwd=root,stdout=subprocess.PIPE,stderr=log) as dec, \
            subprocess.Popen(encoder,cwd=root,stdin=subprocess.PIPE,stderr=log) as enc:
        try:
            for i in range(count):
                if i%12==0 and check:
                    check()
                if i%(25 if vertical else 125)==0 and update:
                    update(f'Animating presenters · {int(100*i/count)}%')
                t=start+i*.08
                speaker=turns[min(len(turns)-1,bisect_right(ends,t+.04))]['speaker']
                strength=level(dec.stdout.read(1280))
                enc.stdin.write(scene.frame(t,speaker,strength).tobytes())
            enc.stdin.close()
            dec.stdout.read()
            if dec.wait() or enc.wait():
                raise BrokenPipeError()
        except BaseException as error:
            dec.kill()
            enc.kill()
            if isinstance(error,BrokenPipeError):
                log.seek(0)
                raise RuntimeError(log.read().decode(errors='replace')[-600:]) from error
            raise
