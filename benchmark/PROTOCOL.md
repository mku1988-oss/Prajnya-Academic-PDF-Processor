# Prajnya benchmark: protocol

**Status:** FROZEN 2026-11-19 (session 39), approved by the researcher before
any tool was run on the corpus. Every later change goes in
**Amendments** at the bottom, with its date and reason, and is never edited
silently.

**Purpose:** measure how Prajnya and other open tools turn scientific PDFs into
structured data, on papers whose correct answer is published by the
publisher, so that nobody hand-labels anything and nobody grades their own
homework. Results live in `benchmark/` for interested readers. They are not
put in the README.

---

## 1. Ground rules

1. **This protocol is written and committed before any tool is run on the
   scored corpus.** Metrics, normalisation and pass/fail rules do not change
   after results are seen. A defect found later in the harness (a bug in our
   code, not a score we dislike) is fixed as an amendment, and every tool is
   re-scored.
2. **Prajnya is frozen** for the scored run: one tagged version (§4), no code
   or config change prompted by benchmark results until the results are
   published. Fixes go to the next release and a later re-run.
3. **Every tool runs as its maintainers ship it**: pinned version, documented
   default settings, the recommended model set. No tuning of any tool on the
   scored corpus, Prajnya included.
4. **A field a tool does not produce is "not supported", never zero.** It is
   shown as `n/s` and left out of that tool's averages.
5. **Everything is published:** harness, adapters, tool settings, per-paper
   scores and raw outputs. Tool maintainers are invited to correct our
   settings, and a correction leads to a re-run that is recorded in the
   amendments.
6. **Losses are published with the wins.** No result is dropped.

## 2. Answer key: publisher JATS XML

Each paper comes from the **PMC Open Access subset** with both its PDF and its
publisher's JATS XML (the structured version of the same article). The XML is
the answer key:

| what is scored | where it is in JATS |
|---|---|
| title, authors, DOI, year, journal | `article-meta` (`article-title`, `contrib[@contrib-type="author"]`, `article-id[@pub-id-type="doi"]`, `pub-date`), `journal-meta/journal-title` |
| abstract | `article-meta/abstract` (the first, untyped one) |
| body text and its order | `body//p`, in document order, under `sec` |
| figures | `fig`: `label`, `caption` |
| tables | `table-wrap`: `label`, `caption`, `table` (cells) |
| reference list | `back/ref-list/ref`: `element-citation` / `mixed-citation` |
| in-text citations | `xref[@ref-type="bibr"]/@rid` → `ref/@id` |
| in-text figure mentions | `xref[@ref-type="fig"]/@rid` → `fig/@id` |

**What JATS cannot key, and how it is handled:**

- **Figure crops and positions.** JATS has no boxes. Figures are scored by
  label and caption only, never by crop quality.
- **Panels.** JATS marks a figure, not its panels. "Panels kept together" is
  scored as *one output object per printed figure label* (§6.3).
- **Tables given only as an image** (`table-wrap` with a `graphic` and no
  `table`) have no cells to compare. They count for table *finding* but are
  left out of cell scoring. How many were left out is reported.
- **Text the PDF and the XML print differently** (hyphenation, ligatures,
  display formulas, footnotes) is handled by the normalisation in §5, the same
  for every tool.
- **Supplementary material** is out of scope on both sides.

The key is built by `benchmark/ground_truth/jats_to_common.py`, which writes
the common format (§3). It is unit-tested, and its output on three papers is
checked by eye against the PDFs before any tool is scored.

## 3. Common format

One adapter per tool converts its output to one JSON file per paper. The answer
key uses the same shape. A field is `null` when the tool does not produce it
(→ `n/s`); an empty list means the tool produces the field and found nothing.

```json
{
  "paper_id": "PMC1234567",
  "tool": "prajnya", "tool_version": "v6.6.4", "track": "offline",
  "metadata": {"title": "...", "authors": [{"surname": "...", "given": "..."}],
               "doi": "10....", "year": 2021, "journal": "..."},
  "abstract": "...",
  "body_paragraphs": ["...", "..."],
  "figures": [{"id": "...", "label": "Figure 3", "label_number": "3",
               "caption": "...", "object_count": 1}],
  "tables":  [{"id": "...", "label": "Table 1", "label_number": "1",
               "caption": "...", "html": "<table>...</table>"}],
  "references": [{"id": "...", "position": 1, "title": "...", "year": 2005,
                  "doi": "10....", "first_author_surname": "...", "raw": "..."}],
  "citation_links": [{"paragraph_index": 12, "reference_ids": ["..."]}],
  "figure_links":   [{"paragraph_index": 12, "figure_ids": ["..."]}]
}
```

`citation_links` and `figure_links` hold each in-text mention as the set of
references (or figures) it names, placed in the paragraph where it occurs.
A range such as "[3–7]" is expanded to the five references.

## 4. Tools and tracks

| tool | version | how it is run | network |
|---|---|---|---|
| **Prajnya** | v6.6.4 (tag), llama.cpp b12035, released `config/` | `run_prajnya.py --noninteractive`, models per the released YAML | `local`: none |
| **Prajnya `online`** | same | `--citations online` | sends only the DOI or title to Crossref / OpenAlex |
| **GROBID** | 0.9.1, image `grobid/grobid:0.9.1-full`, CPU | `/api/processFulltextDocument`, `consolidateHeader=0`, `consolidateCitations=0`, `teiCoordinates=figure` | none |
| **GROBID consolidated** | same | `consolidateHeader=1`, `consolidateCitations=1` (Crossref) | sends extracted fields to Crossref |
| **Docling** | pinned at setup (C1) | default `DocumentConverter`, default pipeline and models | none |
| **Marker** | pinned at setup (C1) | default settings, no LLM option | none |
| **MinerU** | pinned at setup (C1) | default backend, and the VLM backend as a second row | none |

- **Versions and every non-default flag** go in `benchmark/tools.lock.md`,
  committed before the pilot (C4). Each tool lives in its own environment
  (conda env or Docker image), never in Prajnya's `requirements.txt`.
  MinerU (AGPL) and Marker (GPL) are run, not depended on.
- **Two tracks.** Results tables list every row above. A tool that uses the
  network is marked as such in the `network` column; nothing is hidden or
  scored separately because of it. The offline rows can be compared with each
  other as a set.
- **NotebookLM is out of scope.** It is a chat tool and produces no structured
  output to score.

## 5. Normalisation (the same for every tool and for the key)

For every text comparison:

1. Unicode NFKC; ligatures expanded (`ﬁ` → `fi`).
2. Every dash and minus sign mapped to `-`; every quotation mark to `"` or `'`.
3. A hyphen at a line end followed by a lowercase letter is joined
   ("differ-\nentiation" → "differentiation").
4. Whitespace collapsed to single spaces; trimmed.
5. Markup removed (Markdown, HTML, LaTeX commands); the text inside kept.
6. Display formulas left out of body text on both sides (they are not
   scored in this version).
7. For *matching* (finding which output item corresponds to which key item)
   text is also lowercased and stripped of punctuation. For *scoring* text,
   steps 1–6 only.

Labels are reduced to a kind and a number: "FIGURE 3 |", "Fig. 3", "Figure 3."
→ (`figure`, `3`); "Table S2" → supplementary, out of scope.

## 6. Metrics

All scores are computed per paper, then averaged over papers (macro), with the
pooled count (micro) given beside where it differs. Every metric reports its
per-paper distribution, not only the mean.

### 6.1 Metadata
- **title**: exact match after §5 matching normalisation (yes/no), plus
  character similarity (1 − normalised Levenshtein distance).
- **authors**: surname list F1, and whether the order is right.
- **DOI**: exact, case-insensitive, bare form.
- **year**: exact, against the earliest of `pub-date` epub / ppub /
  collection.
- **journal**: exact against `journal-title` or any `abbrev-journal-title`.

### 6.2 Abstract and body text
- **abstract**: character similarity.
- **body coverage**: share of key paragraphs matched by an output paragraph
  span with similarity ≥ 0.8 (output paragraphs may be merged or split; the
  matcher aligns on character spans, not paragraph boundaries).
- **body similarity**: character similarity of the full body text, key vs
  output, in the output's order.
- **reading order**: Kendall's tau between the key order and the output
  order of the matched paragraphs.

### 6.3 Figures
- **found**: figure-label recall and precision (by `label_number`).
- **caption**: character similarity of the caption, for each found figure.
- **kept together**: share of key figures that map to exactly one output
  object (a figure split into two crops, or two figures merged into one,
  fails).

### 6.4 Tables
- **found**: table-label recall and precision.
- **TEDS** (Tree-Edit-Distance-based Similarity, the standard table metric
  from PubTabNet) on structure and content, and **TEDS-S** on structure only,
  for every found table with cells in the key.
- Image-only key tables: counted for *found*, not for TEDS (§2).

### 6.5 References
- **matching**: an output entry matches a key entry by DOI; failing that, by
  title similarity ≥ 0.9 and the same year; failing that, by raw-text
  similarity ≥ 0.8. One-to-one, best match first.
- **recall** and **precision** of entries.
- **per field**, over matched entries: title (similarity ≥ 0.9 counts as
  right), year, DOI, first-author surname.

### 6.6 In-text citations
- For each key paragraph, the multiset of references cited in it (from
  `xref[@ref-type="bibr"]`, ranges expanded) is compared with the multiset
  the tool's links place in the aligned output paragraph(s), after mapping
  output reference IDs to key IDs by §6.5's matching.
- **link precision**: correct links / links the tool made.
- **link recall**: correct links / citations in the key.
- A wrong link counts against precision; a missing link only against recall.

### 6.7 In-text figure mentions
- As §6.6, with `xref[@ref-type="fig"]` and figure IDs.

### 6.8 Determinism
- Every tool runs the whole corpus **twice**, under the same conditions, with
  a restart of the tool's server (and llama-server) between runs.
- Reported: share of papers whose common-format output is byte-identical, and
  for the others, which fields changed.

### 6.9 Cost (reported, not ranked)
- wall time per page (whole corpus ÷ pages), and per paper;
- peak VRAM (`nvidia-smi`, sampled every second) and peak host RAM;
- size of the models used, on disk and in parameters as published;
- hardware: one machine, stated in full (CPU, RAM, GPU 8 GB), Windows 11.

**Fair-timing rule:** each tool runs alone. Before each tool: no other model
server running, all llama-server models unloaded, VRAM at its idle baseline,
which is recorded. Long runs are started detached.

## 7. Corpus

**Size:** 40 scored papers, plus 10 pilot papers drawn separately. Pilot
papers are never scored in the published results.

**Source and licence:** PMC Open Access subset, **CC BY only** (CC BY 4.0 or
3.0), so that PDFs, outputs and scores can be redistributed with attribution.
Each paper's licence is read from its own JATS `license` element and recorded.

**Strata (8 papers each):** Frontiers, PLOS, eLife, Nature Communications,
Cell Press open access (Cell Reports, iScience and similar). Within the 40,
at least:
- 15 papers with a two-column layout and 15 with one column;
- 15 papers with at least one table with cells in JATS;
- 15 papers with at least one figure of three or more panels;
- 10 papers with numbered citations and 10 with author-year;
- a reference list of 60 or more entries in at least 10 papers.

**Field:** biology (life-science subject terms), published 2018–2025.

**Exclusions, applied before the draw:**
- any DOI already in Prajnya's ledger, `run_outputs/`, any `eval/` key or
  `contract/examples/` (this removes the Frontiers Hydra paper);
- papers whose JATS has no `body` (PDF-only deposits), and retracted papers;
- PDFs with no text layer (should not occur in this source; checked).

**Draw:** candidates are listed by a script that queries PMC's OA service per
stratum. Papers are drawn at random with a **seed fixed in this protocol
before the listing is made**: seed `20261119`. If a stratum's quotas cannot
be met, the draw continues in list order and the shortfall is reported. The
list of candidates, the seed and the chosen papers are committed in
`benchmark/corpus/MANIFEST.tsv` (PMCID, DOI, publisher, licence, pages,
strata flags) before any tool runs.

PDFs and JATS files are stored in `benchmark/corpus/` (gitignored) and
re-fetchable from the manifest.

## 8. Phases and their gates

| phase | what | done when |
|---|---|---|
| **C0** | this protocol | committed with "PROTOCOL FROZEN" |
| **C1** | tools installed, versions in `tools.lock.md`, smoke test of each on one non-corpus PDF | every tool returns output |
| **C2** | `jats_to_common.py` + unit tests; key checked by eye on 3 pilot papers | tests pass; eye check noted |
| **C3** | one adapter per tool + unit tests | each adapter maps its smoke output |
| **C4** | **pilot**: 10 pilot papers, Prajnya and GROBID, all metrics | the harness runs end to end; defects found are fixed as amendments. Pilot numbers are not published. |
| **C5** | **full run**: 40 papers, every tool, twice | all outputs present; cost logs complete |
| **C6** | `benchmark/RESULTS.md`: every metric, every tool, distributions, losses, and the conditions | read by the researcher before anything is pushed |

## 9. What this benchmark does not claim

- It measures **one machine** and **40 biology papers** from five publishers.
  It says nothing about other fields, scans or books.
- Figure **crops** are not scored, only labels and captions.
- Formulas are not scored.
- Retrieval quality downstream (RAG) is not measured here.

---

## Amendments

### A1 (2026-11-19, before the draw; no tool had been run on any candidate)

How §7 is carried out, settled while writing the corpus script:

1. **Source.** PMC retired its OA Web Service in August 2026. Papers come from
   PMC's public open-data bucket `s3://pmc-oa-opendata` (per article: a JSON
   record with `license_code`, `is_retracted`, `doi`; the PDF; the JATS XML).
   Candidates are listed with NCBI E-utilities (`db=pmc`,
   `"cc by license"[filter]`, `2018:2025[pdat]`), one query per journal and
   year. The highest version present in the bucket is used.
2. **Journals per stratum:** Frontiers = Front Cell Dev Biol, Front Genet,
   Front Physiol, Front Microbiol, Front Immunol; PLOS = PLoS Biol, PLoS Genet,
   PLoS Pathog; eLife = eLife; Nature Communications = Nat Commun; Cell Press =
   Cell Rep.
3. **Biology.** These journals are life-science journals except Nature
   Communications, whose PMC XML carries no subject codes. For it, a paper is
   eligible only if its PubMed record carries at least one of the MeSH
   headings Animals, Humans, Bacteria, Plants, Viruses, Fungi, Cells Cultured.
4. **Research articles only:** JATS `article-type="research-article"`.
   Corrections, reviews, editorials and the like are not eligible.
5. **Licence:** `license_code` in the bucket's JSON must be exactly `CC BY`.
6. **Quota rule.** Each stratum's candidates are shuffled once with seed
   `20261119`; the first 8 eligible papers are taken. If a §7 minimum is then
   unmet, the script walks forward in each stratum's shuffled list and swaps
   the latest-drawn paper that lacks the feature for the next eligible paper
   that has it, stratum by stratum, until the minimum is met or the lists run
   out. Then the next 2 eligible papers per stratum are the pilot set.
7. **Feature flags** are read from the JATS: tables with cells
   (`table-wrap//table`); a figure of three or more panels (three or more
   distinct panel letters in one caption, as `(A)`, `A,` or a bold letter);
   citation style (`xref[@ref-type="bibr"]` text all digits/ranges → numbered,
   otherwise author-year); reference count (`ref-list/ref`). Column layout is
   read from the PDF (page 2: share of text lines starting right of the page
   centre ≥ 0.25 → two-column).

### A26 (2026-12-28, written BEFORE the next round's papers are drawn, but with its effect on round 5 known) a subscript adds no space

**Why.** The text clean-up (section 5) and the Marker and MinerU adapters replace every HTML tag with a space, so a tool's `CO<sub>2</sub>` becomes
"CO 2", while the answer key has "CO2". A correct reading then counts as slightly wrong.

**The rule, from the next round on.** Tags that stand inside a word or a line (`sub`, `sup`, `i`, `b`, `em`, `strong`, `u`, `span`, `a`) are removed
without a space, for every tool and for the key. Every other tag is still replaced by a space.

**What it does to round 5** (measured on the stored outputs, table cells aside, which are read another way): exact titles MinerU 0.900 to 0.933, Prajnya
0.944 to 0.956, GROBID 0.922 to 0.933; body text similarity Marker 0.792 to 0.794, MinerU 0.791 to 0.793; caption similarity Marker 0.879 to 0.881,
MinerU 0.904 to 0.905; paragraphs intact MinerU 0.579 to 0.564. Round 5 is not scored again for it: the order of the tools does not change, and it
would be one more rule changed after the scores were seen. The one place already without the space is A24's title from Marker's headings.

### A25 (2026-12-28) ⚠️ a correction, made AFTER round 5's scores were published: a table printed in two parts; and body text by page layout

**Why.** A reader of our public post pointed out that publisher XML can have incomplete tables, and that text similarity says little about reading
order in two-column papers. Both were checked on round 5's stored outputs.

**1. A table with several grids under one label is one table.** Some papers print "Table 2" as parts a and b, and the XML then holds two grids in
one `table-wrap`. The answer key kept only the first, so a tool that read both parts was marked down.
- **The key** now holds the rows of all the grids, in order. **The scorer** reads a tool's table the same way: when a tool gives several grids for one
  table, all their rows count (before, only the first grid's did).
- A part that a tool gives as a separate table without a label is not joined on: as before, only a table found under its printed label is scored.
- **What it touches:** two of round 5's 74 tables (PMC10192294 Table 1, PMC11923231 Table 2), and no table of rounds 1 to 4. Round 5 was scored again from
  the stored outputs; no tool was run. Only the cell and structure scores of those two tables changed. BENCHMARK.md lists the old and the new values.
- **No cut-off cells were found in the XML** of the 73 tables that have cells. The check: words that at least two tools read in a table and the XML lacks,
  then the most suspicious tables by eye. A gap that only one tool shows would be missed.

**2. Body text by page layout** (`harness/by_layout.py`), printed with every round from now on: papers are split by A3's column test, and sentences of at
least 14 words are counted as not found, as split by other text (both halves found, but apart), and as kept next to their neighbour. Not part of any
overall score.

**3. A24's rule is now in the code** (`metrics.score_title_abstract`, `overall.py`), ahead of the next round. It gives the recount already published for
round 5, apart from the two tables above.

### A24 (2026-12-27, written BEFORE the next round's papers are drawn, but with round 5's scores in view) The overall score counts the title and the abstract

**Why.** This benchmark judges the parsing of scientific PDFs, not parsing in general. A paper's title and abstract are parts of it that a reader
or a search system asks for by name, so a tool that does not say which text they are has not finished the job.

**The rule, from the next round on.** The overall score is the plain mean of FIVE groups: body text, figures, tables, formulas (all as in A23), and
**title and abstract**, the mean of two measures already defined: title exact (6.1) and abstract similarity (6.2).
- **A tool that gives no title, or no abstract, scores zero on it**, for that paper or for all of them. This replaces, for these two, A23's "only
  groups every tool produces" and "not supported" (n/s).
- **A title given as a heading counts** when the tool has no title field and exactly one heading of the paper is at the tool's highest heading level: that
  heading is the title. With two or more headings at that level, nothing marks the title, and it scores zero. The same rule holds for every tool.
- **An abstract given as ordinary body text scores zero:** nothing marks it.

**What it does to the scores, known when this was written.** It raises Prajnya's overall score and GROBID's, and lowers those of Docling, Marker and
MinerU. Prajnya was first on round 5 under A23 and stays first with this rule. Round 5's published scores are not changed; BENCHMARK.md shows the
round recounted under this rule beside them.

**Always printed beside it:** the four-group score of A23, with A23's checks.

**Also to be said in the report:** the key keeps the abstract out of the body text, so a tool that leaves it there loses some body-text
similarity as well.

### A23 (2026-12-27) ⚠️ made AFTER round 5's scores were seen: one overall score per tool

**Why.** The researcher asked for an overall score and whether percentiles would do. It was decided with the
round's scores in view, so the rule leaves nothing to pick, and other rules are printed beside it.

**The rule** (`harness/overall.py`). Only groups every tool produces: body text, figures, tables, formulas.
Within a group, the mean of every 0-to-1 measure in the published tables that all five tools produce; the two
"left in the body" shares count as 1 - share. Overall = the plain mean of the four groups. An item the paper has
and the tool did not deliver counts as zero. 95% range over 2,000 resamplings of the papers.
- Left out: crops (GROBID has none), running heads per 10 pages (not 0 to 1), time (never part of a score).
- The title page, references, citation links and mentions are made by Prajnya and GROBID only (MinerU lists
  references only). They get a second overall score for those two, by the same rule. Both tools are taken with
  their online lookup.

**Why not percentiles as the score.** A percentile says how often a tool is ahead of the others on a paper, not
by how much or how good it is, and it changes when a tool is added or removed. It is reported as a check.

**Checks, always printed with it:** percentile; one main measure per group; crops counted; undelivered items left
out. Applied to round 5 only; earlier rounds are not recomputed.

### A22 (2026-12-27, written and committed BEFORE the draw it describes; no tool has been run on any candidate) a new mixed-science corpus of 90 papers, series 3, and its first round

**Decided by the researcher, 2026-12-27:** all tools run again; the corpus is 90
new papers of mixed science, in the ratio of rounds 2 and 3; the round compares
the tools with each other. What v6.14.0 changed against v6.13.0 is shown by the
9-PDF pre-release test, not here, so v6.13.0 is not scored in this round.

**Why new papers.** All 80 scored papers of rounds 2 and 3 have since been used to
develop or judge Prajnya's fixes. The series 2 papers are life science only, and
Prajnya's scores on them have been read.

**1. Corpus: 90 papers, all scored, no pilots.** A14's rules (years 2018-2025, CC BY,
research articles with a JATS body, field rules, one paper at a time across the
cells in turn) with the seed **`20261227`**. Rounds 2 and 3 had 20 biology, 10
physics and 10 chemistry papers (2:1:1). 90 does not divide exactly; the
nearest split with equal biology sub-fields is **44 biology, 23 physics, 23 chemistry**:

| field (papers) | journals (papers) |
|---|---|
| biochemistry (11) | eLife 4, Commun Biol 3, PLoS Biol 2, PNAS 2 |
| biophysics (11) | eLife 4, Commun Biol 3, Sci Adv 2, Nat Commun 2 |
| developmental biology (11) | eLife 4, Commun Biol 3, PLoS Genet 2, PNAS 2 |
| computational biology (11) | eLife 4, Nucleic Acids Res 3, PLoS Comput Biol 4 |
| physics (23) | Commun Phys 7, Light Sci Appl 7, PNAS 3, Sci Adv 2, Nat Commun 2, Sci Rep 2 |
| chemistry (23) | Chem Sci 7, Commun Chem 4, JACS Au 3, ACS Cent Sci 3, Front Chem 2, Nat Commun 2, Sci Adv 2 |

**2. Minimums**, A14's scaled from 40 to 90 and rounded up: 34 papers with a table
whose cells are in the JATS, 34 with a display formula in MathML. Kept as in A14;
a shortfall is reported.

**3. Excluded:** every paper of every earlier manifest (series 2 included), every
paper in `eval/fix_sets/LEDGER.tsv`, the probed papers, and the researcher's local
U2 and U4 papers (read at run time, written nowhere).

**4. Benchmark only.** A17 point 5 applies to these papers: never used to develop, tune
or judge a fix, and not opened before the round is scored. The draw reads only what
A14 needs. Series 2 stays reserved as well.

**5. Prajnya:** the frozen v6.14.0, commit `2a612e8`, at its released settings
(`local`), plus the `online` row. No fix is made to it because of this round's results.

**6. Other tools:** GROBID, Docling, Marker and MinerU, each at its newest released
version. The versions are written here, with the pilot check (A18 point 6), before
the round starts, and are fixed from then on. Docling runs once, formula reader on (A18 point 4).

**6a. GROBID runs once, with its online lookup** (researcher, 2026-12-27, before the draw):
header and citation consolidation on (Crossref). The offline run of earlier rounds is dropped.
- **Time before the lookup** is still reported, as for Prajnya. Papers are sent one at a time, and
  GROBID 0.9.1 waits for Crossref before it goes on with a paper (`FullTextParser.java`,
  `CrossrefClient.finish`). Its Crossref client logs each request at DEBUG level, so that one logger is
  set to DEBUG in the container's `grobid.yaml`; no other setting changes. Time before the lookup =
  total time minus the stretches spent waiting for Crossref (header, then references).
- **The split is tried in the pilot check first.** If the log does not give it, only the total is
  reported, and BENCHMARK.md says so.
- **What is no longer measured:** GROBID's own title, authors, journal and reference fields before
  Crossref corrects them. Its metadata and reference scores are therefore set beside Prajnya `online`
  only. Body text, figures, tables and formulas were identical in both GROBID runs of round 4.

**7. One pass** in batch mode, as A18. Run name `s3r1`. All measures and key rules are
unchanged; A19 (missing counts as zero), A20 and A21 (body text from `pages[].body`)
apply. Results are given over all papers and by field.

**8. Not comparable with earlier rounds:** different papers, and Prajnya's body text is
read differently (A20). BENCHMARK.md says so beside the results.

Command: `build_manifest_s3.py`; manifest `corpus/MANIFEST_S3.tsv`, report
`corpus/DRAW_REPORT_S3.json`.

*Draw, 2026-12-27:* 90 papers, 1,285 pages, 39 with tables, 44 with display formulas, no paper
passed over, no cell ended, none used before.

*Pilot check and versions, 2026-12-27, before the round (no series 3 paper run or opened).* Fixed from
here on: **GROBID 0.9.1** (still the newest), **Docling 2.159.2**, **Marker 2.2.1** with surya-ocr 0.24.1
(still the newest), **MinerU 4.5.5**; Prajnya v6.14.0 (`2a612e8`). On the two old pilot papers (run
`s3smoke`, against series 2's pilot):
- GROBID online: same, except reference DOIs and titles on one paper each (Crossref's answers change).
  Its request logs account for all 139 requests: 36 s of reading, 452 s of waiting for Crossref.
- Docling, Marker: every measure the same. MinerU: small changes in body text; formulas lower on one paper
  (display 0.807 -> 0.709, inline 0.352 -> 0.223). No adapter changed.
- Prajnya: body similarity higher (0.725 -> 0.964, 0.468 -> 0.969): v6.14.0's change, read as A20 says. Its
  citation links score 0 on both pilots, as they did in series 2's pilot.
- Neither pilot has a table, so the table adapters are not covered; raw outputs are kept (as in A18).
- The runner's time limit for one GROBID request goes from 15 minutes to an hour, because Crossref answers
  anonymous users one request at a time (2.2 to 3.3 s per reference). GROBID's own settings are unchanged.

*Two power cuts, 2026-12-27, written before any output was scored.* The laptop ran on battery about
09:38-10:02 and 10:41-10:44, and the internet was lost with the mains (Crossref unreachable about 09:40-10:03
and 10:42-10:45). Only GROBID was running. Prajnya `local` had finished at 09:17; MinerU, Marker, Docling and
Prajnya `online` ran later, on mains, with no further cut. The speed check was normal after every tool.
- **25 GROBID papers lost some or all of their Crossref lookups.** They are found from GROBID's own request
  logs, not from the clock: a paper is affected when fewer connections were made than requests, or fewer
  were completed than made. The other 65 papers had every request completed.
- **Those 25 papers are run again** (run `s3r1g`), same container, version and settings, on mains and with
  the connection back, after the main run had ended. The new outputs and times replace the old ones, for all
  measures. GROBID's total time = the first run's total, minus the 25 papers' first times, plus their new times.
- The first outputs, times and logs are kept, unscored for these papers, in `outputs/runs3r1_powercut`.
- Papers run again:
  PMC10786302, PMC10868794, PMC10906247, PMC10907630, PMC10914268, PMC10940728, PMC11009619,
  PMC11040668, PMC11041789, PMC11095937, PMC11106002, PMC11139478, PMC11168090, PMC11190264,
  PMC11363350, PMC11377561, PMC11536079, PMC11540018, PMC11582611, PMC11623930, PMC11759367,
  PMC11831138, PMC12823382, PMC5886393, PMC5903866

*Memory during Marker:* it ran with its own defaults (8 papers at once); the computer's memory reached 31.3 of
31.7 GB, so its time holds for a 32 GB computer that it nearly filled.

### A21 (2026-12-17, written BEFORE any round is scored with it) Offsets follow the blank lines in `pages[].body`

**Decided by the researcher, 2026-12-17.** From contract 1.12, Prajnya's `body` has one
more line break before each paragraph start (`metadata.paragraph_starts`) on pages read
from the text layer. A20's rule for offsets allows for one changed stretch only, so it
would misplace every marker between the first and the last of those breaks.

1. **Offsets.** An offset is first moved as in A20, against `body` without the added
   breaks, then moved on by the number of breaks that stand before it.
2. **Text and scores.** No scoring rule changes. §5 normalisation already reads any run
   of spaces and line breaks as one space, so the added breaks cannot change the text.
3. **Check** (`eval/paragraph_boundaries/measure.py`): on the 80 papers of the working
   pool, every marker and mention keeps its place. Outputs without `paragraph_starts` are
   read exactly as before, so earlier rounds stand.

### A20 (2026-12-16, written BEFORE any round is scored with it) Prajnya's body text is read from `pages[].body`

**Decided by the researcher, 2026-12-16.** Until now the adapter rebuilt each page's body
from `content` by blanking the furniture and `outside_body` spans. From contract 1.10,
Prajnya's `body` can differ from that rebuild (a drop capital rejoined: "T$^{he}$" ->
"The"), so a change made in `body` alone was invisible to the benchmark.

1. **Text.** When a page carries `body` (contract 1.3 and later), the adapter takes
   `body`, then blanks Prajnya's own headings, tables and images in it exactly as before.
   A page without `body` (older outputs) is converted as before.
2. **Offsets.** Citation markers and figure/table mentions give offsets into `content`.
   Each is moved to `body` by subtracting the characters `body` leaves out before it
   (the same rule Prajnya uses to build `body`: spans merged, a span of whole lines
   taken out with its line break). An offset inside a left-out span goes to the place
   where the span was. Where `body` also differs from that rebuild (a rejoined drop
   capital), offsets after the changed stretch move by the change in length.
3. **Check before use.** On every working-pool output on disk with `body`, the body text
   after §5 normalisation must equal the old rebuild's, except where `body` itself was
   changed; each other difference is listed and explained in the change's record.
4. **Earlier rounds are not rescored by this amendment.** Scores from before and after it
   are compared only when both were scored with the same adapter.

### A19 (2026-12-14) ⚠️ made AFTER the series 2 scores had been seen: a missing title, reference list or citations counts as zero

**Decided by the researcher, 2026-12-14.** Prajnya classed one scored paper
(PMC7803741, Nature Communications) as a book; the book route then failed, and
the output has no title, body, figures or references. The body and figure
measures scored it zero. The title, reference and citation measures did not:
§1's rule that a field a tool does not produce is "not supported, never zero"
left the paper out of Prajnya's means, which flattered them.

From this round on: if a tool gives a title, a reference list or citation
links for other papers of the round, but none for a paper where another tool
has a score, it scores zero on that paper (`run_scoring.py --missing-as-zero`). The rule is the
same for every tool; in this round it changes only Prajnya, and only downwards.
Earlier rounds are not rescored. Prajnya is not changed because of this paper
before the release (A18 point 2); the fault is listed as a known issue.

### A18 (2026-12-13, written and committed BEFORE any tool is run on the series 2 corpus) the first series 2 round: newest tool versions, one pass

**Decided by the researcher, 2026-12-13.** No series 2 paper has been opened
or run; its answer keys are not built yet.

1. **Corpus:** A17's 90 papers (`MANIFEST_S2.tsv`, 1,705 pages). Run name `s2r1`.
2. **Prajnya:** the frozen v6.13.0 candidate, commit `47613d9` (worktree
   `D:\wt_rc613b`), at its released settings (`local`), plus the `online` row.
   No fix is made to it because of this round's results (§1.2).
3. **Other tools: the newest released version of each, on 2026-12-13**, in
   place of round 2's pins:

   | tool | rounds 2-3 | this round |
   |---|---|---|
   | GROBID | 0.9.1 | 0.9.1 (still the newest release) |
   | Docling | 2.151.1 | 2.158.0 |
   | Marker | 2.2.0 (surya-ocr 0.23.0) | 2.2.1 (surya-ocr 0.24.1) |
   | MinerU | 4.2.3 | 4.4.6 |

   Versions are fixed from this commit on; a release that appears during the
   round is not taken. Settings stay those of `tools.lock.md`. If a new version
   cannot run with one of them, the change is written here before the round.
4. **Docling runs once, with its formula reader on** (decided in A14 for
   every later round), labelled "Docling, formula reader on (not its default)".
5. **One pass.** §8's second run and the determinism measure (§6.8) are left
   out of this round, and BENCHMARK.md says so.
6. **Adapters are checked first** on two old pilot papers
   (`MANIFEST_SMOKE_R3.tsv`), never on a series 2 paper: each tool's output
   must load, and its scores there are compared with round 2's to catch a
   changed output format. An adapter changes only for a changed format.
7. **Unchanged:** every measure (§6, A11, A14), the key rules, §5
   normalisation, batch mode and seconds per page (A13). Results are grouped by
   publisher (A17's strata), since this corpus has no field quotas.

*Pilot check, 2026-12-13, before the round (no series 2 paper run or opened):*

- **Marker could not start on Windows.** Surya 0.24.1 (and 0.24.0) calls
  `os.WNOHANG`, which Windows lacks, while starting its llama-server; a fix is
  proposed upstream (datalab-to/surya pull request 593) but not released. Our runner now starts
  that server with Surya's own command, model files and settings
  (`runners/serve_surya.py`) and gives Marker its address through Surya's
  documented setting `SURYA_INFERENCE_URL`. No tool code is edited, and the
  server's start is inside Marker's time.
- **No adapter changed.** On the two pilots the scores of GROBID, Docling,
  MinerU and Marker are the same as round 2's or differ slightly
  (`tool_envs/SMOKE.md`). Neither pilot has a table, so the table adapters
  are not covered by this check. Raw outputs are kept, so a changed table
  format can still be read correctly afterwards; such a change would be
  recorded here.

**Restart of the scored run (2026-12-14, before any output was read or scored).**
The first attempt (started 2026-12-13 23:34) was stopped by hand at about 02:15,
during its first tool (Prajnya, about half the papers done). Windows was keeping it
on the processor's four slow "efficiency" cores: the layout model needed ~4 s a
page instead of ~0.4 s (text-only pages 3.1 s against 0.6 s in development runs
of the same week), so no timing was usable. Its output is kept, unscored, in
`outputs/runs2r1_throttled`. The run starts again from the beginning with
`runners/full_speed.py`, which switches Windows' power throttling off and sets
"above normal" priority for every program the run starts on Windows, all tools
alike. GROBID's container runs inside Docker's virtual machine, which the helper
does not reach. No tool, version, setting or paper changed. What makes Windows
start throttling is not known: launch method, locked screen and Docker were the
same in earlier, fast runs; a similar slowdown came and went on 2026-12-02.
The pilot check's timings (2026-12-13) were affected as well.

**Power cut (2026-12-14, before any output was scored).** Mains power and the
internet connection were lost at 08:56. Prajnya `local`, both GROBID runs and
MinerU had finished; Marker had about 2 of its 98 minutes left and finished on
battery (its result and time are kept). Two runs fell wholly in the cut and are
run again, on mains and with the connection back:
- **Docling** (09:19 end): complete output, but timed on battery with the
  graphics card slowed down. The new output replaces the old for accuracy too.
- **Prajnya `online`** (09:30 end): its reference lookups had no connection (534
  connection errors in its log) although it ended with exit 0. Only the lookups
  are repeated, on the same `local` reads, with a new, empty lookup cache.

The first outputs and their log lines are kept, unscored, in
`outputs/runs2r1_powercut`. No tool, version, setting or paper changed.

### A17 (2026-12-11, written and committed BEFORE the draw it describes; no tool has been run on any candidate) a new benchmark-only corpus, series 2

**Why.** From v6.13.0 on, the existing corpus (every paper in every
`MANIFEST*.tsv`) is Prajnya's working pool: development sets and unseen
checks for each fix are drawn from it. A paper used to develop or judge a fix
cannot also judge the release. The researcher decided (2026-12-11) that
benchmark rounds get their own corpus, used for nothing else.

**What changes.**
1. **A new corpus of 90 papers, all scored, no pilots:** 18 per stratum,
   drawn by §7 and A1 (with A3's column test), from the same cached candidate
   listings (19 November; 2018-2025), with a new seed fixed here before the
   draw: **`20261211`**.
2. **Minimums scaled to 90 papers** (§7's 40-paper minimums × 90/40,
   rounded up): 34 two-column, 34 one-column, 34 with a table with cells,
   34 with a figure of three or more panels, 23 numbered citations, 23
   author-year, 23 with 60 or more references.
3. **Swaps as A1 rule 6 is written:** stratum by stratum, repeated until the
   minimum is met or no stratum can supply a paper (the first draw's script
   stopped after one swap per stratum). A swap never removes a paper whose
   loss would take an already-met minimum below its floor. Shortfalls are
   reported.
4. **Excluded**, in addition to §7's exclusions: every DOI of every
   existing manifest (`benchmark/corpus/MANIFEST*.tsv`, all of them), and the
   researcher's local U2 and U4 papers (read at run time, written nowhere),
   as in A14.
5. **Benchmark only.** These papers are never used to develop, tune or judge
   a fix. Until a benchmark round on them is scored, no development script
   reads them and nobody opens their PDFs, XML or outputs. The draw itself
   reads only what §7 and A1 need (licence, article type, JATS flags, the PDF
   column test).
6. **A new series.** Rounds on this corpus are series 2. They are not
   comparable with rounds 1-3 (different papers); BENCHMARK.md says so
   wherever series 2 numbers appear.

Command: `build_manifest_s2.py`; manifest `corpus/MANIFEST_S2.tsv`, report
`corpus/DRAW_REPORT_S2.json`.

### A16 (2026-12-03) ⚠️ made AFTER round 3 pass 1's scores were seen: how Prajnya's change between versions is judged

**Why.** Round 3 draws new papers (11 more journals), so a change from round
2's means mixes the corpus with the tool: every tool scored lower in round 3.
A raw round-to-round difference is therefore NOT reported as a regression
or a gain (researcher, 2026-12-03).

**What is done instead (the researcher's decision).**
1. **Same papers, two versions.** The v6.12.0 candidate (`190efea`, the
   frozen worktree) runs on round 2's 40 scored papers (`MANIFEST_A11.tsv`,
   509 pages), batch mode, run `a16`, then the `online` re-cite. It is
   scored with round 2's keys and measures (plus A14's) and compared paper
   by paper with round 2's v6.9.0 output (run `a11`). Only the version
   differs, so a difference is a change in Prajnya. Reported per measure
   with the papers that moved.
2. **Standing among the tools on each paper.** For each measure and paper,
   Prajnya's percentile among the other tools (GROBID, GROBID
   consolidated, Docling with formula, Marker, MinerU; ties count half) and
   whether it is best, per round. A paper's difficulty hits every tool, so
   this standing is comparable across rounds.
3. Each with a bootstrap 95% interval over papers; a measure resting on
   fewer than 10 papers is marked as such.

**Limits, disclosed.** Round 2's papers are SEEN: their scores and failure
examples were read in November, and fixes since then may have been shaped
by them, which can flatter v6.12.0 on these papers. The comparison is
v6.9.0 against v6.12.0 (three releases apart), not v6.11.0. Round 2 ran
Prajnya one paper at a time; `a16` runs in batch mode (A13), so its time is
reported but is not compared. Nothing here changes any published number.

### A15 (2026-12-03) ⚠️ made AFTER a failure was seen in round 3's first pass: Prajnya's surrogate fix, and the second pass

**What happened.** In pass 1 (run `a14`, frozen candidate `6eb19f4`),
Prajnya read all 38 pages of PMC12407556 but could not save it: stray UTF-16
surrogate halves in its text cannot be written as UTF-8
(`UnicodeEncodeError ... surrogates not allowed`). The paper has no Prajnya
output in pass 1. No score had been computed, and no scored paper was opened.
The fix was designed from the error message alone.

**What changes (the researcher's decision).**
1. **The fix** (`eval/surrogates/GATE.md`, gated before code): a high and a
   low half are joined into their character, and a lone half becomes U+FFFD.
   This is applied in the text normaliser and in every output writer. On
   1,737 stored outputs of development data, it changes nothing.
2. **A new candidate commit** (`v6.12.0`) carries the fix. It is what ships:
   `190efea` (frozen worktree for pass 2). Against `6eb19f4` it changes only
   the surrogate fix's seven source files; S3 (NMR parity 8/8 at `zotero`)
   and S4 (suite green) passed after pass 1 ended.
   *Note, 2026-12-04 (researcher), after round 3 was scored:* the commit
   released as v6.12.0 adds one Studio-only display fix on top of
   `190efea` (`eval/studio_display_maths/`: display equations lost
   `\n...` commands on screen). It touches `src/gui/` only; nothing the
   pipeline writes and no benchmark measure reads it, so every round 3
   number describes the released processing code.
3. **The second pass** (`a14b`, A14's decision: whole corpus, every tool,
   servers restarted, overnight on the researcher's word) runs **Prajnya
   from the new candidate**. Every other tool runs unchanged code in both
   passes.
4. **Published Prajnya numbers come from pass 2** (quality and time). Pass 1
   is reported beside them, with its failure on PMC12407556.
5. **Prajnya's determinism** compares pass 1 and pass 2 on the 39 papers
   that saved in pass 1. A document holding any surrogate could not have
   saved, so the fix cannot change these 39, and any difference among them
   is run-to-run variation. PMC12407556 is reported apart: it fails in pass
   1 and has an output in pass 2.
6. **Unchanged:** the corpus, the keys, every measure, the other tools.

**Why this is not cherry-picking.** The other tools' failures are not
fixed. But the release must be one commit, and the benchmark must describe
the commit that ships. The fix ships, and so it is measured on all 40
papers, never on the failed paper alone; the first pass's failure is
published.

### A14 (2026-12-03) written BEFORE round 3, APPROVED by the researcher 2026-12-03; no tool has been run for it: round 3's corpus, new measures, and failure examples

**Status: APPROVED (researcher, 2026-12-03).** Nothing in round 3 is
drawn, run or scored before it is approved. The researcher fixed these
choices on 2026-12-03:
- the same six fields as round 2, with **more journals**;
- all four "deeper benchmark" items;
- the **other tools stay at round 2's versions**;
- 40 scored papers, no new pilots.

A13 (batch mode, seconds per page) applies.

**1. Prajnya.** Round 3 runs the released v6.12.0 at its defaults. The
missing-text repair is off and the cut-code repair is on; citations are
`local`, plus the `online` row. Nothing is tuned on the scored set (§1).

**2. Corpus: 40 papers, the same fields and field quotas as A11, more
journals.** Years 2018-2025, CC BY, research articles with a JATS body, as
in A11 (`check`). **Seed `20261203`**, fixed here before any listing is
made. Quotas, with each field's journals in table order:

| field (papers) | journals (papers) |
|---|---|
| biochemistry (5) | eLife 2, Commun Biol 1, PLoS Biol 1, PNAS 1 |
| biophysics (5) | eLife 2, Commun Biol 1, Sci Adv 1, Nat Commun 1 |
| developmental biology (5) | eLife 2, Commun Biol 1, PLoS Genet 1, PNAS 1 |
| computational biology (5) | eLife 2, Nucleic Acids Res 1, PLoS Comput Biol 2 |
| physics (10) | Commun Phys 3, Light Sci Appl 3, PNAS 1, Sci Adv 1, Nat Commun 1, Sci Rep 1 |
| chemistry (10) | Chem Sci 3, Commun Chem 2, JACS Au 1, ACS Cent Sci 1, Front Chem 1, Nat Commun 1, Sci Adv 1 |

27 papers come from new journals and 13 from round 2's.

**Field rules.** A paper is eligible only when exactly one field is
reached. A11's rules stay for its journals. For the new journals:
- **eLife:** the `heading` subjects:
  - "Biochemistry and Chemical Biology" gives biochemistry;
  - "Structural Biology and Molecular Biophysics" or "Physics of Living
    Systems" gives biophysics;
  - "Developmental Biology" gives developmental biology;
  - "Computational and Systems Biology" gives computational biology.
- **Commun Biol, Commun Phys, Commun Chem, Light Sci Appl:** Springer
  Nature's subject taxonomy on the keywords, as for Nat Commun (A11).
- **PLoS Biol, PLoS Genet:** the `Discipline-v3` terms "Biochemistry",
  "Biophysics", "Developmental Biology" and "Computational Biology".
- **Nucleic Acids Res:** `heading` "Computational Biology" gives
  computational biology.
- **Chem Sci, JACS Au, ACS Cent Sci:** chemistry, as Front Chem is in A11.

Checked on 4 papers a journal before this draft
(`probe_journals_r3.py`, `corpus/probe_journals_r3.txt`).

**Table and formula minimums.** Among the 40, at least:
- **15 papers with a table whose cells are in the JATS** (a `table-wrap`
  holding a `table`);
- **15 papers with a display formula in MathML.**

The draw fills the cells in A11's round-robin order, each cell's candidates
in their seeded order. A paper is passed over (and counted) only when the
slots left over all cells equal the shortfall still owed to a minimum and
the paper does not reduce that shortfall. So no paper is chosen for its
content until the minimums would otherwise be missed. If a minimum cannot
be met, the shortfall is reported.

**Exclusions** (A11 rule 4, plus):
- every paper of every earlier manifest, including round 2's 40 and its
  pilots, U1 (`MANIFEST_UNSEEN_V612.tsv`), U3 (`MANIFEST_UNSEEN_V612B.tsv`)
  and CC (`MANIFEST_CC_V612B.tsv`);
- the researcher's local U2 and U4 papers, by DOI. The draw reads them at
  run time from a folder outside the repository (named in `.env` as
  `BENCH_LOCAL_EXCLUDE`); no DOI and no path is committed.

*Clarified 2026-12-03, after approval and before any draw:*

"A11's round-robin order" was the wrong description. A11 filled its cells
one after another, field by field. A14's order is **one paper at a time
across all cells in turn**: the rows in table order, and within a row the
cells in table order, skipping cells already full. This is so the minimums
cannot fall on the last field only.

**The draw.** It uses no `next_in_turn`, whose 24-try cap stopped CC (see
`eval/unseen_fixes/GATE.md`, Amendment 2): each cell is walked until it is
filled or its list ends, and a cell that runs out is reported.

**Round 2's 40 become role `seen`**, as round 1's did in A8. The pilots stay
the development set.

**3. New measures** (§6). Every existing measure stays. Each new one is
computed for every tool from the common format. A tool that has no field
the measure needs is `n/s`.

- **3a. Body text, split by what goes wrong.**
  - **Paragraphs intact:** the share of key body paragraphs that one output
    paragraph covers, at least 80% of it, without help from another
    (§6.2's alignment). A key paragraph split across output paragraphs, or
    only partly found, is not intact.
  - **Furniture in the body:** running heads, footers and page numbers that
    reach the body text. A "furniture line" is a text-layer line in the top
    or bottom 8% of the page height that appears, after §5 matching
    normalisation and with digits removed, on at least 3 pages. Reported as
    furniture lines found in the output body per 10 pages (lower is better).
  - **Captions in the body:** the share of key figure and table captions
    whose first 100 characters (normalised) appear in the output body text
    at a similarity of 0.8 or more. Lower is better; a tool that keeps
    captions only in figure objects scores 0.
  - **Table text in the body:** the share of key tables (with cells) more
    than half of whose cells of 4 or more characters appear in the output
    body text. Lower is better.
- **3b. Citations, by stage** (§6.6 stays as the end-to-end measure).
  - **Markers found:** over key paragraphs that cite something, the share
    whose aligned output paragraph(s) carry at least one citation link of
    the tool (any target).
  - **Resolved right:** over the key citations in those paragraphs, the
    share the tool links to the right reference (after §6.5's matching).
  - Together with §6.5 (the reference found) and §6.6 (link precision and
    recall), these show where a citation is lost: the reference list, the
    marker, or the resolution.
- **3c. Failure examples, chosen by rule.** For each measure and each tool:
  - the paper with the lowest score that has the item (ties: the lowest
    PMCID);
  - its worst item, as key text against the tool's text, or, for crops and
    tables, the page with both boxes;
  - written to `benchmark/results/A14_failures.md` with the page image.

  Nothing is chosen by eye. Prajnya's failures are listed exactly as every
  other tool's are.

*Build note, 2026-12-03, fixed on the 10 pilots only, before any scored
paper (`harness/a14_measures.py`, `tests/test_benchmark_a14.py`):*
- "Similarity" for a caption opening is §6.2's similarity: the best-aligned
  span of the body, then 1 minus the normalised edit distance. A plain
  `partial_ratio` scored body sentences ABOUT a figure at 0.81-0.86 against
  its caption. With §6.2's similarity, real leaks score 0.98-1.0 and the
  rest score 0.79 or less.
- A furniture line must be at least 8 characters after normalisation, so
  that a lone page number cannot count. A caption shorter than 20 characters
  is not checked.
- A table cell counts when it has 4 or more characters (as above).

Pilot means, for sanity only and not published: the raw text layer leaks
every caption and table (1.0, 1.0) and carries 17 furniture lines per 10
pages. The tools' values are between 0.06 and 1.8.

*Decision, 2026-12-03 (researcher), before any scored run: **round 3 runs
BEFORE the release, and its results ship with v6.12.0.***

- Prajnya is frozen at one **release-candidate commit**. `PIPELINE_VERSION`
  is v6.12.0 and the configuration is the release's (`citations.level:
  local`, missing text off).
- The commit is recorded in the run's log, and the run reads a frozen copy
  of it: a Lab `git worktree` of that commit (`--prajnya-root`). Lab rather
  than Stage, because the Stage transform changes nothing a run reads: model
  paths (the same files), unused presets, dead launcher keys, the citation pin
  (the runner passes `--citations local`) and the `PRAJNYA_`/`PRAJNYA_` names
  (both are read).
- **That same commit is what is deployed and tagged v6.12.0.** A defect the
  round finds goes to the next release (§1.2); it is not fixed in this one.
- §1 ("Prajnya v6.12.0, released") and §5 (order of work) are read with
  this change. Nothing else in A14 changes.

*Decision, 2026-12-03 (researcher), during the first pass and before any
result was seen: **the two passes are separated.***

- The first pass (run `a14`) is run, measured and scored on its own.
- The second pass for determinism (§6.8, A13 point 4) is still the WHOLE
  corpus, every tool, servers restarted (run `a14b`). It runs **later,
  overnight, on the researcher's word**, not straight after the first.
- (A one-paper determinism check was proposed and recorded at 16:5x the
  same day, then replaced by this decision before any run of it.)

*Decision for the NEXT round, 2026-12-03 (researcher): Docling runs ONCE,
with its formula reader on.*

- Round 3 still runs both A12 rows, as approved.
- From round 4, the plain Docling run is dropped. Round 2's 40 papers showed
  the two runs differ only in display formulas (21 papers), inline formulas
  (2) and figure-crop IoU (4); nothing else differed.
- The row is labelled "Docling, formula reader on (not its default)", and
  its time includes the formula reader.

**4. Unchanged:** the answer key and §5 normalisation; the other tools'
versions and settings (round 2's, `tools.lock.md`), including A12's two
Docling rows; determinism (§6.8); cost (A13); the fair-timing rule; and
"losses published with the wins".

**5. Order of work:**
1. The researcher approves this amendment.
2. The new measures are built, and their unit tests are checked on the
   pilots only.
3. The draw is made and frozen. No scored paper is opened before the
   scores are written (A8's blindness rule).
4. v6.12.0 is released.
5. The round runs and is scored; RESULTS goes to the researcher before
   anything is pushed.

### A13 (2026-11-26) written BEFORE round 3; no tool has been run for it: every tool in batch mode, time per page over the whole corpus

**Why.** Rounds 1 and 2 ran each tool one paper at a time, starting the
tool afresh for each paper (Prajnya with a fresh llama-server per paper).
Every tool then pays its model load on every paper, which is not how any of
them is used on a library: each has a mode that loads its models once and
reads a folder. From v6.10.0 Prajnya's folder mode also groups pages by
model (T39). Timing tools in a mode nobody uses measures start-up, not
reading.

**What changes (§6.9 cost, §4 "how it is run"; nothing else).**

1. **Batch mode, each tool's own, at its defaults.** One run per tool over
   the whole corpus:
   - Prajnya: `run_prajnya.py --pdf <folder>`, one llama-server for the run,
     the released `batching.chunk_size`;
   - GROBID (both rows): the container started once, the papers sent one
     after another (one request at a time: each tool runs alone, §6.9);
   - Docling (both rows): `docling convert <folder>`;
   - Marker: `marker <folder>`, its default worker count;
   - MinerU: one process that loads the engine once and reads every paper
     (`run_mineru.py` given the folder), same effort as before.
2. **Time = seconds per page over the whole corpus:** wall time from the
   launch of the tool's first process (its server or container included)
   to the last output written, divided by the corpus's total page count.
   A batch run reports no per-paper times: inside a batch they are not
   measured the same way for every tool. Peak VRAM and host RAM are taken
   over the whole batch, as before.
3. **A paper that fails** inside the batch is left out of the time
   (researcher, 2026-11-26): its pages leave the page count, and the time
   the tool spent on it (from the tool's log: the end of the paper before
   it to the failure) leaves the wall time. Any re-run of it is a separate
   process, not timed; the paper and its failure are named. A tool whose
   batch stops part-way is restarted on the papers left; the time of both
   parts is added, without the failed paper's, and the restart is disclosed.
4. **Unchanged:** the fair-timing rule (each tool alone, VRAM at its idle
   baseline, recorded), the corpus, the keys, every quality measure, and
   determinism (§6.8: the whole batch run twice, servers restarted between).

5. **Per-paper mode stays available** as an optional, separately labelled
   column, if a round decides to report it: each tool started afresh per
   paper as in rounds 1-2 (Prajnya with `--chunk-size 1` on a folder of one).
   Batch mode is the headline time.

**Not comparable with rounds 1-2.** Round 3's times are reported as a new
column; earlier rounds' per-paper-mode times stay as published and are not
re-labelled.

### A12 (2026-11-23, 20:10) ⚠️ made AFTER the A11 round's scores had been seen: Docling's formula reader

**What happened.** A11 added formulas as a measure, but Docling ran with
the run-2 settings (default `DocumentConverter`), in which the formula
reader is OFF (`--no-enrich-formula` is the default). Its formula items
therefore carry no text, and it scored 0.000 on display and inline
formulas. That measures a setting, not what Docling can do: Marker and
MinerU read formulas by default, Docling needs one switch. The researcher
asked for Docling to be run with formulas on.

**What changes.** Docling is run a second time on the same 50 papers with
`--enrich-formula`, everything else unchanged, as its own column
**`docling_formula`**. The default run stays as recorded (`docling`), so
both are reported; the formula scores, the time and every other measure
of `docling_formula` are reported with this amendment named. No other
tool, key, measure or threshold changes.

No candidate of this round has been listed, and no tool has run on any. The
only papers looked at are the 235 probed for their format (below), which
are excluded.

**Why.** v6.9 changes Prajnya in ways run 2 cannot show (figures split and
labelled, citation fixes, contract 1.6), and the researcher asked for
physics and chemistry papers and for figure crops and formulas to be
scored. Run 2 stays frozen as the blind result of its day; this round is a
new, separate blind set, never pooled with runs 1-3.

**1. The set.** 40 scored papers, **20 biology (5 biochemistry, 5
biophysics, 5 developmental biology, 5 computational biology), 10 physics,
10 chemistry**, plus **10 pilots** drawn at random from the same eligible
pool (development only; never published as results). Research articles
only (`article-type="research-article"`), CC BY only (the bucket's
`license_code` exactly `CC BY`), published 2018-2025, not retracted, with a
JATS `body`.

**2. Journals and quotas** (researcher, 2026-11-23):

| field | journals (papers) |
|---|---|
| biochemistry 5 | PNAS 2, Nature Communications 2, Nature 1 |
| biophysics 5 | Science Advances 2, Nature Communications 2, Scientific Reports 1 |
| developmental biology 5 | PNAS 2, Nature Communications 1, Scientific Reports 1, Nature 1 |
| computational biology 5 | PLOS Computational Biology 5 |
| physics 10 | PNAS 3, Science Advances 3, Nature Communications 2, Scientific Reports 2 |
| chemistry 10 | Frontiers in Chemistry 3, Nature Communications 2, Scientific Reports 2, PNAS 2, Science Advances 1 |

Where a journal runs short of eligible papers, its place goes to the next
journal of the same row, in table order; the shortfall is reported.

**3. A paper's field comes from the publisher's own labels**, never from
any tool's output:

- **PNAS**, `subj-group[@subj-group-type="heading"]`: "Biological Sciences"
  + "Biochemistry" -> biochemistry; "Biological Sciences" + "Developmental
  Biology" -> developmental biology; "Physical Sciences" + "Chemistry" ->
  chemistry; "Physical Sciences" + "Physics" or "Applied Physical
  Sciences" -> physics. Anything else, including the combined "Biophysics
  and Computational Biology", is not eligible.
- **Science Advances**, `heading` and `field` groups: field "Biophysics" ->
  biophysics; heading "Physical and Materials Sciences" with a field naming
  physics ("Physics", "Condensed Matter Physics", "Applied Physics") ->
  physics, naming chemistry ("Chemistry", "Chemical Physics" counts as
  both and is not eligible) -> chemistry.
- **Frontiers in Chemistry**: chemistry.
- **PLOS Computational Biology**: computational biology (by journal; PNAS
  prints one label for biophysics and computational biology together).
- **Nature, Nature Communications, Scientific Reports** print no field
  label; their JATS keywords are terms of Springer Nature's subject
  taxonomy (SciGraph subjects 2017-02-15, CC BY 4.0,
  `corpus_tools/subject_tree.py`). Each keyword is followed up the tree to
  the branches Biochemistry, Biophysics, Developmental biology,
  Computational biology and bioinformatics, Physics, Chemistry; a keyword
  reaching a biology sub-field counts for it and not for its parent
  (biochemistry before chemistry, biophysics before physics). A paper is
  eligible only when its keywords reach exactly one of the six fields.
  Most Nature papers in PMC carry no keywords and so cannot be placed
  (2 of 10 placed in a probe; recorded, not corrected).
- A paper whose labels name two of the six fields is not eligible.

Measured before this amendment (labels and keywords only, never text; all
probed papers excluded below): `corpus/HEADING_SURVEY.json` (200 PNAS and
Science Advances papers), `corpus/PROBED.json` (235 distinct papers in all).

**4. Exclusions:** every DOI in any earlier manifest (both draws, pilots
included), in any `eval/` key, in `contract/examples/`, in Prajnya's
ledger and `run_outputs/`, and every paper in `corpus/PROBED.json`.

**5. Draw.** Candidates per journal and year from E-utilities as A1; each
(field, journal) candidate list is shuffled once with seed **`20261123`**;
eligible papers are taken in that order to fill the quotas; then the 10
pilots are the next eligible papers, taken in turn across the rows. The
manifest (PMCID, DOI, journal, field, licence, pages) is committed before
any tool runs.

**6. Two new scored measures** (§9 said neither was scored):

- **Figure crops.** The bucket holds each figure's publisher image (jpg;
  webp for Scientific Reports). Each key figure's true box on its page is
  found by matching the publisher image against the rendered page
  (multi-scale template matching with OpenCV, the same for every tool); a
  tool's crop scores its overlap with that box (IoU), "crop right" = IoU
  >= 0.8. The locator is checked by eye on the 10 pilots before any tool is
  scored; the match-score threshold below which a figure counts as "not
  located" is fixed on the pilots, and unlocated figures are left out and
  counted.
- **Formulas, display and inline** (researcher, 2026-11-23). The key is the
  JATS MathML (`mml:math`) of each `disp-formula` and `inline-formula`. A
  tool's formula is matched to the key's by position in the body text; both
  are reduced to a token sequence (identifiers, numbers, operators), a tool
  writing LaTeX being converted with latex2mathml first; the score is the
  token-sequence similarity. Display and inline formulas are reported
  separately, per paper with at least one of each.

**7. Tools.** Every tool of run 2, with the settings in `tools.lock.md`
(researcher, 2026-11-23), each run ONCE on the 50 papers. Prajnya frozen at
the merged v6.9 commit, tagged before the run, at `local` and `online`;
every output carries `document_info.provenance` (contract 1.6), which the
run log records too.

**8. Determinism (replaces the every-round rule of §6.8; researcher,
2026-11-23).**

1. A full determinism run (every tool, the whole scored set, twice) at
   every MAJOR version of Prajnya (v7, v8, ...).
2. Between major versions, Prajnya's determinism is checked on the
   pre-release corpus: the first run is the full 9-PDF corpus run made for
   the release; the second run repeats only its 8 research articles (not
   the book), same code, llama-server restarted between; the 8 articles'
   `local` outputs are compared (the `online` re-cite depends on Crossref
   and OpenAlex answers, which can change). Required whenever Prajnya's
   inference stack changed since the last determinism measurement (model
   file, quantisation, llama.cpp build, llama-server flags, ONNX Runtime or
   pypdfium2 version; compared through `document_info.provenance`), and
   reported with the release either way.
3. Other tools are re-checked only when their pinned version changes.

This round no benchmark paper is run twice. The llama-server flags changed
after run 3 (v6.8: no prompt cache, no RAM cache, one slot), so the v6.9
pre-release corpus is run twice under rule 2 and its result is reported
with this round.

**9. Built before the draw** (no candidate is read): the `--a11` mode of
`corpus_tools/build_manifest.py` (journals, field rules, exclusions, seed);
in `ground_truth/`, each figure's image file name kept with its label and
each formula's MathML kept in the common format; in `harness/`, the figure
locator and crop IoU and the formula tokeniser and score, with unit tests
on synthetic pages and formulas.

### A10 (2026-11-22) ⚠️ made AFTER runs 2 and 3 had been seen: Prajnya's separate surnames read when present

**What changed in the tool.** Prajnya's output contract 1.4 adds
`metadata_final.author_names`: each author as `{given, family}`, taken from a
Crossref record at level `online`. Before it, a compound surname could not be
recovered from the joined string by any rule (A9's particle rule still cuts
"Sietske K. Rosendahl Huber" to "Huber", "Diego García Martínez de Artola" to
"de Artola"). Found on the 50 non-scored papers: 6 of the 7 author lists
still wrong at `online` after the registry-list fix were compound surnames.

**What changes in the harness.** `adapters/prajnya.py` reads
`author_names` when it is present and one-to-one with `authors`
(`registry_names`), and falls back to A9's `split_name` otherwise. The other
tools' adapters already read their own surname fields.

**Effect on published results: none.** Runs 2 and 3 were written before
contract 1.4, carry no `author_names`, and score exactly as before. The
change matters only for runs made with a Prajnya that writes the field.

### A9 (2026-11-21) ⚠️ made AFTER run 2's scores had been seen: Prajnya's surnames split wrongly by the adapter

**What was wrong (harness, not tool).** Prajnya writes each author as one
string; its adapter took the last whitespace word as the surname. Surnames
with a particle were cut ("Dennis van der Meer" -> "Meer", "Karen Perez de
Arce" -> "Arce"), and an affiliation mark printed after a name ("Giulia
Zanetti {,}", "Torbjørn Elvsåshagen,,✉") became the "surname" and folded to
nothing. Found while reading Prajnya's wrong author lists on run 2 for the
report's definitions.

**What changes.** `adapters/prajnya.py` `split_name`: the surname is the last
word that has letters, with the particles before it (`SURNAME_PARTICLES`).
Misreadings in Prajnya's output ("Gonc¸ alves", "Galichotte") are untouched.
Runs 2 and 3 were re-scored for every tool, on both keys.

**Effect (run 2, scored).** Only `authors_f1` and `authors_order` moved, and
only for Prajnya: local 0.912 -> 0.945 and 0.625 -> 0.650; online 0.918 ->
0.952 and 0.625 -> 0.650. No other metric or tool changed.

### A8 (2026-11-20, 19:05, written and committed BEFORE the draw it describes) a fresh scored set

**Why.** Prajnya's fixes for item 000a (fixes 1-6) were built on the pilots,
but D1 records that scored papers' text was seen while building fix 1, and
run 1's scored results had been seen before every fix. Scoring Prajnya again
on the same 40 would reward fitting to them. The researcher asked for papers
nobody has looked at.

**What changes.**
1. **A new scored set of 40**, drawn by §7 and A1 (with A3) exactly as
   before, from the same cached candidate listings (19 November), with a new
   seed fixed here before the draw: **`20261120`**.
2. **Excluded** in addition to §7's exclusions: all 50 papers of the first
   draw (every DOI in the current manifest).
3. **No new pilots.** The 10 pilots stay the development set.
4. **The first 40 become role `seen`.** They are kept in the manifest and
   may be reported as a separate, non-blind set; they are never pooled with
   the new 40.
5. **Run 2** runs every tool on the new 40 (and the pilots). Prajnya's code
   is frozen before run 2 starts; its commit is recorded in the run's log.
6. **Blindness.** Until run 2's scores are written, no development script
   reads a `scored` paper, and nobody opens their PDFs, XML or outputs.
   Scripts select papers through the manifest's `role`.

Command: `build_manifest.py --a8 --data-root <development checkout>`; report
`corpus/DRAW_REPORT_A8.json`.

### A7 (2026-11-20) ⚠️ made AFTER scored results had been seen: answer-key defect, Prajnya's new fields, table mentions

**What was wrong (answer key).** §2's paragraph rule skipped any `<p>`
containing another `<p>` as a "wrapper". Cell Press and Nature Communications
JATS anchor a `<fig>` (whose caption has its own `<p>`) or a `<table-wrap>`
inside the paragraph that first cites it, so that paragraph, the very one
naming the figure, was dropped from the key with all its links. It was found
on the pilots (item 000a, fix 1). Conversely, a `<table-wrap>` with no inner
`<p>` (Cell Press's Key Resources Table) stayed in its paragraph, so a whole
table counted as body text.

**What changes.**
1. **Key.** A `<p>` is a wrapper only when a nested `<p>` is itself body text
   (not inside a figure, table, caption, ...). A figure or table anchored in a
   paragraph is not paragraph text, and the cross-references inside it are not
   the paragraph's links.
2. **Table mentions (new metric).** `xref[@ref-type="table"]`, scored exactly
   as §6.7's figure mentions: `table_mention_precision`, `table_mention_recall`.
   GROBID's `<ref type="table">` are read by its adapter.
3. **Prajnya's adapter** reads what contract 1.2 and 1.3 outputs carry: the
   `mentions` block becomes figure and table links; the spans each page marks
   as not running text (`metadata.furniture`, `metadata.outside_body`) are
   blanked like the headings and tables already were. Older outputs convert as
   before.

**How it is reported.** Every metric is reported on the amended key; the
frozen key (`outputs/key_frozen/`) is scored beside it for run 1 and run 2
(`summary_<role>_key_frozen.json`). Run 1's recorded `summary_pilot.json` and
`summary_scored.json` are the frozen-key scores and are not rewritten.

### D1 (2026-11-20) ⚠️ protocol DEVIATION, not a rule change: scored papers' text seen during development

**What happened.** §1 keeps development on the 10 pilot papers. While
building Prajnya's page-furniture rule (item 000a, fix 1, branch
`feature/weak-spots`), the survey read run 1's stored Prajnya outputs from
`outputs/run1/prajnya/rundir/documents`, which holds all 50 papers, not only
the pilots. The first and last lines of every page of the 40 SCORED papers
were seen, and the lines the draft rule labelled on them.

**What it influenced.** Three choices of that rule were partly informed by
scored papers: lines starting with an object label (Figure, Table, Appendix)
never count; every line of a folio shape must agree on one page offset; the
repeat threshold was kept rather than lowered (its false positives on scored
papers were seen). Fixes 2 to 6 were built on the pilots only. The scores
used to judge fix 1 were computed on the pilots only.

**What it means for run 2.** Prajnya's body coverage, body similarity and
link placement on the scored set depend in part on that rule, so they are
not blind for it. Every other metric is unaffected. Run 2's report states
this deviation beside those three metrics. No score was looked at.

**Guard.** Development scripts select papers through the manifest's
`role == "pilot"`, never by listing an outputs folder.

### A6 (2026-11-20, 08:40) ⚠️ made AFTER scored results had been seen

**What was wrong.** §6.5's third matching rule compares raw reference text by
plain similarity. For publishers that deposit structured citations
(`element-citation`: Nature Communications, Cell Reports, eLife), the key's
"raw" text is rebuilt from fields: no "et al.", the year moved, PMIDs added.
A tool that returns references as printed text only (MinerU) then matched
0.13 of Nature Communications references although a word-order-free check
finds a MinerU entry for 904 of 905 Nature Communications and Cell Reports
references.

**What changed.** The raw-text rule compares word sets (rapidfuzz
`token_set_ratio` ≥ 0.8) instead of plain similarity. DOI and title rules are
unchanged; this rule matters only where they fail. Applies to every tool, and
to the reference matching behind §6.6's citation links.

**How it is reported.** `references_recall` uses this rule;
`references_recall_frozen_rule` is the frozen rule, published beside it.

### A5 (2026-11-20, 08:30) ⚠️ made AFTER scored results for Prajnya, GROBID, Docling and MinerU had been seen

**What was wrong.** §6.3 matches figures by printed label only. MinerU keeps a
figure's caption but separates the label line ("FIGURE 6") from it, so a
figure MinerU found and captioned correctly scored as not found. This is a
defect of the rule, not a property of the tool: the protocol's intent is to
ask whether the figure was found.

**What changed.** A key figure not found by label is also matched, one to
one, to an *unlabelled* tool figure whose caption (label stripped) is ≥ 0.8
similar to the key caption. This applies to every tool.

**How it is reported.** Both numbers are published side by side:
`figures_recall` (the frozen rule) and `figures_recall_with_caption_match`
(this amendment); likewise for kept-together. Neither replaces the other.
Effect on run 1 (40 scored papers): Prajnya 0.940 → 0.940; GROBID 0.829 →
0.891; Docling 0.693 → 0.731; MinerU 0.546 → 0.724; Marker scored after.

### A4 (2026-11-20, harness built on pilot papers and on the excluded Frontiers Hydra paper; no scored paper had been looked at)

How the metrics are computed, where §6 left a choice:

1. **Figure object (§6.3).** The unit each tool itself presents as one
   figure: a GROBID `<figure>`; a Docling picture (its caption = its
   `captions` list or caption items whose `parent` is the picture); a Marker
   FigureGroup/PictureGroup, or a Figure/Picture outside any group; a MinerU
   image or chart block; a Prajnya label group (all crops sharing one
   `label_key`). An object whose caption carries no "Figure N" label is
   counted as *unlabelled* and reported separately.
2. **eLife figure supplements** (`fig[@specific-use="child-fig"]`, labels such
   as "Figure 2—figure supplement 1") are supplementary (§2) and leave the key;
   a tool's object with such a label is not a main figure.
3. **Invisible characters** (zero-width spaces, word joiners, soft hyphens)
   are deleted in normalisation (§5 step 1), for every tool and the key: the
   JATS of primer sequences carries zero-width spaces the PDF does not.
4. **Body alignment (§6.2).** Each key paragraph is searched for in the tool's
   whole running text (word 4-gram seeds, 2-gram seeds for paragraphs under 6
   words; then a fuzzy local alignment). The aligned span's similarity is the
   paragraph's score. Running text excludes what the tool itself marks as
   heading, caption, header/footer, table or figure; for Prajnya, whose page
   text is unlabelled, the Markdown headings, embedded tables and images and
   the headings in page metadata are blanked.
5. **Link placement (§6.6-6.7).** A link is placed by its character position:
   it belongs to the key paragraph whose aligned span (score ≥ 0.5) contains
   it, or lies within 40 characters of it; otherwise it is unplaced and
   counts only against precision. Prajnya markers without a `content_offset`
   are placed by their `context_before` text.
6. **References a tool lists but does not parse** (MinerU's `ref_text` list)
   are matched on raw text (§6.5, third rule) and count for recall and
   precision; their per-field scores are `n/s`.
7. **A paper a tool fails on** (no output, or a crash) is scored as an empty
   output in every field that tool supports.
8. **§5 step 3 in the alignment.** The alignment stream joins a word broken
   by a hyphen at a line end before a lowercase letter, as §5 requires, while
   keeping every character's original position for link placement.
9. **Baseline row.** The PDF's raw text layer (pypdfium2, no tool) is aligned
   against the key the same way and reported as a reference row for body
   coverage, so readers can see what a tool adds over plain extraction. It
   also checks the key: a paper whose JATS did not match its PDF would show
   up here (none did: median 0.90, minimum 0.63, all misses traced to
   captions, footers and inline maths interrupting the text layer).
10. **Caption similarity** compares captions without a leading label
    ("Figure 3 |", "Fig. 3."): the key's caption never contains it, and the
    label is scored separately (§6.3 found).
11. **Table precision** is over labelled tool tables, as for figures; tables
    the tool gives without a "Table N" label (appendix tables, continuation
    pieces) are reported as `tables_unlabelled`, not counted as errors.
12. **LaTeX symbols** in tool output (`\alpha`, `\pm`, `^{\circ}`) become their
    Unicode characters during markup removal (§5 step 5 keeps "the text
    inside"); before this fix `\alpha^{r}` lost its α.

Items 10-12 were found by reading the pilot outputs (Prajnya only) before any
scored paper had been scored.

### A3 (2026-11-20, during the draw; no tool had been run on any candidate)

The first draw attempt was stopped and its result discarded:

1. **Column test replaced.** A1's test (share of text runs starting right of
   the centre) called every paper two-column, because PDF text runs split at
   each font change. The test is now: on pages 2-4, group text runs into
   lines by vertical position (3-point bands); a line *crosses* the centre if
   its runs reach 20 points either side of it with no gap wider than 6
   points at the centre. Two-column when fewer than 30% of lines cross. On the
   247 PDFs already fetched it gives PLOS and eLife one-column, the other
   journals two-column (one Front Genet paper one-column).
2. **Swap search capped.** A1 rule 6 now gives up on a stratum after 30
   eligible papers without the needed feature (the uncapped search would have
   walked all 115,057 Frontiers candidates looking for a one-column paper).
   Papers passed over this way are not returned to the pool.

The candidate lists, the seed and every other rule are unchanged; the draw is
re-run from the same cached listings.

### A2 (2026-11-20, during C1 smoke tests; no corpus paper had been run)

Two tools no longer match §4's description; each is run in the configuration
its maintainers provide for this hardware:

1. **Marker 2.2.0** sends its Surya OCR model to a vLLM server in Docker on
   NVIDIA cards, and its own GPU table starts at 16 GB; our card has 8 GB.
   Without a usable server it silently falls back to a CPU OCR path
   ("Indra"). Marker is therefore run with its documented **llama.cpp
   backend** (`SURYA_INFERENCE_BACKEND=llamacpp`), pointing
   `LLAMA_CPP_BINARY` at the same llama.cpp build Prajnya uses (b12035), with
   Surya's own GGUF weights (`datalab-to/surya-ocr-2.5-gguf`). Also
   `PYTHONUTF8=1`: without it Marker crashes on Windows' cp1252 codepage.
2. **MinerU 4.2.3** replaced its backends with **tiers** of one engine
   (layout pipeline + VLM). Its local default tier is `standard`
   (= engine effort `high`). MinerU is run through its engine API
   (`mineru.backend.analyze.doc_analyze`, effort `high`) by
   `benchmark/runners/run_mineru.py`, not through its document-library
   server, which carries telemetry (on by default) and a remote-parse option
   (mineru.net). One MinerU row; §4's "VLM backend" second row no longer
   exists in this version. `MINERU_TELEMETRY_DISABLED=1` is set regardless.
