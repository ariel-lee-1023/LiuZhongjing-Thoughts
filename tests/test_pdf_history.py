"""Reconvert real Git sources in isolation and compare with the restored editions."""
import os
from pathlib import Path
import re
import subprocess
from tempfile import TemporaryDirectory
import unittest
from urllib.parse import unquote
import xml.etree.ElementTree as ET

from cmarkgfm import github_flavored_markdown_to_html
from cmarkgfm.cmark import Options

from scripts.pdf_layout import convert_pdf

ROOT = Path(__file__).resolve().parents[1]
RESTORED = '463e0552a678a50afe3a6202190583ab02de79e7'


def git(*args):
    return subprocess.check_output(['git', *args], cwd=ROOT)


def document(text):
    html = github_flavored_markdown_to_html(text, options=Options.CMARK_OPT_UNSAFE)
    return ET.fromstring('<document>' + html + '</document>')


def contents(markdown):
    # Compare the rendered manuscript, excluding the independently checked navigation.
    body = markdown[markdown.index('<a id="section-1">'):]
    tree = document(body)
    headings = [(e.tag, ''.join(''.join(e.itertext()).split())) for e in tree if e.tag.startswith('h')]
    return headings, ''.join(''.join(tree.itertext()).split())


class HistoricalEditions(unittest.TestCase):
    def test_original_interview_pdfs_match_restored_text_and_headings(self):
        if git('rev-parse', '--is-shallow-repository').strip() == b'true' and not os.getenv('GITHUB_ACTIONS'):
            self.skipTest('Use a full checkout for historical PDF replay')
        for name, count in [('刘仲敬访谈409', 8), ('刘仲敬访谈417', 18),
                            ('刘仲敬论诸夏的历史发明', 13), ('阿拉伯之春概念来源与1848年革命', 11)]:
            with self.subTest(name=name), TemporaryDirectory() as tmp:
                edition = git('show', f'{RESTORED}:content/LZJT/LZJ-Lec-HistPhil_MoralPhil_Epist/{name}.md').decode()
                sha, url = re.search(r'/blob/([a-f0-9]{40})/(incoming/[^)]+)', edition).groups()
                source = Path(tmp) / (name + '.pdf')
                source.write_bytes(git('show', f'{sha}:{unquote(url)}'))
                actual = convert_pdf(source)
                self.assertEqual(actual.count('](#section-'), count)
                self.assertEqual(contents(actual), contents(edition))
