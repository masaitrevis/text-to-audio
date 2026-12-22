"""NextBotics Book Studio. Single-user local server, one render worker."""
import json
import os
import re
import shutil
import threading
import uuid
from typing import Literal
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from fastapi import FastAPI, File, Form, HTTPException, Request, UploadFile
from fastapi.responses import Response, FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from pydantic import BaseModel, Field
from starlette.middleware.trustedhost import TrustedHostMiddleware

from . import books, writing, audio, media, presenters, exports, upgrade
from .access import authorize

ROOT = Path(os.getenv('STUDIO_DATA', 'projects')).resolve()
ROOT.mkdir(parents=True, exist_ok=True)
WEB = Path(__file__).parent/'web'
app = FastAPI(title='NextBotics Book Studio', docs_url=None, redoc_url=None)
app.add_middleware(TrustedHostMiddleware, allowed_hosts=[os.environ['STUDIO_HOST']] if os.getenv('STUDIO_HOST') else ['localhost','127.0.0.1','testserver'])
app.mount('/web', StaticFiles(directory=WEB), name='web')
pool = ThreadPoolExecutor(max_workers=1)
lock = threading.RLock()
preview_lock = threading.Lock()
active = {}
LIMIT = 100 * 1024 * 1024
MODES = {'book','reading','ollama','openai'}


@app.middleware('http')
async def local_only(request: Request, call_next):
    if os.getenv('STUDIO_HOST') and request.headers.get('host') != os.environ['STUDIO_HOST']:
        return JSONResponse({'detail':'Invalid host.'},400)
    response = await authorize(request,ROOT)
    if response is not None:
        return response
    if request.method not in ('GET','HEAD'):
        if request.headers.get('x-studio') != '1':
            return JSONResponse({'detail':'Use the local studio.'}, status_code=403)
        if int(request.headers.get('content-length', '0')) > LIMIT + 1024*1024:
            return JSONResponse({'detail':'Upload limit is 100 MB.'}, status_code=413)
    result = await call_next(request)
    result.headers['X-Content-Type-Options'] = 'nosniff'
    result.headers['Cache-Control'] = 'no-store'
    result.headers['Content-Security-Policy'] = "default-src 'self'; frame-ancestors 'none'; object-src 'none'"
    return result


def folder(key):
    if not re.fullmatch('[0-9a-f]{32}',key) or not (ROOT/key/'job.json').is_file():
        raise HTTPException(404,'Project not found.')
    return ROOT/key


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def status(root, state, message):
    writing.save(root/'state.json',json.dumps({'state':state,'message':message}))


def enqueue(root, task):
    with lock:
        if root in active:
            raise HTTPException(409,'Project is busy.')
        event = active[root] = threading.Event()
        status(root, 'busy', 'Queued')

    def check():
        if event.is_set():
            raise InterruptedError('Stopped. You can resume using the saved recordings.')

    def update(message):
        check()
        status(root, 'busy', message)

    def work():
        try:
            check()
            message = task(update,check)
            status(root,'ready',message)
        except Exception as exc:
            status(root,'error',str(exc)[:650] or type(exc).__name__)
        finally:
            with lock:
                active.pop(root,None)
    pool.submit(work)
    return {'id':root.name}


def voices():
    return (writing.NEURAL if os.getenv('KOKORO_URL') else []) + writing.VOICES


@app.get('/')
def home():
    return FileResponse(WEB/'index.html')


@app.get('/api')
def info():
    keys = sorted(ROOT.glob('*/job.json'),key=lambda x:x.stat().st_mtime,reverse=True)
    return dict(voices=voices(),presenters={v:presenters.gender(v) for v in voices()},
                localAI=bool(os.getenv('OLLAMA_URL') or not os.getenv('STUDIO_HOST')), cloud=bool(os.getenv('OPENAI_API_KEY')),
                secured=bool(os.getenv('STUDIO_HOST')), projects=[dict(id=p.parent.name,title=read(p)['title']) for p in keys])


@app.get('/api/presenter/{voice}/{seat}')
def portrait(voice: str, seat: Literal['A','B']):
    if voice not in voices():
        raise HTTPException(404)
    return Response(presenters.portrait(presenters.gender(voice)=='Male',int(seat=='B')),media_type='image/png')


@app.get('/api/voice/{voice}')
def preview(voice: str, delivery: str="conversation"):
    if delivery not in writing.DELIVERY:
        raise HTTPException(400, "Unknown delivery style.")
    if voice not in voices():
        raise HTTPException(404)
    cache = ROOT/'samples'
    cache.mkdir(exist_ok=True)
    with preview_lock:
        sample,_ = audio.synth(cache,voice,'Wait. Did you hear that? After all those years, the train was coming home!',delivery)
    return FileResponse(sample, media_type='audio/wav')


def prepare(root):
    cfg = read(root/'job.json')
    def task(update,check):
        update('Extracting text')
        text, note = books.prepare_text(books.extract(root/cfg['source']),cfg.get('skip_front',True))
        update(f'Preparing {len(text.split()):,} words')
        script = writing.plan(cfg,text,root/'cache',update)
        writing.save(root/'script.txt',script)
        return (note+' Review the script before recording.').strip()
    return enqueue(root,task)


@app.post('/api/projects')
def create(title:str=Form(...,max_length=100), mode:str=Form(...),
           minutes:int=Form(60,ge=1,le=60), voiceA:str=Form(''), voiceB:str=Form(''),
           skip_front:bool=Form(True), delivery:str=Form('conversation'),
           art:bool=Form(False), cast_cover:bool=Form(False), prompt:str=Form('',max_length=450),
           book:UploadFile|None=File(None), text:str=Form('')):
    voiceA,voiceB = voiceA or voices()[0], voiceB or voices()[1]
    if delivery not in writing.DELIVERY:
        raise HTTPException(400,'Unknown delivery style.')
    if mode not in MODES or not title.strip() or voiceA not in voices() or voiceB not in voices():
        raise HTTPException(400,'Check the title, format and voices.')
    if mode!='book' and voiceA==voiceB:
        raise HTTPException(400,'Choose a different voice for each host.')
    if mode=='ollama' and os.getenv('STUDIO_HOST') and not os.getenv('OLLAMA_URL'):
        raise HTTPException(400,'Local discussion is unavailable. Choose Reading room.')
    if art and cast_cover:
        raise HTTPException(400,'Choose one cover style.')
    if (mode=='openai' or art) and not os.getenv('OPENAI_API_KEY'):
        raise HTTPException(400,'Set OPENAI_API_KEY or choose local options.')
    if not book and not text.strip():
        raise HTTPException(400,'Provide a book or paste text.')
    if book and text.strip():
        raise HTTPException(400,'Use either a book or pasted text.')
    ext = Path(book.filename or '').suffix.lower() if book else '.txt'
    if ext not in ('.txt','.md','.pdf','.docx','.epub'):
        raise HTTPException(400,'Unsupported format.')
    if book and (book.size or 0)>LIMIT:
        raise HTTPException(413,'Upload limit is 100 MB.')
    root = ROOT/uuid.uuid4().hex
    (root/'cache').mkdir(parents=True)
    source = root/('source'+ext)
    if book:
        with source.open('wb') as output:
            shutil.copyfileobj(book.file,output)
    else:
        writing.save(source,text)
    cfg = dict(title=' '.join(title.split()),mode=mode,minutes=minutes,voiceA=voiceA,
               voiceB=voiceB,skip_front=skip_front,delivery=delivery,art=art,cast_cover=cast_cover,prompt=prompt,source=source.name)
    writing.save(root/'job.json',json.dumps(cfg))
    return prepare(root)


def outputs(root):
    names = ['script.txt','episode.mp3','cover.png','episode.srt','timeline.json','episode.mp4','episode-hosts.mp4','episode-hosts.srt']
    names += ['episode.original.mp4','episode-hosts.original.mp4','thumbnail.jpg']
    names += sorted(p.name for p in root.glob('clip-*') if p.suffix in ('.mp4','.srt') and '.tmp.' not in p.name)
    return [n for n in names if (root/n).exists()]


@app.get('/api/projects/{key}')
def project(key:str):
    root = folder(key)
    with lock:
        state = read(root/'state.json') if (root/'state.json').exists() else {'state':'busy'}
        if state['state']=='busy' and root not in active:
            state = dict(state='error',message='Interrupted. Retry to reuse cached work.')
        if root in active:
            state['state']='busy'
        result = dict(**state,config=read(root/'job.json'),files=outputs(root),id=key,
                      upgrade=upgrade.progress(root))
        result['checks']={n:info for n in result['files'] if n.endswith(('.mp4','.mp3'))
                          and (info:=exports.checked(root/n,result['config']))}
    if (root/'timeline.json').exists():
        result['duration'] = read(root/'timeline.json')[-1]['end']
    return result


@app.get('/files/{key}/{name}')
def files(key:str,name:str,download:bool=False):
    root = folder(key)
    if name not in outputs(root):
        raise HTTPException(404)
    return FileResponse(root/name,filename=name if download else None)


@app.post('/api/projects/{key}/retry')
def retry(key:str):
    root = folder(key)
    if (root/'script.txt').exists():
        raise HTTPException(409,'Use the recording or export buttons.')
    return prepare(root)


class Render(BaseModel):
    script: str = Field(min_length=1,max_length=7_000_000)
    video: bool = False
    style: Literal["cover","hosts"] = "cover"


@app.post('/api/projects/{key}/render')
def render(key:str, options:Render):
    root = folder(key)
    cfg = read(root/'job.json')
    def task(update,check):
        script = options.script.strip()
        writing.parse(script,cfg['mode'])
        if not (root/'script.txt').exists():
            raise ValueError('Wait for a draft before recording.')
        if script != (root/'script.txt').read_text(encoding='utf-8'):
            for name in outputs(root):
                if name not in ('script.txt','cover.png'):
                    (root/name).unlink()
            writing.save(root/'script.txt',script)
        if not (root/'timeline.json').exists() or not (root/'episode.mp3').exists():
            segments = audio.record(root,cfg,script,update,check)
        else:
            segments = read(root/'timeline.json')
        writing.save(root/'episode.srt',media.captions(segments,0,segments[-1]['end'],cfg['mode']!='book'))
        update('Creating cover art')
        if not (root/'cover.png').exists():
            media.cover(root,cfg)
        media.thumbnail(root,cfg)
        if options.video:
            migration=upgrade.progress(root)
            target='episode-hosts.mp4' if options.style=='hosts' else 'episode.mp4'
            if migration and migration['file']==target and (root/target).exists():
                return 'This video is already being updated. You can keep using your saved audio.'
            update('Rendering widescreen video')
            media.video(root,cfg,segments,check=check,style=options.style,update=update)
        return 'Recording ready. Play the episode or cut a clip.'
    return enqueue(root,task)


class Take(Render):
    voiceA: str
    voiceB: str
    delivery: str


@app.post('/api/projects/{key}/take')
def take(key:str, options:Take):
    """Record a separate version without invalidating existing exports."""
    with lock:
        original = folder(key)
        if original in active or not (original/'script.txt').exists():
            raise HTTPException(409,'Wait for the draft to finish.')
        cfg = read(original/'job.json')
        if options.voiceA not in voices() or options.voiceB not in voices() or options.delivery not in writing.DELIVERY:
            raise HTTPException(400,'Choose available voices and a delivery style.')
        if cfg['mode']!='book' and options.voiceA == options.voiceB:
            raise HTTPException(400,'Choose a different voice for each host.')
        try:
            writing.parse(options.script,cfg['mode'])
        except ValueError as exc:
            raise HTTPException(400,str(exc)) from exc
        root = ROOT/uuid.uuid4().hex
        cfg.update(voiceA=options.voiceA,voiceB=options.voiceB,delivery=options.delivery,
                   title=cfg['title'][:86]+' · New take',source='source.txt',art=False)
        (root/'cache').mkdir(parents=True)
        writing.save(root/'source.txt',options.script)
        writing.save(root/'script.txt',options.script.strip())
        if (original/'cover.png').exists() and not cfg.get('cast_cover'):
            shutil.copyfile(original/'cover.png',root/'cover.png')
        writing.save(root/'job.json',json.dumps(cfg))
        return render(root.name,options)


class Cut(BaseModel):
    style: Literal["cover","hosts"] = "cover"
    start: float = Field(ge=0,allow_inf_nan=False)
    length: float = Field(ge=3,le=90,allow_inf_nan=False)


@app.post('/api/projects/{key}/clip')
def clip(key:str, cut:Cut):
    root = folder(key)
    def task(update,check):
        if not (root/'timeline.json').exists() or not (root/'episode.mp3').exists():
            raise ValueError('Record the episode before exporting clips.')
        update('Rendering vertical clip')
        output = media.video(root,read(root/'job.json'),read(root/'timeline.json'),cut.start,cut.length,check,style=cut.style,update=update)
        return 'Ready: '+output
    return enqueue(root,task)


@app.post('/api/projects/{key}/stop')
def stop(key:str):
    root = folder(key)
    with lock:
        if root in active:
            active[root].set()
    return {'id':key}


@app.delete('/api/projects/{key}')
def delete(key:str):
    root = folder(key)
    with lock:
        if root in active:
            raise HTTPException(409,'Stop the job first.')
        shutil.rmtree(root)
    return {'deleted':key}
