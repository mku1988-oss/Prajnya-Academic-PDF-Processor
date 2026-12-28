# Prajnya

### Scientific PDF processing, with the evidence attached

![Status](https://img.shields.io/badge/Status-Active%20development-orange?style=for-the-badge) ![Version](https://img.shields.io/badge/Version-6.14.3-blue?style=for-the-badge) ![License](https://img.shields.io/badge/License-Apache%202.0-purple?style=for-the-badge) ![Python](https://img.shields.io/badge/Python-3.14-blue?style=for-the-badge)

<p align="center">
  <img src="assets/readme/prajnya_overview.png" alt="Prajnya: scientific PDFs into data you can check, offline on one 8 GB GPU. Figures and panel groups, tables rebuilt as grids, figure and table mentions linked to their objects, citations linked to references, metadata verified" width="100%">
</p>

**Prajnya turns a scientific paper into data you can check: every figure, table
and reference as its own object, linked to the sentences that rely on it.**

It follows a paper the way a scientist does, from a claim to the figure, table
or reference behind it. On 90 research articles it had never seen, in biology,
physics and chemistry ([how it was measured](#measured)):

- **It gets the evidence out whole.** 97% of the figures found under their
  printed number and kept in one piece, 90% cropped to their true outline, 92%
  of the tables found.
- **It keeps the trail from claim to evidence.** 86% of the figure mentions in
  the text found, and 87% of their links right; 98% of the references found\*.
- **It says where things come from.** The DOI right in all 90 papers and the
  author list right, in order, in 98%\*. The source of each value is recorded, and
  every repair to the PDF's own text is listed.
- **It runs on your own machine.** One 8 GB GPU, fully offline as shipped, so
  unpublished and licensed papers stay with you.

<sub>\* With the opt-in `online` level, which sends only a paper's DOI or title.</sub>

*prajñā* (Sanskrit): insight, wisdom. Built by a biologist, for researchers.

---

## Built for research articles

A general PDF converter turns pages into text. A research article is more than
its text: its claims point to figures, tables, equations and other papers, and
a reader checking a claim follows those pointers. Prajnya keeps them. From a
real paper:

> "These results indicated that hrpG and hrpX regulate the expression of
> Aac5_2166 (**Figure 8A**)."

In Prajnya's output, that "Figure 8A" leads straight to this, cut from the page
as one object with its caption:

<p align="center">
  <img src="contract/examples/frontiers_acidovorax_hrp/figures/PMC5880930/p10_fig1.png" alt="Figure 8 of Zhang et al. 2018 as Prajnya cropped it: panel A, relative mRNA level of Aac5_2166 in the wild type and two mutants; panel B, promoter activity" width="70%">
</p>
<p align="center"><em>Zhang et al., 2018, Frontiers in Microbiology, CC BY 4.0. Prajnya's own crop, unedited.</em></p>

| what the article has | what Prajnya gives you |
|---|---|
| numbered figures, often in panels | one object per figure under its printed label, panels grouped, cropped to the figure's outline, with its caption |
| "Fig. 3B", "Table 2" in the text | each mention linked to the figure or table it names |
| tables of results | the table rebuilt as a grid, next to its crop |
| equations | LaTeX, display equations set apart |
| citations such as "(Doi et al., 2005)" or "[12]" | linked to their entries in the reference list (`online` level), when that list can be read and matched; otherwise no link rather than a wrong one |
| title, authors, DOI, journal, year | checked against the page and, if you allow it, against Zotero or Crossref |
| unpublished or licensed papers | read on your machine; nothing leaves it in the shipped configuration |

**What you can do with it:**

- tables of results for a review or meta-analysis;
- a searchable literature database, with figures and tables as entries of
  their own;
- a citation network: who cites whom, and where in the text;
- an AI assistant that answers from your own papers and shows the figure,
  table or reference behind each claim;
- training or evaluation data for machine-learning models.

**For AI assistants, the source material decides.** They answer questions about
research only as well as what they are given. Retrieval-augmented generation
(RAG) finds the relevant passages, figures and tables in your library and hands
them to the model. A library that dropped the pointers can return a sentence,
but not the evidence behind it.

> **«In RAG, what goes in determines what comes out.»**

---

## Contents

[Built for research articles](#built-for-research-articles) · [What you get](#what-you-get) · [How it works](#how-it-works) · [Measured](#measured) · [Is it for you?](#is-prajnya-right-for-you) · [Install](#installation) · [Quick start](#quick-start) · [Prajnya Studio](#prajnya-studio) · [Manual](MANUAL.md) · [Citation](#citation) · [Licence](#licence)

---

## What you get

One JSON per document, plus a folder of figure and table crops. Here is what
Prajnya wrote for a real 12-page paper, unedited:
[`contract/examples/frontiers_acidovorax_hrp/`](contract/examples/frontiers_acidovorax_hrp/)
(Zhang et al., 2018, *Frontiers in Microbiology*, CC BY).

**Figures and tables are objects, under the label the paper prints.** Each has
a crop, its caption, its page and a stable ID; panels of one figure are grouped
under one label.

```jsonc
{ "figure_id": "p10_fig1", "printed_label": "FIGURE 8", "label_key": "figure 8",
  "page": 10, "image_path": "figures/PMC5880930/p10_fig1.png",
  "caption": "FIGURE 8 | Effects of hrpG and hrpX genes on the regulation of type 3 effectors…" }
```

Tables carry the same, plus the table rebuilt as an HTML grid, so their
numbers can be searched while the crop stays available to a multimodal model.

**Mentions are linked to those objects, offline.** This is the "Figure 8A" from
the sentence [above](#built-for-research-articles): where it stands, and which
object it means.

```jsonc
"mentions": { "figures": [
  { "page_number": 7, "content_offset": 1975, "text": "Figure 8A", "number": "8",
    "targets": ["p10_fig1"] } ], … }
```

Two western blots that look alike are told apart by the text that cites them.

**Citations are linked to the reference list** (the opt-in `online` level,
which sends only the paper's DOI or title, never its content). Numbered and
author–year styles are both read; one citation can name several entries:

```jsonc
"markers": [ { "page_number": 1, "content_offset": null, "kind": "author_year",
               "text": "Schaad et al., 1978, 2008", "numbers": [41, 40] } ],
"references": [ { "position": 40, "first_author": "Schaad", "year": 2008,
                  "doi": "10.1016/j.syapm.2008.09.003", … },
                { "position": 41, "first_author": "Schaad", "year": 1978,
                  "doi": "10.1099/00207713-28-4-621", … } ]
```

**Metadata is verified, not believed**: the title page, the text layer and an
authority (Crossref or your Zotero library) are reconciled, and the source of
each value is recorded.

**Every page says how it was read.** In this paper: the title page's text from
the text layer and its metadata by a vision model, four pages straight from the
text layer, the rest by a vision model, one of them repaired from its table's
own crop. Each page also marks its
running heads and page numbers, and gives its running text (`body`) without
them, ready to split into passages.

The full format is a published contract,
[`contract/prajnya_document.schema.json`](contract/prajnya_document.schema.json),
described field by field in the [manual](MANUAL.md#what-you-get).

---

## How it works

<p align="center">
  <img src="assets/readme/prajnya_pipeline.png" alt="Prajnya's pipeline: a CPU pre-pass classifies each page and finds its layout; plain-text pages are read from the text layer with no GPU, scans and dense layouts by a local vision model; the result is figures with panel groups, tables as grids and a citation map, in one JSON per paper, offline by default" width="80%">
</p>

On one GPU, time is the amount of model work, so Prajnya avoids model calls it
does not need. A CPU pass routes each page once: plain prose comes straight from
the PDF's text layer, figures and tables are cropped and read as objects, and
only scans and dense layouts are read by a vision model. One model sits on the
GPU at a time, so 8 GB is enough.

No model name appears in the code. Each job (`extraction`, `title_detection`,
`layout_detector`, …) is bound to a model in configuration, so swapping a
model, or giving one job to a cloud model, is a configuration change.

---

## Measured

Prajnya is benchmarked on research articles it has never seen, drawn at
random and scored blind against each publisher's own structured version of
the article (no hand labelling). The latest round: v6.14.0, whose
output this release leaves unchanged, on 90 papers from 17 journals, 44 in
biology, 23 in physics and 23 in chemistry, run before its release on the processing code released.

**Overall score: 0.86 out of 1** (95% range 0.83 to 0.88), the highest of the
five open-source tools measured. It is the plain mean of four groups. The rule
was set after the results were known; [BENCHMARK.md](BENCHMARK.md#overall-score)
shows it beside four other ways of counting.

| body text | figures | tables | formulas | title and abstract\* |
|---|---|---|---|---|
| 0.89 | 0.96 | 0.90 | 0.69 | 0.94 |

<sub>\* Not part of the 0.86. A parser for scientific papers should say which text
is the title and which is the abstract, so from the next round on they count as a
fifth group, and a tool that does not give them scores zero. Counted that way,
this round's overall score is **0.87**, again the highest of the five. This rule,
too, was set after the results were known, and it favours Prajnya:
[both scores, side by side](BENCHMARK.md#round-5-under-the-next-rounds-rule).</sub>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="benchmark/plots/r5_prajnya_by_field_dark.png">
  <img src="benchmark/plots/r5_prajnya_by_field_light.png" alt="Prajnya's mean scores on 90 unseen papers, in biology, physics and chemistry: figures found 0.97, figure crops right 0.90, table structure 0.91, display formulas 0.74, figure mentions found 0.86, title 0.97, DOI 1.00, year 0.99" width="100%">
</picture>

Every figure comes out as its own crop, cut to the figure's true outline. A
typical one, chosen by rule rather than by eye:

<p align="center">
<picture>
  <source media="(prefers-color-scheme: dark)" srcset="benchmark/plots/r5_prajnya_crop_dark.png">
  <img src="benchmark/plots/r5_prajnya_crop_light.png" alt="A PLOS Computational Biology page with Prajnya's crop of Figure 7 drawn over the figure's true box; IoU 0.96" width="60%">
</picture>
</p>

Compared with leading open-source tools, Prajnya is strongest at what it was
built for: finding and cropping figures, linking figure and table mentions to
their objects, and verified bibliographic metadata. Its body text is level with
the best, and its tables are close behind.

**Its main weakness is formulas**, both on their own line and inside the text. It
also trails on citation links: 12 of the 90 papers got none
([known issues](CHANGELOG.md#6140)). And it is slow: two of the other tools read
a page about seven times faster.

The benchmark, its protocol and every result are in
[**BENCHMARK.md**](BENCHMARK.md); the code to rerun it is in
[`benchmark/`](benchmark/).

---

## Is Prajnya right for you?

**Use it if** you need scientific PDFs turned into structured data you own, for
a RAG system, a literature database or your own scripts, and especially if the
documents cannot leave your machine. Unpublished, embargoed and licensed papers
often cannot be uploaded to a third party; in the shipped configuration no page,
title or citation leaves your machine.

**It does not (yet):**

- **chunk, embed or retrieve.** It is the ingestion layer; retrieval is the next
  layer's job (Shastrasaara, in development).
- **read anything but PDFs.** No DOCX, HTML or slides.
- **install in one click.** Local mode needs `llama-server` and about 13 GB of
  model weights. Cloud models are optional, per job.
- **race to be fastest.** About 7.5 s per page on an 8 GB laptop GPU, measured on
  the benchmark's 90 papers as one folder run; a single short paper or a scan
  takes longer per page. It would rather take longer than hand you a wrong table,
  caption or citation.

---

## Installation

**Requirements:** Windows 10/11 (the only platform tested: CI and every
published number run on Windows; Linux and macOS may work but are untested);
Python **3.14**; for local mode an
8 GB NVIDIA GPU, [llama.cpp](https://github.com/ggml-org/llama.cpp)'s
`llama-server`, and ~13 GB of model weights. In cloud mode no GPU is needed.

```bash
git clone https://github.com/mku1988-oss/Prajnya-Academic-PDF-Processor.git
cd Prajnya-Academic-PDF-Processor

conda create -n prajnya python=3.14
conda activate prajnya
pip install --require-hashes -r requirements.lock   # other systems: pip install -r requirements.txt
```

Then download the models ([`models/README.md`](models/README.md) lists each
file, its licence and where it goes), tell the launcher where `llama-server` is
(`PRAJNYA_LLAMA_SERVER=/path/to/llama-server` in `.env`), and check the install:

```bash
python run_llama_server.py --check
```

| model | job | licence |
|---|---|---|
| PP-DocLayoutV4 (ONNX) | layout detection, on the CPU | Apache-2.0 |
| GLM-OCR | page reading and tables | MIT / Apache-2.0 |
| olmOCR-2-7B | title pages, scanned fallback | Apache-2.0 |
| DeepSeek-OCR (the first version; profile id `deepseek-ocr-v2`) | figure second opinion | MIT |

> **A note on names.** **Prajnya** is this engine and **Prajnya Studio** its
> interface. **Shastrasaara** is the larger scientific RAG system it feeds; the
> project began under that name, which is why it remains in the source tree.

---

## Quick start

```bash
conda activate prajnya
python run_llama_server.py                                   # start the model server, leave it running

python -u run_prajnya.py --pdf "paper.pdf"                   # one paper, fully offline
python -u run_prajnya.py --pdf "paper.pdf" --citations online   # ...with its reference list and linked citations
python -u run_prajnya.py --pdf "C:/papers" --recursive --noninteractive   # a folder, unattended

python -u run_prajnya_studio.py                              # or the interface, in its own window
```

Start the server with `run_llama_server.py`, not by hand: it uses the right
paths and keeps one model on the GPU at a time. Results go to `run_outputs/`.
Every option is in the [manual](MANUAL.md#the-command-line).

---

## Prajnya Studio

The same engine in a desktop window: process a folder, read the results, follow
the links, fix metadata, choose models.

<p align="center">
  <img src="assets/readme/studio_results_figures.png" alt="Prajnya Studio, Results: Figure 8 of a paper with its crop, its caption, and the two sentences of the text that mention it" width="100%">
</p>
<p align="center"><em>Every figure with the sentences that mention it, one hop from the text.</em></p>

<p align="center">
  <img src="assets/readme/studio_results_tables.png" alt="Prajnya Studio, Results: a table's crop beside its rebuilt grid, and the sentence citing it" width="49%">
  <img src="assets/readme/studio_results_references.png" alt="Prajnya Studio, Results: the reference list, one entry opened to show the eight sentences that cite it" width="49%">
</p>
<p align="center"><em>Left: a table's crop beside its rebuilt grid. Right: the reference list, each entry with the sentences that cite it.</em></p>

<p align="center">
  <img src="assets/readme/studio_results_metadata.png" alt="Prajnya Studio, Results: verified metadata and link counts above the page text" width="49%">
  <img src="assets/readme/studio_library.png" alt="Prajnya Studio, Library / Batch: a folder of PDFs classified on the CPU before any model runs" width="49%">
</p>
<p align="center"><em>Left: verified metadata and link counts. Right: a folder classified on the CPU, before any model runs.</em></p>

<p align="center">
  <img src="assets/readme/studio_results_equations.png" alt="Prajnya Studio, Results: the Equations panel of a fluid-dynamics paper, each display equation drawn as maths with its page" width="100%">
</p>
<p align="center"><em>Every equation set on its own line, drawn as maths, with its page.</em></p>

Screens: Library / Batch, Results, Ledger, Review Queue, Chapter Map, Strategy
Lab, Settings, Help. What each does is in the [manual](MANUAL.md#prajnya-studio).

---

## Documentation

| | |
|---|---|
| [**MANUAL.md**](MANUAL.md) | how to use it: command line, Studio, local or cloud, books, metadata review, citation levels, the output format, configuration, troubleshooting |
| [**BENCHMARK.md**](BENCHMARK.md) | how it measures up, and how to rerun the benchmark |
| [`contract/`](contract/) | the output schema and real examples |
| [`CHANGELOG.md`](CHANGELOG.md) | what changed in each release |

---

## Citation

If you use Prajnya in your research, please cite:

```bibtex
@software{prajnya2026,
  title   = {Prajnya: A Scientific PDF Processing Engine},
  author  = {Manu Unni},
  year    = {2026},
  version = {6.14.3},
  url     = {https://github.com/mku1988-oss/Prajnya-Academic-PDF-Processor}
}
```

---

## Acknowledgments

Prajnya is built on these projects, all permissively licensed. Full
attributions are in [`NOTICE`](NOTICE).

- **Serving**: [llama.cpp](https://github.com/ggml-org/llama.cpp) · **Interface**: [NiceGUI](https://github.com/zauberzeug/nicegui)
- **PDF & imaging**: [pypdfium2 / PDFium](https://github.com/pypdfium2-team/pypdfium2) · [Pillow](https://github.com/python-pillow/Pillow) · [OpenCV](https://opencv.org/) · [NumPy](https://numpy.org/)
- **Layout**: [PP-DocLayoutV4](https://huggingface.co/PaddlePaddle/PP-DocLayoutV4_onnx) (Apache-2.0) via [onnxruntime](https://onnxruntime.ai/)
- **Reading**: [GLM-OCR](https://huggingface.co/zai-org) · [AllenAI olmOCR-2](https://huggingface.co/allenai/olmOCR-2-7B-1025) · [DeepSeek-OCR](https://huggingface.co/deepseek-ai)
- **Metadata**: [Crossref](https://www.crossref.org/) · [OpenAlex](https://openalex.org/) · [Zotero](https://www.zotero.org/) via [pyzotero](https://github.com/urschrei/pyzotero)

---

## Licence

[Apache-2.0](LICENSE). Third-party attributions in [`NOTICE`](NOTICE).

Prajnya ships only permissively licensed components (Apache-2.0, MIT, BSD).
PyMuPDF is AGPL-3.0, so it is not on the shipping path: the default PDF backend
is pypdfium2. PyMuPDF remains an optional backend that is not in
`requirements.txt` and is never required for a run to succeed.
