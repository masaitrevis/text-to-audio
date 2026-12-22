"""One-off migration of saved exports. Existing media remains playable throughout."""
import json
import os
from pathlib import Path
import re
import tempfile
import time

from . import media, exports
from .writing import save


def progress(root):
    path=root/'upgrade.json'
    try:
        if time.time()-path.stat().st_mtime < 300:
            return json.loads(path.read_text())
    except FileNotFoundError:
        pass
    return None


def upgrade(root, path):
    cfg=json.loads((root/'job.json').read_text())
    if exports.checked(path,cfg):
        return
    match=re.fullmatch(r'(episode|clip-(\d+)-(\d+))(-hosts)?\.mp4',path.name)
    if not match:
        return
    mp3=root/'episode.mp3'
    initial=(mp3.stat().st_ino,path.stat().st_ino)

    def check():
        if (mp3.stat().st_ino,path.stat().st_ino)!=initial:
            raise InterruptedError('Project changed while exporting.')

    def report(message):
        save(root/'upgrade.json', json.dumps({'file':path.name,'message':message}))

    report('Preparing HD video')
    try:
        with tempfile.TemporaryDirectory(dir=root) as directory:
            work=Path(directory)
            for name in ('cover.png','episode.mp3','timeline.json'):
                (work/name).hardlink_to(root/name)
            turns=json.loads((work/'timeline.json').read_text())
            start,length=(int(match[2])/1000,int(match[3])/1000) if match[2] else (0,None)
            result=media.video(work,cfg,turns,start,length,check,
                               'hosts' if match[4] else 'cover',report)
            check()
            original=root/(path.stem+'.original.mp4')
            if not original.exists():
                original.hardlink_to(path)
            (work/result).replace(path)
            (work/(result+'.check.json')).replace(root/(result+'.check.json'))
            print('Checked and updated',path.name,flush=True)
    finally:
        (root/'upgrade.json').unlink(missing_ok=True)


def main():
    data=Path(os.environ['STUDIO_DATA'])
    queue=[]
    for job in data.glob('*/job.json'):
        root=job.parent
        if not (root/'timeline.json').exists() or json.loads((root/'state.json').read_text())['state']!='ready':
            continue
        cfg=json.loads(job.read_text())
        audio=root/'episode.mp3'
        turns=json.loads((root/'timeline.json').read_text())
        if audio.exists() and not exports.checked(audio,cfg):
            exports.remember(audio,cfg,exports.inspect(audio,turns[-1]['end']))
        if not (root/'thumbnail.jpg').exists():
            media.thumbnail(root,cfg)
        queue.extend(root.glob('*.mp4'))
    errors=0
    for path in sorted(queue,key=lambda f:f.stat().st_size if f.exists() else 0):
        try:
            upgrade(path.parent,path)
        except (FileNotFoundError, InterruptedError):
            print('Skipped changed project',flush=True)
        except Exception as exc:
            print('Unable to upgrade',path.name,type(exc).__name__,str(exc)[:140],flush=True)
            errors+=1
    if errors:
        raise SystemExit(1)


if __name__=='__main__':
    main()
