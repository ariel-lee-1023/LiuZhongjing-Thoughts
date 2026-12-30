"""Convert single-column, text-based PDFs. Ambiguous layout requires review."""
from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, replace
from pathlib import Path
import re
import unicodedata
import xml.etree.ElementTree as ET

from cmarkgfm import github_flavored_markdown_to_html
from cmarkgfm.cmark import Options
import pymupdf as pdf

MAJOR = {'内容概要', '內容概要', '金句收集', '本期语录', '本期語錄', '正文'}
CONTENTS = {'目录', '目錄', '目次', 'Contents', 'Table of Contents'}
SPEAKER = re.compile(r'^(?:问|問|答|主持人|提问|提問|刘仲敬|劉仲敬)[:：]')
ROW = re.compile(r'(.+?)(?:\s*[.…．·]{2,}\s*|\s+)([0-9]{1,5})$')
FLAGS = ((pdf.TEXTFLAGS_DICT & ~pdf.TEXT_PRESERVE_IMAGES & ~pdf.TEXT_USE_CID_FOR_UNKNOWN_UNICODE)
         | pdf.TEXT_INHIBIT_SPACES)


@dataclass(frozen=True)
class Line:
    page: int
    text: str
    size: float
    bold: bool
    left: float
    right: float
    top: float
    target: int | None
    space: bool
    font: str


@dataclass(frozen=True)
class Block:
    level: int  # 0 is prose, 1 is a section, 2 is a subsection
    text: str


def compact(text):
    return ''.join(text.split())


def decode(text, quartz):
    # Older macOS Songti exports use radical code points for regular glyphs.
    # In particular the glyph for 口 is encoded as ⼜, which NFKC maps to 又.
    if quartz:
        text = text.translate(str.maketrans('⼜⻄︖︔〺', '口西？；卅'))
        text = ''.join(unicodedata.normalize('NFKC', c) if '⼀' <= c <= '⿕' else c for c in text)
    return text


def page_lines(page, quartz):
    number = page.number + 1
    if page.rotation or page.get_image_info() or page.first_widget:
        raise ValueError(f'page {number}: rotated or illustrated page, check reading order and images')
    drawings = [d['rect'] for d in page.get_drawings()]
    if (any(min(rect.width, rect.height) > 12 for rect in drawings)
            or sum(rect.height > 36 for rect in drawings) >= 2):
        raise ValueError(f'page {number}: possible table, illustration or outlined text')
    raw = page.get_text('text', flags=FLAGS)
    if not compact(raw) or any(c == '�' or unicodedata.category(c) in ('Co', 'Cs', 'Cn', 'Cc')
                               for c in compact(raw)):
        raise ValueError(f'page {number}: missing or undecodable text')
    trace = ''.join(chr(ch[0]) for span in page.get_texttrace() if span['type'] == 0
                    for ch in span['chars'])
    if compact(trace) != compact(raw):
        raise ValueError(f'page {number}: painted glyphs and extracted text disagree')
    links = page.get_links()
    if any(link['kind'] != pdf.LINK_GOTO for link in links):
        raise ValueError(f'page {number}: external or unresolved PDF annotations need review')
    lines = []
    for block in page.get_text('dict', flags=FLAGS)['blocks']:
        for row in block.get('lines', []):
            spans = row['spans']
            original = ''.join(s['text'] for s in spans)
            text = original.strip()
            if not text:
                continue
            if row['dir'][0] < 0.99:
                raise ValueError(f'page {number}: non-horizontal text')
            rect = pdf.Rect(row['bbox'])
            span = max(spans, key=lambda s: len(s['text'].strip()))
            bold = bool(span['flags'] & pdf.TEXT_FONT_BOLD) or 'Bold' in span['font']
            targets = {a.get('page', -1) + 1 for a in links if (rect & a['from']).get_area() > rect.get_area() * .35}
            if len(targets) > 1:
                raise ValueError(f'page {number}: overlapping destinations')
            lines.append(Line(number, decode(text, quartz), round(span['size'], 1), bold,
                              rect.x0, rect.x1, rect.y0, next(iter(targets), None),
                              original.endswith(' '), span['font']))
    if compact(decode(raw, quartz)) != compact(''.join(line.text for line in lines)):
        raise ValueError(f'page {number}: text and layout extraction disagree')
    return lines


def single_column(lines):
    for a, b in zip(lines, lines[1:]):
        if b.top >= a.top + .45 * min(a.size, b.size) or a.text in {'•', '▪'}:
            continue
        # A justified Chinese caption can be emitted as a year and separated glyphs.
        if (abs(a.top - b.top) < 2 and 0 <= b.left - a.right < 3.2 * a.size
                and (len(a.text) == 1 or re.fullmatch('[12][0-9]{3}', a.text))):
            continue
        raise ValueError(f'page {a.page}: overlapping rows or columns')


def read_pdf(path):
    with pdf.open(path) as doc:
        if not doc.is_pdf or doc.needs_pass or not doc.page_count:
            raise ValueError('not a readable, unencrypted PDF')
        fonts = [f[3] for f in doc[0].get_fonts()]
        songti = (abs(doc[0].rect.width - 612) < 1 and abs(doc[0].rect.height - 792) < 1
                  and any('STSongti' in f for f in fonts))
        quartz = 'Quartz PDFContext' in (doc.metadata.get('producer') or '') and songti
        pages = [page_lines(page, quartz) for page in doc]
        outline = [(depth, decode(name.strip(), quartz), page) for depth, name, page in doc.get_toc()]
        width, height = doc[0].rect.width, doc[0].rect.height
        # Require a complete series of right-margin folios. Never filter digits globally.
        folios = [[x for x in page if x.text == str(n) and x.left >= .8 * width
                   and x.top >= .92 * height] for n, page in enumerate(pages, 1)]
        if len(pages) > 1 and all(len(group) == 1 for group in folios):
            for page, (folio,) in zip(pages, folios):
                page.remove(folio)
                if not page and page is not pages[-1]:
                    raise ValueError(f'page {folio.page}: only a page number')
        for page in pages:
            single_column(page)
    return [line for page in pages for line in page], outline, songti


def source_index(lines, outline):
    """A TOC can only consume a contiguous prefix with verified later headings."""
    explicit = bool(lines and lines[0].text in CONTENTS)
    start = int(explicit)
    rows = []
    for line in lines[start:]:
        match = ROW.fullmatch(line.text)
        if not match or not (explicit or line.target is not None or re.search(r'[.…．·]{3,}', line.text)):
            break
        page = int(match[2])
        if line.target is not None and page != line.target:
            raise ValueError(f'page {line.page}: printed destination differs from PDF link')
        rows.append((match[1].strip(), page))
    if len(rows) == 1 and not explicit and lines[0].target is None:
        rows.clear()  # A lone line containing an ellipsis and a number can be prose.
    if explicit and not rows:
        raise ValueError('unresolved printed contents')
    body = lines[start + len(rows):]
    if any(line.target is not None or line.text in CONTENTS for line in body):
        raise ValueError('unresolved PDF navigation outside initial contents')
    if rows and outline and [(compact(t), p) for t, p in rows] != [(compact(t), p) for _, t, p in outline]:
        raise ValueError('printed contents and PDF bookmarks disagree')
    titles = outline or [(0, t, p) for t, p in rows]
    matches = {}
    pos = 0
    for depth, name, page in titles:
        if not name or depth > 2 or page < 1:
            raise ValueError('invalid or unsupported bookmark')
        idx = next((j for j in range(pos, len(body)) if body[j].page == page
                    and compact(body[j].text) == compact(name)), None)
        if idx is None:
            raise ValueError(f'page {page}: no exact heading for {name[:60]!r}')
        matches[idx] = depth
        pos = idx + 1
    return body, matches


def paragraphs(lines, matches, size, songti):
    left = min(line.left for line in lines)
    # Word's Songti template has a 72 pt margin and a two-character first-line indent.
    indented = songti and sum(abs(x.left - 96) < 1 for x in lines) >= 5
    right = max(line.right for line in lines)
    blocks = []
    buf = ''
    previous = None
    major_seen = False

    def flush():
        nonlocal buf
        if buf:
            blocks.append(Block(0, buf))
            buf = ''

    for idx, line in enumerate(lines):
        t = line.text
        named = t in MAJOR
        if any(t.startswith(name) and t != name for name in MAJOR):
            raise ValueError(f'page {line.page}: check possible fused heading')
        numbered = (not songti and re.match(r'^第[一二三四五六七八九十百0-9]+[章节篇講讲節]', t)
                    and len(t) <= 45 and not re.search('[，。！？；]', t))
        styled = line.bold or line.size > size * 1.10 or (songti and 'STKaiti' in line.font) or numbered
        if idx in matches or named or styled:
            if (len(t) > 110 or SPEAKER.match(t)
                    or (not named and (t.endswith('。') or re.search(r'[。！？]\S', t)))):
                raise ValueError(f'page {line.page}: check possible merged heading')
            flush()
            depth = matches.get(idx) or (1 if named or not major_seen else 2)
            blocks.append(Block(depth, t))
            major_seen = major_seen or named
            previous = None
            continue
        if previous:
            # Never append prose to a heading. Infer wraps only at a full right edge.
            same_page = line.page == previous.page
            new = (line.left > left + size * .75 or SPEAKER.match(t)
                   or previous.right < right - size * 1.8
                   or previous.text.endswith(('。', '！', '？', '。”', '。」', '？』'))
                   or (same_page and line.top - previous.top > size * 2.8))
            if indented:
                new = (abs(line.left - 96) < 1 or SPEAKER.match(t)
                       or (same_page and line.top - previous.top > size * 3.8))
            elif songti:
                english_wrap = re.search('[A-Za-z],?$', previous.text) and re.match('[a-zA-Z]', t)
                new = ((previous.space and not english_wrap) or abs(line.left - 90) < 1
                       or SPEAKER.match(t)) and abs(line.left - 108) > 1
            if new:
                flush()
        space = ''
        if buf and (previous.space or (not songti and buf[-1].isascii() and t[0].isascii())):
            space = ' '
        buf += space + t
        previous = line
    flush()
    if not any(not b.level for b in blocks):
        raise ValueError('no manuscript body')
    for n, b in enumerate(blocks):
        if b.level and (n + 1 == len(blocks) or 0 < blocks[n+1].level <= b.level):
            raise ValueError(f'empty section: {b.text[:60]!r}')
    if blocks[0].level > 1:
        raise ValueError('orphan subsection')
    return blocks


def literal(t):
    # Escape source punctuation that GFM could interpret as structure.
    t = re.sub(r'([\\`*\[\]~_<>#&])', r'\\\1', t)
    return re.sub(r'^(\d{1,9})([.)])(?=\s|$)|^([-+=])', lambda m:
                  (m[1] or '') + '\\' + (m[2] or m[3]), t)


def render(title, blocks):
    out = ['# ' + literal(title)]
    toc, body = [], []
    for block in blocks:
        text = literal(block.text)
        if block.level:
            target = f'section-{len(toc) + 1}'
            toc.append('  ' * (block.level - 1) + f'- [{text}](#{target})')
            body.extend([f'<a id="{target}"></a>', '#' * (block.level + 1) + ' ' + text])
        else:
            body.append(text)
    if toc:
        out.append('**目录**\n\n' + '\n'.join(toc))
    return '\n\n'.join(out + body) + '\n'


def verify(markdown, title, blocks, source_text):
    """Read the actual GFM result, including paragraph boundaries and link targets."""
    html = github_flavored_markdown_to_html(markdown, options=Options.CMARK_OPT_UNSAFE)
    try:
        root = ET.fromstring('<article>' + html + '</article>')
    except ET.ParseError as error:
        raise ValueError('malformed rendered Markdown') from error
    def text(node):
        return ''.join(node.itertext())
    headings = [b for b in blocks if b.level]
    if not len(root) or root[0].tag != 'h1' or text(root[0]) != title:
        raise ValueError('title did not render separately')
    start = 1
    if headings:
        if len(root) < 4 or text(root[1]) != '目录' or root[2].tag != 'ul':
            raise ValueError('missing contents list')
        links = [(a.get('href'), text(a)) for a in root[2].iter('a')]
        expected = [(f'#section-{n}', b.text) for n, b in enumerate(headings, 1)]
        levels = [1 if li in list(root[2]) else 2 for li in root[2].iter('li')]
        if links != expected or levels != [b.level for b in headings]:
            raise ValueError('contents order, labels or targets changed')
        start = 3
    nodes = iter(root[start:])
    seen = []
    index = 0
    for block in blocks:
        if block.level:
            index += 1
            anchor = next(nodes, None)
            if (anchor is None or anchor.tag != 'p' or len(anchor) != 1 or text(anchor)
                    or anchor[0].tag != 'a' or anchor[0].get('id') != f'section-{index}'):
                raise ValueError('misplaced, missing or duplicate anchor')
        node = next(nodes, None)
        tag = 'h' + str(block.level + 1) if block.level else 'p'
        if node is None or node.tag != tag or text(node) != block.text:
            raise ValueError('rendered paragraph or heading changed')
        seen.append(text(node))
    if next(nodes, None) is not None:
        raise ValueError('unexpected extra rendered content')
    if compact(''.join(seen)) != compact(source_text):
        raise ValueError('rendered text differs from PDF body')


def separate_speakers(lines):
    for line in lines:
        prefix = next((name for name in MAJOR if line.text.startswith(name)
                       and SPEAKER.match(line.text[len(name):])), None)
        if prefix and line.target is None:
            yield replace(line, text=prefix)
            yield replace(line, text=line.text[len(prefix):], bold=False, font='', size=0)
        else:
            yield line


def convert_pdf(path: Path) -> str:
    lines, outline, songti = read_pdf(path)
    size = Counter(x.size for x in lines).most_common(1)[0][0]
    if len(lines) < 2:
        raise ValueError('insufficient structure for an automatic conversion')
    lines = list(separate_speakers(lines))
    first = lines[0]
    title = path.stem
    titled = compact(first.text).rstrip('。') == compact(title).rstrip('。')
    if (not titled and compact(first.text).startswith(compact(title))
            and first.text.endswith(('。', '！', '？', '.'))):
        raise ValueError('page 1: document title and opening text share a line')
    if (first.target is None and first.text not in MAJOR | CONTENTS
            and not any(page == 1 and name == first.text for _, name, page in outline)
            and (titled or (first.size >= size * 1.25 and len(first.text) < 96))):
        if not titled and (first.text.endswith('。') or re.search(r'[。！？]\S|(?:问|答|主持人|刘仲敬)[:：]', first.text)
                           or any(first.text.startswith(n) for n in MAJOR)):
            raise ValueError('page 1: possible fused document title')
        title = lines.pop(0).text
    body, matches = source_index(lines, outline)
    if not body or len(compact(''.join(x.text for x in body))) < 20:
        raise ValueError('insufficient text')
    blocks = paragraphs(body, matches, size, songti)
    result = render(title, blocks)
    # The only allowed whitespace variation is at physical line boundaries.
    # Within a line even a single removed English word separator is a failure.
    visible = ''.join(b.text for b in blocks)
    offset = 0
    for line in body:
        while offset < len(visible) and visible[offset].isspace():
            offset += 1
        if not visible.startswith(line.text, offset):
            raise ValueError(f'page {line.page}: lost text, spacing or source order')
        offset += len(line.text)
    verify(result, title, blocks, ''.join(x.text for x in body))
    return result
