import json
import os
import subprocess
import wave

import httpx

from .writing import cache_key, NEURAL, parse, save, VOICES


def ff(folder, *args, check=None):
    cmd = ['ffmpeg', '-nostdin', '-hide_banner', '-loglevel', 'error', '-y', *map(str,args)]
    with subprocess.Popen(cmd, cwd=folder, stderr=subprocess.PIPE, stdout=subprocess.DEVNULL) as p:
        try:
            while True:
                try:
                    _, err = p.communicate(timeout=1)
                    break
                except subprocess.TimeoutExpired:
                    if check:
                        check()
        except BaseException:
            p.kill()
            p.wait()
            raise
    if p.returncode:
        raise RuntimeError('FFmpeg: ' + err.decode(errors='replace')[-650:])


def duration(path):
    return float(subprocess.check_output([
        'ffprobe','-v','error','-show_entries','format=duration',
        '-of','default=nw=1:nk=1',str(path)]))


def phrasing(text, delivery):
    """Change cadence around reactions and questions without shifting pitch."""
    rate, rest = {
        'conversation': (1.0, .17),
        'story': (.94, .28),
        'energy': (1.055, .12),
    }[delivery]
    ending = text.rstrip().rstrip('"’”')
    if ending.endswith(('...', '…', '—')):
        rate -= .04
        rest += .27
    elif ending.endswith('?'):
        rate -= .025
        rest += .12
    elif ending.endswith('!'):
        rate += .025
        rest = max(.08, rest-.04)
    elif len(text.split()) <= 5:
        rate -= .03
        rest += .07
    return round(rate,3), round(rest,3)


def synth(cache, voice, text, delivery='conversation'):
    if voice not in VOICES + NEURAL:
        raise ValueError('Unknown voice.')
    engine = 'flite' if voice in VOICES else os.getenv('KOKORO_URL', '')
    local = os.getenv('STUDIO_PROSODY') == '1'
    rate, rest = phrasing(text, delivery) if voice in NEURAL else (1., .15)
    key = (cache_key('neural-v2', engine, local, voice, text, delivery)
           if voice in NEURAL else cache_key('v1', engine, voice, text))
    path = cache / (key + '.wav')
    if not path.exists():
        temp = cache / (key + '.tmp.wav')
        source = cache / (key + '.txt')
        try:
            if voice in VOICES:
                save(source, text)
                inputs = ['-f','lavfi','-i',f'flite=textfile={source.name}:voice={voice}']
            else:
                if not engine:
                    raise ValueError('Set KOKORO_URL or select a built-in voice.')
                body = dict(model='kokoro',input=text,voice=voice,response_format='wav',speed=rate)
                if local:
                    body['delivery'] = delivery
                try:
                    response = httpx.post(engine.rstrip('/') + '/v1/audio/speech',
                                          json=body,timeout=300).raise_for_status()
                except httpx.HTTPError as exc:
                    raise RuntimeError('Neural speech is unavailable. Check the voice service and retry. '
                                       'Completed passages are saved.') from exc
                source.write_bytes(response.content)
                inputs = ['-f','wav','-i',source.name]
            ff(cache, *inputs, '-af',f'apad=pad_dur={rest}','-ar','24000','-ac','1',
               '-c:a','pcm_s16le',temp.name)
            temp.replace(path)
        finally:
            source.unlink(missing_ok=True)
            temp.unlink(missing_ok=True)
    with wave.open(str(path)) as wav:
        seconds = wav.getnframes()/wav.getframerate()
    return path, seconds


def record(root, cfg, script, update, check):
    turns = parse(script, cfg['mode'])
    segments, files, elapsed = [], [], 0.
    for i,(host,line) in enumerate(turns):
        check()
        if i % max(1,len(turns)//200) == 0:
            update(f'Recording {i+1} of {len(turns)}')
        filename, seconds = synth(root/'cache', cfg['voice'+host], line,
                                  cfg.get('delivery','conversation'))
        files.append("file 'cache/" + filename.name + "'")
        segments.append(dict(start=elapsed,end=elapsed+seconds,speaker=host,text=line))
        elapsed += seconds
    target = cfg['minutes'] * 60 if cfg['mode'] != 'book' else elapsed
    speed = elapsed / target
    if not .74 <= speed <= 1.30:
        raise ValueError(f'This draft records at {elapsed/60:.1f} min. Edit the script to about '
                         f'{round(len(script.split())/speed)} words and retry for a natural pace.')
    update('Mastering audio')
    save(root/'tracks.txt', '\n'.join(files)+'\n')
    # Keep natural dynamics. A limiter catches peaks when voices switch.
    neural = any(cfg['voice'+host] in NEURAL for host,_ in turns)
    filters = (['highpass=f=60','acompressor=threshold=0.2:ratio=1.6:attack=20:release=180:makeup=1.3',
                'alimiter=limit=0.93:level=0:latency=1'] if neural else
               ['highpass=f=70', 'acompressor=threshold=0.12:ratio=2:makeup=1.4'])
    if cfg['mode'] != 'book':
        filters += [f'atempo={speed:.9f}', 'apad', f'atrim=duration={target}']
    ff(root, '-f','concat','-safe','1','-i','tracks.txt','-af',','.join(filters),
       '-ar','48000','-ac','1','-c:a','libmp3lame','-b:a','128k',
       '-metadata','title='+cfg['title'],'master.tmp.mp3',check=check)
    length = duration(root/'master.tmp.mp3')
    if abs(length-target) > .2:
        raise RuntimeError('Unexpected audio duration. Check the source and retry.')
    for s in segments:
        s['start'] /= speed
        s['end'] /= speed
    (root/'master.tmp.mp3').replace(root/'episode.mp3')
    save(root/'timeline.json',json.dumps(segments, ensure_ascii=False))
    return segments
