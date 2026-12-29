"""Read-only checks for the reviewed PDF editions, finals and mobile volumes."""
from collections import Counter
import hashlib
import json
import os
from pathlib import Path
import re
import subprocess
import unittest
from urllib.parse import unquote

from scripts.check_manuscripts import CONTENT, MANIFEST, ROOT
from scripts import shujuan_reading as edition


def manuscripts(kind):
    inventory = json.loads(MANIFEST.read_text(encoding='utf-8'))
    for name, record in inventory.items():
        if record.startswith(kind + ' '):
            yield CONTENT / name


class Editions(unittest.TestCase):
    def test_internal_navigation(self):
        for path in (*manuscripts('定稿'), *manuscripts('PDF')):
            with self.subTest(file=path.name):
                text = path.read_text(encoding='utf-8')
                self.assertNotRegex(text, r'(?m)^\*\*(?:问|答|主持人|刘仲敬)：\*\*\S')
                ids = re.findall(r'<a id="([^"]+)"></a>', text)
                self.assertEqual(len(ids), len(set(ids)))
                # Five finals use GitHub's automatic IDs for their Chinese headings.
                targets = set(ids)
                for title in re.findall(r'^#{2,4} (.+)$', text, re.M):
                    targets.add(''.join(c for c in title.lower()
                                        if c.isalnum() or c in ' -_').replace(' ', '-'))
                links = re.findall(r'\]\(#([^)\n]+)\)', text)
                for target in links:
                    self.assertIn(unquote(target), targets)
                for anchor in ids:
                    if anchor.startswith('section-'):
                        self.assertIn(anchor, links)
                        self.assertRegex(text, f'<a id="{re.escape(anchor)}"></a>\n\n'
                                         r'#{2,4} [^\n]+\n\n')

    def test_figure_inventory_and_links(self):
        directory = CONTENT / 'LZJ-Writings' / 'figures'
        manifest = ROOT / 'tests' / 'figure-manifest.json'
        expected = json.loads(manifest.read_text(encoding='utf-8'))
        self.assertTrue(expected)
        references = []
        for path in manuscripts('PDF'):
            for link in re.findall(r'!\[[^\n]*?\]\(([^)]+)\)', path.read_text(encoding='utf-8')):
                image = (path.parent / unquote(link)).resolve()
                references.append(image.relative_to(directory.resolve()).as_posix())
        self.assertEqual(Counter(references), Counter(expected.keys()))
        self.assertEqual(set(expected), {p.relative_to(directory).as_posix()
                                         for p in directory.rglob('*') if p.is_file()})
        for name, digest in expected.items():
            with self.subTest(figure=name):
                self.assertEqual(hashlib.sha256((directory / name).read_bytes()).hexdigest(), digest)

    def test_large_book_matches_all_published_volumes(self):
        text = (ROOT / edition.ARCHIVE).read_text(encoding='utf-8')
        expected = edition.pages(text)
        folder = ROOT / edition.READING
        self.assertEqual(set(expected), {p.name for p in folder.glob('*.md')})
        sections = []
        for name, page in expected.items():
            with self.subTest(page=name):
                data = (folder / name).read_bytes()
                self.assertLess(len(data), 1_000_000)
                self.assertEqual(data, page.encode('utf-8'))
                if name != 'README.md':
                    sections.append(data.decode('utf-8').split('\n\n', 1)[1].rsplit('\n\n---\n\n', 1)[0])
                for target in re.findall(r'\]\(([^)]+\.md)\)', page):
                    self.assertTrue((folder / unquote(target)).is_file(), target)
        self.assertEqual(len(sections), 22)
        self.assertEqual('\n\n'.join(sections) + '\n', text[text.index('<a id="section-1">'):])

    def test_numbered_prose_stays_in_the_body(self):
        lectures = CONTENT / 'LZJ-Lec-HistPhil_MoralPhil_Epist'
        interview = (lectures / '刘仲敬访谈409.md').read_text(encoding='utf-8')
        body = interview.split('\n## 正文\n\n', 1)[1]
        self.assertTrue(body.startswith('**问**：阿姨好，第一个问题是，如果从1926年的北伐算起'))
        self.assertIn('1900年的东南互保', body.split('\n\n', 1)[0])
        profile = (lectures / '刘仲敬论潜伏者叶剑英.md').read_text(encoding='utf-8')
        self.assertIn('\n\n叶剑英，1894年4月28日', profile)

    def test_linked_pdf_sources_exist_in_git_history(self):
        refs = []
        for path in manuscripts('PDF'):
            text = path.read_text(encoding='utf-8')
            link = re.search(r'^> \[原始 PDF\]\(https://github\.com/ariel-lee-1023/'
                             r'LiuZhongjing-Thoughts/blob/([0-9a-f]{40})/(incoming/[^)]+)\)', text, re.M)
            self.assertIsNotNone(link, path.name)
            file = unquote(link[2])
            self.assertIn(f'> original PDF: `{Path(file).name}`', text)
            refs.append(f'{link[1]}:{file}')
        self.assertTrue(refs)
        if os.environ.get('GITHUB_ACTIONS') != 'true' and subprocess.check_output(
                ['git', 'rev-parse', '--is-shallow-repository'], cwd=ROOT).strip() == b'true':
            self.skipTest('Full history required for PDF references')
        kinds = subprocess.check_output(['git', 'cat-file', '--batch-check=%(objecttype)'],
                                        input=''.join(r + '\n' for r in refs).encode(), cwd=ROOT)
        self.assertEqual(kinds.splitlines(), [b'blob'] * len(refs))
