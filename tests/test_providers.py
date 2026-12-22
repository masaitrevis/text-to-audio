import base64
from io import BytesIO
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
import httpx
from PIL import Image
from docx import Document
from studio import books, writing, media


class Providers(unittest.TestCase):
    def setUp(self):
        d = tempfile.TemporaryDirectory()
        self.addCleanup(d.cleanup)
        self.root = Path(d.name)

    def test_docx(self):
        doc = Document()
        doc.add_paragraph('Chapter one.')
        doc.add_paragraph('Chapter two.')
        p = self.root/'small.docx'
        doc.save(p)
        self.assertEqual(books.extract(p),'Chapter one.\nChapter two.')

    @patch.dict(os.environ, {'OPENAI_API_KEY':'fake-test-key'})
    @patch('httpx.post')
    def test_chat_and_cache(self, post):
        for provider, data in [('ollama',{'message':{'content':'{"notes":"abc"}'}}),
                               ('openai',{'choices':[{'message':{'content':'{"notes":"abc"}'}}]})]:
            post.return_value=httpx.Response(200,request=httpx.Request('POST','http://test'),json=data)
            for _ in range(2):
                self.assertEqual(writing.chat(provider,'sys','user',self.root),{'notes':'abc'})
        self.assertEqual(post.call_count,2)

    @patch.dict(os.environ, {'OPENAI_API_KEY':'fake-test-key'})
    @patch('httpx.post')
    def test_cover(self,post):
        buf = BytesIO()
        Image.new('RGB',(100,100),'blue').save(buf,'PNG')
        post.return_value=httpx.Response(200,request=httpx.Request('POST','http://test'),
            json={'data':[{'b64_json':base64.b64encode(buf.getvalue()).decode()}]})
        for _ in range(2):
            media.cover(self.root,dict(art=True,title='A blue book',mode='reading'))
        self.assertEqual(post.call_count,1)
        with Image.open(self.root/'cover.png') as cover:
            self.assertEqual(cover.size,(1600,1600))
