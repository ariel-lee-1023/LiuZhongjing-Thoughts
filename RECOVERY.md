# December 28 interview recovery

The [scheduled run](https://github.com/ariel-lee-1023/LiuZhongjing-Thoughts/actions/runs/52279433769) started at [9ddc8eb](https://github.com/ariel-lee-1023/LiuZhongjing-Thoughts/commit/9ddc8ebeed65304d7777344a44a0b233d2eb0a8b), scanned 443 Markdown files and pushed [8a896ff](https://github.com/ariel-lee-1023/LiuZhongjing-Thoughts/commit/8a896ff9989470e2692361ccf1fe05b0eea0089c). Replaying the old formatter on the parent produced the same content tree. All 281 changed interviews carry the 校对稿 marker. The other 162 files were unchanged.

## Offline use

Use Python 3.9 or newer and a local Git checkout with both commits. Run these commands at the repository root. The tool does not fetch, change branches, stage files, commit or push. Use `--repo PATH` to operate on a different checkout.

```sh
# Inspect the fetched branch even if the working tree is on a different commit.
python3 scripts/repair_interviews.py --dry-run --ref origin/main --only 001 003
python3 scripts/repair_interviews.py --dry-run --ref 8a896ff --json

# Inspect the working tree. This is also the default with no arguments.
python3 scripts/repair_interviews.py --dry-run

# Only on a checkout with the damaged files, after reviewing its preview.
python3 scripts/repair_interviews.py --apply
python3 scripts/repair_interviews.py --check
python3 scripts/mobile_interviews.py
python3 -B -m unittest discover -s tests -p 'test_mobile*.py' -v
```

- `--ref` reads a snapshot and cannot be combined with `--apply`. Omit it to check or repair the working tree. A checkout at the original parent should report 281 clean files.
- `--only 001 003` limits any mode to those files. The default scope is the complete diff between the two pinned commits. Requests outside it, including 002 and 114, fail before any write.
- `--check` returns 1 if there is a pending repair. Conflicts and errors return 2. Other successful operations return 0. With `--json`, each file has a path and a status. Diagnostics describe the damage **before** any writes. Run `--check` after `--apply` to verify the result.
- Only an exact damaged blob with matching HEAD and index can be replaced. A different edit, missing file, link or incompatible staged change blocks the entire selected batch. Keep those edits and review them separately. There is no force option.
- Each replacement uses the exact original bytes and a same-directory temporary file. The tool rechecks the current content before renaming and verifies the result. It attempts to roll back earlier writes on a caught failure and reports unresolved files. Avoid concurrent edits. The batch cannot be atomic across a crash or power loss.

## How the damage occurred

1. The [old workflow](https://github.com/ariel-lee-1023/LiuZhongjing-Thoughts/blob/8a896ff9989470e2692361ccf1fe05b0eea0089c/.github/workflows/optimize-formatting.yml#L27-L43) ran the PDF-oriented optimizer on existing Markdown and pushed changes directly. It ran no integrity check. The [source guard](https://github.com/ariel-lee-1023/LiuZhongjing-Thoughts/blob/8a896ff9989470e2692361ccf1fe05b0eea0089c/scripts/optimize_formatting.py#L276-L325) exempted an exact 定稿 line near the start. The 校对稿 header fell through and only the first heading was protected.
2. [Reflow](https://github.com/ariel-lee-1023/LiuZhongjing-Thoughts/blob/8a896ff9989470e2692361ccf1fe05b0eea0089c/scripts/optimize_formatting.py#L141-L197) stripped Markdown markers, indentation and many paragraph boundaries. It joined unfinished buffers without a separator. The hard-coded section names omitted 本期语录 and all 1,843 interview subheadings. NFKC also changed punctuation and spacing.
3. The [PDF contents filters](https://github.com/ariel-lee-1023/LiuZhongjing-Thoughts/blob/8a896ff9989470e2692361ccf1fe05b0eea0089c/scripts/optimize_formatting.py#L89-L138) skipped short summaries and quotes until 正文. The writer dropped empty sections. In 279 files both blocks disappeared. In 088 and 264 the text survived but 本期语录 lost its heading. Of 2,686 original TOC links, 2,403 lost their targets.
4. The same page heuristics dropped 285 body lines across 146 interviews. The first matching rule was a cluster of short numbers for 173 lines, leader dots for 67 and an initial page-like number for 45. Interview 003 lost [an entire answer on line 47](https://github.com/ariel-lee-1023/LiuZhongjing-Thoughts/blob/9ddc8ebeed65304d7777344a44a0b233d2eb0a8b/content/LZJT/LZJ-Lec-HistPhil_MoralPhil_Epist/刘仲敬访谈003.md#L47). The [resulting line 13](https://github.com/ariel-lee-1023/LiuZhongjing-Thoughts/blob/8a896ff9989470e2692361ccf1fe05b0eea0089c/content/LZJT/LZJ-Lec-HistPhil_MoralPhil_Epist/刘仲敬访谈003.md#L13) joins the surrounding paragraphs.

For diagnosis only, the tool locates missing lines under 正文 by comparing letters and numbers after NFKC normalization. Original line lengths include punctuation and spaces, excluding newlines. The 285 lines total 43,664 characters. Recovery and acceptance require exact bytes, including original punctuation, indentation and paragraph breaks.

## Prevention

The revised workflow has read-only permissions. It checks the current structure and index, while the historical replay runs in a separate local clone. A shallow checkout without both objects skips replay tests. The scheduled checkout requests full history and fails if either commit is missing. The legacy optimizer only considers marked PDF exports and rejects changes to nonblank lines. The separate [PDF importer](README.md#upload-a-pdf) now has its own pre-publication checks.

The [index](INTERVIEWS.md) also lists 002, which was unaffected. If a future edit changes a title, review `python3 scripts/mobile_interviews.py --print-index` before replacing the index. The anchor check covers the characters in this series. Unrecognized punctuation requires review. The optional [reading export](README.md#mobile-reading-and-archive-checks) adds shortcuts and a disclosure around the nested list, leaving the archived Markdown untouched.

## Reviewing planned edits

The weekly job reads [the approved checksums](tests/archive-manifest.json) for every Markdown file under `content/LZJT/`. At recovery, all 443 entries matched the original Git blobs. They include 281 校对稿, 104 定稿 and 58 PDF conversions. The check detects even a single deleted sentence with intact headings. It also reports missing markers, renamed manuscripts and new editions. An intentional edit needs review before its checksum changes.

1. Run `python3 scripts/check_manuscripts.py` and inspect the listed changes against the source.
2. Run `python3 scripts/check_manuscripts.py --print-manifest` to see the proposed inventory. Update only the entries you have reviewed in `tests/archive-manifest.json`. Keep untouched entries identical.
3. Review the manuscript and inventory diffs together. Run the check and the mobile tests again. Keep the incident commits in the recovery script fixed.

The checker has no write mode. Keep any future repair separate from the recurring job.

## Follow-up audit of finals and PDF conversions

The December 28 diff left these two groups untouched. Earlier PDF cleanup runs had already removed paragraphs containing dates, several numbers or repeated dots. Replaying the historical filters reproduced the missing first question in 刘仲敬访谈409 and the missing opening in 刘仲敬论潜伏者叶剑英.

The follow-up compared 104 finals with their separately held sources. Six needed narrow Markdown corrections for speaker labels or accidental strikethrough. The archive now holds 281 校对稿, 104 定稿 and 57 PDF conversions. One anthology was withdrawn separately. Independent interviews retain their own paths.

- For the 57 remaining PDF editions the source line links to a specific upload in Git history. The comparison used 4,087 pages. For 44 shorter works corresponding document paragraphs were checked against printed text, accounting for misencoded glyphs, title variants, list labels and page furniture. The inventory of biographies follows the spatial order of the printed tables and retains its original source links.
- For the 12 books, the visible text check compared the PDF text layer in reading order with the rendered Markdown after removing whitespace and added navigation. The 12 shadow copies of headings in 民国纪事本末 were counted once. Chapter images, bookmarks and printed contents helped locate headings. The image inventory covers the distinct book illustrations, covers and maps. Repeated copies and small navigation icons are excluded.
- The weekly checks use the reviewed byte inventories, internal targets, Git source paths and published reading files. They do not re-extract the PDFs. An intentional illustration change requires review of the image and the corresponding SHA-256 in [the figure inventory](tests/figure-manifest.json). The [mobile volumes](reading/shujuan/README.md) are derived copies outside the canonical archive. Their combined sections must match the complete book byte for byte.

These checks establish coverage of the source text layer, including material that may be inaccurate in the supplied edition. Transcription accuracy, factual claims and the availability of third-party sites require separate review.
