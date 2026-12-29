"""Derive the mobile volumes of 数卷残编言论集 from the single archival file."""
import argparse
from pathlib import Path
import re
from urllib.parse import quote

ROOT = Path(__file__).resolve().parents[1]
ARCHIVE = Path('content/LZJT/LZJ-Writings/数卷残编言论集 (刘仲敬).md')
READING = Path('reading/shujuan')


def pages(text):
    """Keep each section verbatim. Only add navigation outside the source blocks."""
    starts = list(re.finditer(r'^<a id="section-(\d+)"></a>\n\n## ([^\n]+)\n\n', text, re.M))
    if [int(m[1]) for m in starts] != list(range(1, 23)):
        raise ValueError('Expected the 22 ordered volume headings from the PDF bookmarks')
    whole = f'[完整稿](../../{quote(ARCHIVE.as_posix())})'
    index = ['# 数卷残编言论集', f'[返回首页](../../README.md) · {whole}']
    result = {}
    rows = []
    for n, m in enumerate(starts, 1):
        end = starts[n].start() if n < len(starts) else len(text)
        section = text[m.start():end].rstrip('\n')
        if not text[m.end():end].strip():
            raise ValueError(f'Empty volume {n}')
        name = f'{n:02}.md'
        rows.append(f'- [{m[2]}]({name})')
        nav = ['[分卷目录](README.md)']
        if n > 1:
            nav.append(f'[上一卷]({n-1:02}.md)')
        if n < len(starts):
            nav.append(f'[下一卷]({n+1:02}.md)')
        links = ' · '.join(nav)
        result[name] = f'{links}\n\n{section}\n\n---\n\n{links}\n'
    result['README.md'] = '\n\n'.join(index + ['\n'.join(rows)]) + '\n'
    return result


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--export', type=Path, required=True,
                        help='write a preview to a new directory for review')
    args = parser.parse_args()
    files = pages((ROOT / ARCHIVE).read_text(encoding='utf-8'))
    args.export.mkdir(parents=True, exist_ok=False)
    for name, data in files.items():
        (args.export / name).write_bytes(data.encode('utf-8'))
