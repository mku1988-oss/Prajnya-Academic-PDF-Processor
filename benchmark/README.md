# The benchmark

This folder holds everything needed to check Prajnya's benchmark, run it again,
or score another PDF parser with it. The results are in
[BENCHMARK.md](../BENCHMARK.md).

**The idea.** For many open-access papers, PubMed Central holds both the PDF and
the publisher's own structured version of the article (JATS XML). The XML marks
the title, authors, paragraphs, figures, tables, formulas and references, and
which figure or reference each sentence points to. So it can serve as the
answer key, and nobody has to label a paper by hand:

```
paper's PDF ─► a parser ─► its output ─► adapter ─► common format ─┐
                                                                   ├─► scores
paper's XML ─────────────────────────► answer key ─► common format ┘
```

- [Score your own parser](#score-your-own-parser)
- [Use your own papers](#use-your-own-papers)
- [Run the published rounds again](#run-the-published-rounds-again)
- [What is in this folder](#what-is-in-this-folder)
- [What we keep public](#what-we-keep-public)

## Set up

Scoring needs Python 3.14 and no GPU. From the repository root:

```
python -m pip install -r requirements.txt -r benchmark/requirements.txt
```

All of it was run on Windows 11 only. `runners/run_tools.py`, which starts the
published tools, expects Windows; you do not need it to score your own parser.

## Score your own parser

These steps use the 10 `pilot` papers of the first round, the ones the scoring
code was built on. Get your adapter working on them before you touch the
`scored` papers.

**1. Download the papers and build the answer key.**

```
python benchmark/corpus_tools/fetch_corpus.py
python benchmark/ground_truth/jats_to_common.py
```

This fetches all 90 papers of the first round's list, because the key is built for
the whole list (about 480 MB). The PDFs and XML files go to `benchmark/corpus/cache/`, named by PMC version
(`PMC1234567.1.pdf`), and the keys to `benchmark/outputs/key/`.

**2. Run your parser** on those PDFs. Save its output for each paper under a run
name of your choice, here `mine`:

```
benchmark/outputs/runmine/myparser/PMC1234567.1.md
```

**3. Write an adapter,** `benchmark/adapters/myparser.py`. It turns one output
file into the common format. This one reads Markdown and gives body text and
formulas:

```python
from .common import empty_document, formulas_of_pieces, math_pieces


def convert(path, paper_id):
    """One Markdown file -> the common format."""
    text = path.read_text(encoding="utf-8")
    document = empty_document(paper_id, "myparser", "1.0", "offline")
    blocks = [block.strip() for block in text.split("\n\n") if block.strip()]
    # Headings are not body text, so they are left out.
    document["body_paragraphs"] = [b for b in blocks if not b.startswith("#")]
    document["formulas"] = formulas_of_pieces(math_pieces(text))
    return document
```

**4. Register it** in `benchmark/harness/run_scoring.py`, in five places:

| where | add |
|---|---|
| the `from adapters import ...` line | `myparser` |
| `TOOLS` | `"myparser"` |
| `paths` in `convert()` | `"myparser": folder / f"{version}.md",` |
| the last `return` of `convert()` | `"myparser": myparser,` |
| `SUPPORTED_FIELDS` | `"myparser": ["body_paragraphs"],` (`formulas` is added for every tool) |

**5. Score it.** `pdf_text_layer` is the PDF's plain text with no parser, a
useful floor to compare with:

```
python benchmark/harness/run_scoring.py --run mine --role pilot --tools pdf_text_layer,myparser --a11 --a14 --missing-as-zero
```

The means are printed and saved in `benchmark/outputs/runmine/scores/`, with one
line per paper in `per_paper_*.jsonl`. Sort that file by a measure to find your
worst papers. That is where we find most of what we fix.

### Giving it more than body text

| field | what it holds | helper in `adapters/common.py` |
|---|---|---|
| `metadata` | title, authors, DOI, year, journal | |
| `abstract` | the abstract, as one text | |
| `lone_top_heading` | the title, if your parser only gives it as a heading | `lone_top_heading` |
| `figures` | label, caption, crop boxes | `figure_entry`, `crop`, then `collapse_figures` |
| `tables` | label, caption, cells as HTML | `table_entry`, `cells_to_html` |
| `formulas` | LaTeX, `display` or `inline`, in reading order | `math_pieces`, `formulas_of_pieces` |
| `references` | title, year, DOI, first author, printed text | |
| `citation_links`, `figure_links`, `table_links` | where in the text a mention is, and what it points to | |

- **`None` and `[]` are different.** `None` means the parser does not produce the
  field, and it is not scored on it. `[]` means it does, and found nothing.
- **The title and the abstract are the exception.** In the overall score, a parser that
  does not give them scores zero for them (amendment A24).
- **A paper with no output file counts as empty,** against the parser. List in
  `SUPPORTED_FIELDS` every field your adapter fills, so that this works.
- **Leave captions, running heads, tables and the reference list out of
  `body_paragraphs`** if your parser marks them as such.
- **Figure crops** also need each figure's true position on its page. This step
  downloads the publisher's figure images and finds them on the page:
  `python benchmark/ground_truth/locate_key_figures.py --manifest MANIFEST.tsv --role pilot`.
  It can take a minute or more per paper. Without it, everything but the crops is
  still scored.

Every field and measure is defined in [PROTOCOL.md](PROTOCOL.md) (sections 3, 5
and 6, and the amendments). The adapters already here are working examples.

## Use your own papers

Make a tab-separated file in `benchmark/corpus/`, for example `MANIFEST_MINE.tsv`,
with these columns. Any paper with a PDF and full-text XML in the PMC Open Access
subset will do:

| column | example |
|---|---|
| `role` | `scored` |
| `stratum` | a group you want to compare, such as a publisher or a field |
| `pmcid` | `PMC1234567` |
| `version` | `PMC1234567.1` |

Then give its name to each script: `--manifest MANIFEST_MINE.tsv`
(`jats_to_common.py` takes it without the flag).

**What keeps the result fair:**

- Draw the papers at random with a fixed seed, before running anything.
  `corpus_tools/build_manifest_s3.py` is how the latest set was drawn.
- Do not use a paper you have developed on. Once you fix something because of a
  paper, that paper can no longer test the fix.
- Mix publishers. A parser can do very well on one and badly on another.
- Do not compare means from different sets of papers. To compare two versions of
  a parser, run both on the same papers.

## Run the published rounds again

You need each tool installed as in [tools.lock.md](tools.lock.md), and a GPU. The
commands for each round are in BENCHMARK.md:

| round | commands | papers |
|---|---|---|
| 5 | [Reproducing round 5](../BENCHMARK.md#reproducing-round-5) | `MANIFEST_S3.tsv` |
| 4 | [Reproducing round 4](../BENCHMARK.md#reproducing-round-4) | `MANIFEST_S2.tsv` |
| 3 | [Reproducing round 3](../BENCHMARK.md#reproducing-round-3) | `MANIFEST_A14.tsv` |
| 2 | [Reproducing round 2](../BENCHMARK.md#reproducing-round-2) | `MANIFEST_A11.tsv` |
| 1 | [Reproducing](../BENCHMARK.md#reproducing) (also the general set-up) | `MANIFEST.tsv` |

## What is in this folder

| path | what it holds |
|---|---|
| [`PROTOCOL.md`](PROTOCOL.md) | the rules: answer key, text clean-up, every measure, and every later change (the amendments, A1 onwards) |
| [`tools.lock.md`](tools.lock.md) | each tool's version, licence and settings |
| `corpus/` | the paper lists (`MANIFEST*.tsv`) and how each was drawn (`DRAW_REPORT*.json`) |
| `corpus_tools/` | drawing the papers and downloading them |
| `ground_truth/` | building the answer key, and finding each figure's true position |
| `runners/` | running the tools and logging time and memory |
| `adapters/` | one converter per tool, to the common format |
| `harness/` | the scoring, the result tables and the plots |
| [`results/`](results/) | result tables, and each tool's worst failures |
| `plots/` | the figures shown in BENCHMARK.md |
| `corpus/cache/`, `outputs/` | made when you run it, not in the repository |

## What we keep public

- **Every published round stays in [BENCHMARK.md](../BENCHMARK.md)**, including the
  measures where Prajnya is behind.
- **Rule changes are written down as amendments** in PROTOCOL.md, with the reason,
  and say so when they were made after scores had been seen.
- **Failures are picked by a rule, not by hand:** for every tool and measure, the
  worst paper and its worst item, since round 3
  ([the latest](results/A14_failures_s3r1.md)).
- **Not in the repository:** the papers, the tools' raw outputs and the per-paper
  scores. The scripts above make them again.
- **Not reported:** 40 papers marked `seen` in `MANIFEST.tsv`, an earlier draw that
  was used during development.

Prajnya's authors run this benchmark. If a tool's setting looks wrong, or you find
an error in the key or the scoring, please open an issue. A correction leads to a
new run.
