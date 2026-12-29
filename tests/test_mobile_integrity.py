"""Ensure text loss cannot pass the weekly check just because the headings survived."""
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from scripts import check_manuscripts as audit


class ManuscriptTests(unittest.TestCase):
    def test_current_archive(self):
        expected = json.loads(audit.MANIFEST.read_text(encoding='utf-8'))
        self.assertTrue(expected)
        self.assertEqual(audit.differences(expected, audit.inventory(audit.CONTENT)), [])

    def test_silent_deletion_changed_provenance_and_new_file(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            file = root / '访谈.md'
            text = ('# 标题\n\n> 根据校对稿 `访谈.docx` 使用 Anamnesis Converter 转换。\n\n'
                    '## 正文\n\n答：第一段。\n\n第二段。\n')
            file.write_bytes(text.encode())
            expected = audit.inventory(root)
            self.assertEqual(list(expected), [file.name])
            file.write_bytes(text.replace('答：第一段。\n\n', '').encode())
            self.assertEqual(audit.differences(expected, audit.inventory(root)), ['changed: 访谈.md'])
            file.write_bytes(text.replace('根据校对稿', '不详').encode())
            self.assertEqual(audit.differences(expected, audit.inventory(root)), ['changed: 访谈.md'])
            file.unlink()
            self.assertEqual(audit.differences(expected, audit.inventory(root)), ['missing: 访谈.md'])
            other = root / '新版.md'
            other.write_bytes(text.replace('校对稿', '定稿').encode())
            self.assertEqual(audit.differences({}, audit.inventory(root)), ['new: 新版.md'])

    def test_legacy_and_unmarked_files_are_covered(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp)
            pdf = root / 'legacy.md'
            pdf.write_bytes(b'# Title\n\n> original PDF: `T.pdf`\n\nOriginal.\n')
            clean = audit.inventory(root)
            self.assertTrue(clean[pdf.name].startswith('PDF '))
            pdf.write_bytes(pdf.read_bytes().replace(b'Original.', b''))
            (root / 'unknown.md').write_bytes(b'No marker.')
            self.assertEqual(audit.differences(clean, audit.inventory(root)),
                             ['changed: legacy.md', 'new: unknown.md'])

    def test_symlinked_directory_cannot_hide_files(self):
        with TemporaryDirectory() as tmp:
            parent = Path(tmp)
            root = parent / 'content'
            target = parent / 'external'
            root.mkdir()
            target.mkdir()
            (target / 'extra.md').write_bytes(b'Outside the archive')
            (root / 'linked').symlink_to(target, target_is_directory=True)
            with self.assertRaisesRegex(ValueError, 'symlink'):
                audit.inventory(root)
