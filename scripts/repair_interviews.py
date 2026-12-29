#!/usr/bin/env python3
"""Recover LZJT interviews affected on 2026-12-28. Default mode never writes."""
from __future__ import annotations

import argparse
from io import BytesIO
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
from tempfile import NamedTemporaryFile
import unicodedata

BASE = '9ddc8ebeed65304d7777344a44a0b233d2eb0a8b'
BAD = '8a896ff9989470e2692361ccf1fe05b0eea0089c'
DIRECTORY = 'content/LZJT/LZJ-Lec-HistPhil_MoralPhil_Epist'
ROOT = Path(__file__).resolve().parents[1]
EPISODE = re.compile(re.escape(DIRECTORY) + r'/刘仲敬访谈([0-9]{3})\.md')


def git_env():
    # A hook or another checkout may have exported its own worktree and index.
    env = {k: v for k, v in os.environ.items() if not k.startswith('GIT_')}
    return dict(env, GIT_OPTIONAL_LOCKS='0', GIT_NO_LAZY_FETCH='1')


def git(root, *args, data=None):
    proc = subprocess.run(
        ['git', '--no-replace-objects', '-C', str(root), *args],
        input=data, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
        env=git_env(),
    )
    if proc.returncode:
        raise ValueError(proc.stderr.decode('utf-8', 'replace').strip())
    return proc.stdout


def changed(root, *args):
    raw = git(root, 'diff', '--no-ext-diff', '--no-renames', '--name-only', '-z', *args, '--')
    return set(os.fsdecode(path) for path in raw.split(b'\0') if path)


def select(root, only):
    if git(root, 'rev-parse', '--show-prefix').strip():
        raise ValueError('--repo must name the top of a Git checkout')
    try:
        parent = git(root, 'rev-parse', '--verify', BAD + '^').decode().strip()
    except ValueError as exc:
        raise ValueError('Use a full checkout containing 8a896ff and its parent 9ddc8eb') from exc
    if parent != BASE:
        raise ValueError('Expected the original parent of the formatting commit')
    names = changed(root, BASE, BAD)
    if len(names) != 281 or not all(EPISODE.fullmatch(name) for name in names):
        raise ValueError('Unexpected incident manifest. Refusing to guess the affected paths.')
    paths = {EPISODE.fullmatch(name)[1]: name for name in sorted(names)}
    unknown = set(only or ()) - paths.keys()
    if unknown:
        raise ValueError('Outside this incident: ' + ', '.join(sorted(unknown)))
    return [path for n, path in paths.items() if not only or n in only]


def blobs(root, rev, paths):
    """Read immutable Git blobs as bytes. Do not run checkout filters or textconv."""
    queries = [f'{rev}:{name}'.encode('utf-8') for name in paths]
    stream = BytesIO(git(root, 'cat-file', '--batch', data=b'\n'.join(queries) + b'\n'))
    result = {}
    for name in paths:
        header = stream.readline().split()
        if len(header) != 3 or header[1] != b'blob':
            raise ValueError(f'Cannot read {rev}:{name} as a regular blob')
        size = int(header[2])
        result[name] = stream.read(size)
        if len(result[name]) != size or stream.read(1) != b'\n':
            raise ValueError(f'Truncated Git response for {name}')
    return result


def diagnostics(good, damaged):
    """Estimate lost body lines for the known pair only. Never authorize a write by this test."""
    def letters(text):
        return ''.join(c for c in unicodedata.normalize('NFKC', text) if c.isalnum())

    source = good.decode('utf-8')
    current = damaged.decode('utf-8')
    lines = set(current.splitlines())
    headings = [s for s in source.splitlines() if s.startswith(('## ', '### '))]
    body = source.split('\n## 正文\n', 1)[1]
    remaining = letters(current.split('\n## 正文\n', 1)[1])
    missing = [s for s in body.splitlines()
               if s and not s.startswith('#') and letters(s) not in remaining]
    return {
        'broken_targets': sum(s not in lines for s in headings),
        'missing_body_lines': len(missing),
        'missing_body_chars': sum(map(len, missing)),
    }


def read_regular(path):
    if path.resolve() != path or not path.is_file() or path.stat().st_nlink != 1:
        raise ValueError('missing, linked or non-regular path')
    return path.read_bytes()


def replace_exact(path, before, after):
    """Same-directory atomic replacement, preserving mode. Recheck just before renaming."""
    mode = stat.S_IMODE(path.stat().st_mode)
    with NamedTemporaryFile(dir=path.parent, prefix='.lzjt-', delete=False) as tmp:
        pending = Path(tmp.name)
        try:
            tmp.write(after)
            tmp.flush()
            os.fchmod(tmp.fileno(), mode)
            os.fsync(tmp.fileno())
            if pending.read_bytes() != after or read_regular(path) != before:
                raise OSError(f'File changed during repair: {path}')
            os.replace(pending, path)
        finally:
            pending.unlink(missing_ok=True)


def write_batch(root, pending, damaged, original):
    written = []
    try:
        for name in pending:
            replace_exact(root / name, damaged[name], original[name])
            written.append(name)
            if read_regular(root / name) != original[name]:
                raise OSError(f'Post-write verification failed for {name}')
    except (OSError, ValueError, KeyboardInterrupt) as error:
        failed = []
        for name in reversed(written):
            try:
                # Do not overwrite a concurrent edit even during recovery.
                replace_exact(root / name, original[name], damaged[name])
            except (OSError, ValueError):
                failed.append(name)
        if failed:
            raise OSError('Rollback needs review: ' + ', '.join(failed)) from error
        raise


def repair(root, only=None, *, apply=False, ref=None):
    if apply and ref is not None:
        raise ValueError('--ref is read-only and cannot be combined with --apply')
    root = Path(root).resolve(strict=True)
    names = select(root, only)
    original = blobs(root, BASE, names)
    damaged = blobs(root, BAD, names)
    if ref is not None:
        ref = git(root, 'rev-parse', '--verify', '--end-of-options', ref + '^{commit}').decode().strip()
        snapshot = blobs(root, ref, names)
    else:
        # A staged change or a different checked-out version is never an implicit opt-in.
        staged = changed(root, '--cached', 'HEAD')
        protected = staged | changed(root, '--cached', BAD)
        conflicting_index = protected & changed(root, '--cached', BASE)

    files, pending = [], []
    for name in names:
        row = dict(path=name, status='conflict', broken_targets=0,
                   missing_body_lines=0, missing_body_chars=0)
        files.append(row)
        try:
            data = snapshot[name] if ref is not None else read_regular(root / name)
        except (ValueError, OSError, RuntimeError) as exc:
            row['reason'] = str(exc)
            continue
        if ref is None and name in conflicting_index:
            row['reason'] = 'unexpected staged or committed version'
        elif data == original[name]:
            row['status'] = 'clean'
        elif data != damaged[name]:
            row['reason'] = 'differs from both pinned versions'
        elif ref is None and name in protected:
            row['reason'] = 'HEAD or the index differs from the incident'
        else:
            row.update(diagnostics(original[name], damaged[name]), status='pending')
            pending.append(name)

    conflicts = sum(row['status'] == 'conflict' for row in files)
    if apply and not conflicts and pending:
        write_batch(root, pending, damaged, original)
        for row in files:
            if row['status'] == 'pending':
                row['status'] = 'written'

    summary = {key: sum(row[key] for row in files)
               for key in ('broken_targets', 'missing_body_lines', 'missing_body_chars')}
    summary.update(scanned=len(files), conflicts=conflicts)
    for status in ('pending', 'written', 'clean'):
        summary[status] = sum(row['status'] == status for row in files)
    return dict(base=BASE, incident=BAD, target=ref or 'worktree', files=files, summary=summary)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--repo', type=Path, default=ROOT, help='Git root (default: this repository)')
    parser.add_argument('--ref', help='inspect a local Git revision instead of working files (read only)')
    parser.add_argument('--only', nargs='+', metavar='NNN', help='limit the batch, e.g. 001 003')
    parser.add_argument('--json', action='store_true', help='per-file report on stdout')
    modes = parser.add_mutually_exclusive_group()
    modes.add_argument('--dry-run', action='store_true', help='preview without writing (default)')
    modes.add_argument('--check', action='store_true', help='exit 1 if any repairs are needed')
    modes.add_argument('--apply', action='store_true', help='repair exact incident files on disk')
    args = parser.parse_args(argv)
    try:
        report = repair(args.repo, args.only, apply=args.apply, ref=args.ref)
    except (ValueError, OSError) as exc:
        print(f'Repair stopped: {exc}', file=sys.stderr)
        return 2

    report['mode'] = 'apply' if args.apply else 'check' if args.check else 'dry-run'
    summary = report['summary']
    if args.json:
        print(json.dumps(report, ensure_ascii=False, indent=2))
    else:
        print(f"{report['mode']}  target={report['target']}  baseline={BASE}")
        for row in report['files']:
            if row['status'] == 'conflict':
                print(f"CONFLICT {row['path']}  {row['reason']}")
            elif args.only:
                print(f"{row['status']} {row['path']}  broken_targets={row['broken_targets']} "
                      f"missing_body_lines={row['missing_body_lines']}")
        print('  '.join(f'{k}={v}' for k, v in summary.items()))
        if summary['conflicts']:
            print('Batch blocked. No files written.')
    if summary['conflicts']:
        return 2
    return int(args.check and summary['pending'] > 0)


if __name__ == '__main__':
    sys.exit(main())
