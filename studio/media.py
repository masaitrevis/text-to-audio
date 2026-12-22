"""Local cover layout, timed captions and video exports."""
import base64
import io
import math
import os
import re
import textwrap
from pathlib import Path

import httpx
from PIL import Image, ImageDraw, ImageFont, ImageOps

from . import exports
from .audio import ff
from .writing import api_key, save

INK = '#11142b'
MINT = '#a3f6d0'
PAPER = '#fff9ea'


def font(size, bold=True):
    return ImageFont.truetype('DejaVuSans-Bold.ttf' if bold else 'DejaVuSans.ttf', size)


def title_block(draw, title, x, y, width, height, size):
    for n in range(size, 9, -2):
        face = font(n)
        lines = textwrap.wrap(title, width=max(4, int(width/(n*.60))))
        if all(draw.textlength(l, font=face) < width for l in lines) and len(lines)*n*1.23 < height:
            break
    for line in lines:
        draw.text((x,y),line,font=face,fill=PAPER,anchor='lt')
        y += round(n*1.23)


def cover(root, cfg):
    photo = root/'illustration.png'
    if cfg.get('cast_cover'):
        from .presenters import Scene
        scene=Scene(dict(cfg,title=None),False)
        # Use the same cast and wardrobe as the video. Keep the title editable.
        frame=scene.frame(1.2,'A',.32)
        im=Image.new('RGB',(1600,1600),INK)
        if scene.solo:
            # Use the clean center of the studio behind the narrator.
            panel=frame.crop((175,0,1105,578))
            panel=panel.resize((1600,994),Image.Resampling.LANCZOS)
            im.paste(panel,(0,65))
        else:
            panel=frame.crop((0,0,1280,578)).resize((1600,723),Image.Resampling.LANCZOS)
            im.paste(panel,(0,300))
        d=ImageDraw.Draw(im)
        d.line((92,1090,1508,1090),fill=MINT,width=5)
        d.rounded_rectangle((72,54,590,150),radius=32,fill=INK)
        d.text((110,80),'N E X T B O T I C S',font=font(38),fill=MINT)
        title_block(d,cfg['title'],92,1150,1416,366,110)
        im.save(root/'cover.png')
        return
    if cfg['art'] and not photo.exists():
        prompt = ('Create square editorial cover art for a book podcast, no text, no logos. '
                  'Use rich cinematic lighting, graphic shapes and a strong central metaphor. '
                  'Book title: '+cfg['title']+'. Art direction: '+cfg.get('prompt',''))
        resp = httpx.post('https://api.openai.com/v1/images/generations',
            headers=api_key(), timeout=300,
            json={'model':os.getenv('OPENAI_IMAGE_MODEL','gpt-image-2.5-flare'),'prompt':prompt})
        raw = base64.b64decode(resp.raise_for_status().json()['data'][0]['b64_json'])
        with Image.open(io.BytesIO(raw)) as img:
            img.convert('RGB').save(photo)
    if cfg['art']:
        im = ImageOps.fit(Image.open(photo).convert('RGB'), (1600,1600))
        shade = Image.new('L',(1,1600))
        shade.putdata([max(0,min(240,int((y-720)*.47))) for y in range(1600)])
        im.paste(INK,(0,0,1600,1600),shade.resize(im.size))
    else:
        im = Image.new('RGB',(1600,1600),INK)
        d = ImageDraw.Draw(im)
        for i in range(400,0,-2):
            d.ellipse((800-i,563-i,800+i,563+i),fill=(251,166-i//5,75+i//8))
        for i in range(43):
            pts = [(x,round(740+9*i+90*math.sin(x/246+i/15)
                       +54*math.cos(x/129+i/13))) for x in range(0,1602,4)]
            d.polygon(pts+[(1600,1600),(0,1600)],fill=INK)
            d.line(pts,fill=(120+i*2,224-i*3,193+i),width=4)
    d = ImageDraw.Draw(im)
    label = 'AUDIOBOOK' if cfg['mode']=='book' else 'PODCAST'
    d.rounded_rectangle((86,82,764,162),radius=40,fill=INK)
    d.text((118,104),'NEXTBOTICS   /   '+label,fill=MINT,font=font(37),anchor='lt')
    title_block(d,cfg['title'],92,1130,1416,404,120)
    im.save(root/'cover.png')


def backdrop(root, vertical):
    im = Image.new('RGB',(1080,1920) if vertical else (1280,720),INK)
    d = ImageDraw.Draw(im)
    size = 782 if vertical else 516
    x,y = (149,190) if vertical else (70,102)
    art = Image.open(root/'cover.png').resize((size,size),Image.Resampling.LANCZOS)
    im.paste(art,(x,y))
    d.rectangle((x,y,x+size,y+size),outline='#434964',width=2)
    if vertical:
        d.text((540,110),'N E X T B O T I C S    /    O N   A I R',font=font(29),anchor='mm',fill=MINT)
        d.line((150,1230,930,1230),fill='#434964',width=2)
    else:
        d.text((671,140),'N E X T B O T I C S',font=font(29),fill=MINT)
        d.text((673,190),'BOOK STUDIO     /     NOW PLAYING',font=font(17,False),fill=PAPER)
        d.line((668,390,1210,390),fill='#434964',width=2)
    return im


def thumbnail(root,cfg):
    from .presenters import Scene
    scene=Scene(dict(cfg,title=None),False)
    image=scene.frame(1.2,'A',.38)
    draw=ImageDraw.Draw(image)
    title_block(draw,cfg['title'],60,593,1160,112,50)
    image.save(root/'thumbnail.tmp.jpg',quality=93,optimize=True)
    (root/'thumbnail.tmp.jpg').replace(root/'thumbnail.jpg')


def stamp(seconds):
    h, rem = divmod(round(seconds*1000),3600000)
    m, rem = divmod(rem,60000)
    s, ms = divmod(rem,1000)
    return f'{h:02d}:{m:02d}:{s:02d},{ms:03d}'


def captions(segments, start, stop, podcast=True):
    lines = []
    for turn in segments:
        if turn['end'] <= start or turn['start'] >= stop:
            continue
        parts = textwrap.wrap(turn['text'], 42)
        length = sum(len(x) for x in parts)
        cursor = turn['start']
        for part in parts:
            end = cursor+(turn['end']-turn['start'])*len(part)/length
            lo,hi = max(0,cursor-start),min(stop,end)-start
            if hi-lo > .04:
                prefix = turn['speaker']+'  ·  ' if podcast else ''
                clean = re.sub(r'[<>{}\\]', '', part)
                lines.append(f'{len(lines)+1}\n{stamp(lo)} --> {stamp(hi)}\n{prefix}{clean}\n\n')
            cursor = end
    return ''.join(lines)


def video(root, cfg, segments, start=0, length=None, check=None, style="cover", update=None):
    vertical = length is not None
    total = segments[-1]['end']
    if vertical and not (0 <= start < total and 3 <= length <= 90 and start+length <= total+.02):
        raise ValueError('Choose 3 to 90 seconds inside the recording.')
    length = length or total
    if length>43199.9:
        raise ValueError('Keep each video under 12 hours. Split the book into volumes.')
    name = f'clip-{round(start*1000)}-{round(length*1000)}' if vertical else 'episode'
    if style == 'hosts':
        name += '-hosts'
    path = root/(name+'.mp4')
    if path.exists() and exports.checked(path,cfg):
        return path.name
    save(root/(name+'.srt'), captions(segments,start,start+length,cfg['mode']!='book'))
    if style == 'hosts':
        from .presenters import render
        render(root,cfg,segments,start,length,name,vertical,check,update)
    else:
        bg = 'portrait.png' if vertical else 'wide.png'
        backdrop(root,vertical).save(root/bg)
        # ASS uses a 384x288 reference frame for style dimensions.
        style = ('FontName=DejaVu Sans,PrimaryColour=&H00F1FAFF,Outline=0,Shadow=0,Bold=1,'
                 'Alignment=10,MarginV=0,'+
                 ('FontSize=36,MarginL=20,MarginR=20' if vertical else 'FontSize=38,MarginL=8,MarginR=8'))
        # Render subtitles on a dedicated panel so they wrap within the safe area.
        panel = '880x460' if vertical else '554x246'
        pos = '100:1250' if vertical else '660:400'
        wave = '640x146' if vertical else '480x114'
        xy = '220:1040' if vertical else '700:255'
        graph = (f'[1:a]aresample=48000,showwaves=s={wave}:mode=cline:rate=25:colors=0xa3f6d0:scale=lin[w];'
                 f'[0:v][w]overlay={xy}:shortest=1[art];'
                 f"color=c=0x11142b:s={panel}:r=25,subtitles={name}.srt:force_style='{style}'[words];"
                 f'[art][words]overlay={pos}:shortest=1,{exports.scale(vertical)}[v]')
        ff(root, '-loop','1','-framerate','25','-i',bg,'-ss',f'{start:.3f}','-t',f'{length:.3f}',
           '-i','episode.mp3','-filter_complex_threads','2','-filter_complex',graph,'-map','[v]',
           '-map','1:a',*exports.encoder(length,vertical),name+'.tmp.mp4',check=check)
    temp = root/(name+'.tmp.mp4')
    report=exports.inspect(temp,length,vertical)
    if check:
        check()
    if path.exists():
        original=root/(name+'.original.mp4')
        if not original.exists():
            original.hardlink_to(path)
    temp.replace(path)
    exports.remember(path,cfg,report)
    return path.name
