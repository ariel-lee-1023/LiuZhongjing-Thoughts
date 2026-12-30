"""Exercise the real PyMuPDF text layer, layout conversion and Markdown output."""
from pathlib import Path
import re
from tempfile import TemporaryDirectory
import unittest

import pymupdf

from scripts.pdf_layout import convert_pdf


def pdf(path, *pages):
    """Rows are (point size, text). None denotes a scan with no text layer."""
    with pymupdf.open() as doc:
        for rows in pages:
            page = doc.new_page()
            if rows is None:
                with pymupdf.open() as source:
                    scan = source.new_page()
                    scan.insert_text((60, 100), '扫描页也有文字。', fontname='china-s', fontsize=19)
                    page.insert_image(page.rect, pixmap=scan.get_pixmap())
                continue
            for n, (size, text) in enumerate(rows):
                page.insert_text((60, 82 + 36 * n), text, fontsize=size,
                                 fontname='helv' if text.isascii() else 'china-s')
        doc.save(path)
    return path


class PDFLayoutTests(unittest.TestCase):
    def setUp(self):
        tmp = TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = Path(tmp.name)

    def test_short_summary_numbered_speech_and_repeated_subheadings(self):
        topic = '牛、羊和马'
        lines = [
            (22, '测试访谈'), (17, '内容概要'), (11, '简短概要。'),
            (17, '本期语录'), (11, '“这段没有被删掉。”'),
            (17, '正文'), (14, topic),
            (11, '主持人：第1步，第5步，第5步，第15步。'),
            (11, '答：这不是页码......下文继续。'),
            (11, '3个人分为两组。'),
            (14, topic), (11, '第二次讨论同一个话题……仍需保留。'),
        ]
        path = pdf(self.folder / '测试访谈.pdf', lines)
        original = path.read_bytes()
        # china-s can map U+2026 to U+22EF. Compare to the stored PDF text layer.
        with pymupdf.open(path) as doc:
            extracted = doc[0].get_text().splitlines()
            self.assertEqual(len(extracted), len(lines))
        md = convert_pdf(path)
        self.assertEqual(path.read_bytes(), original)
        self.assertTrue(md.startswith('# 测试访谈\n\n'))
        pairs = re.findall(r'(?m)^<a id="(section-\d+)"></a>\n\n#{2,4} ([^\n]+)\n\n', md)
        self.assertEqual([label for _, label in pairs],
                         ['内容概要', '本期语录', '正文', topic, topic])
        self.assertEqual(len({anchor for anchor, _ in pairs}), len(pairs))
        self.assertEqual(re.findall(r'(?m)^ *- \[([^\n]+?)\]\(#(section-\d+)\)$', md),
                         [(label, anchor) for anchor, label in pairs])
        self.assertEqual(md.count('简短概要。'), 1)
        self.assertEqual(md.count('“这段没有被删掉。”'), 1)
        body = md.split('\n## 正文\n\n', 1)[1]
        body = re.sub(r'(?m)^<a id="section-\d+"></a>$|^#{2,4} ', '', body)
        # Compare the full ordered stream, including punctuation and both titles.
        self.assertEqual(''.join(body.replace('**', '').split()),
                         ''.join(extracted[6:]))

    def test_page_break_mid_sentence_and_final_english_paragraph(self):
        path = pdf(self.folder / '跨页记录.pdf', [
            (22, '跨页记录'), (11, '第一页的第一段有独立的句尾。'),
            (11, '这一句从上一页开始，'),
        ], [
            (11, '直到下一页才结束。'),
            (11, '下一段从这里开始。'),
            (11, 'The last paragraph survives.'),
        ])
        md = convert_pdf(path)
        self.assertRegex(md, r'这一句从上一页开始，\s*直到下一页才结束。')
        self.assertIn('第一页的第一段有独立的句尾。', md)
        self.assertIn('下一段从这里开始。', md)
        self.assertTrue(md.rstrip().endswith('The last paragraph survives.'))

    def test_printed_contents_cannot_target_a_missing_section(self):
        path = pdf(self.folder / '目录错误.pdf', [
            (22, '目录错误'), (17, '目录'), (11, '第一章 起点......2'),
            (11, '第二章 失踪的章节......3'),
        ], [
            (17, '第一章 起点'), (11, '这一章确实存在，正文足够长，不能把遗漏的章节当作不存在。'),
            (11, '即使第一页有完整目录，也必须检查正文是否有对应标题。'),
        ], [
            (11, '第三页依然是第一章的内容。指向本页的第二章标题并不存在。'),
        ])
        with self.assertRaises(ValueError):
            convert_pdf(path)

    def test_empty_or_scanned_middle_page_requires_review(self):
        for label, page in [('空白页', []), ('扫描页', None)]:
            with self.subTest(label=label):
                path = pdf(self.folder / (label + '.pdf'), [
                    (22, label), (11, '第一页的文字超过最低要求，整本文件依然可能漏掉中间一页。'),
                ], page, [
                    (11, '最后一页也有文字。前后两页都有正文不能证明中间的页面完整。'),
                ])
                with pymupdf.open(path) as doc:
                    self.assertEqual(doc.page_count, 3)
                    self.assertFalse(doc[1].get_text().strip())
                    self.assertEqual(bool(doc[1].get_images()), page is None)
                with self.assertRaises(ValueError):
                    convert_pdf(path)
                self.assertTrue(path.is_file())

    def test_glued_section_and_speaker(self):
        path = pdf(self.folder / '访谈.pdf', [
            (22, '访谈'), (11, '正文问：能不能把标题跟正文分开？'),
            (11, '答：每个字都应该在原来的位置。'),
        ])
        md = convert_pdf(path)
        self.assertIn('\n\n## 正文\n\n问：能不能把标题跟正文分开？', md)
        self.assertIn('- [正文](#section-1)', md)

    def test_styled_heading_with_prose_needs_review(self):
        path = pdf(self.folder / '单篇.pdf', [
            (22, '单篇'), (17, '正文正文的第一段不能变成标题。'),
            (11, '这里还有第二段。仅仅检查标题数量并不能识别这样的错误。'),
        ])
        with self.assertRaises(ValueError):
            convert_pdf(path)

    def test_printed_contents_exact_page_and_nonstandard_titles(self):
        path = pdf(self.folder / '目录样本.pdf', [
            (22, '目录样本'), (16, '目录'), (11, '未列入白名单的标题......2'),
            (11, '另一个新标题......3'),
        ], [
            (11, '未列入白名单的标题'), (11, '第一部分说了什么？这里是第一节正文。'),
        ], [
            (11, '另一个新标题'), (11, '最后一节的末段也必须能够读到。'),
        ])
        md = convert_pdf(path)
        self.assertIn('- [未列入白名单的标题](#section-1)', md)
        self.assertIn('- [另一个新标题](#section-2)', md)
        self.assertIn('## 另一个新标题\n\n最后一节', md)
        self.assertEqual(md.count('未列入白名单的标题'), 2)

    def test_rendered_mistakes_are_detected(self):
        from scripts.pdf_layout import Block, render, verify
        blocks = [Block(1, '正文'), Block(0, '第一段。'), Block(1, '第二节'), Block(0, '第二段。')]
        good = render('书名', blocks)
        source = '正文第一段。第二节第二段。'
        verify(good, '书名', blocks, source)
        for bad in (good.replace('第一段。', ''), good.replace('](#section-2)', '](#section-1)'),
                    good.replace('第二节](#', '其他](#'), good.replace('## 正文\n\n', '## 正文'),
                    good.replace('<a id="section-1"></a>\n\n## 正文\n\n第一段。',
                                 '## 正文\n\n第一段。\n\n<a id="section-1"></a>')):
            with self.subTest(markdown=bad), self.assertRaises(ValueError):
                verify(bad, '书名', blocks, source)

    def test_filename_title_with_inline_body_is_not_published_as_heading(self):
        path = pdf(self.folder / '题目.pdf', [
            (22, '题目这是被挤在标题里的第一段。'),
            (11, '剩下的段落虽然很长，仍然不能掩盖首段被错误地合并进标题的问题。'),
        ])
        with self.assertRaises(ValueError):
            convert_pdf(path)

    def test_only_margin_page_sequence_is_removed(self):
        path = self.folder / '编号.pdf'
        with pymupdf.open() as doc:
            for n in (1, 2):
                page = doc.new_page()
                if n == 1:
                    page.insert_text((65, 60), '编号', fontname='china-s', fontsize=20)
                page.insert_text((65, 141), str(n + 1900))
                page.insert_text((65, 190), 'No omissions even when there are four numbers 1 2 3 4.')
                page.insert_text((520, 805), str(n))
            doc.save(path)
        md = convert_pdf(path)
        self.assertIn('1901', md)
        self.assertIn('1902', md)
        self.assertEqual(md.count('No omissions'), 2)
        self.assertNotRegex(md, r'(?m)^[12]$')

    def test_body_literal_markdown_and_ranges_survive(self):
        from cmarkgfm import github_flavored_markdown_to_html
        path = pdf(self.folder / 'Literal.pdf', [
            (22, 'Literal'), (11, '1. Text **visibly** literal, 3~5 and 6~9.'),
            (11, 'Example <i>tags</i>, [label](url) and a_b_c.'),
        ])
        html = github_flavored_markdown_to_html(convert_pdf(path))
        self.assertNotIn('<del>', html)
        self.assertNotIn('<strong>', html)
        self.assertIn('1. Text **visibly** literal, 3~5 and 6~9.', html)
        self.assertIn('Example &lt;i&gt;tags&lt;/i&gt;, [label](url) and a_b_c.', html)
