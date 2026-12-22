"""Single-owner sign-in for the isolated HTTPS deployment."""
import asyncio
from collections import deque
import hashlib
import os
from pathlib import Path
import secrets
import time

from fastapi.responses import HTMLResponse, JSONResponse, RedirectResponse
from starlette.concurrency import run_in_threadpool

from .writing import save

COOKIE = '__Host-studio'
LIFE = 7 * 86400
sessions = {}
attempts = deque()
gate = asyncio.Lock()


def digest(password, salt):
    return hashlib.scrypt(password.encode(), salt=bytes.fromhex(salt), n=2**15,
                          r=8, p=1, maxmem=64*1024*1024).hex()


def form(first, error=''):
    setup = '''<label>One-time setup code<input type="password" required name="code"
                 autocomplete="one-time-code" maxlength="128"></label>''' if first else ''
    title = 'Set your password' if first else 'Welcome back'
    label = 'New password · 12 characters or more' if first else 'Password'
    auto = 'new-password' if first else 'current-password'
    submit = 'Activate studio' if first else 'Sign in'
    # The proxy sends no-referrer, which can turn the Origin of a form POST
    # into "null". Supply a referrer only within this origin on this page.
    body = f'''<!doctype html><html lang="en"><head><meta charset="utf-8">
    <meta name="referrer" content="same-origin">
    <meta name="viewport" content="width=device-width,initial-scale=1">
    <title>Sign in · NextBotics Book Studio</title>
    <style>body{{background:#142921;color:#152922;margin:0;display:grid;place-items:center;
    min-height:100svh;font:15px/1.6 system-ui}}main{{padding:36px;width:min(76vw,380px);
    border-radius:22px;background:#f7f7ef}}h1{{font:36px Georgia;margin:8px 0 24px}}
    b{{color:#176549;font-size:12px;letter-spacing:2px}}input,button{{display:block;
    padding:14px;width:100%;box-sizing:border-box;border:1px solid #c8d5cf;border-radius:10px;
    margin:6px 0 18px;font:16px system-ui}}button{{color:white;background:#176549;
    font-weight:bold;cursor:pointer}}p{{color:#983f21}}</style></head>
    <body><main><b>NEXTBOTICS / BOOK STUDIO</b><h1>{title}</h1>
    <form method="post" action="./login">{setup}<input type="hidden" name="username" value="owner">
    <label>{label}<input type="password" required minlength="12" maxlength="256"
    autocomplete="{auto}" name="password"></label>
    <p role="alert">{error}</p><button>{submit}</button></form></main></body></html>'''
    return HTMLResponse(body, status_code=401 if error else 200,
        headers={'Cache-Control':'no-store','X-Frame-Options':'DENY',
                 'Content-Security-Policy':"default-src 'none'; style-src 'unsafe-inline'; form-action 'self'; frame-ancestors 'none'"})


async def authorize(request, root):
    host = os.environ.get('STUDIO_HOST')
    if not host:
        return None
    if request.method not in ('HEAD','GET') and request.headers.get('origin') != 'https://' + host:
        return JSONResponse({'detail':'Invalid origin.'},403)
    token = request.cookies.get(COOKIE, '')
    now = time.monotonic()
    for key in list(sessions):
        if sessions[key] <= now:
            del sessions[key]
    path = request.url.path
    credentials = root/'.owner'
    if path == '/logout' and request.method=='POST':
        sessions.pop(token,None)
        response = JSONResponse({'ok':True})
        response.delete_cookie(COOKIE,secure=True,httponly=True,samesite='strict')
        return response
    if token in sessions:
        return None
    if path == '/login' and request.method=='POST':
        if int(request.headers.get('content-length','0')) > 2048 or not request.headers.get('content-type','').startswith('application/x-www-form-urlencoded'):
            return JSONResponse({'detail':'Invalid form.'},400)
        async with gate:
            first = not credentials.exists()
            while attempts and attempts[0]<now-60:
                attempts.popleft()
            if len(attempts)>=12:
                return form(first,'Please wait one minute before trying again.')
            attempts.append(now)
            fields=await request.form()
            password=fields.get('password','')
            if not 12<=len(password)<=256:
                return form(first,'Enter a password of 12 to 256 characters.')
            if first:
                setup=Path(os.getenv('STUDIO_SETUP_FILE','/run/secrets/activation'))
                if not setup.is_file():
                    return form(True,'Setup is unavailable.')
                expected=setup.read_bytes().strip()
                if len(expected)<20 or not secrets.compare_digest(expected,fields.get('code','').encode()):
                    return form(True,'That setup code is invalid.')
                salt=secrets.token_hex(16)
                hashed=await run_in_threadpool(digest,password,salt)
                save(credentials,salt+':'+hashed)
                credentials.chmod(0o600)
            else:
                salt,stored=credentials.read_text().split(':')
                candidate=await run_in_threadpool(digest,password,salt)
                if not secrets.compare_digest(stored,candidate):
                    return form(False,'That password is incorrect.')
            attempts.clear()
            token=secrets.token_urlsafe(32)
            sessions[token]=now+LIFE
            response=RedirectResponse('./',303)
            response.set_cookie(COOKIE,token,max_age=LIFE,secure=True,httponly=True,samesite='strict')
            return response
    if path in ('/','/login') and request.method=='GET':
        return form(not credentials.exists())
    return JSONResponse({'detail':'Sign in required.'},401,headers={'Cache-Control':'no-store'})
