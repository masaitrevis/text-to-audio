"""Encoding contract for both renderers. Check the output before publishing it."""
import json
import subprocess
from fractions import Fraction

from .writing import cache_key, save

SIZES = ((1920,1080), (1080,1920))
VERSION = 'hd-cast-1'


def scale(vertical):
    w,h = SIZES[vertical]
    return (f'scale={w}:{h}:flags=bicubic:in_color_matrix=bt601:out_color_matrix=bt709,'
            'setsar=1,format=yuv420p')


def encoder(length, vertical):
    # No B-pyramid so decoding reordering costs only one frame at 25 fps.
    return ['-map_metadata','-1','-map_chapters','-1','-c:v','libx264','-threads','3',
            '-preset','veryfast','-profile:v','high','-pix_fmt','yuv420p','-crf','18',
            '-color_primaries','bt709','-color_trc','bt709','-colorspace','bt709',
            '-maxrate','12M','-bufsize','16M','-g','13','-bf','2',
            '-x264-params','open-gop=0:b-pyramid=none:cabac=1',
            '-c:a','aac','-profile:a','aac_low','-ar','48000','-ac','2','-b:a','384k',
            '-movflags','+faststart','-use_editlist','1' if vertical and length>89.9 else '0',
            '-t',f'{length:.6f}']


def inspect(path, length, vertical=None):
    data=json.loads(subprocess.check_output([
        'ffprobe','-v','error','-show_entries',
        'format=duration,format_name,size:stream=codec_name,codec_type,width,height,profile,'
        'pix_fmt,avg_frame_rate,sample_rate,channels,field_order,color_space,duration,start_time,bit_rate',
        '-of','json',str(path)]))
    fmt=data['format']
    seconds=float(fmt['duration'])
    tracks=data['streams']
    audio=[s for s in tracks if s['codec_type']=='audio']
    video=[s for s in tracks if s['codec_type']=='video']
    if len(audio)!=1 or len(tracks)!=(1 if vertical is None else 2):
        raise ValueError('Unexpected number of audio or video tracks.')
    if abs(seconds-length)>.24 or any(abs(float(s['duration'])-length)>.24 for s in tracks):
        raise ValueError('Incomplete export. Check the recording duration and try again.')
    a=audio[0]
    report=dict(duration=seconds,bytes=int(fmt['size']),audio=a['codec_name'],channels=a['channels'],
                rate=int(a['sample_rate']),kbps=round(int(a.get('bit_rate',0))/1000))
    if vertical is None:
        if fmt['format_name']!='mp3' or a['codec_name']!='mp3' or a['channels'] not in (1,2):
            raise ValueError('Invalid MP3 audio track.')
        return report
    if not (len(video)==1 and 'mp4' in fmt['format_name'].split(',') and
            a['codec_name']=='aac' and a['profile']=='LC' and report['rate']==48000 and a['channels']==2):
        raise ValueError('Expected MP4 with stereo AAC-LC audio.')
    v=video[0]
    if not (v['codec_name']=='h264' and v['profile']=='High' and v['pix_fmt']=='yuv420p' and
            v['field_order']=='progressive' and v['color_space']=='bt709' and
            (v['width'],v['height'])==SIZES[vertical] and float(v['start_time'])<=.05 and
            abs(float(Fraction(v['avg_frame_rate']))-25)<.1):
        raise ValueError('The video does not match the HD upload preset.')
    with path.open('rb') as f:
        if b'moov' not in f.read(256):
            raise ValueError('MP4 fast start is missing.')
    if seconds>43200 or report['bytes']>256_000_000_000:
        raise ValueError('Split the video into shorter episodes for upload.')
    report.update(width=v['width'],height=v['height'],fps=25,video='h264',vertical=vertical)
    if vertical:
        report['spotifyClip']=15<=seconds<=90 and report['bytes']<1_000_000_000
    return report


def signature(cfg,path):
    stat=path.stat()
    return cache_key(VERSION,cfg.get('voiceA'),cfg.get('voiceB'),cfg['mode'],stat.st_size,stat.st_mtime_ns)


def remember(path,cfg,report):
    save(path.with_suffix(path.suffix+'.check.json'),json.dumps(dict(key=signature(cfg,path),report=report)))


def checked(path,cfg):
    try:
        info=json.loads(path.with_suffix(path.suffix+'.check.json').read_text())
        if info['key']==signature(cfg,path):
            return info['report']
    except (FileNotFoundError, KeyError, ValueError):
        pass
    return None
