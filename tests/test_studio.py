import json
import os
import subprocess
import tempfile
import time
import unittest
import zipfile
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from studio import app, books, media, writing

TEXT = ('Early in the morning, Nia looked out of the train window. The hills had turned blue. '
        'Her grandfather had left a small map on the table. The final station was marked in red. ')


class StudioTest(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root = Path(d.name)
        self.client = TestClient(app.app, headers={'X-Studio':'1'})
        p = patch.object(app,'ROOT',self.root)
        p.start()
        self.addCleanup(p.stop)

    def wait(self, url):
        for _ in range(3000):
            res = self.client.get(url).json()
            if res['state'] != 'busy':
                self.assertEqual(res['state'],'ready',res)
                return res
            time.sleep(.1)
        self.fail('Timed out')

    def test_book(self):
        text = (TEXT+'x'*600+' ')*800
        parts = list(books.chunks(text))
        self.assertTrue(max(map(len,parts)) <= 360)
        self.assertEqual(''.join(''.join(parts).split()),''.join(text.split()))
        self.assertEqual(writing.plan({'mode':'book'},text,None,None),text)

    def test_epub_order(self):
        p=self.root/'book.epub'
        with zipfile.ZipFile(p,'w') as z:
            z.writestr('META-INF/container.xml','<container><rootfile full-path="O/book.opf"/></container>')
            z.writestr('O/book.opf','<package><manifest><item id="z" href="z.html"/><item id="a" href="a.html"/></manifest>'
                       '<spine><itemref idref="z"/><itemref idref="a"/></spine></package>')
            z.writestr('O/a.html','<p>Last.</p>')
            z.writestr('O/z.html','<p>First.</p>')
        self.assertEqual(books.extract(p),'First.\nLast.')

    def test_dialogue(self):
        with patch('studio.writing.chat',return_value={'turns':[
            {'speaker':'A','text':TEXT*2},{'speaker':'B','text':TEXT*2}]}):
            script=writing.discussion('Train',TEXT*10,1,'ollama',self.root,lambda _:None)
        self.assertEqual([x[0] for x in script],['A','B'])
        with self.assertRaises(ValueError):
            writing.parse('A: only one speaker','reading')
        with self.assertRaises(ValueError):
            writing.reading('Book',TEXT,60)

    def test_boundaries(self):
        turns=[dict(start=5,end=10,speaker='B',text='One thought.')]
        clip=media.captions(turns,7,9)
        self.assertIn('00:00:00,000 --> 00:00:02,000',clip)
        with self.assertRaises(ValueError):
            media.video(self.root,{},turns,8,10)
        self.assertEqual(TestClient(app.app).post('/api/projects').status_code,403)
        self.assertEqual(self.client.get('/files/invalid/job.json').status_code,404)

    def test_offline(self):
        res=self.client.post('/api/projects',data=dict(title='The journey',mode='book'),
            files={'book':('book.txt',TEXT.encode())})
        self.assertEqual(res.status_code,200,res.text)
        key=res.json()['id']
        url='/api/projects/'+key
        self.wait(url)
        base='/files/'+key+'/'
        self.assertEqual(self.client.get(base+'source.txt').status_code,404)
        script=self.client.get(base+'script.txt').text
        self.assertEqual(script,TEXT.strip())
        self.client.post(url+'/render',json={'script':script,'video':True}).raise_for_status()
        state=self.wait(url)
        self.assertIn('episode.mp4',state['files'])
        self.assertIn('thumbnail.jpg',state['files'])
        self.assertEqual(state['checks']['episode.mp4']['width'],1920)
        self.assertEqual(state['checks']['episode.mp3']['audio'],'mp3')
        self.assertEqual(self.client.get('/api/presenter/rms/A').headers['content-type'],'image/png')
        self.assertEqual(self.client.get('/api/presenter/unknown/A').status_code,404)
        self.assertIn('attachment',self.client.get(base+'episode.mp4?download=true').headers['content-disposition'])
        self.assertNotIn('content-disposition',self.client.get(base+'episode.mp4').headers)
        self.client.post(url+'/clip',json={'start':1,'length':3}).raise_for_status()
        state=self.wait(url)
        for name,dims in [('episode.mp4',(1920,1080)),('clip-1000-3000.mp4',(1080,1920))]:
            self.assertIn(name,state['files'])
            streams=json.loads(subprocess.check_output(['ffprobe','-v','error','-show_streams',
                '-of','json',str(self.root/key/name)]))['streams']
            self.assertEqual([s['codec_name'] for s in streams],['h264','aac'])
            self.assertEqual((streams[0]['width'],streams[0]['height']),dims)
        self.assertIn('episode.srt',state['files'])
        self.assertEqual(self.client.get(base+'episode.mp3',headers={'Range':'bytes=0-19'}).status_code,206)
        self.client.delete(url).raise_for_status()
        self.assertFalse((self.root/key).exists())

    @unittest.skipUnless(os.getenv('TEST_HOUR')=='1','Opt in with TEST_HOUR=1')
    def test_hour(self):
        source='\n'.join('Station %d. '%i+TEXT*2 for i in range(1200))
        cfg=dict(mode='reading',minutes=60,title='A journey',voiceA='slt',voiceB='rms')
        root=self.root
        (root/'cache').mkdir()
        script=writing.plan(cfg,source,root/'cache',print)
        turns=app.audio.record(root,cfg,script,print,lambda:None)
        self.assertAlmostEqual(app.audio.duration(root/'episode.mp3'),3600,delta=.15)
        self.assertEqual({t['speaker'] for t in turns},{'A','B'})

    def test_opening_and_speech(self):
        opening = 'Title\nContents\nPreface ... iv\nChapter 1 ..... 9\nPreface\nPersonal thanks.\n'
        body = 'Chapter 1\nDr. Nia spent 3.14 dollars. Really?\n...\n* * *\nPage 2 of 7\nYes!'
        expected = 'Chapter 1\nDr. Nia spent 3.14 dollars. Really?\nYes!'
        for skip in (True,False):
            key = self.client.post('/api/projects',data=dict(title='Journey',mode='book',
                text=opening+body,skip_front=skip)).json()['id']
            job = self.wait('/api/projects/'+key)
            script = self.client.get('/files/'+key+'/script.txt').text
            if skip:
                self.assertIn('Skipped',job['message'])
                self.assertEqual(script,expected)
                self.assertEqual(writing.parse(script,'book'), [('A','Chapter 1. Dr. Nia spent 3.14 dollars. Really? Yes!')])
            else:
                self.assertIn('Personal thanks.',script)
            self.assertEqual((self.root/key/'source.txt').read_text(),opening+body)
        with self.assertRaises(ValueError):
            writing.parse('....\n***','book')
        self.assertEqual(writing.parse('A: ...\nB: Really?\nA: Yes!','reading'),[('B','Really?'),('A','Yes!')])

    def test_safe_opening(self):
        for title in ('Chapter I','CHAPTER ONE — Leaving','Prologue','Introduction','Part 1','Book One'):
            body=title+'\nThe first line.\nChapter 2\nShe mentions the preface.'
            self.assertEqual(books.prepare_text('Foreword\nThanks.\n'+body)[0],body)
        for source in ('A preface to the trip.\nChapter 1\nHello.', 'Preface\nNo clear starting point.',
                       '1984\nA memorable opening.'):
            self.assertEqual(books.prepare_text(source)[0],source)
        with patch('studio.books.sections',return_value=['Copyright © 2026\nContents\nChapter 1\nChapter 2',
                                                          'PREFACE\nThanks.', 'Chapter 1\nStart here.']):
            self.assertEqual(books.prepare_text(books.extract(Path('test.pdf')))[0],'Chapter 1\nStart here.')

    def test_take(self):
        with patch.dict(os.environ,{'KOKORO_URL':'http://speech'}):
            self.assertEqual(app.voices()[:2],['af_heart','am_michael'])
            self.assertGreater(app.audio.phrasing('Why?', 'story')[1],app.audio.phrasing('Why?', 'energy')[1])
        key = self.client.post('/api/projects',data=dict(title='Journey',mode='book',text=TEXT)).json()['id']
        url = '/api/projects/'+key
        self.wait(url)
        original = self.root/key/'episode.mp3'
        original.write_bytes(b'original')
        result = self.client.post(url+'/take',json=dict(script='Hello.\n...\nReady?',voiceA='rms',
                                  voiceB='slt',delivery='story')).json()['id']
        self.assertNotEqual(key,result)
        state = self.wait('/api/projects/'+result)
        self.assertIn('episode.mp3',state['files'])
        self.assertEqual(state['config']['voiceA'],'rms')
        self.assertEqual(original.read_bytes(),b'original')
