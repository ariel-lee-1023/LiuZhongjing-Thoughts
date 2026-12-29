#!/usr/bin/env python3
"""Check the edited 001–283 series and build optional mobile Markdown copies."""
from __future__ import annotations

import argparse
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
DIRECTORY = Path('content/LZJT/LZJ-Lec-HistPhil_MoralPhil_Epist')
SECTIONS = ['## 内容概要', '## 本期语录', '## 正文']
SOURCE = re.compile(r'> 根据(?:校对稿|定稿) `[^`\n]+` 使用 Anamnesis Converter 转换。')


def anchor(label):
    # All headings in this series use letters, digits and these five punctuation
    # marks. Require review for anything else, rather than guessing a GitHub id.
    slug = label.translate(str.maketrans('', '', '、，·《》')).lower()
    if not slug.isalnum():
        raise ValueError(f'Unrecognized heading punctuation in {label!r}')
    return slug


def check_source(text):
    blocks = text.split('\n\n')
    if (len(blocks) < 10 or not re.fullmatch(r'# 刘仲敬访谈[0-9]{3}', blocks[0])
            or not re.fullmatch(r'\*\*[^*\n]+\*\*', blocks[1])
            or not blocks[2].strip() or '\n' in blocks[2] or not SOURCE.fullmatch(blocks[3])):
        raise ValueError('Check the interview title, credits and source line')

    headings = [s for s in text.splitlines() if s.startswith('#')]
    if headings[:4] != [blocks[0], *SECTIONS] or len(headings) < 5 or blocks[5] != SECTIONS[0]:
        raise ValueError('Missing or misplaced summary, quotes, body or subsections')

    entries, slugs = [], set()
    for i, heading in enumerate(headings[1:]):
        marker, _, label = heading.partition(' ')
        if i >= 3 and marker != '###':
            raise ValueError(f'Unexpected heading: {heading}')
        if f'\n\n{heading}\n\n' not in text:
            raise ValueError(f'Heading must occupy its own block: {heading}')
        slug = anchor(label)
        if slug in slugs:
            raise ValueError(f'Duplicate anchor: {slug}')
        slugs.add(slug)
        entries.append(('  ' if i >= 3 else '') + f'- [{label}](#{slug})')
    if blocks[4].splitlines() != entries:
        raise ValueError('TOC labels, link targets, nesting or line breaks do not match the headings')
    for heading in [*SECTIONS[:2], *headings[4:]]:
        following = blocks[blocks.index(heading) + 1]
        if not following.strip() or following.startswith('#'):
            raise ValueError(f'Empty section: {heading}')
    return blocks[4]


def reading_copy(data):
    """Add navigation around the complete TOC. Never reflow archival content."""
    toc = check_source(data.decode('utf-8')).encode('utf-8')
    opening = ('[正文](#正文) · [本期语录](#本期语录) · [刘仲敬访谈 001–283](README.md)\n\n'
               '<details>\n<summary>目录</summary>\n\n').encode('utf-8')
    return data.replace(toc, opening + toc + b'\n\n</details>', 1)


def series(root):
    result = {}
    for number in range(1, 284):
        path = root / DIRECTORY / f'刘仲敬访谈{number:03}.md'
        if number == 114 and not path.exists():  # Missing in the source collection.
            continue
        try:
            data = path.read_bytes()
            view = reading_copy(data)
            lines = data.decode('utf-8').splitlines()
            if lines[0] != '# ' + path.stem:
                raise ValueError('File number disagrees with the title')
        except (ValueError, OSError) as exc:
            raise ValueError(f'{path.name}: {exc}') from exc
        result[number] = (path.name, lines[2][2:-2], view)
    return result


def index(items, prefix):
    lines = ['# 刘仲敬访谈 001–283', '',
             '按期号展开目录。点篇名查看全篇，点 **正文** 直接读访谈。', '']
    if 114 not in items:
        lines.extend(['本库未收录第 114 期。', ''])
    for start in range(1, 284, 25):
        end = min(start + 24, 283)
        lines.extend(['<details>', f'<summary>{start:03}–{end:03}</summary>', ''])
        for n in range(start, end + 1):
            if n in items:
                name, title, _ = items[n]
                link = prefix + name
                lines.append(f'- [{n:03} · {title}]({link}) · [正文]({link}#正文)')
                lines.append('')
        lines.extend(['</details>', ''])
    return '\n'.join(lines).encode('utf-8')


def export(items, destination):
    dest = destination.resolve()
    if dest == ROOT or ROOT in dest.parents:
        raise ValueError('Choose a new directory outside the checkout')
    dest.mkdir(exist_ok=False)
    outputs = [(name, view) for name, _, view in items.values()]
    outputs.append(('README.md', index(items, '')))
    for name, data in outputs:
        path = dest / name
        with path.open('xb') as output:
            output.write(data)
        if path.read_bytes() != data:
            raise OSError(f'Could not verify {name}')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    group = parser.add_mutually_exclusive_group()
    group.add_argument('--export', type=Path, help='create a new reading folder outside the repository')
    group.add_argument('--print-index', action='store_true', help='write the repository index to stdout')
    args = parser.parse_args()
    try:
        items = series(ROOT)
        expected = index(items, DIRECTORY.as_posix() + '/')
        if args.print_index:
            sys.stdout.buffer.write(expected)
            return 0
        if args.export:
            export(items, args.export)
        elif (ROOT / 'INTERVIEWS.md').read_bytes() != expected:
            raise ValueError('INTERVIEWS.md has changed. Review --print-index output.')
        print(f'Checked {len(items)} interviews. Archive unchanged.')
    except (OSError, ValueError) as exc:
        print(exc, file=sys.stderr)
        return 1
    return 0


if __name__ == '__main__':
    sys.exit(main())
