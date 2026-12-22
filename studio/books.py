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
        part = '\n'.join(' '.join(line.split()) for line in
                         part.replace('\x00', ' ').splitlines() if line.strip())
        if not part:
            continue
        size += len(part) + 1
        if size > MAX_CHARS:
            raise ValueError('Split the book into volumes of up to 6 million characters.')
        data.append(part)
    if not data:
        raise ValueError('No readable text. Scanned books need OCR first.')
    return '\n'.join(data)


# Only skip material when both a front-matter heading and a subsequent
# recognizable beginning are present. Never search the entire book for a cut.
FRONT = re.compile(
    r"(?:(?:author['’]s |editor['’]s )?(?:preface|foreword)(?: (?:to|by|for) .{1,65})?"
    r"|(?:table of )?contents|dedication|acknowledgements?|copyright(?: page)?"
    r"|(?:copyright )?© ?\d{4}.*|copyright \d{4}.*|about the author)", re.I)
BEGIN = re.compile(
    r"(?:prologue|introduction|(?:chapter|part|book|section) (?:0*1|one|i))"
    r"(?:(?:\s*[:.—–-]\s*|\s+)[^\n]{1,90})?", re.I)
LEADER = re.compile(r'(?:[.·…]\s*){3,}|…{2,}')
PAGE = re.compile(r'(?i)(?:page \d+(?: (?:of|/) \d+)?|[-–—] *\d+ *[-–—])')


def opening(text):
    """Return the start offset and a short note for the draft review."""
    seen = False
    candidates = []
    for match in re.compile(r'[^\n]+').finditer(text, 0, 120_000):
        line = match[0].strip(' \t#*_:.')
        if len(line)>120 or LEADER.search(line):
            continue
        if not seen:
            if match.start()>12000:
                break
            seen = bool(FRONT.fullmatch(line))
        elif BEGIN.fullmatch(line):
            # A page number after a title usually indicates a contents entry.
            if re.search(r'\s(?:\d+|[ivxlcdm]+)$',line,re.I) and not re.fullmatch(
                    r'(?:chapter|part|book|section) (?:0*1|i)',line,re.I):
                continue
            candidates.append((match.start(),line))
    for start, heading in candidates:
        # Skip lists of headings but keep short chapters and real prologues.
        after = text.find('\n',start)
        if after<0:
            continue
        sample = text[after+1:after+1501]
        if not re.search(r'[^\W_]',sample):
            continue
        body = re.split(r'(?im)^(?:#{1,6} )?(?:(?:chapter|part|book|section) (?:\d+|one|two|i|ii)\b'
                        r'|preface$|foreword$|introduction$|prologue$)',sample,1)[0]
        if len(body.split())<14 and not re.search(r'[.!?]["”’]?(?:\s|$)',body) and len(body)<len(sample):
            continue
        return start, f'Skipped {len(text[:start].split()):,} opening words. Starting at “{heading}”.'
    if seen:
        return 0, 'Opening section detected but the first chapter is unclear. Kept the text for review.'
    return 0, ''


def clean_lines(text):
    """Remove layout artifacts, keeping punctuation within prose for prosody."""
    for line in text.splitlines():
        line = line.strip()
        if not line or PAGE.fullmatch(line):
            continue
        if len(line)<300:
            line = re.sub(r'(?:[.·]\s*){4,}\d+$','',line)
        line = re.sub(r'(?:[.·…] ){3,}|[.·…]{4,}', '… ', line)
        line = re.sub(r'(?<!\S)[.,!?;:]+(?=\s|$)', '', line).strip()
        if re.search(r'[^\W_]',line):
            yield line


def prepare_text(text, skip=True):
    start, note = opening(text) if skip else (0,'')
    result = '\n'.join(clean_lines(text[start:]))
    if not result:
        raise ValueError('No readable words. Check the extracted text or use OCR.')
    return result, note


def chunks(text, limit=360):
    """Sentence-aware, bounded input for TTS, including long unbroken tokens."""
    # Separate chapter titles from the opening sentence in spoken passages.
    lines = []
    for line in clean_lines(text):
        heading = line.strip('#*_ ')
        if BEGIN.fullmatch(heading) and not heading.endswith(('.', '!', '?')):
            line = heading + '.'
        lines.append(line)
    text = '\n'.join(lines)
    pending = ''
    for sentence in re.split(r'(?<=[.!?])\s+|\n+', text.strip()):
        sentence = sentence.strip()
        if not re.search(r'[^\W_]',sentence):
            continue
        if pending and len(pending) + len(sentence) + 1 > limit:
            yield pending
            pending = ''
        while len(sentence) > limit:
            cut = sentence.rfind(' ', 0, limit + 1)
            if cut < 1:
                cut = limit
            if re.search(r'[^\W_]',sentence[:cut]):
                yield sentence[:cut]
            sentence = sentence[cut:].lstrip()
        if re.search(r'[^\W_]',sentence):
            pending = (pending + ' ' + sentence).strip()
    if pending:
        yield pending
