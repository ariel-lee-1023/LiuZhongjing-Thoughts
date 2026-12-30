"""End-to-end upload tests in disposable Git repositories with real PDFs."""
from contextlib import redirect_stdout
from io import StringIO
import json
from pathlib import Path
import subprocess
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from urllib.parse import quote

import pymupdf

from scripts import convert_incoming_pdfs as importer
from scripts.check_manuscripts import inventory


class ArchiveTests(unittest.TestCase):
    def git(self, *args):
        return subprocess.check_output(['git', '-C', str(self.root), *args])

    def upload(self, name, text='A complete paragraph with dates 1926, 1900, 1949 and 2026.'):
        src = self.folder / name
        with pymupdf.open() as doc:
            page = doc.new_page()
            page.insert_text((70, 72), 'Example', fontsize=18)
            page.insert_text((70, 105), text)
            doc.save(src)
        self.commit()
        return src

    def commit(self):
        self.git('add', '-A')
        self.git('commit', '-qm', 'Fixture')

    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.enterContext(redirect_stdout(StringIO()))
        self.root = Path(tmp.name)
        self.git('init', '-q')
        self.git('config', 'user.name', 'PDF fixture')
        self.git('config', 'user.email', 'test@example.com')
        self.git('config', 'commit.gpgSign', 'false')
        sub = 'LZJ-FiguresCritique'
        self.folder = self.root / 'incoming' / sub
        self.folder.mkdir(parents=True)
        self.content = self.root / 'content/LZJT'
        self.out = self.content / sub
        self.out.mkdir(parents=True)
        self.old = self.out / 'Reviewed.md'
        self.old.write_bytes(b'# Existing\n\nChecked by hand.\n')
        self.manifest = self.root / 'tests/archive-manifest.json'
        self.manifest.parent.mkdir()
        self.baseline = inventory(self.content)
        self.manifest.write_text(json.dumps(self.baseline, indent=2) + '\n')
        self.src = self.upload('Example (访谈).PdF')
        self.dst = self.out / 'Example (访谈).md'

    def test_preview_upload_and_identical_reupload(self):
        data = self.src.read_bytes()
        sha = self.git('rev-parse', 'HEAD').decode().strip()
        self.assertEqual(importer.run(self.root, apply=False), 0)
        self.assertEqual(self.git('status', '--porcelain'), b'')
        self.assertTrue(self.src.exists())
        self.assertFalse(self.dst.exists())
        self.assertEqual(importer.run(self.root, apply=True), 0)
        self.assertFalse(self.src.exists())
        original = self.dst.read_bytes()
        pinned = f'/blob/{sha}/{quote(self.src.relative_to(self.root).as_posix())}'
        self.assertIn(pinned.encode(), original)
        self.assertIn(b'1926, 1900, 1949 and 2026.', original)
        self.assertEqual(json.loads(self.manifest.read_text()), inventory(self.content))
        self.assertEqual(self.git('diff', '--cached', '--name-status').count(b'\n'), 3)
        self.commit()
        self.src.write_bytes(data)
        self.commit()
        before = self.dst.stat()
        self.assertEqual(importer.run(self.root, apply=True), 0)
        self.assertFalse(self.src.exists())
        self.assertEqual(self.dst.read_bytes(), original)
        self.assertEqual(self.dst.stat().st_ino, before.st_ino)
        self.assertEqual(self.git('diff', '--cached', '--name-only').count(b'\n'), 1)

    def test_mixed_batch_releases_only_verified_files(self):
        scan = self.folder / 'empty.pdf'
        with pymupdf.open() as doc:
            doc.new_page()
            doc.save(scan)
        malformed = self.folder / 'broken.pdf'
        malformed.write_bytes(b'not a PDF')
        nested = self.folder / 'extra' / 'unknown.pdf'
        nested.parent.mkdir()
        nested.write_bytes(self.src.read_bytes())
        self.commit()
        before = {p: p.read_bytes() for p in [scan, malformed, nested, self.old]}
        summary = self.root.parent / (self.root.name + '-report')
        self.addCleanup(summary.unlink, missing_ok=True)
        self.assertEqual(importer.run(self.root, apply=True, summary=summary), 2)
        self.assertTrue(self.dst.is_file())
        self.assertFalse(self.src.exists())
        for path, data in before.items():
            self.assertEqual(path.read_bytes(), data)
        self.assertIn('page 1', summary.read_text())
        self.assertIn('3 for review', summary.read_text())
        self.assertEqual(json.loads(self.manifest.read_text()), inventory(self.content))
        self.assertEqual(self.git('diff', '--cached', '--name-status').count(b'\n'), 3)

    def test_reject_same_name_different_source(self):
        self.assertEqual(importer.run(self.root, apply=True), 0)
        self.commit()
        before = self.dst.read_bytes()
        self.upload(self.src.name, 'Different contents should never replace an earlier manuscript.')
        self.assertEqual(importer.run(self.root, apply=True), 2)
        self.assertEqual(self.dst.read_bytes(), before)
        self.assertTrue(self.src.is_file())
        self.assertEqual(self.git('status', '--porcelain'), b'')

    def test_colliding_names_are_held_together(self):
        other = self.upload('Example_访谈.pdf')
        self.assertEqual(importer.run(self.root, apply=True), 2)
        self.assertTrue(other.exists() and self.src.exists())
        self.assertFalse(self.dst.exists())
        self.assertEqual(self.git('status', '--porcelain'), b'')

    def test_destination_symlink_refused(self):
        self.dst.symlink_to(self.old)
        self.commit()
        with self.assertRaises(ValueError):
            importer.run(self.root, apply=True)
        self.assertTrue(self.dst.is_symlink())
        self.assertTrue(self.src.exists())

    def test_edited_archive_cannot_be_blessed_by_an_import(self):
        before = self.manifest.read_bytes()
        self.old.write_bytes(b'Deleted a paragraph')
        self.commit()
        with self.assertRaisesRegex(ValueError, 'archive already differs'):
            importer.run(self.root, apply=True)
        self.assertEqual(self.manifest.read_bytes(), before)
        self.assertTrue(self.src.exists())

    def test_unrelated_staged_files_are_rejected(self):
        extra = self.root / 'other'
        extra.write_bytes(b'local change')
        self.git('add', 'other')
        with self.assertRaisesRegex(ValueError, 'clean checkout'):
            importer.run(self.root, apply=True)
        self.assertEqual(self.git('diff', '--cached', '--name-only'), b'other\n')
        self.assertTrue(self.src.exists())

    def test_input_changed_during_extraction(self):
        convert = importer.convert_pdf

        def changed(path):
            result = convert(path)
            path.write_bytes(b'an updated source')
            return result

        with patch.object(importer, 'convert_pdf', side_effect=changed):
            with self.assertRaises(ValueError):
                importer.run(self.root, apply=True)
        self.assertEqual(self.src.read_bytes(), b'an updated source')
        self.assertFalse(self.dst.exists())

    def test_write_failure_keeps_input_and_old_inventory(self):
        data = self.src.read_bytes()
        before = self.manifest.read_bytes()
        with patch.object(importer.os, 'fsync', side_effect=[None, OSError('disk full')]):
            with self.assertRaises(OSError):
                importer.run(self.root, apply=True)
        self.assertEqual(self.src.read_bytes(), data)
        self.assertEqual(self.manifest.read_bytes(), before)
        self.assertEqual(self.git('status', '--porcelain'), b'')
