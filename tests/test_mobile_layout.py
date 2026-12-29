"""Regression tests for the scheduled formatter. No network or PDF library."""
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

from scripts import mobile_interviews as mobile
from scripts import optimize_formatting as optimizer


SAMPLE = """# 刘仲敬访谈003

**论人类社会建构的基础原理**

2018年9月20日　　陈易宏医师主持　　三马兄整理

> 根据校对稿 `刘仲敬访谈003.docx` 使用 Anamnesis Converter 转换。

- [内容概要](#内容概要)
- [本期语录](#本期语录)
- [正文](#正文)
  - [母猫、小猫与生存竞争](#母猫小猫与生存竞争)

## 内容概要

一段短概要。

## 本期语录

“引语。”

## 正文

### 母猫、小猫与生存竞争

主持人：为什么？

答：第1步，第5步，第5步，第15步。

1949年……后来呢？

3个人分成两组。
"""


class FormattingTests(unittest.TestCase):
    def test_legacy_formatter_preserves_edited_markdown(self):
        with TemporaryDirectory() as tmp:
            root = Path(tmp) / 'content' / 'LZJT'
            folder = root / optimizer.SUBFOLDERS[-1]
            folder.mkdir(parents=True)
            samples = [
                SAMPLE,
                SAMPLE.replace('校对稿', '定稿'),
                SAMPLE.replace('校对稿', '新稿'),
                SAMPLE.replace('> 根据校对稿', '译者注\n\n> 根据校对稿'),
                SAMPLE.replace('> 根据校对稿', '日期> 根据校对稿'),
                SAMPLE.split('- [内容概要]', 1)[-1],
            ]
            originals = {}
            for i, text in enumerate(samples):
                path = folder / f'example-{i}.md'
                originals[path] = text.encode('utf-8')
                path.write_bytes(originals[path])
            with patch.object(optimizer, 'CONTENT_ROOT', root):
                self.assertEqual(optimizer.main(), 0)
            for path, data in originals.items():
                with self.subTest(path=path.name):
                    self.assertEqual(path.read_bytes(), data)

    def test_pdf_cleanup_may_not_drop_paragraphs(self):
        with TemporaryDirectory() as tmp:
            path = Path(tmp) / 'Example.md'
            data = ('# Example\n\n> original PDF: `Example.pdf`  \n\n'
                    '## 正文\n\n答：第1步，第5步，第5步，第15步。\n\n'
                    '1926年与1900年的情形有何不同？……这段话仍是正文。\n\n'
                    '1949年……后来呢？\n\n'
                    '3个人分成两组。\n\n'
                    '标题和正文不能挤在一起。\n').encode('utf-8')
            path.write_bytes(data)
            with patch.object(optimizer, 'CONTENT_ROOT', path.parent / 'content'):
                self.assertFalse(optimizer.optimize_one(path))
            self.assertEqual(path.read_bytes(), data)


class ReadingTests(unittest.TestCase):
    def test_toc_is_reversible_including_nested_items(self):
        data = SAMPLE.encode('utf-8')
        toc = SAMPLE.split('\n\n')[4].encode('utf-8')
        view = mobile.reading_copy(data)
        self.assertIn(b'<details>', view)
        self.assertIn(b'\n\n' + toc + b'\n\n</details>', view)
        self.assertEqual(view[view.index('## 内容概要'.encode()):],
                         data[data.index('## 内容概要'.encode()):])
        self.assertEqual(view, mobile.reading_copy(data))

    def test_bad_sources_are_not_published(self):
        for bad in (SAMPLE.replace(')\n- [', ')- [', 1),
                    SAMPLE.replace('  - [', '- ['),
                    SAMPLE.replace('### ', ''),
                    SAMPLE.replace('## 本期语录\n', ''),
                    SAMPLE.replace('#母猫小猫', '#错误'),
                    SAMPLE.replace('### 母猫、小猫与生存竞争\n\n', '### 母猫、小猫与生存竞争'),
                    SAMPLE.replace('根据校对稿', '根据未知版本')):
            with self.subTest(source=bad[:45]), self.assertRaises(ValueError):
                mobile.reading_copy(bad.encode('utf-8'))

    def test_collection_navigation_and_reversible_export(self):
        items = mobile.series(mobile.ROOT)
        self.assertIn(2, items)
        self.assertEqual((mobile.ROOT / 'INTERVIEWS.md').read_bytes(),
                         mobile.index(items, mobile.DIRECTORY.as_posix() + '/'))
        with TemporaryDirectory() as tmp:
            dest = Path(tmp) / 'reading'
            mobile.export(items, dest)
            with self.assertRaises(FileExistsError):
                mobile.export(items, dest)
            for name, _, view in items.values():
                with self.subTest(name=name):
                    original = (mobile.ROOT / mobile.DIRECTORY / name).read_bytes()
                    self.assertEqual(view, (dest / name).read_bytes())
                    *prefix, toc_and_body = original.split(b'\n\n', 4)
                    before, inside = view.split(b'<details>\n<summary>', 1)
                    self.assertTrue(before.startswith(b'\n\n'.join(prefix) + b'\n\n'))
                    after = inside.split(b'</summary>\n\n', 1)[1]
                    self.assertEqual(after.replace(b'\n\n</details>', b'', 1), toc_and_body)
