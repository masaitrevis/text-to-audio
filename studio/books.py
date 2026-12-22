"""Read books without extracting untrusted archives onto disk."""
import posixpath
import re
import zipfile
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import unquote
from xml.etree import ElementTree as ET

MAX_CHARS = 6_000_000


class Reader(HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts = []
        self.hidden = 0

    def handle_starttag(self, tag, attrs):
        if tag in ('script', 'style', 'head', 'nav'):
            self.hidden += 1
        if tag in ('br', 'p', 'h1', 'h2', 'h3', 'div', 'li'):
            self.parts.append('\n')

    def handle_endtag(self, tag):
        if tag in ('script', 'style', 'head', 'nav'):
            self.hidden = max(0, self.hidden - 1)
        if tag in ('p', 'h1', 'h2', 'h3', 'div', 'li'):
            self.parts.append('\n')

    def handle_data(self, data):
        if not self.hidden:
            self.parts.append(data)


def epub(z):
    root = ET.fromstring(z.read('META-INF/container.xml'))
    opf = root.find('.//{*}rootfile').attrib['full-path']
    package = ET.fromstring(z.read(opf))
    items = {x.attrib['id']: x.attrib['href'] for x in package.findall('.//{*}manifest/{*}item')}
    for ref in package.findall('.//{*}spine/{*}itemref'):
        if ref.get('linear') == 'no':
            continue
        href = unquote(items[ref.attrib['idref']].split('#')[0])
        name = posixpath.normpath(posixpath.join(posixpath.dirname(opf), href))
        parser = Reader()
        parser.feed(z.read(name).decode('utf-8-sig', errors='replace'))
        parser.close()
        yield ''.join(parser.parts)


def sections(path: Path):
    ext = path.suffix.lower()
    if ext in ('.txt', '.md'):
        yield path.read_text(encoding='utf-8-sig')
    elif ext == '.pdf':
        from pypdf import PdfReader
        reader = PdfReader(path)
        if reader.is_encrypted and not reader.decrypt(''):
            raise ValueError('Please unlock your PDF before import.')
        for page in reader.pages:
            yield page.extract_text() or ''
    elif ext in ('.docx', '.epub'):
        with zipfile.ZipFile(path) as z:
            if len(z.infolist()) > 15000 or sum(i.file_size for i in z.infolist()) > 350_000_000:
                raise ValueError('Expanded document is too large. Split the book first.')
            if ext == '.epub':
                yield from epub(z)
            else:
                from docx import Document
                for paragraph in Document(path).paragraphs:
                    yield paragraph.text
    else:
        raise ValueError('Use a PDF, DOCX, EPUB, Markdown or UTF-8 text file.')


def extract(path):
    data, size = [], 0
    for part in sections(path):
        part = re.sub(r'\s+', ' ', part.replace('\x00', ' ')).strip()
        if not part:
            continue
        size += len(part) + 1
        if size > MAX_CHARS:
            raise ValueError('Split the book into volumes of up to 6 million characters.')
        data.append(part)
    if not data:
        raise ValueError('No readable text. Scanned books need OCR first.')
    return '\n'.join(data)


def chunks(text, limit=360):
    """Sentence-aware, bounded input for TTS, including long unbroken tokens."""
    pending = ''
    for sentence in re.split(r'(?<=[.!?])\s+|\n+', text.strip()):
        sentence = sentence.strip()
        if not sentence:
            continue
        if pending and len(pending) + len(sentence) + 1 > limit:
            yield pending
            pending = ''
        while len(sentence) > limit:
            cut = sentence.rfind(' ', 0, limit + 1)
            if cut < 1:
                cut = limit
            yield sentence[:cut]
            sentence = sentence[cut:].lstrip()
        pending = (pending + ' ' + sentence).strip()
    if pending:
        yield pending
