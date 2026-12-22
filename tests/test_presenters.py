import os
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
import secrets
from fastapi.testclient import TestClient
from studio import app, access, presenters, audio, media, writing, exports, upgrade


class StudioTests(unittest.TestCase):
    def test_owner(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            secret=root/'setup'
            code=secrets.token_urlsafe(22)
            secret.write_text(code)
            host='testserver'
            url='https://'+host
            with patch.object(app,'ROOT',root),patch.dict(os.environ,STUDIO_HOST=host,STUDIO_SETUP_FILE=str(secret)),patch.object(access,'sessions',{}):
                client=TestClient(app.app,base_url=url,headers={'Origin':url})
                for path in ('/api','/web/app.js','/files/xyz/script.txt','/api/voice/slt'):
                    self.assertEqual(client.get(path).status_code,401)
                pw=secrets.token_urlsafe(24)
                for origin in ('null', 'https://wrong.test'):
                    result=client.post('/login',headers={'Origin':origin},data=dict(code=code,password=pw))
                    self.assertEqual(result.status_code,403)
                    self.assertFalse((root/'.owner').exists())
                self.assertEqual(client.post('/login',data=dict(code='invalid',password=pw)).status_code,401)
                self.assertEqual(client.post('/login',data=dict(code=code,password=pw)).status_code,200)
                self.assertNotIn(pw,(root/'.owner').read_text())
                self.assertEqual(client.get('/api').status_code,200)
                self.assertEqual(client.post('/logout').status_code,200)
                self.assertEqual(client.get('/api').status_code,401)
                self.assertEqual(client.post('/login',data=dict(code=code,password=pw+'z')).status_code,401)
                self.assertEqual(client.post('/login',data=dict(password=pw)).status_code,200)
                self.assertEqual(client.post('/api/projects',headers={'Origin':'https://wrong.test'}).status_code,403)

    def test_pose(self):
        self.assertEqual(presenters.pose(1,0,False,.95)[0],0)
        self.assertEqual(presenters.pose(1,0,True,0)[0],0)
        self.assertGreater(presenters.pose(1,0,True,.95)[0],0)
        s=presenters.Scene({'title':'Light','mode':'reading'},True)
        self.assertNotEqual(s.frame(1,'A',.5).tobytes(),s.frame(1,'B',.5).tobytes())

    def test_cast(self):
        self.assertEqual(set(writing.VOICES+writing.NEURAL),presenters.MALE|presenters.FEMALE)
        self.assertFalse(presenters.MALE & presenters.FEMALE)
        for voice in writing.NEURAL+writing.VOICES:
            male=voice in ('rms','awb','kal16','kal') or voice.startswith(('am_','bm_'))
            self.assertEqual(presenters.cast(dict(voiceA=voice, voiceB=voice)),(male,male))
        cfg=dict(title='Radio',mode='book',voiceA='bm_george',voiceB='af_heart')
        for vertical in (True,False):
            scene=presenters.Scene(cfg,vertical)
            self.assertEqual(scene.male,(True,False))
            other=presenters.Scene(dict(cfg,voiceA='af_heart'),vertical)
            self.assertNotEqual(scene.frame(1,'A',.3).tobytes(),other.frame(1,'A',.3).tobytes())
        mixed=presenters.Scene(dict(cfg,mode='reading'),True)
        self.assertEqual(mixed.positions(1),[(1,360)])
        self.assertNotEqual(presenters.portrait(True,0),presenters.portrait(False,0))

    def test_host_video(self):
        with tempfile.TemporaryDirectory() as td:
            root=Path(td)
            audio.ff(root,'-f','lavfi','-i','sine=frequency=330:duration=4','episode.mp3')
            cfg={'title':'Radio','mode':'reading','voiceA':'bm_george','voiceB':'af_heart'}
            turns=[dict(speaker='A',text='Good morning.',start=0,end=2),
                   dict(speaker='B',text='Welcome.',start=2,end=4)]
            a=media.video(root,cfg,turns,style='hosts')
            b=media.video(root,cfg,turns,1,3,style='hosts')
            self.assertEqual(a,'episode-hosts.mp4')
            self.assertEqual(b,'clip-1000-3000-hosts.mp4')
            for filename,expected in [(a,4),(b,3)]:
                self.assertAlmostEqual(audio.duration(root/filename),expected,delta=.1)
                info=exports.checked(root/filename,cfg)
                self.assertEqual(info['width'],1920 if filename==a else 1080)
                self.assertEqual(info['rate'],48000)
                self.assertIsNone(exports.checked(root/filename,dict(cfg,voiceA='af_sarah')))
            self.assertFalse(info['spotifyClip'])
            import json
            (root/'job.json').write_text(json.dumps(cfg))
            (root/'timeline.json').write_text(json.dumps(turns))
            media.cover(root,dict(cfg,art=False))
            (root/(b+'.check.json')).unlink()
            before=(root/b).stat().st_ino
            upgrade.upgrade(root,root/b)
            self.assertEqual((root/b.replace('.mp4','.original.mp4')).stat().st_ino,before)
            self.assertNotEqual((root/b).stat().st_ino,before)
            self.assertTrue(exports.checked(root/b,cfg))
            self.assertIsNone(upgrade.progress(root))
