#!/usr/bin/env python3
"""Check committed PDF uploads. --apply stages an exact, verified import in a clean checkout."""
from __future__ import annotations

import argparse
from collections import Counter
from dataclasses import dataclass
import hashlib
import html
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import tempfile
import unicodedata
from urllib.parse import quote, unquote

if __package__:
    from .check_manuscripts import inventory, differences
    from .pdf_layout import convert_pdf
else:
    from check_manuscripts import inventory, differences
    from pdf_layout import convert_pdf

ROOT = Path(__file__).resolve().parents[1]
FOLDERS = {'LZJ-Writings', 'LZJ-FiguresCritique', 'LZJ-Lec-HistPhil_MoralPhil_Epist'}
ARCHIVE = Path('content/LZJT')
MANIFEST = Path('tests/archive-manifest.json')
BASE_URL = 'https://github.com/ariel-lee-1023/LiuZhongjing-Thoughts/blob/'


def git(root, *args):
    return subprocess.check_output(['git', '-C', os.fspath(root), '--literal-pathspecs', *args])


def clean_head(root):
    if git(root, 'status', '--porcelain', '--untracked-files=all'):
        raise ValueError('Use a clean checkout with the uploads already committed')
    return git(root, 'rev-parse', '--verify', 'HEAD').decode().strip()


def file_id(root, path):
    full = root / path
    for parent in (full, *full.parents):
        if parent == root:
            break
        if parent.is_symlink():
            raise ValueError('symlink in import path')
    if not full.is_file():
        raise ValueError('expected a regular PDF file')
    return git(root, 'hash-object', '--no-filters', '--', path).decode().strip()


def key(path):
    # Match legacy names that were stripped of punctuation as well as exact names.
    stem = unicodedata.normalize('NFKC', path.stem).casefold()
    return path.parent.name, re.sub(r'\W+', '_', stem).strip('_')[:120]


@dataclass(frozen=True)
class Import:
    source: Path
    oid: str
    destination: Path
    data: bytes | None  # None means the identical, pinned PDF is already archived.


def plan(root, head, path, existing):
    if len(path.parts) != 3 or path.parent.name not in FOLDERS:
        raise ValueError('place the PDF directly in a supported incoming folder')
    if (path.name.startswith('.') or not key(path)[1] or '`' in path.name
            or any(unicodedata.category(c).startswith('C') for c in str(path))):
        raise ValueError('unsupported filename')
    oid = file_id(root, path)
    if git(root, 'rev-parse', f'{head}:{path}').decode().strip() != oid:
        raise ValueError('upload differs from its committed source')
    dest = ARCHIVE / path.parent.name / (path.stem + '.md')
    if key(dest) in existing:
        if not (root / dest).is_file() or (root / dest).is_symlink():
            raise ValueError('name collides with another edition')
        old = (root / dest).read_text(encoding='utf-8')
        source = re.search(r'^> \[原始 PDF\]\(' + re.escape(BASE_URL)
                           + r'([a-f0-9]{40})/(incoming/[^)]+)\)', old, re.M)
        if (not source or unquote(source[2]) != path.as_posix()
                or git(root, 'rev-parse', f'{source[1]}:{path}').decode().strip() != oid):
            raise ValueError('destination exists with a different or unverified source')
        return Import(path, oid, dest, None)

    converted = convert_pdf(root / path)
    title, body = converted.split('\n\n', 1)
    url = BASE_URL + head + '/' + quote(path.as_posix())
    data = (f'{title}\n\n> original PDF: `{path.name}`  \n'
            f'> folder: `LZJT/{path.parent.name}`  \n'
            f'> [原始 PDF]({url})\n\n{body}').encode()
    if len(data) >= 1_000_000:
        raise ValueError('large edition needs a separate mobile reading copy')
    return Import(path, oid, dest, data)


def write_bytes(path, data, *, replace=False):
    """Verify the temporary file, then install without overwriting manuscripts."""
    path.parent.mkdir(parents=True, exist_ok=True)
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as f:
        name = Path(f.name)
        try:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
            if name.read_bytes() != data:
                raise OSError('staged bytes differ')
            if replace:
                os.replace(name, path)
            else:
                os.link(name, path)
        finally:
            name.unlink(missing_ok=True)


def stage(root, head, imports, baseline, original_manifest):
    if clean_head(root) != head:
        raise ValueError('HEAD changed during conversion')
    approved = dict(baseline)
    changes = {}
    for item in imports:
        if file_id(root, item.source) != item.oid:
            raise ValueError('input changed during conversion')
        changes[item.source] = 'D'
        if item.data is not None:
            rel = item.destination.relative_to(ARCHIVE).as_posix()
            if rel in baseline:
                raise ValueError('refusing to replace an existing manuscript')
            approved[rel] = 'PDF ' + hashlib.sha256(item.data).hexdigest()
            changes[item.destination] = 'A'
    manifest = root / MANIFEST
    if approved != baseline:
        changes[MANIFEST] = 'M'
    if manifest.read_bytes() != original_manifest:
        raise ValueError('inventory changed during conversion')
    created = []
    removed = []
    staged = False
    updated = False
    try:
        for item in imports:
            if item.data is not None:
                write_bytes(root / item.destination, item.data)
                created.append(item)
        if inventory(root / ARCHIVE) != approved:
            raise ValueError('installed archive differs from approved outputs')
        if MANIFEST in changes:
            data = (json.dumps(approved, ensure_ascii=False, sort_keys=True, indent=2) + '\n').encode()
            write_bytes(manifest, data, replace=True)
            updated = True
        for item in imports:
            if file_id(root, item.source) != item.oid:
                raise ValueError('source changed before removal')
            (root / item.source).unlink()
            removed.append(item)
        git(root, 'add', '--', *changes)
        staged = True
        diff = git(root, 'diff', '--cached', '--no-renames', '--name-status', '-z').decode().split('\0')
        actual = {Path(p): s for s, p in zip(diff[::2], diff[1::2])}
        if actual != changes or git(root, 'rev-parse', 'HEAD').decode().strip() != head:
            raise ValueError('unexpected staged changes or stale checkout')
        if git(root, 'diff', '--name-only'):
            raise ValueError('unstaged changes appeared during import')
        if git(root, 'show', ':' + MANIFEST.as_posix()) != manifest.read_bytes():
            raise ValueError('staged inventory does not match the verified file')
        for item in created:
            if git(root, 'show', ':' + item.destination.as_posix()) != item.data:
                raise ValueError('index differs from verified Markdown')
    except Exception:
        if staged:
            git(root, 'restore', '--staged', '--', *changes)
        for item in removed:
            write_bytes(root / item.source, git(root, 'cat-file', 'blob', item.oid))
        if updated:
            write_bytes(manifest, original_manifest, replace=True)
        for item in created:
            path = root / item.destination
            if path.is_file() and not path.is_symlink() and path.read_bytes() == item.data:
                path.unlink()
        raise


def run(root, *, apply, summary=None):
    head = clean_head(root)
    if (root / MANIFEST).is_symlink() or (root / 'tests').is_symlink():
        raise ValueError('unexpected inventory symlink')
    original = (root / MANIFEST).read_bytes()
    baseline = json.loads(original)
    changes = differences(baseline, inventory(root / ARCHIVE))
    if changes:
        raise ValueError('archive already differs from the inventory: ' + changes[0])
    inputs = [Path(p) for p in git(root, 'ls-files', '-z', '--', 'incoming').decode().split('\0')
              if p.lower().endswith('.pdf')]
    counts = Counter(map(key, inputs))
    existing = {key(Path(p)) for p in baseline}
    accepted, messages = [], []
    for path in inputs:
        try:
            if counts[key(path)] > 1:
                raise ValueError('multiple uploads have colliding names')
            item = plan(root, head, path, existing)
        except (ValueError, OSError, RuntimeError, subprocess.CalledProcessError) as error:
            messages.append(f'REVIEW {path!s}: {error}')
        else:
            accepted.append(item)
            messages.append(f'{"NEW" if item.data else "DUPLICATE"} {path!s}')
    if apply and accepted:
        stage(root, head, accepted, baseline, original)
    held = len(inputs) - len(accepted)
    messages.append(f'{"Staged" if apply else "Preview"}: {len(accepted)} accepted, {held} for review.')
    report = '\n'.join(messages)
    print(report.replace('\r', ' ').replace('\n::', '\n  ::'))
    if summary:
        with Path(summary).open('a', encoding='utf-8') as f:
            f.write('## PDF intake\n\n<pre>' + html.escape(report) + '</pre>\n')
    return 2 if held else 0


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument('--apply', action='store_true', help='stage accepted imports in this clean checkout')
    modes.add_argument('--dry-run', action='store_true', help='check committed uploads without writing (default)')
    args = parser.parse_args()
    try:
        return run(ROOT, apply=args.apply, summary=os.environ.get('GITHUB_STEP_SUMMARY'))
    except (ValueError, OSError, RuntimeError, subprocess.CalledProcessError) as error:
        print(f'Import stopped: {error}', file=sys.stderr)
        return 1


if __name__ == '__main__':
    sys.exit(main())
