# Changelog

What changed in each release of Prajnya. Versions are tagged in this
repository (`git tag`), and every output JSON records the version that produced
it in `document_info.pipeline_version`.

---

## 6.14.3

- **Two tables of the latest benchmark round were scored against an incomplete
  answer key.** Each is printed in two parts under one label, and the key held only
  the first. The key and the scorer now read all parts. The overall scores move by
  0.002 at most and the order of the tools is the same: Prajnya's is 0.857 (0.856
  before), its table score 0.906 (0.893 before).
  [The old and new values](BENCHMARK.md#correction-of-28-december-2026-tables-printed-in-two-parts).
- **Body text by page layout.** `benchmark/harness/by_layout.py` counts missing and
  split sentences in two-column and one-column papers;
  [the result](BENCHMARK.md#body-text-by-page-layout) is in BENCHMARK.md.
- **The score with title and abstract can be recomputed by anyone.**
  `benchmark/harness/overall.py` now prints it beside the published one.
- **A known fault, fixed from the next round on:** the scorer's text clean-up puts a
  space before a subscript ("CO 2"), which costs every tool a little, MinerU's titles
  the most. BENCHMARK.md gives the size of it.
- Prajnya itself, and its output, are unchanged from 6.14.0.

---

## 6.14.2

- **The benchmark's overall score will count the title and the abstract** from the
  next round on. The rule is amendment A24 in
  [`benchmark/PROTOCOL.md`](benchmark/PROTOCOL.md), and
  [BENCHMARK.md](BENCHMARK.md#round-5-under-the-next-rounds-rule) shows the latest
  round counted both ways, as does the README. The published score of 0.86 is not
  changed.
- Documentation only: the code and the output are unchanged from 6.14.1.

---

## 6.14.1

- **The benchmark folder explains itself.** [`benchmark/README.md`](benchmark/README.md)
  shows how to score another PDF parser on the same papers, how to use papers of
  your own, how to run the published rounds again, and what each folder holds.
- **The figure-crop scores can be rerun by anyone.** `fetch_corpus.py` did not
  download each paper's PMC record, so the step that finds the publisher's
  figures on the page (`locate_key_figures.py`) stopped with an error on a fresh
  copy. It now downloads it. If you already have the papers, run
  `fetch_corpus.py` again: it adds only the missing files. The published scores
  are not affected.
- Prajnya itself, and its output, are unchanged from 6.14.0.

---

## 6.14.0

- **Research articles are no longer taken for books.** Three things misled the
  document check: the ISBN of a book the paper cites, figure labels that look
  like a contents list, and a long review's own contents list. An ISBN in a
  reference list is now ignored, a contents page must have rising page
  numbers, and a paper with a journal DOI on page 1 and no ISBN or book DOI is
  never a book. Checked on 314 articles and on 49 others not used to
  develop it: all read as articles.
- **A document wrongly sent to the book route no longer loses its pages.** It
  is still marked `failed`, with a message saying why.
- **Back matter leaves the body text.** Acknowledgements, funding, author
  contributions, competing interests, data and code availability, publisher's
  notes and similar sections after the article are now marked as outside the
  body (`outside_body` kind `back_matter`, output contract 1.9); the page text
  (`content`) keeps them. Reference lists printed without a "References"
  heading after such a section leave the body with it. On 25 papers not used to
  develop it, body text came closer to the published text by 0.088 on average.
  **Known limit:** an ethics statement or a disclaimer printed among the back
  matter leaves the body too.
- **The title block and the abstract leave the body text of page 1.** The
  title, authors, affiliations and the abstract are marked as outside the body
  (output contract 1.10), and the abstract is given in its own top-level
  `abstract` field. A drop capital split by the PDF ("T$^{he}$ germline") is
  joined back into its word in the body. On 25 papers not used to develop it,
  body text came closer to the published text by 0.10 on average, and the
  abstract matched the published one at 0.95.
- **Figure and table legends leave the body text.** A legend the page still
  held as running text, because its maths was written differently from its
  record, because it printed on the page after its figure, because it
  continued from the previous page, or because the stored caption kept only
  its first lines, is now marked as a `caption` outside the body (output
  contract 1.11). Every `caption` span now names its figure or table records
  (`figure_ids` / `table_ids`). On 25 papers not used to develop it, legends
  left in the body fell from 54 to 6, and body text came closer to the
  published text by 0.026 on average, with no article text removed.
  **Known limits:** a legend whose figure was not detected stays in the body,
  and so do video legends that have no figure of their own.
- **A book's running headers leave the body text.** Each chapter prints its
  authors on one page and its title on the facing one; Prajnya missed many of
  them, and some were joined to the page's last word. In the one book tested,
  headers left in the body fell from 71 to 0 in the chapters used to develop
  the fix and from 20 to 6 in the others, with no text of the book removed.
  **Known limit:** very short chapters (3 and 8 pages in that book) keep some
  of their headers.
- **Paragraphs are marked on pages read from the PDF's text layer.** Those
  pages were one run of lines; now a blank line in `body` separates
  paragraphs, headings and list items, as on model-read pages, and each page
  says whether it opens in the middle of a paragraph
  (`metadata.starts_mid_paragraph`; output contract 1.12). The starts are
  found from the printed layout (indents, spacing, type), not from
  punctuation, and are also given as offsets in `content`
  (`metadata.paragraph_starts`). The page text itself is unchanged.
- **Captions garbled by maths fonts.** Greek letters that a "Symbol" font
  stores under private codes are now written as letters (μ, α). And a figure
  or table record can carry a second caption, `caption_read`: the same legend
  as the reading model wrote it, with "=" where the PDF's font gives "¼", and
  with its sub- and superscripts. It is kept only when it agrees with the PDF's
  caption, which stays as it was in `caption` (output contract 1.13).
  **Known limit:** where the model left the legend out of the page text, a
  caption garbled in any other way stays garbled.

**Benchmark.** A new round on 90 papers in biology, physics and chemistry, with
one overall score per tool: [BENCHMARK.md](BENCHMARK.md#round-5-v6140-2026-12-27).

**Known issues**

- **Some papers get no citation links at all.** It happened to 12 of the 90
  benchmark papers, at citation level `online`. When the reference list in the
  PDF cannot be read, or does not match Crossref's, Prajnya gives the
  reference list but leaves `citations.markers` empty instead of guessing.
- **The `abstract` field is work in progress.** A cover sheet added by a
  library (JSTOR) can be taken for the abstract, and an abstract that runs on
  to page 2 is cut at the foot of page 1. The page text (`content`) is complete
  in both cases.
- **Formulas are the weakest part** in the benchmark: 0.74 for formulas on their
  own line and 0.64 for those inside the text.

---

## 6.13.0

Most of this release is about tables and figures: every table's grid is now in
the page text, tables are found on every kind of page, and figure captions are
kept whole. Measured on 90 papers it had never seen ([BENCHMARK.md](BENCHMARK.md)),
it finds 99% of the numbered tables and 97% of the figures.

**Known issues**

- **A research article can be taken for a book.** It happened to 1 of the 90
  benchmark papers. The book route then stopped on an over-long title, and the
  output has no pages. Such a file says so: `document_info.status` is `failed`
  and `document_info.document_type` is `book`. Look for `failed` files after a
  folder run.
- **Body text is behind the rest.** It is less close to the published text than
  figures and tables are, and about a quarter of figure and table captions are
  also left in it. This is the focus of the next version.

**Security**

- **Prajnya Studio no longer uses the `orjson` library.** Its newest release has
  four published memory-safety flaws and no fixed version, and Studio handed it
  text taken from PDFs. Studio now uses Python's own JSON code and looks the
  same. The command line never used it. **If you use Studio from 6.12.0 or
  earlier, update.** Security scanners still list the package, because NiceGUI
  installs it. Details: [SECURITY_REVIEW.md](SECURITY_REVIEW.md).

**Changes**

- **A new layout model: PP-DocLayoutV4 replaces PP-DocLayoutV3** as the
  model that finds figures, tables and captions on each page (still on the
  CPU, still Apache-2.0). On the benchmark papers it finds 503 of 554 known
  figures against 449, keeps 470 of them whole against 420, boxes a table on
  183 of 188 olmOCR-bench table pages against 176, and takes ~29% less time
  per page. Fetch the new file per `models/README.md`
  (`models/layout/pp-doclayoutv4.onnx`, 137 MB). Known weakness: in a book
  it can call an abbreviation list a table.
- **The layout model is chosen in the config, like every other model.**
  `layout_detector` in the strategy config now names a layout profile in
  `config/layout_profiles/` (`pp-doclayoutv4` by default, `pp-doclayoutv3`
  to go back), which holds the model file and its settings. **Action needed
  for an edited config:** the old value `onnx` is no longer accepted; the run
  stops with a message naming the available profiles. Replace it with
  `pp-doclayoutv4`.
- **One table, one box.** When the layout model boxes a table in pieces (the
  whole table plus some of its rows, or an upper and a lower half), the
  pieces are now joined into one box before the table is read, so no row is
  read twice and no table is read in halves. Checked on 90 papers the rule
  was not designed on: with V4, 9 tables joined correctly, none wrongly. Two tables
  with a caption or heading between them stay apart. Rare remaining risk:
  two separate tables stacked with almost no gap and nothing detected
  between them can be joined.
- **Every table's grid is now in the page text.** On a page the full-page
  model reads, each table is also read from its own crop into a grid of rows
  and cells; until now that grid was kept only on the table object
  (`metadata.tables[].grid`) and the page text (`content`) kept the
  full-page read's own version, often plain lines whose cells were lost. The
  grid now replaces that version, where the table was printed, behind the
  marker `<!-- table grid (crop read) <table id> -->`; a line is removed only
  when the grid carries it, so nothing the crop read missed is lost. Where
  the page holds no copy (a scan, or a table the full-page read skipped) the
  grid is added at the end of the page. `body` leaves the grids out, as it
  leaves out every table. On 25 papers not used to build it,
  no page lost text and no page kept a copy beside its grid (`eval/table_in_text/GATE_R3.md`).
  A row the full-page read wrote with broken HTML in it no longer stays in
  front of the grid, where it hid the whole table from an HTML reader
  (1 line in 21,363 archived pages; `eval/broken_table_line/`).
- **Figure captions no longer stop before the end of the printed legend.** About one figure in
  ten had a caption that stopped early. The main causes: a legend printed on
  the page after its figure was stored as its first line only; a legend
  running over a page break (PLOS, Cell Press, eLife, Frontiers) was never
  continued; and a superscript or symbol in a line could end the reading.
  Captions also no longer run on into the page footer, which happened to
  Science Advances figures at the foot of a page. On 38 papers not used to
  build it, captions that end early went from 8 to 2 of 248, captions running on
  by ten words or more from 15 to 3, and none lost text. Legends with built-up
  formulas can still stop early (`eval/cut_captions/GATE.md`).
- **Figure legends printed in two side-by-side columns are kept whole, in
  reading order.** Until now such a legend often kept only one of its columns,
  or the two came out mixed line by line where the space between them is
  narrow (Springer books); the lost half was missing from the page text too.
  On 157 papers not used to build it, 24 figures had lost more than 15% of
  such a legend; now none has, and no caption lost text. A two-column legend
  that also runs over a page break can still stop at the break
  (`eval/two_column_legends/GATE.md`).
- **A page whose reading ran out of room is read again, in pieces.** The
  reading model sometimes repeats itself until its output limit, or a page is
  too dense for one read (about 1 page in 500); the rest of the page was then
  missing. Such a page is now cut along its columns and read piece by piece.
  If a piece runs out of room too, the first read is kept, and the page's
  `metadata.finish_reason` still says `length`. A page dominated by rows of
  dots can still fail this way. `metadata.read_in_pieces` records it.
- **`online`: co-authors with the same surname are no longer mixed up.** When
  a paper had two authors with one surname, one could be replaced by the
  other (Mei Zhao by Tingchang Zhao), and a string holding two names could
  replace a correct one. The registry's list was right; our spelling step was
  not. On 195 papers the exact author list goes from 163 to 195. **Papers
  processed at `online` with earlier versions should have their metadata
  renewed** if two authors share a surname (`eval/same_surname/`).
- **Figures that our PDF renderer left undrawn are drawn.** A few PDFs leave a
  required setting out of a figure's colour profile; PDFium then draws
  nothing, so the models saw a white hole and the figure was lost. Its
  picture is now taken from the PDF directly. Rare: 2 of 5,710 pages checked
  (`eval/blank_images/`).
- **Tables on pages read from the PDF's own text now get a grid too.** A
  page whose text Prajnya takes straight from the PDF (no picture model)
  never had its tables found: their cells stayed as loose lines in the page
  text and the table was missing from `metadata.tables`. The layout model,
  which already looks at every such page for display equations, now also
  reports its tables; each is read from its crop, listed in
  `metadata.tables`, and its grid replaces the table's lines in the page
  text, behind the same marker. Pages without a table are unchanged. On 19
  papers not used to build it, 20 tables were added, all real, every one in
  place of its lines, no other page changed and no text lost
  (`eval/table_on_text_pages/GATE.md`). Trade-off: the PDF's own text is
  exact, and the grid is the picture model's reading, which can misread a
  cell (2 of ~110 DNA/protein sequences in those tables); about 6 s more
  per paper that has such a table.
- **Tables on pages the picture model reads whole are no longer missed.**
  Such a page was shown to the layout model only when words went missing,
  when it was a scan, or when it held a picture, so a table set as plain
  text never reached the table step: no crop, no grid, no entry in
  `metadata.tables`. The CPU layout model now takes one look at these pages
  (~0.6 s); a table it finds is read from its crop and listed, and its grid
  goes into the page text as above. Where the picture model wrote that
  table as an HTML table, the grid replaces it; where it wrote a LaTeX
  array (maths papers), the array is kept and the grid stays in
  `metadata.tables` only (`table_placement[].placed` = `kept_latex`). Pages
  without a table are unchanged. On 9 papers not used to build it, 4 tables
  were added, all real; 3 of them the picture model had skipped entirely;
  no other page changed and no text lost
  (`eval/table_on_full_reads/GATE.md`). Trade-off: where the grid replaces
  the picture model's own version, the grid can miss a cell or header that
  version had.
- **Table cells keep their spaces.** The model that reads a table from its
  crop often drops spaces inside a cell: `2 (9.5%)` came back as
  `2(9.5%)`, `Wnt 1` as `Wnt1`, `CRC, HCC` as `CRC,HCC`, so a keyword
  search for "Wnt 1" missed the table. On a page with a text layer, each
  cell is now compared with the PDF's own words inside the table's box, and
  a space is put back only where the PDF has a word boundary and the match
  is certain. No character is added, removed or replaced, and no space is
  removed; a scan is unchanged. On 20 papers not used to build it, 826
  cells changed and 1 of 150 checked by hand was wrong
  (`eval/table_cells/GATE.md`). Known limit: a construct name that wraps
  just before `::` or `-` still gets a space there.
  A cell of several lines is also matched when the PDF stores the table row
  by row, with other cells' words between its lines (`eval/stacked_cells/`).
- **Simple LaTeX in table cells is now written as plain characters.** The
  table reader writes some cells in LaTeX: `$\alpha1$` for α1, `$\mu m$`
  for μm, `$ 2^{\circ} $` for 2°, so a search for "α1" or "°C" missed
  them. Symbols are now written as themselves (α, μ, ±, ×, Å, °), and sub-
  and superscripts keep the marks text-layer pages already use:
  `α$_{5}$(IV)`, `168.0±2.6$^{c}$`, `CaCl$_{2}$·6H$_{2}$O`. A cell missing
  one `$` (`95\%^{b}$`) is repaired. Real formulas (fractions, roots,
  equations, anything else) are left as the reader wrote them. On 42 papers
  not used to build it, 284 cells changed and none of 150 checked by hand
  was wrong; nothing else on any page changed
  (`eval/table_latex/GATE.md`). Not yet converted: statistics written as
  equations (`$\tau=-0.074,p=0.033$`) and `\checkmark`.

## 6.12.0

- **A paper with certain maths letters no longer fails to save.** A
  mathematical letter beyond the basic character range (such as italic α,
  U+1D6FC) can reach Prajnya as two stray halves (UTF-16 surrogates)
  instead of one character. Text holding them cannot be written as UTF-8,
  so the whole document was read and then lost at the save. Found by the
  benchmark (one paper of 40, 38 pages read and lost). The halves are now
  joined into their letter as the text is taken from the PDF, and every
  output file is checked once more before it is written; a lone half that
  encodes nothing becomes U+FFFD. None of 1,737 stored outputs changes.
- **Prajnya Studio draws ∇, ν and ≠ again in equations set on their own
  line.** The Markdown library Studio uses deletes every `\n` from such an
  equation before drawing it, so LaTeX commands that start with n lost two
  letters: `\nabla` showed as "abla", `\nu` as "u", `\neq` as "eq". Studio
  now draws these equations itself, with the same converter. Of 535 stored
  pages with such equations, the 70 holding one of these commands now draw
  correctly and nothing else changes. The output JSON was always correct;
  only the screen was wrong.
- **Benchmark round 3** ran on this release before it was published:
  40 unseen papers from 17 journals, every tool in its own batch mode, new
  measures for body-text cleanliness and for each stage of citation
  linking. Results, losses included, are in [BENCHMARK.md](BENCHMARK.md).
- **Faster and steadier connection to the local model server.** On Windows,
  each new connection to `localhost` first tried IPv6, where llama-server
  does not listen, and took about 2 s. Prajnya now reaches `localhost`
  through `127.0.0.1` and opens a fresh connection for each local request.
  On this machine (8 sample articles, one folder run) the run was 25% faster
  (1,310 s to 979 s, median of two runs each), and one 8-page article
  processed alone 34% faster. The output is identical. Your configuration
  files do not change.
  - **If your llama-server listens only on IPv6,** write its address as
    `http://[::1]:9931/...` in the configuration: `localhost` now means
    `127.0.0.1`. Other addresses (`127.0.0.1`, `::1`, network addresses,
    host names) are used exactly as written.
  - Model swaps now wait until the old model has left the GPU before
    loading the next one, and read the server's answer: a refused load is
    reported at once with the server's message (it used to wait 3 minutes),
    and "model limit reached" is asked again for up to 10 s. This also
    holds when the server runs with more than one model slot.
  - A crop read that gets no answer at all (the connection dropped) is
    asked once more, with a warning in the log.
- **Greek letters that PDFium read as Korean are restored.** For some maths
  fonts, PDFium returns a mathematical letter (for example italic β,
  U+1D6FD) with its top bit cut off, which turns it into a Korean syllable
  (U+D6FD, "훽"). Prajnya now changes such a character back only when the
  embedded font proves it: the font program names the glyph (`u1D6FD`),
  and the same font draws no Korean in that paper. Real Korean text is never
  touched. Only text taken from the PDF's text layer is repaired (page text,
  headings, captions and reference entries' printed text), never text a model
  wrote. The title-page text kept for metadata stays as read. So far this
  has been seen in one paper of the development set (470 letters: α, β, γ
  and μ). On 84 unseen papers, 49 groups of such letters (α, β, γ, δ, ε,
  ϵ, ζ, η, θ, κ, λ, μ, ν, π, ρ, σ, τ, φ, ψ, ω) were all repaired and none
  was changed wrongly; a maths digit (𝟙) is listed, not changed. Turn it off in Prajnya Studio (Settings, Text Repairs)
  or with `text_repair: cut_codes: false` in the strategy configuration.
- **Text the reading model skipped can be put back (off by default).** On a page the model
  reads, it sometimes leaves out a whole block of prose, such as a boxed
  panel or a table caption. Prajnya now compares the page text with the
  PDF's own words inside the layout model's text boxes, three words at a
  time; a long stretch the page text lacks is put back, from the PDF, as its
  own paragraph. This applies only to born-digital pages. On a scan the text
  layer is itself an OCR guess, so the block is only listed. No model is
  called. On the 18 development papers it found 2 real losses (one put
  back, one on a scan) and one false alarm (on a scan, so nothing changed),
  and missed one lost table caption (now found by the fix below). **It is
  switched off by default.** On 60 unseen papers it found every lost block
  planted for the test, but of the 7 real blocks it put back only 3 or 4
  were clean. One repeated a line the model had already written as a
  formula, and two went in the wrong place (beside a display equation, or
  after a paragraph when the text belonged mid-sentence). Turn it on in
  Prajnya Studio (Settings, Text Repairs) or with
  `text_repair: missing_text: true`.
- **A table title just over 40 points above its table is now found.** When
  the layout model does not box a table's caption, Prajnya reads the printed
  "Table N" title from the PDF. That lookup placed the table about 3.5 points
  too low (it ignored the white border of the page image), so a title just
  over its 40-point reach was missed and the table had no caption. If the
  lookup finds nothing, it now tries again with the table placed correctly.
  A caption found before never changes. On the 18 development papers this
  gave one table its caption (and linked 3 mentions of that table to it).
- **A model that repeats itself is cut back to one copy.** A page-reading
  model sometimes gets stuck and writes the same few characters until it
  runs out of room: on one scanned page of the development set it wrote
  " ..." 4,072 times (16,288 characters that are not on the page). A unit
  of 1 to 40 characters repeated 10 or more times in a row, over 300 or more
  characters, is now kept once, as soon as the model's read comes back.
  Blank lines and empty table cells are never cut. Nothing is read again.
  Over every archived run (13,738 pages) this rule fires only on that page.
  `tools/check_loops.py <output folder>` lists any loop left in an output
  folder. Each model-read page now also records why the model stopped
  (`finish_reason`; `length` means it ran out of tokens).
- **Fewer prose pages sent to the reading model.** A short line near the
  middle of the page counts as a possible equation, and one is enough to
  keep a page off the text layer. On narrow single-column pages, an
  indented first line or a heading that runs to the column's edge passed
  that test. Such a line must now be centred in its own column (a line
  ending in an equation number such as "(3)" is judged as before). This is
  used only where the PDF's text can be trusted: not on scans, and not on
  pages whose text layer lost a symbol (some fonts give "~" as an invisible
  code, so "~4%" would read "4%"). On the 18 development papers it moves 3
  prose pages of one paper to the text layer, about 31 s less GPU time, and
  no other page changes.
- **Wrong characters the PDF cannot repair are now listed.** Some fonts
  give no character for a printed symbol, so "~4%" was stored as "4%" with
  no trace, and two maths fonts give "¼" for "=", "ð" and "Þ" for
  brackets and "þ" for "+" ("N ¼ 1, 4"). Prajnya cannot prove from the PDF
  what each one should be, so it changes nothing, but now lists them in
  `text_repairs.suspect_characters`: each page that lost symbols (with the
  surrounding words) and each of these maths-font characters that reached
  the stored text (font, pages, examples). On the 18 development papers:
  74 lost symbols on text-layer pages (in 8 papers) and 120 maths-font
  characters in stored text; every one viewed was a real error.
- **An operations report: where a run's time and memory went.** A folder
  run now adds, to `batch_summary.json`, each document's time by stage
  (title page, metadata, body pages, figure second opinion, references, text
  repairs, writing), how often and how long each model was loaded and called
  (full-page reads, crop reads by kind, layout detection, retries), and peak
  GPU memory and RAM, per document and for the run. On Windows it also
  watches each llama-server's SHARED GPU memory: when a model no longer fits
  on the card, Windows quietly moves part of it into system RAM and the run
  becomes several times slower with the same output, which `nvidia-smi`
  does not show. Prajnya now writes a warning to the log when that happens.
  The report costs about 0.3% of a run and changes no output file. It is not
  in Prajnya Studio yet. Turn it off with `operations_report: false`. New
  dependency: psutil (BSD-3-Clause).
- **More of what produced a file is recorded.** Each output file's
  `provenance` now also says:
  - which run made it (`run_id`, for example `20261202T143005Z-3f9a1c07`),
    the same in every file of one run and in its `batch_summary.json`;
  - the settings each model ran with: what Prajnya sends with each request
    (temperature, seed, token limit), the title page's two shots' own
    settings, and the model's llama-server settings from `model.ini`;
  - for each model file (and the vision projector beside it), the sha256
    its Hugging Face repository publishes, and whether the local file's size
    matches. Prajnya never hashes the weights itself: the hashes come from
    the new `models/manifest.yaml`, filled by hand with
    `tools/update_model_manifest.py`, and a run never contacts Hugging Face;
  - why any part is missing: `unavailable` (it could not be read),
    `not_applicable` (it does not exist for this run) or `omitted` (left out
    on purpose: full paths).
- **The figure second opinion's model is named correctly.** The model
  behind the `deepseek-ocr-v2` profile is the first DeepSeek-OCR, not
  DeepSeek-OCR-2: its files match the first version's published sizes and
  differ from the second's. The README, `models/README.md`, `NOTICE` and the
  configuration comments now say so, and its licence is listed as MIT (the
  first version's), not Apache-2.0. The id `deepseek-ocr-v2` is kept, so
  your configuration and `model.ini` need no change. Earlier notes about
  "DeepSeek-OCR-2" in this project describe the first version.
- **Sub- and superscripts made of letters are kept apart on text-layer
  pages.** The PDF stores a raised or lowered letter as an ordinary
  character with no space, so a page read from the text layer said
  "tRNATrp", "Vmax", "KM". It now says "tRNA$^{Trp}$", "V$_{max}$",
  "K$_{M}$", as model-read pages and the title page already do, and Studio
  draws them as sub- and superscripts. Only groups of letters (no digits)
  set smaller and off the line, glued to the letter or digit before them,
  are marked. Numbers stay as they were: a raised number is often a
  citation ("stability245"), and citation links are unchanged. Nothing else
  in the text changes. On the 18 development papers: 175 marks on 18 of
  100 text-layer pages, each checked against the page; the check on unseen
  papers runs before this release. The page's `metadata.scripts` says how
  many were marked.
- **A folder is no longer accepted as the ledger.** With a folder in
  Studio's "Ledger File" (or in `PRAJNYA_LEDGER_PATH`), Prajnya opened an empty
  ledger and saved it into a stray `.tmp` file inside the folder, so nothing
  was ever recorded and every file was processed again on every run.
  Settings now refuses to save a folder, and a folder that still reaches a
  run (an older settings file, the environment variable) is refused with a
  warning: the run goes on without a ledger and writes nothing there.
- **A dollar sign in the text is shown as text in Studio.** Studio draws
  maths between dollar signs, so "costs $5 and $10" was drawn as a formula,
  and a lone "$67 nm" (where the page prints "~67 nm") turned the prose up
  to the next formula into maths. A dollar sign followed by a number and
  then a word or punctuation is now shown as a plain "$". A number followed
  by a colon is not counted as a price, because a formula can start that
  way (`$1:\Delta H \leq 0$`, found on an unseen paper). Formulas are
  unchanged, and so is the stored output.
- **`--out` for one PDF can be a folder.** `--out my_run` with one `--pdf`
  used to write a JSON file literally named `my_run`, with the figures and
  tables beside it. A path ending in `.json` is still the output file
  itself; any other path is now the run folder, laid out as for a folder
  run (`my_run/documents/`, `figures/`, `tables/`).
- **Studio reads where your batches write.** With an "Output Root" set in
  Settings, batches were saved there but Results, the Review Queue and the
  Ledger export still read `run_outputs/`: the documents did not appear,
  and a correction in the Review Queue never reached their JSON. All three
  now follow the setting, and a change applies without restarting Studio.
  Figure and table images are served one file at a time; the web route
  over the whole output folder is gone.
- **A clearer log line.** "Regenerated <file> from the ledger." now reads
  "Updated <file> with its metadata record.": the update happens the same
  way when a run has no ledger.
- **Every package is now pinned, hash-checked and listed.**
  `requirements.lock` pins all 108 packages of a clean install (the 19
  Prajnya names and everything they pull in) with the sha256 of each file
  PyPI publishes, so `pip install --require-hashes -r requirements.lock`
  gives exactly the set every published number was measured on and
  refuses a tampered download (Windows, Python 3.14; `requirements.txt`
  elsewhere). `sbom.cdx.json` (CycloneDX 1.6) lists every package and model
  file with its licence and hashes. `SECURITY_REVIEW.md` is this release's
  vulnerability review: no known vulnerability in any of the 108 packages,
  and what such a scan cannot cover. `models/manifest.yaml` now gives each
  model file's own licence and download URL. Three dependencies of
  `requests` and NiceGUI are MPL-2.0 (certifi, bidict, orjson), used
  unmodified; NOTICE lists them.
- **Output contract 1.8:** `document_info.text_repairs` lists both repairs.
  `cut_codes`: each change (from, to, count, pages, evidence), each code
  left unchanged with the reason, and how many characters were replaced.
  `missing_text`: each block put back (page, words, where, its text) and
  each block only flagged on a scan. `loops`: each loop cut (page, unit,
  copies, characters removed); a page also carries `loop_removed` and
  `finish_reason`. `suspect_characters`: the wrong characters above. It is
  `null` when the repairs did not run. The change is additive.

---

## 6.11.0

A new Python and up-to-date dependencies, with output unchanged, and two
improvements to Prajnya Studio. The output contract stays at 1.7.

- **Python 3.14** (was 3.10, which reached end of life in October 2026).
  Every dependency moves to its current release, including numpy 2.5,
  Pillow 13, OpenCV 5, onnxruntime 1.32 and NiceGUI 4. On the 9-PDF sample
  corpus the output is identical to 6.10.0 in every field, figure crop,
  table cell and reference, and the run is 1.4% faster. Create a fresh
  environment (`conda create -n prajnya python=3.14`, then
  `pip install -r requirements.txt`); both entrypoints refuse any other
  Python. Python 3.15 waits for onnxruntime, which has no 3.15 build yet.
- **Two dependencies are now declared.** `pywebview` gives Prajnya Studio its
  desktop window: Studio always opened in its own window, but a fresh
  install failed to start because the package was never listed. The
  benchmark scorer's packages are in their own `benchmark/requirements.txt`.
- **`--no-browser` now works.** It starts Studio's server with no window;
  open `http://127.0.0.1:8850` in a browser. Before, the window opened anyway.
- **Studio draws every formula in page text as maths.** Formulas written
  `\( … \)` or `\[ … \]` (olmOCR's style) showed as garbled text with stray
  italics; they are now drawn like `$…$` ones. A formula the maths
  converter cannot read no longer stops the whole page from showing: it
  appears as its LaTeX and the rest of the page draws.
- **Studio's Results screen lists a document's equations.** A new
  "Equations" section shows every equation set on its own line, drawn as
  maths, with its page and, where the printed label was read unambiguously,
  its number. It is read from the page text; equations are not yet separate
  items in the output JSON.
- **llama.cpp.** Results are measured with llama-server build b12035. A
  newer build (b12760) loads every model and answers correctly, but changes
  a few words of output (a change in how it breaks ties between equally
  likely tokens), so the measured build stays b12035.

## 6.10.0

Speed. The 9-PDF sample corpus runs 15.6% faster than 6.9.0 (articles 25%
faster) with the same figures, tables, references and metadata. The output
contract goes from 1.6 to 1.7 by adding fields; every existing field keeps its
meaning.

- **The title page is read from the PDF's own text.** On a born-digital title
  page, the first of the two title-page reads now takes the text stored in
  the PDF instead of asking the vision model to transcribe the page image
  (about 22 s saved per paper). The second read, which fills in title,
  authors, journal and DOI, still sees the image. A scanned page, or one
  with fewer than 50 words of text, is still transcribed by the model.
  Superscripts and subscripts in that text are marked from the characters'
  size and position, so an affiliation letter is no longer glued to a
  surname ("Harvey-Samuela"). Page 1's `content` is now that text; a
  graphical abstract's in-image labels, which the model used to read off
  the picture, are no longer in it. To go back:
  `vlm_provider.title_page.shot1_source: vlm`.
- **Titles carry real subscripts and superscripts.** "CO$_{2}$",
  "Ca^{2+}" or "P2RY_{12}" in a title is written "CO₂", "Ca²⁺", "P2RY₁₂"
  (the plain characters when Unicode has no such form).
- **A folder is processed model by model.** In chunks of 25 documents,
  every title page is read first, then every body, so the two vision models
  are each loaded once per chunk instead of once per document. Title pages
  wait on disk in the run folder between the two steps and are removed when
  the run ends. `--chunk-size 1` (or `batching.chunk_size: 1`) restores the
  old one-document-at-a-time order. Prajnya Studio still runs one document
  at a time.
- **The title-page model no longer spills into system memory.** Its batch
  size was halved (`ubatch-size` 1024 in `model.ini`), which kept it from
  overflowing an 8 GB card into much slower shared memory; the title page
  went from about 52 s to 28 s.
- **Each output records the code and the settings that produced it**
  (contract 1.7). `provenance.source` gives the git commit (and whether
  files had been changed from it), `provenance.config_sha256` one hash of
  the effective configuration: equal hashes mean equal settings, across
  machines. No path and no key is hashed.
- **Prajnya Studio's exposure is pinned by tests:** it listens on this
  computer only unless started with `--host`, and serves only its own icons
  and the output folder.
- **Windows is the only tested platform**, as the README now says.
- **Benchmark protocol amendment A13** (for the next round): every tool runs
  in its own batch mode and time is reported per page over the whole corpus.

## 6.9.0

Formulas, figures and citations, and a second benchmark round. The output
contract goes from 1.5 to 1.6 by adding fields; every existing field keeps
its meaning.

- **Display formulas on text-layer pages are read as LaTeX.** A page read
  straight from the PDF's text layer used to keep a displayed equation as
  the text layer spells it, and many fonts spell math as ordinary letters
  ("qtmd ¼ Dm r"). The CPU layout model now checks each such page for
  displayed formulas, and each one found is read from its crop by the
  vision model with its formula prompt and stored as `$$...$$` in the page
  text. Each formula's box and outcome are recorded in
  `pages[].metadata.display_formulas` (contract 1.6). About 0.7 s more per
  text-layer page, plus about 3 s per formula found.
- **A figure printed beside its caption gets its label.** A caption set to
  the side of its figure (common in Cell Press papers) is now paired with it
  when no caption sits above or below.
- **Two figures merged into one crop are split.** When the layout model
  draws one box over two side-by-side figures, the crop is cut between them
  where two printed figure labels sit on one row below a clear gap.
- **More citations are found and linked.**
  - A word broken across lines in an author name or a reference entry is
    joined again ("Lomvar das" becomes "Lomvardas").
  - Accented names match whichever way the PDF encodes the accent.
  - A cover sheet's own "References" heading no longer hides the paper's
    reference list.
  - Superscript citation numbers set slightly above the line are no longer
    cut onto lines of their own.
  - A false column split at the top of a page no longer breaks a reference
    list's numbering.
  - Author lists written without a space after the comma ("Siegel,R.") are
    read, and so are references from before 1800.
- **A DOI broken at a line end is read whole.** The full DOI printed on the
  page is taken, not the part before the break.
- **The journal name at `local` is cleaned and checked.** Where no registry
  confirms the record, a volume, issue or date that a running header added
  to the journal name is cut off, and a "journal name" that is really a
  section heading ("REVIEWS") is kept but flags the record for review.
- **Each output records what produced it** (contract 1.6).
  `document_info.provenance` lists the Python, OS, PDF and imaging library
  versions, the PDFium build, the layout model file, each model's file and
  quantisation, the llama.cpp build, and the GPU, driver and CUDA version.
  It holds file names only, never paths.
- **Outputs can be shared without your folder names.**
  `python -m src.processing.export <file>` writes a copy whose only change
  is `profile.pdf_path` cut to the PDF's file name. The copy still validates
  against the contract.
- **Job files are tidied.** The small file each document writes so a failed
  run can be repeated by hand is now removed once the document finishes
  cleanly. It is kept when the document fails.
- **`requirements.txt` pins exact versions.** Every package is pinned to the
  version the published numbers were measured with, and a test checks it.
- **18 more test files ship.** They read their sample PDFs from one setting
  and are skipped cleanly without them.
- **Benchmark round 2.** 40 unseen papers in biology, physics and chemistry,
  with two new measures, figure crops and formulas. Results are in
  [BENCHMARK.md](BENCHMARK.md).
- **Equations in tables keep their subscripts.** A table whose cells are
  equations could come back as plain text ("1/T1=Rc+hb/h(Rbp-Rc)"). Such a
  table (two or more equation cells) is now read a second time with the
  model's formula prompt, and its equation cells are stored as LaTeX
  ("$1/T_{1}=R_{c}+...$"); every other cell is kept from the table read.
  About 5 s per equation table; other tables are not read again.

**Known limitation.** A hyphen at the end of a line is joined in page text
and now in reference lists too, so a compound broken at its own hyphen
("collagen-related") comes out as one word. The PDF does not say which
line-end hyphens are real. To be addressed in v7.

## 6.8.1

- **A fresh install opens Prajnya Studio's table view again.** Studio draws
  formulas in tables with `latex2mathml`, which older NiceGUI installed as a
  dependency and NiceGUI 3.x does not. It is now listed in
  `requirements.txt`. Found by the first run of the release's own tests on
  GitHub.

## 6.8.0

Fixes found after 6.7.0 was released, and a reliability pass. The output
contract goes from 1.3 to 1.5 by adding fields; every existing field keeps its
meaning.

- **A page with a huge vector figure no longer exhausts memory.** A network
  graph drawn as half a million strokes made the page check run out of memory
  (over 40 GB) and the page was written empty. A page with more than 10,000
  drawn strokes is now treated as one figure without grouping its strokes;
  every other page is checked exactly as before. Such pages are also faster
  to check (12.5 s to 0.35 s on the slowest).
- **A page that cannot be read keeps its text.** Its words come from the PDF's
  text layer instead of being lost; its figures and tables are missing.
- **A document that lost pages says so, and is tried again** (contract 1.5).
  `document_info.status` is `success`, `partial` or `failed`, and
  `document_info.failed_pages` lists the pages that failed. A partial or
  failed document is not recorded as processed, so the next run retries it;
  the batch summary and Prajnya Studio show it. `success` keeps its meaning.
- **Prajnya Studio no longer hangs on a document whose libraries print many
  warnings.** The background process's error output is now read while it
  runs, so it can never fill up and stop the run.
- **A run stopped while writing never leaves a cut-off output file.** The
  document JSON, a hand correction, a citation refresh and the batch summary
  are written whole under a temporary name and then swapped in, so the file
  from the previous run stays intact until the new one is complete.
- **Stop works while Prajnya Studio waits on a book question.** It used to do
  nothing until the question was answered; now it closes the question and
  ends the batch at once, before any document is processed.
- **Two PDFs with the same file name no longer overwrite each other.** Outputs
  are named after the PDF, so `a/paper.pdf` and `b/paper.pdf` in one batch
  used to write the same files. The first now runs as usual; the second is
  not run, and the pre-flight table and batch summary say why. Rename it and
  run again. A file listed twice runs once.
- **The contract schema requires what each version added.** A file that says
  it follows contract 1.2 or later must now carry the fields that version
  introduced (`mentions`; each page's `body`, `furniture`, `outside_body`;
  `author_names`; `status` and `failed_pages`). Before, only 1.1's
  `citations` was enforced. Older files stay valid. `--recite`, which
  stamps a file with the current version, now fills in `status`,
  `failed_pages` and `author_names` too.
- **The release now includes its tests and runs them on every push.** The
  74 test files that need no model, GPU or sample PDFs ship, with a GitHub
  Actions job (Windows, Python 3.10). The checks that need the models or a
  sample corpus stay release gates on the maintainer's machine. MANUAL.md
  says how to run them.
- **A registry's cut-off author list no longer drops authors.** At the
  `online` level, a Crossref record that names only the paper's first
  author(s) is no longer taken over the full byline (found in the release
  check: one corpus paper lost its second author).
- **Long reads no longer fill system memory.** The model server kept up to
  8 GB of earlier requests in RAM (its prompt cache, on by default) and
  split each model into 4 slots; on a whole book the reading model grew to
  10 GB. Every model in `config/vlm_profiles/model.ini` now runs with one
  slot and no prompt cache. Reading a 345-page book now peaks at 7.5 GB for
  all of Prajnya (was 13.7), with identical output.
- **The page quality score is labelled as the rough guess it is.** The
  contract, the manual and Prajnya Studio ("Quality estimate (rough)") now
  say it comes from simple checks and is not a measured accuracy; nothing
  acts on it.
- **Prajnya Studio warns when it is opened to other computers.** Started with
  `--host` on any address other than this computer's own, it says at
  start-up that it has no login and that anyone who can reach the address
  can read every processed document.
- **Reference lists with stray words in the column gap are read correctly.**
  A few words of the neighbouring column printed in the gap no longer make
  the next column look indented, which split some entries in two.

- **Figure crops fit their figure.** A crop no longer carries the first lines
  of its own legend (Frontiers frames a figure together with its legend), and
  panels or side labels the layout model missed are brought back from the
  space the printed caption labels. Logos, header rules, edge tabs and download
  stamps around the text are left out.
- **Each author's surname is kept apart** (contract 1.4). At the `online`
  level, `metadata_final.author_names` lists every author as given names and
  surname, from Crossref, so a compound surname such as "Rosendahl Huber" or
  "Garcia Martinez de Artola" is no longer split at its last word.
- **Author lists at `online` follow the registry.** When Crossref or OpenAlex
  holds the paper's record, its author list is kept as it is, instead of a
  merge that could keep a misread name from the title page.
- **Frontiers reference lists are read.** Frontiers' newer layout prints
  "Conflict of interest" and "Publisher's note" inside the list's columns and
  indents each entry's first line; the list is now read in full, so in-text
  citations are linked on those papers.
- **Settings are named `PRAJNYA_*`.** The environment settings in `.env`
  (`PRAJNYA_LLAMA_SERVER`, `PRAJNYA_LEDGER_PATH`, `PRAJNYA_CACHE_PATH`,
  `PRAJNYA_CITATION_CACHE_PATH`, `PRAJNYA_GUI_STORAGE_SECRET`) replace the
  old names, which still work; a warning names the one to write instead.
  The old names are `SARA_*`. <!-- release-rename: keep -->
- **Citations with initials are linked.** "Gong S et al., 2015" and "Gong Z
  et al., 2015" (printed when two first authors share a surname and a year)
  now link to the entry whose first author has those initials; before, they
  were not linked at all.
- **Figure legends leave the page `body` the same way on every run** (the
  longest legend is taken first when two overlap).

## 6.7.0

**Links to figures and tables, a cleaner page text, and a published benchmark.**
The output contract goes from 1.1 to 1.3 by adding fields; every existing field
keeps its meaning.

- **Figure and table mentions are linked** (contract 1.2). A new top-level
  `mentions` block ties every "Fig. 3B", "Figures 2 and 4" or "Table 2" in the
  text to the figure or table object carrying that printed label, with its page
  and its place in the text. It is made at every citation level, offline.
  Supplementary items ("Figure S1", "Extended Data Fig. 2") are counted and left
  unlinked.
- **Running heads and page numbers are labelled, and each page has a `body`**
  (contract 1.3). `pages[].metadata.furniture` marks running heads, footers and
  page numbers; `metadata.outside_body` marks placeholders, tables, legends and
  the reference list; `pages[].body` is the running text without them, ready to
  split into passages. `content` is unchanged and every offset still indexes it.
- **Better reading on the pages the benchmark found weak:** authors at the
  `local` level when the title page prints them as one string with affiliation
  marks; Cell Reports captions no longer stop after their bold title; table
  titles ("Table 2") taken from the text layer; author-year citations linked on
  Cell Press papers whose Methods follow the reference list; a scanned page whose
  text boxes cross the column gutter is no longer split into the wrong columns.
- **Studio shows the links.** Results lists, under every figure and table, the
  sentences that mention it; under every page, the links that start on it; and
  the reference list with the sentences citing each entry. The figure gallery
  follows the printed order.
- **A benchmark against leading open-source tools**, run blind on 40 biology
  papers with the publisher's XML as the answer key: `BENCHMARK.md`, with the
  code to rerun it in `benchmark/`.
- **New README and a manual.** The README says what Prajnya is for; everything
  on using it is in `MANUAL.md`. The real example in `contract/examples/` is now
  `frontiers_acidovorax_hrp/`, a benchmark paper with all its crops. The conda
  environment in the instructions is now named `prajnya`.
- The release corpus (9 documents) was re-run on this code and passed the
  release marks against 6.6.0.

---

## 6.6.4

- **API keys no longer appear in the log.** The HTTP library under the Zotero
  client printed every request address at the normal log level, and Zotero's
  address contains your API key; `--verbose` could likewise print an OpenAlex
  key. These libraries now log only warnings and errors. **If you shared a
  Prajnya log made with a Zotero key, regenerate the key** (zotero.org,
  Settings, Security, Applications).
- **`online` is no longer described as unbuilt** in Studio's Settings and in
  `--help`. It has shipped since 6.6.0.
- Output is unchanged from 6.6.3.

---

## 6.6.3

- **The real example explains its Figure 1B.** `contract/examples/README.md`
  now says why the example's one table (`p6_tab1`) is panel B of Figure 1 and
  has an empty caption. Documentation only: the code and the output are
  unchanged from 6.6.1.

---

## 6.6.2

- **A real example of the output**, in
  `contract/examples/frontiers_hippo_hydra/`: one open-access paper (CC BY 4.0)
  processed end to end at citation level `online`, unedited. It holds the
  document JSON, the figure and table manifests and three crops; the
  attribution is in `contract/examples/README.md`. Documentation only: the
  code and the output are unchanged from 6.6.1.

---

## 6.6.1

- **Results screen: formulas and table headers display properly.** Table cells
  that hold LaTeX (`$R_{\mathrm{b}}(\mathrm{s}^{-1})$`) were shown as raw text;
  they are now drawn as formulas, offline, in both the table grids and the page
  text. A table's header row is marked as a header, a caption repeated as the
  first row is not shown twice, and grids get borders and padding. Display only:
  the stored JSON is unchanged.
- **README rewritten**, with screenshots of Prajnya Studio.

---

## 6.6.0

### New: reference lists, with every in-text citation linked

- **At citation level `online`, each paper gets its reference list**, in
  printed order: the publisher's deposited list from Crossref, gaps filled
  from OpenAlex, checked against the list printed in the PDF. Each entry
  carries its position, printed number, first author, year, title, journal,
  DOI and the text as printed.
- **Every citation printed in the paper's text is linked to the entry it
  names**, numbered (`[3–7]`, `(12, 14)`, superscripts) and author–year
  (`(Doi et al., 2005)`, `Berendsen (1962)`). Each one records the entries it
  cites and where it stands in the page text Prajnya writes out.
- **A wrong link is worse than none.** A numbered citation links only where
  an entry's printed number equals its place in the list; numbers beyond the
  list and affiliation marks on author lines are not citations. An
  author–year citation links only when exactly one entry has that surname and
  year; two candidates, or none, give no link.
- **`online` sends only the paper's DOI or title** to Crossref and OpenAlex,
  never page content. The default level is still `local`, which sends
  nothing. `--recite --citations online` adds reference lists and links to
  documents already processed, without reading their pages again.

### Changed: the citation level, and its default

- **One setting now decides how a paper's bibliographic record is
  established:** `citations.level` in
  `config/research_article_strategy.yaml`, with `--citations` on the command
  line to override it for one run, and a "Citation Level" choice on the
  Studio's Settings page.
  - `local` (**the new default**): Prajnya's own reading of the PDF. Nothing
    leaves the computer.
  - `zotero`: checked against your Zotero library, as before.
  - `online`: Crossref, by DOI or by title under a strict acceptance rule,
    with OpenAlex as fallback; the only level with reference lists and
    linked citations.
- **If you use Zotero, set `level: zotero`.** Until now Zotero was used
  whenever its credentials were present; from this release it is used only
  at that level. At `zotero` the results are unchanged (checked on the
  corpus). At `local` the title, authors and DOI are the same for every
  corpus document that prints a DOI, but the journal name is less reliable
  (`eval/citation_levels/GATE_S0B.md`).
- **`--recite` changes the level of documents already processed, without
  re-processing them.** It works out each document's record again from what
  its run already read: about two seconds for nine documents, with no PDF
  read and no model called. Pages, figures and tables are untouched, and a
  record corrected by hand is never replaced. A run that skips documents
  processed at another level now says so
  (`eval/citation_levels/GATE_S0C.md`).
- The old `zotero.enabled` and `zotero.offline_mode` switches are gone from
  the shipped config. A config file that still has them and names no level
  behaves as it did.
- A document's record of where its DOI came from (`doi_source`) is now kept
  in the output; it used to be dropped.

### Output format (contract 1.1)

- **Every document now says how to cite it.** A new top-level `citations`
  block gives the citation level the run used (`local`, `zotero` or
  `online`), which step supplied the metadata, and a short label to cite the
  document by ("Bella, 2016"). A document with no usable author, editor or
  title is cited by its file name, and says so; the file name is never
  written into the title. At `online` the block also carries the paper's
  reference list (`references`) and its linked in-text citations
  (`markers`, whose `numbers` are positions in `references`).
  This is an addition: programs written for contract 1.0 are unaffected.
  Two example files are in `contract/examples/`
  (`docs/citation_levels_plan.md`).

### Improved

- **A table continued onto the next page gets its column headers back.** When
  a table runs over two pages and the second page prints no header row, the
  header is taken from the first page and shown to the reader above the
  continuation, then removed from the result. It applies only when the two
  pages' column lines match exactly and the reader returns the header; any
  doubt reads the table as before. On the corpus it fixes the Springer book's
  Table 13.1 continuation (a dropped column put every value under the wrong
  gene) and improves Table 13.3's; the continuations that print their own
  header are unchanged, as are all other tables
  (`eval/header_carry/GATE.md`).
- **A figure the layout detector missed is recovered from its caption.**
  When a printed caption ("Figure 11 ...") has no figure cut out on its page,
  the space above that caption is searched again with a lower confidence
  threshold, and what is found there becomes the figure. Two corpus figures
  that were never extracted are now there, and a figure that had been given
  the wrong number from the previous page now carries its own
  (`eval/orphan_captions/GATE.md`).
- **A figure caption cut short is completed from the PDF's text** when the
  detected caption is only the figure's title, or stops partway: six article
  captions now carry their full legend (`eval/caption_source/GATE.md`).

---

## 6.5.0

### Setup

- **pypdfium2 is now 5.15.2, pinned exactly** (was `>=4.24,<5`). Reinstall
  from `requirements.txt`. Each pypdfium2 release bundles a different PDFium,
  and they extract text differently, so the version is fixed to the one the
  corpus was measured on.

### Improved

- **Figure captions end where the caption ends.** A caption read from the
  PDF's text now stops at the first line set in the article's body type
  (journals print captions in another font, or smaller). Captions that ran
  on into the article's prose now stop at their last sentence, and captions
  cut short by a stray symbol are complete. Measured on the corpus: every
  caption that changed is better (`eval/caption_endings/GATE.md`).
- **Text lines are grouped by their baseline**, not the top of each word's
  box, so a degree sign, a symbol or a bold label no longer splits a printed
  line in two.
- **Ligatures in the Springer book are read correctly** ("fibril", not
  "fbril"), from the newer PDFium.

### Fixed

- **A book's contents page is read under the new PDFium**, which no longer
  extracts the dots between a chapter title and its page number. The dots
  are now found as a page object (15 of 15 chapters found).
- **A figure label beside a narrow-gutter side caption is found**
  (Springer, "Fig. 2.3").
- **A figure panel whose detected caption was only its panel's sentence now
  gets its figure's label** when the caption is printed on the facing page.
  No figure in the corpus is left unlabelled.

### Known

- In the Springer book, a side caption printed beside the body column can
  still run into it (p70, p333). The book path is not yet a focus.
- The newer PDFium drops some spaces inside equations (`3 4hb` -> `34hb`).

## 6.4.0

### Setup

- **Tested with llama.cpp build b12035.** llama.cpp 1.0.0 (13 November 2026)
  rejects some vision-projector files at load that earlier builds accepted
  (llama.cpp PRs #32129 and #32130). Prajnya's three OCR projectors were
  checked against those rules on file and appear to comply, but they have not
  yet been loaded on 1.0.0; until then, stay on a build before it.

- **The model server's default port is now 9931, not 8080.** llama-server
  has used 9931 as its own default since build b11541 (10 October 2026), so a
  server started without `--port` was no longer where Prajnya looked.
  `run_llama_server.py` and `config/research_article_strategy.yaml` both
  change, and a test now checks that the two agree. **If you start
  llama-server yourself with `--port 8080`, either drop that flag or set
  `vlm_provider.local_server.port` and `api_endpoint` back to 8080.**

### Fixed

- **A fresh install of 6.3.0 could not process any page.** The requirements
  allowed any pypdfium2 from 4.24 up, so a new install received 5.x, which
  renamed a method the page classifier calls on every page. Prajnya now works
  with either name, and pypdfium2 is pinned below 5: version 5's newer PDFium
  also reads text differently (on a book's contents page it drops the dots
  and the space before each page number, so "Life . . . 45" becomes
  "Life45"), which needs measuring before it is adopted.

- **Word positions from the PDF are now exact.** The text layer's word boxes
  were estimated by dividing each run of text evenly among its words, which
  erased the gaps between them and, where runs overlapped, repeated characters
  (1,922 on 240 of the corpus's 505 pages: "NiNi" for "Ni", "fifi" for the fi
  ligature). They are now built from each character's own box, and match
  PyMuPDF's exact boxes closely (median overlap 0.90, was 0.66). Caption text,
  figure labels and region text read from the page no longer carry doubled
  characters.
- **Figure captions beside a column of prose are found again.** The caption
  scan split a line into two columns only at a gap of 6% of the page width,
  wider than a real two-column gutter, so on some pages a caption ran into the
  neighbouring column's prose and its label was missed. The split is now
  measured in text heights. Corpus: 3 figure labels gained, none lost.
- **More figure captions are read in full.** Rotated text in a page margin
  (a journal's "Downloaded from ..." stamp) and lines from the neighbouring
  column no longer cut a caption short. On the corpus, 13 captions that used
  to stop after their first line are now read further. Known issue: on 3 of
  them the caption runs on into the first lines of the next paragraph, and a
  caption printed in two columns can come back with its lines interleaved.
- **Short words are no longer mistaken for rotated text.** Whether a word is
  rotated now comes from the PDF's own character angles instead of the shape
  of its box, which dropped words such as "of" and sent 26 prose pages to
  the slower model read for no reason. The corpus run is 3% faster than 6.3.0.
- **The check that sends a page for a table re-read is honest again.** It
  credited a "missing" word if the word appeared anywhere inside another word
  of the reading, so a page could lose 40% of its words and still pass. It
  now credits only real ligature and hyphenation splits (including PDFium's
  own line-end hyphen and a ligature that kept only its first letter).

### Output format

- **The output JSON now has a written contract.** `contract/` holds a JSON
  Schema and a one-page explanation of what a program reading our files may
  rely on, and `document_info.contract_version` (currently `1.0`) says which
  version a file follows. Nothing about the existing shape changed: the schema
  describes the files 6.3.0 already wrote, and a test checks it against all of
  them. Things the shape alone did not say are now written down, among them
  that chapter `page_range` counts from zero while `page_number` counts from
  one, that figure boxes are in pixels but heading boxes are in PDF points,
  and that two `processing_method` values mean the page's read **failed**.

---

## 6.3.0

### Tables

- **Tables are read from the table itself, the right way up.** The reading
  model is now given only the table body, without its caption and footnote,
  and a table printed sideways on the page is turned upright before it is
  read. Sideways tables are recognised from the PDF's own text, so nothing
  has to be marked by hand. The saved table image and its caption are
  unchanged. On the sample corpus this corrected 4 of the 7 tables that had
  been read seriously wrong (previously 1), and on 20 tables picked at random
  from a reference library it made none worse; on both, the text read from
  tables matches the printed table more closely, and table reading is about
  20% faster.
- **Known trade-off:** the transcription can be slightly less literal. On one
  long table, printed "...." no-data markers come out as empty cells, and two
  single-character misreads were seen ("1½" read as "1%", "Drosophila" as
  "Brosophila") that the previous crop read correctly.

---

## 6.2.1

### Output

- **Every body page records how long it took to read**, as `page_time` (seconds)
  in its metadata. The title page already recorded its `total_time`.

### Documentation

- **The README's performance table now reports cost per kind of page** (title
  page, text layer, model read, table page, scanned page) instead of seconds per
  page for each document. Per document it misled: an 8-page paper looked slower
  per page than a 25-page one, because every document pays a fixed start-up
  cost that weighs more on a short one.

---

## 6.2.0

### Tables

- **A table printed as two sub-tables is read in full.** Some papers print two
  blocks under one heading (for example "At 20 °C" and "At 25 °C"), close enough
  that they are detected as one table. The reading model used to stop after the
  first block, losing everything below it; each block is now read and the rows
  combined. On the sample corpus this recovered 64 missing values in one table.
- **Very long tables are no longer cut off.** A 55-row table was stored ending at
  row 41, because the page image and the transcription share the reading
  model's working memory and the transcription ran out of room. Table reads now
  have the space they need.

### Prajnya Studio

- **The "Ledger File" setting now takes effect.** It was saved but never used:
  a batch, the Ledger screen and the Review Queue all read the default ledger
  whatever the setting said.
- **"Restore Defaults" restores a working configuration.** The stored defaults
  had fallen behind the live configuration, so restoring them could leave a
  model-server setting that current `llama-server` builds reject, and undo the
  long-table fix above.

### Documentation

- The README is reorganised and shorter; release history moved here.

---

## 6.1.0

### Figures

- Captions printed on the page after their figure are found.
- Figures printed side by side in two columns are no longer merged into one.
- 26 captions get back their opening sentence, which is the part a search
  matches on; panel letters are no longer stored as captions.
- **97% of figure crops now carry their printed label** (was 89%).

### Tables

- **Every table now leaves with its reconstructed grid.** Only tables that went
  through the repair path used to be transcribed, so 14 of the sample corpus's
  31 tables had no grid and their numbers reached no search index.

### New page fields, for retrieval layers

- `headings`: the typography of each line that looks like a heading (size,
  weight and capitalisation relative to the body text).
- `reference_density`, `has_reference_heading`: how much a page reads like a
  bibliography.
- `page_type`: recorded on every page.

### Other

- DeepSeek-OCR-2 loads again on current `llama-server` builds.
- The release version is now checked across the repository, so it cannot fall
  out of step again. (Some of these changes were first published on
  2026-11-04 without a version bump; 6.1.0 is the version that includes them.)

---

## 6.0.0

A rewrite, not an increment. The previous release (5.x) adopted better OCR
models and became **slower**, because on a single 8 GB GPU processing time is
essentially total model work, and each better model added work rather than
removing it. 6.0.0 starts from the opposite premise: **the most effective
speed-up is not making the model call at all.**

| | 5.x | **6.0.0** |
|---|---|---|
| 8-page benchmark | 413s | **194s** |
| how pages are read | every page by the vision model | **61.9% never reach the GPU** |
| layout detection | a second vision model held in memory | **a 131 MB CPU model** |
| a 345-page book | not supported in practice | **23.5 min, 4.1 s/page** |

### New

- **Figures and tables as retrievable objects**: cropped, captioned, given a
  stable identity, panels grouped under their printed label, tables with a
  reconstructed grid.
- **Prajnya Studio, rebuilt**: eight screens, including a results viewer, a
  review queue, a book chapter map and a dark theme.
- **Books are first-class**: front matter, a parsed contents page, per-chapter
  authorship and chapter-scoped reading.
- **Documents are classified before processing** and routed to a
  research-article, book or book-chapter pipeline; a whole folder is
  pre-flighted on the CPU first.
- **A permanent ledger**, keyed by file SHA-256, with a metadata review flow.
- **Local or cloud, chosen per role.**
- **Strategy Lab**: change which model does which job, with a diff before every
  save and a Restore Defaults.

### Fixed

- Figures on pages containing equations were silently discarded; fixing it
  recovered 22% more figures across the sample corpus.
- Reference lists full of boxed links were mistaken for figures; they are now
  told apart by how densely they are covered in text.
- `--force` now genuinely re-derives metadata instead of returning what the
  first run had stored.

### Licensing

Only OSI-permissive components ship. PyMuPDF (AGPL-3.0) left the shipping path
and DocLayout-YOLO (AGPL-3.0) was replaced by PP-DocLayoutV3 (Apache-2.0). **The
project licence became Apache-2.0.**

### Upgrading from 5.x

5.x remains available at the tags `v5.0.0` and `v5.2.0`. 6.0.0 is a rewrite
rather than an upgrade: the output format, the configuration layout and the
interface all changed, and there is no in-place migration. The differences
that matter first:

| | 5.x | 6.x |
|---|---|---|
| command line | `run_Prajnya.py` | `run_prajnya.py` |
| interface | `prajnya_studio/studio_app.py` | `run_prajnya_studio.py` |
| interface port | 8080 | **8850** (8080 is the model server's) |
| configuration | inside `prajnya_studio/` | one `config/` tree |
| output | beside the PDF | `run_outputs/` in the repository |
| ledger | none written | `persistence/semantic_ledger.csv` |
