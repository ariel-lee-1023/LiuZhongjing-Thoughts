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

## How to use (drop-folder workflow)

1. Download the PDFs from the three LZJT sub-folders on biji.com.
2. Upload them into the matching folders in this repo:

```
incoming/
├── LZJ-Writings/                       
├── LZJ-FiguresCritique/                 
└── LZJ-Lec-HistPhil_MoralPhil_Epist/    
```

3. Push (or just upload via the GitHub web UI).  
   The Action will automatically:
   - convert every `*.pdf` with **PyMuPDF** + CJK-aware layout cleanup & paragraph reflow + mobile length balancing
   - write the `.md` files into the corresponding place under `content/LZJT/`
   - delete the source PDF (keeps the repo light)
   - commit & push the result

You can also trigger it manually: **Actions → Convert incoming LZJT PDFs → Run workflow**.

### Handling duplicate files and conflicts

The importer checks the exact output bytes before removing an input. An identical result is a duplicate. A different file at the same path, an unreadable file or failed verification leaves the input in place and causes a nonzero exit. Review the files in `incoming/`, rename distinct editions or resolve the conflict, then rerun the workflow. A failed batch does not reach the automatic commit step.

## Mobile reading and archive checks

Every Monday at 03:00 UTC, the [read-only check](.github/workflows/optimize-formatting.yml) compares every Markdown file under `content/LZJT/` with the reviewed [inventory](tests/archive-manifest.json). It also validates the interview index, headings and links, then tests recovery in a disposable clone. A discrepancy fails the run and identifies the files for review. The job has no push step or write permission. Manual runs use the same checks. The separate PDF import workflow is unchanged.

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

- Extraction uses PyMuPDF (layout-aware, continuous CJK text).  
  Post-processing removes inter-character spacing artifacts common in Chinese PDFs, joins mid-sentence lines across page breaks, balances paragraph length for mobile reading, and isolates detected section titles.
- The old 得到大脑 OpenAPI path is no longer used — the public API cannot see the deep folder PDFs.
