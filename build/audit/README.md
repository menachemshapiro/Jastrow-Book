# The audit: the site against the 1903 scans

Compares every page of the site with an OCR of the HebrewBooks scans and lists the differences, each with the piece of the scan it comes from. It also checks the site's text on its own, and its Bavli references. It runs on your computer with no Claude involved. You send Claude only `summary.txt`, plus any findings you want judged.

## Running it

```
source ~/jastrow/venv/bin/activate
cd ~/jastrow/Jastrow-Book
python3 build/audit/audit.py --check            # tools, Hebrew model, scans, paths
python3 build/audit/audit.py --pages 1-10       # the pilot
xdg-open work/audit/report/index.html            # the report
```

`--pages` also takes `1,5,7-9` or `all`. Each page's OCR is kept in `work/audit/pages/`, so a second run only compares again, which takes seconds. Add `--force` to OCR again, for example after changing `--dpi`. A page laid out by an older version of the layout step is laid out again by itself; it is OCR'd again only if its columns moved. Other options: `--jobs N`, `--dpi N` (default 400), `--no-talmud`, `--no-quotes`, `--no-verify`, `--no-reread` (skip stage 3), `--no-stage4`, `--entry-lines flush|indent`, `--out DIR`, `--site DIR`.

Needs: `pdftoppm` (poppler-utils), `tesseract` with the `eng` and `heb` models (`sudo apt install tesseract-ocr-heb`), and `pip install numpy pillow`. The scans are found through `build/paths.py` (`work/scans/*1.pdf` and `*2.pdf`, or `JASTROW_SCANS`). The quotation search needs Sefaria's Talmud text in `work/talmudtext`. Without it, only the range check runs.

## What comes out (in `work/audit/`)

| File | What |
|---|---|
| `summary.txt` | Counts by kind and per page. Paste this to Claude. |
| `findings.jsonl` | Every finding, one per line: page, entry, kind, severity, site text, OCR text, note |
| `report/index.html` | Start here. Likely errors first, then "worth a check"; minor ones are hidden until you tick their tile. Each finding is two boxes side by side: **Site** (the site's text with the words concerned highlighted, or a ‸ where words are missing) and **Book** (the scan crop with the words boxed in red, and what the OCR read). Filter by kind or page. Each finding can open the whole entry (text beside its stitched scan), the whole scan page, the layout picture and the site's page (local and live). Places where the OCR could not read the Hebrew are only counted (per page, at the foot): they say nothing about the site. |
| `report/entries.html` | Every entry: its scan, in all its parts (across columns and pages, in reading order), beside the site's text with every finding highlighted by severity. Hover over a highlight for what it is; click it to go to the finding. The same page links. |
| `marks.json` | Your verdicts. In the report, each finding has **Site is wrong**, **False alarm** and **Not sure**, and a note. They are kept in the browser as you go. In Chrome or Edge, **Autosave to a file…** (pick `jastrow-audit-marks.json` in Downloads once) then writes the file two seconds after every change and once a minute, so a crash loses nothing; after reopening the report, click **Resume autosave**. **Export marks** saves them as `jastrow-audit-marks-<date>-<time>.json` (in Downloads); each export holds every mark so far. Every marks file a run reads, and `work/audit/marks.json` before it is rewritten, is copied into `work/audit/marks_backup/` under its time, so no export or autosave overwrites the only copy. The next run reads that file from Downloads (or `--marks FILE`), merges it into `work/audit/marks.json`, and shows each verdict again on the same finding; filter by "not yet marked" to see only what is new. `summary.txt` then lists the false alarms by kind. Send Claude the marks file: each mark carries its finding, so it is all Claude needs to tune the audit. **Import marks** loads a file into a report by hand (Firefox keeps the browser's copy per run folder). |
| `pages/pNNNN/layout.png` | What the layout step found. Columns are red, the running head and foot green, a letter heading purple, lines blue. Look here first if a page's results look wrong. |

The "site page (local)" links expect the local preview: run `python3 -m http.server` in the repository, or point them elsewhere with `--site-url`. The live links go to the merged site (`main`), which may differ from your branch.

Severity: 1 = likely an error, 2 = check, 3 = minor or uncertain; the report shows `ib_named` and `abbreviation` in a section of their own, "Decide as a group". Two kinds group differences that look systematic, so they can be decided together: `ib_named` (the book prints "Ib." where the site names the work, e.g. "Snh.": Sefaria's expansion?) and `abbreviation` (the same abbreviation spelt with a letter more or less, e.g. the site's "Kidd." for the book's "Kid."). Treated as the OCR's doing, so minor or dropped: a word divided at a line's end however the OCR read the hyphen (rule 2.8); a space the OCR lost ("R.s.", "thealphabet"); c read as e; a misread Roman numeral; a headword whose reading is too unclear to compare (counted as not checked); two spellings of one word whose order can't be told from the OCR; a printer's signature at a column's foot. A number the OCR misread in a familiar way (a raised folio letter read as a digit: 39ᵇ as 895; a digit as a letter where the site has the digits) is minor. A column break the audit could only estimate is a check.

## How it works

1. **Scan** (`scan.py`). Each page is rendered from the PDF (book page n ≤ 683 → PDF 1 page n+16; n ≥ 684 → PDF 2 page n−683) and straightened. Its layout is found next:
   - the running head, and a rule under it;
   - a printed vertical rule between the columns (pp. 6 and 8 have one), taken out first;
   - the line pitch, measured in each column separately;
   - the gutter, found in two passes so that a letter heading crossing it doesn't narrow it;
   - any band crossing the gutter, which is a letter heading part-way down the page;
   - the column segments (two above such a heading, two below);
   - a printer's signature line at the foot, which is ignored.

   A column's box is never set into the gutter. A layout that cannot be right (a gutter much wider than a few percent of the page, a "heading" more than five lines high) is reported as a layout finding rather than used. Every column is OCR'd twice, with Tesseract's English and Hebrew models.
2. **Site** (`sitetext.py`). The page's HTML from `data/` becomes word tokens. Each token knows its entry, its offset in the text the column break is counted in, and whether it is Hebrew, a headword, a binyan form or a sense number. It also knows which right-to-left island the browser sets it in. The site's own column breaks are worked out the way `index.html` does it (letter pages, mid-page letters, `pages.json`).
3. **Compare** (`compare.py`). Each scan word is classed as Hebrew or English by which OCR reads it more confidently. A word hyphenated at a line's end is joined (rule 2.8). The whole page is aligned word for word in reading order, so an entry that runs from one column into the next, or onto the next page, is compared as one piece. The differences are then classified:
   - run-together and split words; words and numbers that differ (re-read at double size before being reported); folio sides;
   - text missing on the site, or not in the scan; doubled text;
   - words that slipped across a page break;
   - column breaks, compared with the site's (`column_break`), or proposed where the site has none (`column_break_unset`, with the offset to put in `breaks_all2.json` or `mid_breaks.json`);
   - Hebrew: the same words in the same left-to-right order on each line as the site shows them; headwords letter by letter. The order is checked only on words of three letters or more that the OCR read closely (`heb_order_sim`) and confidently (`heb_order_conf`), with boxes clearly apart; it is a likely error only when every word was read exactly. A headword whose letters differ is read again by itself at double size (cached in `reread_heb.json`); if the second reading agrees with the site, nothing is reported. A difference in letters the OCR confuses, or a ו or י more or less (a holam, shuruk or hiriq read as a letter), is minor. A site word the OCR read too poorly to pair (it dropped or added letters) is counted as not checked, not reported as different; short "words" the OCR makes of vowel points (דד, זז) are ignored;
   - entries: the site's entries are paired, in order, with the lines the book indents. The book indents an entry's first line by about an em and sets the lines after it flush; each line is measured against its own column's flush edge, so a column box that is a little off does not matter. One left over on either side is a missing entry, or two entries run into one;
   - word counts (`word_count`): each entry's English words, the site's against the book's. Differences the word-by-word comparison let pass without a finding, or with only a minor one (OCR noise, next to Hebrew), are added up per entry; an entry with two or more of the book's or the site's words left over is reported, with the words and the likely cause. Only words the book uses elsewhere count, and not numbers or Roman numerals. A safety net: on test pages the word-by-word comparison had already caught what it would catch;
   - the running head: page number and guide words. A wrong page number means the PDF page mapping is off.
   - **is the scan page whole?** (`scan_incomplete`, listed first in the report and in `summary.txt`). The page is flagged when:
     - the text runs to the image's edge (cropped);
     - there is a blank stretch of several lines inside a column;
     - a run of 15 or more of the site's words is not in the scan at all (the message says whether at the top, middle or foot);
     - under 75% of the site's words are found;
     - the image or text block is a different size from the other pages in the run.

     A column that ends lines above the other is reported as a "check", because the book balances its columns. Findings on a flagged page may come from the scan, not the site.
   - **stage 4, content first, order second** (`compare.stage4`): per entry, the words each side has that the other lacks are compared as a bag before their order. The same words on both sides at different places are one finding, "Same words, other order" (`order_differs`), not "missing" plus "extra". A word missing on one side and a word like it extra on the other (alike once the letters the OCR confuses are made the same) are one word read or typed two ways: a `word_differs`, which stage 3 tests. Hebrew words are paired as a bag too, and their order is then checked on each line and across lines (the word the site gives first must stand on the earlier line). A phrase doubled is caught whichever copy the alignment takes for the book's. What is not an error (AUDIT_PLAN.md, "Things to look out for") is applied before: words divided at a line's end however the OCR read the hyphen, final letters, mirrored brackets, vowel points (Hebrew is compared by its letters), spacing and punctuation.
   - **stage 3, both readings tested against the image** (`reread.py`, `compare.stage3`): every word, number, Hebrew and headword-letter finding, every Hebrew order finding, and every stretch of text the OCR did not match, is read again with Tesseract's character alternatives (`-c lstm_choice_mode=2`, hOCR): for each character it read, the others it considered and their confidences. It is read four ways, at the page's size and at double size, in grey and in black and white, cut to the word's own ink (from the OCR's box out to the spaces on either side; the OCR's box of a word it misread often leaves out a letter). Then Sefaria's reading and the OCR's are scored letter by letter against the alternatives: the best path that lines the reading up with them, each letter costing its confidence, a letter not among the alternatives (or missing, or one too many) costing much more. Each finding gets a verdict, shown in the report with both readings and their scores (and a filter):
     - **the OCR misread the book**: every letter of Sefaria's is among the alternatives and the word is nearly as likely as the OCR's (`re_ok`), or read with Sefaria's word as the only dictionary word (`--user-words`, system dictionaries off) the OCR finds it. Not a finding: kept as minor, with the scores.
     - **likely Sefaria's error**: the four reads agree on another word, it fits well, it is much likelier than Sefaria's (`re_err`), and the two are one word read two ways. Raised to "likely error".
     - **unclear**: both fit, or neither (worn print, or a crop that missed the word). For you.
     Then the words are asked too ("which side"): where the OCR's reading is no word of the book (seen once or never on the site) and Sefaria's is a common one, the OCR misread worn type. Numbers are judged on their digits (a raised side letter read as one more digit is allowed for). Next to Hebrew, each of Sefaria's English words is looked for among the scan's words of the gap: if all are there, the OCR took them for Hebrew or noise. For Hebrew order, both placings of the two words are scored against the two places in the scan: only the site's placing confirmed by the image is an error. Everything read is cached in `pages/pNNNN/reread3.json`, by crop, way of reading and model, so a second run reads nothing again. The reads use the same models as the OCR (`scan.lang_args`), so `--trained` swaps in the trained ones; the cache keeps them apart. Thresholds are in `compare.CFG` (`re_ok`, `re_err`, `re_good`, `re_weak`, `near_word`, `heb_order_conf_low`).
4. **Site-only checks** (`checks.py`): unbalanced brackets, sense numbers out of sequence, "un- worthy" hyphens, stray characters, repeated phrases, headword punctuation and display, alphabetical order.
5. **Bavli** (`checks.py`, using `talmud_index.citations` and `talsearch`). Each citation is checked against the tractate's range. Then the Hebrew that follows it (past a short remark such as "(prov.)"; Hebrew before it only when no full stop, semicolon or "v." comes between) is searched, without and with Jastrow's bracketed variants, and with the readings he names after it ("read …", "Ar.", "ed. …", "Ms. M. …") put in. When the phrase isn't found, every word of it on the cited daf (all but one, for three words or more) counts as found. It is searched on the cited daf, its neighbouring amudim, the rest of the tractate, and the whole Bavli, with abbreviations expanded (rule 2.5).

## Learning from the book itself

- **The OCR's misreadings, measured** (`ocrmodel.py`). Each run first counts, on every page audited so far, how the OCR misreads this book: wherever one site word stands against one scan word, the change between them ("5;" → "53", ב → כ). The counts are kept in `pages/pNNNN/pairs.json`. Your marks teach it too: a "false alarm" counts three times, a "site is wrong" is left out. A difference made only of changes seen three times or more is minor ("a misreading this OCR makes often"); once enough pairs are counted, a change never seen before stands out, and a confident, re-read word with such a change is a likely error.
- **Which side is wrong.** Sefaria's text was made by OCR too, so its typos are the same confusions ("narne" for "name"). A site word that is rare on the whole site (twice or less) where the book reads a common one (five times or more) is reported as a likely error in Sefaria's text.
- **Training the OCR on the book** (`train_ocr.py`). Where the scan and the site agree, the site's text is what the page says: those places are cut out as training pairs (English stretches of three words or more, Hebrew words with their vowel points), and Tesseract's best models are fine-tuned on them. Then `audit.py --trained` reads the scans with the trained models; pages read with other models are OCR'd again by themselves.

```
pip install python-bidi                                   # once
python3 build/audit/audit.py --pages 1-150                # the more pages OCR'd, the more to train on
python3 build/audit/train_ocr.py check
python3 build/audit/train_ocr.py prepare                  # training pairs from every page OCR'd
python3 build/audit/train_ocr.py train                    # a few hours; can be stopped and run again
python3 build/audit/train_ocr.py status
python3 build/audit/audit.py --trained --pages 1-10       # the audit with the trained models
```

## Two focused checks: columns and headwords (`focus.py`)

```
python3 build/audit/focus.py --pages 1-20              # both; or `columns` / `headwords` before --pages
```

Reads the audit's cached OCR (OCRs any page not yet done) and writes `work/audit/focus/<pages>_<time>/columns.html`, `headwords.html` and `summary.txt`. The site's text checks the scan as well as the other way round: Sefaria's text was made from this book and is mostly right, so a disagreement is flagged only when the image confirms it.

- **Columns.** For each column, the scan's first and last two lines beside the site's words at that end. Column breaks and page starts and ends come from the audit (`column_break`, `page_start`, `page_end`). The site's Hebrew words on either side of each break are also looked for in the image: first by the OCR's letters, matched loosely, then by re-reading each place with the OCR's alternatives (stage 3) and scoring the site's word. A Hebrew word the image places in the other column confirms the break is wrong. If the Hebrew sits where the site puts it, an estimated break is downgraded.
- **Headwords.** The headword is found in the ink: stretches of ink separated by word spaces, measured in the line's letter band, whose letters are large. These run from the line's start, with only marks, a homonym number or a joining word (constr., also, a., or) between them. A grammar label (ch., m., pr. n.) ends the headword. Flagged:
  - a first letter that is not the section's;
  - English in the headword, or a second headword in the entry;
  - letters: stage 3 runs for headword findings only. A letter is flagged only when the image fits the OCR's reading clearly better than Sefaria's. Confusions the OCR makes 100 times or more on this book (ג/נ, ט/מ) are left as minor;
  - forms: the site's words are looked for among the large words, matched loosely. A flag is raised only for a large word the site lacks that was read surely, or a site word with no large word for it. A word the OCR split or joined doesn't count;
  - punctuation: doubled marks, a space before a comma, stray points, full stops, unpaired brackets. Each proposed removal is tested against the marks in the image in that gap between the headword's words. "Scan confirms: no mark here" is likely wrong. "Scan shows a mark here: keep" drops the proposal.
- In the report, click a character to strike it or bring it back, and mark the entry Wrong. **Export** then writes the removals as `text_fixes` records (page, entry, old, new, why) for `build/apply/commit_round.py`.

Pages 1–20 (31 Oct): columns 14 likely / 3 check. Each of the 14 (7 breaks, both sides) is confirmed by the Hebrew at the edge. Headwords 3 likely / 26 check / 127 minor; before the two-way tests, 1 / 51 / 237. The 3 likely were checked against the crops, and all are real: A00018 (אַכָּה for the book's אַבָּה), A00271 and A00286 (", ," where the book has one comma or none).

**Side by side** (headwords.html): each card's **Side by side** button opens the whole entry, the site's text set with the website's own stylesheet and fonts beside the scan of the entry on that page (cut from the page image, so nothing extra is saved). **Side by side: all** opens every card shown as you scroll. **columns.html** has a **Side by side** button on each page: the page on the website (live site by default; type http://localhost:8000/ in the "site" box for your local copy) beside the whole scan page. In both reports **OK** means the site is right (a false alarm), **Wrong** that the site is wrong and needs fixing. Reports made before this view existed get it with `python3 build/audit/focus_patch.py` (every folder in work/audit/focus/, a few minutes for the whole book; the old file is kept as headwords.orig.html). To regenerate the headword reports instead: `bash build/audit/focus_all.sh 1 1800 headwords`.

**Damaged PDF pages.** pp. 133 and 134 (cut off at the binding) and 1269 (a fragment) are read from replacement GIFs in the private Jastrow-Notes repo (`scans/gif/`, see its `scans/README.md`); so are pages the layout step cannot lay out from the PDF (461, 1203, 1650). scan.py finds them by itself; no option is needed when checking the whole book.

## Limits

- Tesseract does not read vowel points reliably. Hebrew is compared by its letters, and only headwords letter by letter.
- Whether the browser *shows* a headword correctly is checked from the site's markup (`unicode-bidi` islands, spacing), not by rendering the page.
- Thresholds live in `compare.CFG`. They were tuned on synthetic pages (`tests/make_synthetic.py`) and will need adjusting on the real scans.

## Line review: training and test lines for OCR engines

`linereview.py` makes a page for checking the scan line by line (KRAKEN_PLAN.md, "Line review"). Each card is one of kraken's lines: the scan crop; the site's text for that line, divided where the book divides it (the audit's alignment puts each matched word on its line; the words between are shared out, and a line whose ends were only estimated is flagged); and, with the words that differ marked, the readings of Tesseract, of the PDF's own OCR layer, and of kraken. Vowel points are not compared. You mark each line Right, Edit (correct it), Bad line or Skip, and Export `jastrow-lines-<name>-<time>.json`: these become kraken's hand-checked training lines and, from held-out pages, the gold lines that measure every engine.

```
source ~/jastrow/kraken-venv/bin/activate          # kraken's lines, once per page (about a minute a page)
M=~/.local/share/htrmopo/78d7d26e-50b3-55f8-b839-c7a882ea2053/McCATMuS_nfd_nofix_V1.mlmodel
for p in 0013 0151; do kraken --threads 3 -x -i work/audit/pages/p$p/page.png work/audit/pages/p$p/kraken_mccatmus.xml segment -bl ocr -m $M; done
source ~/jastrow/venv/bin/activate
python3 build/audit/linereview.py --pages 13,151 --site ~/jastrow/jb-site --name NAME
xdg-open work/audit/lines/NAME/index.html
```

## Line ends from the trained readers (`line_ends.py`)

`linereview.py` cuts the site's text into lines by what stock Tesseract and the PDF's text layer saw, which is often wrong at a line's first and last word. `line_ends.py` places each line by the r6 readings instead: the run of the page's words that best fits what kraken_r6 read, and separately tess_r6; an end is moved only when both choose the same run. The text always comes from the site, never from a reader.

```
python3 build/audit/line_ends.py score   --lines lines.json --marks marks.jsonl --site ~/jastrow/jb-site
python3 build/audit/line_ends.py propose --lines lines.json --marks marks.jsonl --site ~/jastrow/jb-site --out proposals.json
```

On the 2,047 lines of pp. 1-300 marked Right or Fixed by 25 Dec 2026, by how far the readers bear the placing out:

| Both readers place the line alike, and... | Marked lines | Right |
|---|---|---|
| read every word of it; the ends stay | 925 | 924 |
| read every word of it; an end moves | 302 | 296 |
| not every word; the ends stay | 641 | 620 |
| not every word; an end moves | 98 | 67 |
| (only one reader, and it agrees with the present ends) | 63 | 57 |

So the first two rows can be taken by machine and the rest need a look. It writes proposals only. `kraken_prep.py --ends FILE` (any command; off by default) takes the lines' texts from its `proposals.json`, or from `line_texts.json` in Jastrow-Notes: lines both readers read in full become the tier `ends`, lines compared with the scan `eye`, and the user's marks and the held-out pages still come first. `linereview.py` itself is unchanged. A proposal also says `swapped` where the site has two Hebrew words at the break the other way round from the book, and `clash` where two neighbouring lines do not meet.

`line_ends.py split` (same options) joins the Hebrew that ends a line to the Hebrew that begins the next and lists the phrases whose words the site has in another order: 23 on pp. 1-300, all confirmed on the scan, from the 4,575 lines of the Line Check page (plus one false one, 82:57).

`pack_lines.py` (run in kraken's environment) puts every line's readings from `work/` into one small file that `line_ends.py` reads, to upload to a chat; with `--crops` it packs the images of the lines left open.

## The next pages, in one command

```
bash build/audit/next_pages.sh 301 600        # cut into lines, read by both r6 readers, laid beside the site, sent
bash build/audit/send_to_notes.sh 1 300       # only the sending: page images, readings, training scripts
```

`next_pages.sh` keeps what is done: run it again after a stop or a failed page. It sends to branch `scans` of Jastrow-Notes, which is kept apart from `main` (`pack_pages.py` makes the images: one bit a pixel, fifty pages to a zip). Neither script changes the site or a mark.

## Vowel points without a scan (`point_checks.py`)

Lists pointing that cannot be right in itself (two vowels on one letter, a dagesh in ח, a holam on the letter before its vav). Whether a possible pointing is the book's needs the scan: the readers so far were trained without points.

## Measuring it

`tests/measure.py` says whether a change to the audit makes it better (AUDIT_PLAN.md, "How we know it is getting better"). It plants errors of the kinds Sefaria's text has in a copy of `data/` (`tests/plant.py`: typos rn/m, c/e, n/u, u/n, h/b; one or two words missing; a phrase doubled; two Hebrew words swapped; a headword letter changed for a look-alike; a folio digit), audits the unchanged site and the copy, and counts:

- **found**: planted errors with a "likely error" or "check" at their place (not one the re-reading settled as the OCR's);
- **false**: "likely error" and "check" findings on the unchanged site from the comparison with the scan (the checks of the site's text alone, the Talmud checks and the layout are left out); on the real scans your marks say which of them are real;
- **unclear**: findings the re-reading left unclear among those, the ones you would have to read.

```
python3 build/audit/tests/measure.py --pages 1-10 --label after                 # the real scans' OCR in work/audit/pages
python3 build/audit/tests/measure.py --pages 1-10 --label before --audit-args "--no-reread --no-stage4"
python3 build/audit/tests/measure.py --pages 1-10 --synthetic                     # no scans needed
```

Each run adds a line to `work/audit_measure/results.tsv` and prints a summary (also in `last_summary.txt`); `--seed N` plants other errors. Keep a change only if it doesn't make these worse.

## Testing without the scans

`tests/make_synthetic.py [--worn] OUTDIR 1 2 3` sets the site's text as a two-column book page and writes a PDF laid out like the real ones; `--worn` makes it look like a worn printing scanned in grey (faint, broken and spread ink, speckles, grey paper, blur). Run the audit on it with `JASTROW_SCANS=OUTDIR`. On unchanged text it should report almost nothing; on a copy of `data/` with errors put in, it should find them.
