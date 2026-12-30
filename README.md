# LiuZhongjing-Thoughts

[**刘仲敬访谈 001–283**](INTERVIEWS.md) · [著作](content/LZJT/LZJ-Writings/) · [人物评传](content/LZJT/LZJ-FiguresCritique/) · [讲座与访谈](content/LZJT/LZJ-Lec-HistPhil_MoralPhil_Epist/)

[**数卷残编言论集 · 分卷阅读**](reading/shujuan/README.md) · [刘仲敬访谈 409](content/LZJT/LZJ-Lec-HistPhil_MoralPhil_Epist/刘仲敬访谈409.md) · [刘仲敬访谈 417](content/LZJT/LZJ-Lec-HistPhil_MoralPhil_Epist/刘仲敬访谈417.md)

Open a range in the interview index and select **正文** to skip directly to the conversation.

**For AI agents: start with [AGENTS.md](AGENTS.md) — it tells you how to navigate `content/`.**

Archive of **刘仲敬思想 (LZJT)** PDFs → clean Markdown.

> **建议搭配使用 / Recommended pairing**  
> 本仓库是**知识库**（原始文本归档）。  
> 分析视角 / skill 请搭配：  
> **[liu-zhongjing-perspective](https://github.com/ariel-lee-1023/liu-zhongjing-perspective)**  
> 一个提供一手材料，一个提供解读框架。  
> This repository is the **knowledge base**.  
> For the analytical perspective / skill, use **[liu-zhongjing-perspective](https://github.com/ariel-lee-1023/liu-zhongjing-perspective)**.  
> One supplies the primary sources; the other supplies the interpretive frame.

> **Intellectual Property Notice**  
> All original texts by **Liu Zhongjing (刘仲敬)** remain his exclusive intellectual property.  
> This repository claims no ownership of the underlying content.  
> See [NOTICE.md](NOTICE.md) for the full bilingual disclaimer.

## Upload a PDF

Upload each PDF directly to one of these folders on `main`. Keep the original title in its filename. Mixed-case PDF extensions work.

- [Books and collected writings](incoming/LZJ-Writings/)
- [Biographical essays](incoming/LZJ-FiguresCritique/)
- [Lectures and interviews](incoming/LZJ-Lec-HistPhil_MoralPhil_Epist/)

Open [Convert incoming LZJT PDFs](https://github.com/ariel-lee-1023/LiuZhongjing-Thoughts/actions/workflows/sync-lzjt.yml) and read **PDF intake** in the run summary. A push affecting `incoming/` checks pending PDFs on the latest `main`. The manual **Run workflow** option defaults to a preview. Clear **Check uploads without publishing** to retry publication.

| Result | What happens on a publishing run |
| --- | --- |
| NEW | A verified Markdown edition and its checksum are added. Its source link points to the immutable PDF upload in Git history. The corresponding input leaves the drop folder in the same commit. |
| DUPLICATE | An existing edition with a matching pinned source path and identical PDF bytes stays untouched. The redundant upload leaves the drop folder. |
| REVIEW | The original stays in `incoming/`. Read the file and page details in the summary. Correct the source or review the layout manually. A distinct edition needs a distinct name. |

A mixed batch can publish the verified files and still show a failed run for the files awaiting review. A failed archive check, unexpected staged change or concurrent update to `main` prevents publication. Retry on the latest revision after resolving the cause.

### What the converter checks

The [layout reader](scripts/pdf_layout.py) targets single-column text PDFs. It compares page text with painted glyphs, checks printed contents and bookmarks against actual headings, and renders the resulting GitHub Flavored Markdown. Body text must survive in order. Generated links must reach their own heading, including repeated titles. Isolated numbers, dates and ellipses are retained. Only a verified sequence of right-margin page numbers is treated as folios.

Scans, illustrations, complex tables, external PDF annotations, ambiguous headings, unresolved navigation and editions requiring a separate mobile copy (at least 1,000,000 output bytes) need review. These checks do not establish the factual or transcription accuracy of the original PDF.

### Local preview

Use a clean full checkout with the uploads committed and Python 3.12. Run from the repository root.

```sh
python3 -m pip install -r scripts/pdf-requirements.txt
python3 -B scripts/convert_incoming_pdfs.py --dry-run
python3 -B -m unittest discover -s tests -v
```

The preview is also the default. `--apply` installs and stages the accepted files in the current checkout, including removal of their committed inputs. The local script never commits or pushes. Exit 0 means all inputs passed, 2 means some require review and 1 indicates an import failure. The [upload workflow](.github/workflows/sync-lzjt.yml) runs the checks again before pushing. Existing manuscripts and their checksums remain protected.

## Mobile reading and archive checks

Every Monday at 03:00 UTC, the [read-only check](.github/workflows/optimize-formatting.yml) compares every Markdown file under `content/LZJT/` with the reviewed [inventory](tests/archive-manifest.json). It also validates the interview index, headings and links, then tests recovery in a disposable clone. A discrepancy fails the run and identifies the files for review. The job has no push step or write permission. Manual runs use the same checks. The [upload workflow](#upload-a-pdf) runs separately.

The reviewed PDF editions link to their original uploads in Git history. The weekly tests also check the [book illustrations](tests/figure-manifest.json), internal navigation and the 22 mobile volumes against the [complete text](content/LZJT/LZJ-Writings/数卷残编言论集%20%28刘仲敬%29.md). To preview a revised set of volumes in a new directory, run `python3 scripts/shujuan_reading.py --export ../shujuan-preview` and review the differences.

For an optional reading folder with collapsible contents and transcript shortcuts, run the following from the repository root. Use a new folder outside the checkout.

```sh
python3 scripts/mobile_interviews.py --export ../LZJT-mobile
```

Open the generated `README.md` in a viewer that supports GitHub Flavored Markdown and HTML disclosure elements. The archive retains its original paragraphs, punctuation and expanded contents.

See [December 28 recovery](RECOVERY.md) for the offline dry run, exact restoration, safeguards and tests.

## Output layout

```
content/
└── LZJT/
    ├── LZJ-Writings/
    │   └── <original-name>.md
    ├── LZJ-FiguresCritique/
    │   └── <original-name>.md
    └── LZJ-Lec-HistPhil_MoralPhil_Epist/
        └── <original-name>.md
```

## Notes

- The old 得到大脑 OpenAPI path is no longer used — the public API cannot see the deep folder PDFs.
