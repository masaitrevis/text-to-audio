import json
import os
import subprocess
import wave
from pathlib import Path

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


def synth(cache, voice, text):
    if voice not in VOICES + NEURAL:
        raise ValueError('Unknown voice.')
    engine = 'flite' if voice in VOICES else os.getenv('KOKORO_URL', '')
    key = cache_key('v1', engine, voice, text)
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
                response = httpx.post(engine.rstrip('/') + '/v1/audio/speech', timeout=300,
                    json=dict(model='kokoro',input=text,voice=voice,response_format='wav'))
                source.write_bytes(response.raise_for_status().content)
                inputs = ['-f','wav','-i',source.name]
            ff(cache, *inputs, '-af','apad=pad_dur=0.15','-ar','24000','-ac','1',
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
        filename, seconds = synth(root/'cache', cfg['voice'+host], line)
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
    filters = ['highpass=f=70', 'acompressor=threshold=0.12:ratio=2:makeup=1.4']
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
