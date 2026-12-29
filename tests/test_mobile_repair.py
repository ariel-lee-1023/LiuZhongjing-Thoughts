"""Offline replay of the two published snapshots. Uses a disposable local clone."""
from contextlib import redirect_stdout
from io import StringIO
import json
import os
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from scripts import repair_interviews as repair

ROOT = Path(__file__).resolve().parents[1]


def git(root, *args):
    return subprocess.check_output(['git', '-C', str(root), *args], env=repair.git_env())


class IncidentTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        for rev in (repair.BASE, repair.BAD):
            if subprocess.run(['git', '-C', str(ROOT), 'cat-file', '-e', rev],
                              env=repair.git_env(), stderr=subprocess.DEVNULL).returncode:
                if os.environ.get('GITHUB_ACTIONS') == 'true':
                    raise RuntimeError(f'Missing required Git history for {rev}')
                raise unittest.SkipTest('Incident history unavailable. Use a full local clone.')
        tmp = TemporaryDirectory()
        cls.addClassCleanup(tmp.cleanup)
        cls.root = Path(tmp.name).resolve() / 'clone'
        git(ROOT, 'clone', '--quiet', '--no-checkout', '--shared', str(ROOT), str(cls.root))
        if Path(os.fsdecode(git(cls.root, 'rev-parse', '--show-toplevel').strip())) != cls.root:
            raise RuntimeError('Refusing to touch anything except the disposable clone')
        git(cls.root, 'checkout', '--quiet', '--detach', repair.BAD)
        cls.first = cls.root / repair.DIRECTORY / '刘仲敬访谈001.md'
        cls.third = cls.root / repair.DIRECTORY / '刘仲敬访谈003.md'

    def run_cli(self, *args, status=0):
        out = StringIO()
        with redirect_stdout(out):
            code = repair.main(['--repo', str(self.root), '--json', *args])
        self.assertEqual(code, status, out.getvalue()[:800])
        return json.loads(out.getvalue())

    def original(self, file):
        return git(self.root, 'show', f'{repair.BASE}:{file.relative_to(self.root)}')

    def setUp(self):
        self.addCleanup(git, self.root, 'restore', '--source=HEAD', '--staged', '--worktree',
                        '--', repair.DIRECTORY)

    def test_examples_and_no_write_by_default(self):
        before = self.first.stat()
        data = self.run_cli('--only', '001', '003')
        self.assertEqual(data['summary']['pending'], 2)
        a, b = data['files']
        self.assertEqual([a['broken_targets'], b['broken_targets']], [7, 10])
        self.assertEqual([a['missing_body_lines'], b['missing_body_lines']], [0, 1])
        self.assertEqual(self.first.stat().st_mtime_ns, before.st_mtime_ns)
        self.assertFalse(git(self.root, 'status', '--porcelain'))
        self.run_cli('--check', '--only', '003', status=1)
        self.run_cli('--apply', '--only', '001', '003')
        for file in self.first, self.third:
            self.assertEqual(file.read_bytes(), self.original(file))
        self.assertIn('答：他是理科生的思路', self.third.read_text(encoding='utf-8'))
        self.assertEqual(len(git(self.root, 'diff', '--name-only', '-z').split(b'\0')) - 1, 2)

    def test_full_repair_is_exact_and_idempotent(self):
        expected = git(self.root, 'diff', '--name-only', '-z', repair.BASE, repair.BAD)
        dry = self.run_cli('--dry-run', '--ref', 'HEAD')
        self.assertEqual(dry['summary']['pending'], 281)
        self.assertEqual(dry['summary']['broken_targets'], 2403)
        self.assertEqual(dry['summary']['missing_body_lines'], 285)
        self.assertEqual(sum(f['missing_body_lines'] > 0 for f in dry['files']), 146)
        self.assertFalse(git(self.root, 'status', '--porcelain'))
        result = self.run_cli('--apply')
        self.assertEqual(result['summary']['written'], 281)
        self.assertEqual(git(self.root, 'diff', '--name-only', '-z'), expected)
        self.assertFalse(git(self.root, 'diff', '--name-only', repair.BASE, '--', 'content'))
        self.assertFalse(git(self.root, 'diff', '--cached', '--name-only'))
        self.run_cli('--check')
        stamp = self.third.stat().st_mtime_ns
        self.assertEqual(self.run_cli('--apply')['summary']['written'], 0)
        self.assertEqual(self.third.stat().st_mtime_ns, stamp)

    def test_an_edit_blocks_the_batch_even_with_valid_headings(self):
        edited = self.original(self.third).replace('理科生'.encode(), '文科生'.encode(), 1)
        self.third.write_bytes(edited)
        before = self.first.read_bytes()
        result = self.run_cli('--apply', '--only', '001', '003', status=2)
        self.assertEqual(result['summary']['conflicts'], 1)
        self.assertEqual(self.first.read_bytes(), before)
        self.assertEqual(self.third.read_bytes(), edited)

    def test_staged_edit_is_preserved_even_if_worktree_is_damaged_again(self):
        damaged = self.first.read_bytes()
        self.first.write_bytes(b'new staged copy')
        git(self.root, 'add', '--', str(self.first))
        self.first.write_bytes(damaged)
        self.run_cli('--apply', '--only', '001', status=2)
        self.assertEqual(self.first.read_bytes(), damaged)
        self.assertEqual(git(self.root, 'show', ':' + str(self.first.relative_to(self.root))),
                         b'new staged copy')

    def test_missing_or_linked_file_blocks_writes(self):
        before = self.first.read_bytes()
        self.third.unlink()
        self.run_cli('--apply', '--only', '001', '003', status=2)
        self.third.symlink_to(self.first)
        self.run_cli('--apply', '--only', '001', '003', status=2)
        self.assertTrue(self.third.is_symlink())
        self.assertEqual(self.first.read_bytes(), before)

    def test_mid_batch_failure_rolls_back(self):
        replace = repair.os.replace

        def fail_second(src, dst):
            if dst == self.third:
                raise OSError('simulated write failure')
            replace(src, dst)

        with patch.object(repair.os, 'replace', side_effect=fail_second):
            with self.assertRaisesRegex(OSError, 'simulated write failure'):
                repair.repair(self.root, ['001', '003'], apply=True)
        self.assertFalse(git(self.root, 'status', '--porcelain'))

    def test_staged_edit_is_detected_even_when_disk_matches_base(self):
        self.first.write_bytes(b'new staged copy')
        git(self.root, 'add', '--', str(self.first))
        self.first.write_bytes(self.original(self.first))
        before = self.third.read_bytes()
        self.run_cli('--apply', '--only', '001', '003', status=2)
        self.assertEqual(self.third.read_bytes(), before)
        self.assertEqual(git(self.root, 'show', ':' + str(self.first.relative_to(self.root))),
                         b'new staged copy')

    def test_safe_scope_and_git_environment(self):
        with patch.dict(os.environ, {'GIT_DIR': '/nonexistent', 'GIT_INDEX_FILE': '/nonexistent'}):
            self.run_cli('--dry-run', '--only', '001')
        with self.assertRaisesRegex(ValueError, 'read-only'):
            repair.repair(self.root, apply=True, ref='HEAD')
        for unknown in ('002', '114', '../001'):
            with self.assertRaisesRegex(ValueError, 'Outside'):
                repair.repair(self.root, ['001', unknown], apply=True)
        self.assertFalse(git(self.root, 'status', '--porcelain'))
