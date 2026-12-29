#!/usr/bin/env python3
"""Check the bytes of archived Markdown against a reviewed inventory. Read only."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import re
import sys

ROOT = Path(__file__).resolve().parents[1]
CONTENT = ROOT / 'content' / 'LZJT'
MANIFEST = ROOT / 'tests' / 'archive-manifest.json'
MARKER = re.compile(r'^> 根据(校对稿|定稿) `[^`\n]+` 使用 Anamnesis Converter 转换。$', re.M)


def markdown_files(content):
    def stop(error):
        raise error

    if content.is_symlink() or content.parent.is_symlink():
        raise ValueError(f'Unexpected symlink in archive root: {content}')
    for base, dirs, files in os.walk(content, followlinks=False, onerror=stop):
        for name in dirs + files:
            path = Path(base) / name
            if path.is_symlink():
                raise ValueError(f'Unexpected symlink: {path}')
        for name in files:
            if name.lower().endswith('.md'):
                yield Path(base) / name


def inventory(content):
    result = {}
    for path in sorted(markdown_files(content)):
        data = path.read_bytes()
        text = data.decode('utf-8').replace('\r\n', '\n')
        marker = MARKER.search(text)
        kind = marker[1] if marker else 'PDF' if '\n> original PDF:' in text else 'other'
        result[path.relative_to(content).as_posix()] = kind + ' ' + hashlib.sha256(data).hexdigest()
    return result


def differences(expected, current):
    changes = []
    for name in sorted(expected.keys() | current.keys()):
        if name not in current:
            changes.append(f'missing: {name}')
        elif name not in expected:
            changes.append(f'new: {name}')
        elif current[name] != expected[name]:
            changes.append(f'changed: {name}')
    return changes


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--print-manifest', action='store_true',
                        help='send a candidate inventory to stdout for review')
    args = parser.parse_args()
    current = inventory(CONTENT)
    if not current:
        parser.error('No Markdown found')
    if args.print_manifest:
        print(json.dumps(current, ensure_ascii=False, indent=2))
        return 0
    expected = json.loads(MANIFEST.read_text(encoding='utf-8'))
    changes = differences(expected, current)
    for change in changes:
        print(change)
    print(f'Archive: {len(expected)} expected, {len(current)} present, {len(changes)} differences.')
    for kind in ('校对稿', '定稿', 'PDF', 'other'):
        count = sum(value.startswith(kind + ' ') for value in current.values())
        if count:
            print(f'{kind}: {count}')
    return int(bool(changes))


if __name__ == '__main__':
    sys.exit(main())
