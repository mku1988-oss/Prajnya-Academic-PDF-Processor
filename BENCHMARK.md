# Prajnya benchmark

How Prajnya and four other open-source tools turn scientific PDFs into
structured data, measured on research articles whose correct answer is
published by the publisher. Nobody labelled anything by hand.

There have been five rounds, each on its own set of papers drawn blind, after
the protocol and the scoring code were fixed. They are reported separately
and never pooled. **Scores of different rounds cannot be compared**, because
the papers differ; the one exception, made on the same papers, is
[Prajnya over time](#prajnya-over-time-judged-fairly).

| round | Prajnya | papers | fields | new measures |
|---|---|---|---|---|
| [Round 5](#round-5-v6140-2026-12-27) | v6.14.0 | 90 | biology, physics, chemistry (17 journals) | one overall score per tool |
| [Round 4](#round-4-v6130-2026-12-14) | v6.13.0 | 90 | life sciences (5 publishers, 11 journals) | (round 3's measures) |
| [Round 3](#round-3-v6120-2026-12-04) | v6.12.0 | 40 | biology, physics, chemistry (17 journals) | body-text cleanliness, citation stages, failure examples, batch timing |
| [Round 2](#round-2-v690-2026-11-23) | v6.9.0 | 40 | biology, physics, chemistry | figure crops, formulas |
| [Round 1](#round-1-v670-2026-11-20) | v6.7.0 | 40 | biology | (first round) |

## Round 5: v6.14.0, 2026-12-27

### At a glance

One overall score per tool: the mean of four equal groups that every tool
produces (body text, figures, tables, formulas). [How it is made, and what
happens when it is counted differently](#overall-score).

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="benchmark/plots/r5_compare_overall_dark.png">
  <img src="benchmark/plots/r5_compare_overall_light.png" alt="Round 5 overall score with its 95% range: Prajnya 0.86, MinerU 0.83, Marker 0.81, Docling 0.71, GROBID 0.62, and the four group scores behind each" width="100%">
</picture>

In the plots below, each dot is a tool's mean score over the papers that have
the item (0 to 1, higher is better); the line through it is the 95% range of
that mean, resampling the papers. Each tool is shown at its best setting for
each measure; every setting is in the [full tables](#full-tables).

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="benchmark/plots/r5_compare_figures_tables_formulas_dark.png">
  <img src="benchmark/plots/r5_compare_figures_tables_formulas_light.png" alt="Round 5 dot plots, five tools, six measures: figures found, figure crops right, tables found, table structure and content, display formulas, inline formulas" width="100%">
</picture>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="benchmark/plots/r5_compare_text_references_links_dark.png">
  <img src="benchmark/plots/r5_compare_text_references_links_light.png" alt="Round 5 dot plots, five tools, six measures: body text similarity, reference titles, citation link precision and recall, figure and table mentions found" width="100%">
</picture>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="benchmark/plots/r5_compare_metadata_dark.png">
  <img src="benchmark/plots/r5_compare_metadata_light.png" alt="Round 5 dot plots of bibliographic metadata for the two tools that extract it: title, authors, author order, DOI, year, journal" width="100%">
</picture>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="benchmark/plots/r5_compare_speed_dark.png">
  <img src="benchmark/plots/r5_compare_speed_light.png" alt="Round 5 bar chart of seconds per page: Prajnya 7.5, GROBID 0.3 before its online lookup and 9.4 with it, Docling 1.1, Marker 3.7, MinerU 1.1" width="100%">
</picture>

**A figure crop, on a real page,** chosen by the same rule as in the earlier
rounds (the figure whose Prajnya crop is closest to Prajnya's median crop,
among those every cropping tool cropped):

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="benchmark/plots/r5_compare_crops_dark.png">
  <img src="benchmark/plots/r5_compare_crops_light.png" alt="One PLOS Computational Biology page shown four times, with the true figure box and the crop of Prajnya, Docling, Marker and MinerU" width="100%">
</picture>

### Overall score

| | **overall** | 95% range | body text | figures | tables | formulas |
|---|---|---|---|---|---|---|
| Prajnya | **0.857** | 0.83–0.88 | 0.886 | 0.956 | 0.900 | 0.688 |
| MinerU | **0.829** | 0.80–0.85 | 0.841 | 0.823 | 0.868 | 0.783 |
| Marker | **0.805** | 0.78–0.83 | 0.845 | 0.688 | 0.932 | 0.756 |
| Docling | **0.711** | 0.68–0.74 | 0.846 | 0.901 | 0.730 | 0.365 |
| GROBID | **0.620** | 0.58–0.65 | 0.831 | 0.870 | 0.605 | 0.176 |

**The rule.** Only groups every tool produces count. Within a group, the score
is the mean of every 0-to-1 measure in the [full tables](#full-tables) that all
five tools produce; the shares of captions and table text left in the body count
as 1 minus the share. The overall score is the plain mean of the four groups.
Something a paper has and a tool did not deliver counts as zero. Time is not
part of the score.

**This rule was made after the round's scores had been seen** (amendment A23).
It therefore leaves nothing to pick by hand, and the same papers are also
counted by four other rules:


| rule | Prajnya | GROBID | Docling | Marker | MinerU |
|---|---|---|---|---|---|
| the overall score | 0.857 | 0.620 | 0.711 | 0.805 | 0.829 |
| percentile among the tools, paper by paper | 0.639 | 0.331 | 0.433 | 0.526 | 0.570 |
| one main measure per group | 0.868 | 0.658 | 0.750 | 0.781 | 0.815 |
| figure crops counted too | 0.855 | 0.577 | 0.709 | 0.802 | 0.802 |
| what was not delivered left out, not zero | 0.863 | 0.643 | 0.735 | 0.808 | 0.839 |

Prajnya has the highest value under each rule, and in 99.0% of 2,000
resamplings of the papers. Second and third place are closer: MinerU and Marker
are level when figure crops are counted. A **percentile** is the share of
the other tools a tool is ahead of on a paper, averaged over papers (0.5 = the
middle of the field). It says how often a tool is ahead, not by how much or how
good its output is, and it changes when a tool is added, so it is a check here
and not the score.

**An average hides what matters for one job.** Prajnya is not first in tables
or formulas; for either alone, read that column and not the overall score.

#### Round 5 under the next round's rule

This benchmark judges the parsing of scientific PDFs, so a parser should say
which text is the title and which is the abstract. From the next round on, the
overall score has a fifth group, the mean of the title (exact) and the abstract
(similarity). A tool that does not give one scores zero for it (amendment A24).
The same 90 papers, counted that way:

| | **overall, new rule** | overall, this round's rule | title | abstract | title and abstract |
|---|---|---|---|---|---|
| Prajnya | **0.874** | 0.857 | 0.944 | 0.937 | 0.941 |
| MinerU | **0.753** | 0.829 | 0.900 | 0 | 0.450 |
| Marker | **0.719** | 0.805 | 0.744 | 0 | 0.372 |
| GROBID | **0.666** | 0.620 | 0.922 | 0.780 | 0.851 |
| Docling | **0.569** | 0.711 | 0 | 0 | 0 |

- **This rule, too, was made after the round's scores had been seen, and it
  favours Prajnya.** The four-group score above therefore stays the round's
  score, and later rounds print both.
- **Docling, Marker and MinerU do read the title and the abstract.** None gives
  them as fields. The abstract comes out as ordinary body text, so nothing marks
  it. A title counts when it is the paper's only heading at the tool's highest
  level: so in 69 papers for Marker and 89 for MinerU, of which 67 and 81 match
  exactly. Docling gives the title the same level as every other heading.
- **They already lose some body-text similarity for it,** because the key keeps
  the abstract out of the body.
- Papers without an abstract count as zero here (3 for Prajnya, 7 for GROBID).
  Prajnya and GROBID are taken with their online lookup, as in the overall score.
- `harness/overall.py` prints both scores (since v6.14.3).

**The title page, references and links** are produced by two tools only (MinerU
lists references, but not the rest), so they are scored apart, by the same
rule, both tools with their online lookup:


| | **overall** | 95% range | title page | references | citation links | figure and table mentions |
|---|---|---|---|---|---|---|
| Prajnya | **0.883** | 0.86–0.91 | 0.972 | 0.967 | 0.744 | 0.848 |
| GROBID | **0.840** | 0.82–0.86 | 0.919 | 0.936 | 0.829 | 0.675 |

### Correction of 28 December 2026: tables printed in two parts

Two of the round's 74 tables are printed in two parts under one label. The answer
key held only the first part, so a tool that read both was marked down. The key
now holds both, and the round was scored again from the stored outputs; no tool
was run again (amendment A25). **Every number of round 5 on this page is the
corrected one.** The order of the tools is the same. What changed:

| | overall, first published | overall, corrected | table content, first published | table content, corrected |
|---|---|---|---|---|
| Prajnya | 0.856 | 0.857 | 0.893 | 0.906 |
| MinerU | 0.827 | 0.829 | 0.905 | 0.914 |
| Marker | 0.805 | 0.805 | 0.923 | 0.923 |
| Docling | 0.713 | 0.711 | 0.892 | 0.875 |
| GROBID | 0.619 | 0.620 | 0.647 | 0.654 |

- **Docling loses a little by it.** In one of the two papers it gives the second
  part as a separate table without a label, and only a table found under its
  printed label is scored.
- Rounds 1 to 4 have no such table in their answer keys, and are unchanged.
- The mistake was found while answering a reader's comment on incomplete tables
  in publisher XML. No cut-off cells were found in the XML of the other tables.

**Known and not corrected in this round: a subscript adds a space.** The text
clean-up turns `CO<sub>2</sub>` into "CO 2", so some correct readings count as
slightly wrong. Without it, exact titles would be 0.933 for MinerU (0.900 now),
0.956 for Prajnya (0.944) and 0.933 for GROBID (0.922), and body text similarity
0.002 higher for Marker and MinerU. MinerU loses the most by it. The order of the
tools would not change. It is fixed from the next round on (amendment A26).

### What is new in this round

- **Physics and chemistry are back.** 90 new papers, about two biology papers
  to one physics and one chemistry, as in rounds 2 and 3. None was used before, and
  none is used to develop Prajnya. **The scores cannot be compared with
  the earlier rounds':** the papers are different.
- **Prajnya's body text is read from the field meant for it,** each page's
  `body` (amendments A20 and A21, written before this round). Earlier rounds
  scored the full page text with the marked parts taken out, which misses
  corrections made in `body` alone. v6.14.0 also keeps more out of `body`: the
  title block, the abstract, back matter and more of the legends.
- **GROBID runs once, with its online lookup.** Its time is split into reading
  and waiting for Crossref from its own request logs. What it would have given for
  metadata and references without the lookup is not measured.
- **One overall score per tool** (above).
- **The newest release of every tool** on 27 December 2026.

### Method

The answer key, the text clean-up and every measure are as in
[round 3](#method-2). The full protocol is
[`benchmark/PROTOCOL.md`](benchmark/PROTOCOL.md), amendments A20 to A26.

**Corpus.**

| | |
|---|---|
| Papers | 90 research articles, published 2018–2025, CC BY, from the PMC Open Access subset |
| Fields | biology 44 (biochemistry, biophysics, developmental and computational biology, 11 each), physics 23, chemistry 23 |
| Journals | eLife 16, Communications Biology 9, PNAS 7, Communications Physics 7, Light: Science & Applications 7, Chemical Science 7, Science Advances 6, Nature Communications 6, PLOS Computational Biology 4, Communications Chemistry 4, Nucleic Acids Research 3, JACS Au 3, ACS Central Science 3, PLOS Biology 2, PLOS Genetics 2, Scientific Reports 2, Frontiers in Chemistry 2 |
| Selection | at random within each field and journal, with a fixed seed (`20261227`), drawn before any tool was run; every paper of the earlier rounds and of Prajnya's development is excluded |
| Size | 1,285 pages; 551 figures; 74 tables (in 31 papers); 267 display formulas (in 44 papers) and 1,376 inline (in 38); 5,238 references |

**Tools.** Prajnya v6.14.0 (commit `2a612e8`, output contract 1.13) at citation
level `local`, plus the `online` row; GROBID 0.9.1 with its Crossref lookup;
Docling 2.159.2 with its formula reader on (not its default); Marker 2.2.1;
MinerU 4.5.5. Settings are in
[`benchmark/tools.lock.md`](benchmark/tools.lock.md). Every tool ran in its own
batch mode, timed from the first launch to the last output; GROBID was sent one
paper at a time.

### What happened during the round

- **Two power cuts while GROBID was running** (27 December, about 09:38 and
  10:41) took the network away. GROBID's own logs show that 25 of its papers lost
  some or all of their Crossref lookups. Those 25 were run again with the
  network back, before anything was scored, and the new outputs and times
  replace the first ones. No other tool was running.
- **Prajnya linked no citation in 12 papers.** In each, the reference list in the
  PDF could not be read, or did not match Crossref's, and it then gives no links
  at all. All 12 count as zero. It is a fault of the released version, listed
  in the [changelog](CHANGELOG.md#6140).
- **Marker nearly filled the computer's memory** (31.3 of 31.7 GB) with its own
  default of eight papers at once.
- No tool failed a paper.

### Full tables

The number after each measure is the papers behind the mean (those that
have the item). `n/s`: the tool does not produce it.

#### Metadata

| | Prajnya local | Prajnya online | GROBID consol. |
|---|---|---|---|
| title exact (90) | 0.967 | 0.944 | 0.922 |
| authors found (surname F1) (90) | 0.971 | 0.998 | 0.995 |
| author list exact, in order (90) | 0.867 | 0.978 | 0.944 |
| DOI (90) | 0.900 | 1.000 | 0.867 |
| year (90) | 0.944 | 0.989 | 0.956 |
| journal (90) | 0.878 | 0.922 | 0.833 |

#### Body text

| | text layer | Prajnya local | Prajnya online | GROBID consol. | Docling formulas | Marker | MinerU |
|---|---|---|---|---|---|---|---|
| paragraphs found (coverage) (90) | 0.815 | 0.871 | 0.871 | 0.862 | 0.891 | 0.873 | 0.849 |
| text similarity (90) | 0.527 | 0.889 | 0.889 | 0.886 | 0.628 | 0.792 | 0.791 |
| reading order (Kendall τ) (90) | 0.996 | 0.996 | 0.996 | 0.997 | 0.997 | 0.997 | 0.996 |
| paragraphs intact (90) | 0.765 | 0.739 | 0.739 | 0.742 | 0.712 | 0.607 | 0.579 |
| running heads and page numbers in the body, per 10 pages (lower is better) (90) | 20.357 | 0.392 | 0.392 | 1.241 | 0.365 | 0.276 | 0.338 |
| captions in the body (lower is better) (87) | 0.985 | 0.074 | 0.074 | 0.120 | 0.036 | 0.077 | 0.048 |
| table text in the body (lower is better) (31) | 0.991 | 0.105 | 0.105 | 0.380 | 0.113 | 0.124 | 0.124 |

#### Body text, by page layout

Reading order (Kendall τ) hardly separates the tools, because it only orders the
paragraphs that were found. In a two-column paper a parser can also mix two
columns inside a sentence. So the publisher's sentences of at least 14 words were
looked up one by one: 10,968 in the 64 two-column papers and 6,361 in the 26
one-column papers. In percent (added on 28 December 2026, amendment A25):

| | not found, two-column | not found, one-column | split by other text, two-column | split by other text, one-column | neighbours kept, two-column | neighbours kept, one-column |
|---|---|---|---|---|---|---|
| Prajnya | 5.9 | 1.7 | 0.35 | 0.14 | 99.6 | 99.6 |
| GROBID | 6.0 | 3.9 | 0.21 | 0.25 | 99.6 | 99.6 |
| Docling | 4.0 | 1.6 | 0.15 | 0.38 | 99.6 | 99.6 |
| Marker | 6.0 | 2.0 | 0.16 | 0.35 | 99.6 | 99.6 |
| MinerU | 7.9 | 2.7 | 0.30 | 0.44 | 99.6 | 99.7 |

*Split by other text*: the sentence is not there whole, but both its halves are,
apart. *Neighbours kept*: two sentences that follow each other, both found, with
no other found sentence between them.

- **Mixed columns are rare in all five tools.** Prajnya has the most split
  sentences in two-column papers, and the fewest in one-column papers.
- **All five miss more sentences in two-column papers.** The two sets come from
  different journals, so this need not be the layout.

| | | Prajnya | GROBID | Docling | Marker | MinerU |
|---|---|---|---|---|---|---|
| text similarity | two-column | 0.906 | 0.888 | 0.644 | 0.808 | 0.805 |
| text similarity | one-column | 0.846 | 0.882 | 0.587 | 0.751 | 0.756 |
| paragraphs found | two-column | 0.844 | 0.844 | 0.876 | 0.857 | 0.820 |
| paragraphs found | one-column | 0.937 | 0.905 | 0.928 | 0.912 | 0.922 |
| paragraphs intact | two-column | 0.717 | 0.722 | 0.686 | 0.561 | 0.519 |
| paragraphs intact | one-column | 0.791 | 0.792 | 0.775 | 0.723 | 0.728 |
| reading order (Kendall τ) | two-column | 0.995 | 0.996 | 0.995 | 0.995 | 0.995 |
| reading order (Kendall τ) | one-column | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |

#### Figures

| | Prajnya local | Prajnya online | GROBID consol. | Docling formulas | Marker | MinerU |
|---|---|---|---|---|---|---|
| found under its printed label (87) | 0.965 | 0.965 | 0.886 | 0.907 | 0.642 | 0.745 |
| found by label or by caption (87) | 0.965 | 0.965 | 0.911 | 0.907 | 0.642 | 0.908 |
| kept in one piece (87) | 0.965 | 0.965 | 0.818 | 0.907 | 0.642 | 0.745 |
| caption similarity (87) | 0.936 | 0.936 | 0.874 | 0.881 | 0.879 | 0.904 |
| crop right (IoU ≥ 0.8) (87) | 0.898 | 0.898 | n/s | 0.859 | 0.616 | 0.288 |
| crop IoU (87) | 0.887 | 0.887 | n/s | 0.852 | 0.597 | 0.383 |

#### Tables

| | Prajnya local | Prajnya online | GROBID consol. | Docling formulas | Marker | MinerU |
|---|---|---|---|---|---|---|
| found under its printed label (31) | 0.918 | 0.918 | 0.712 | 0.704 | 0.925 | 0.876 |
| TEDS (cells and structure) (31) | 0.906 | 0.906 | 0.654 | 0.875 | 0.923 | 0.914 |
| TEDS-S (structure only) (31) | 0.935 | 0.935 | 0.714 | 0.898 | 0.947 | 0.933 |

#### Formulas

| | Prajnya local | Prajnya online | GROBID consol. | Docling formulas | Marker | MinerU |
|---|---|---|---|---|---|---|
| display formulas (44) | 0.741 | 0.741 | 0.332 | 0.730 | 0.766 | 0.871 |
| inline formulas (38) | 0.636 | 0.636 | 0.019 | 0.001 | 0.745 | 0.695 |

#### References

| | Prajnya online | GROBID consol. | MinerU |
|---|---|---|---|
| entries found (90) | 0.980 | 0.942 | 0.965 |
| precision (90) | 0.960 | 0.930 | 0.990 |
| title right (81) | 0.973 | 0.952 | n/s |
| year right (82) | 0.998 | 0.995 | n/s |
| DOI right (90) | 0.903 | 0.835 | n/s |
| first author right (90) | 0.986 | 0.986 | n/s |

#### In-text links

| | Prajnya local | Prajnya online | GROBID consol. |
|---|---|---|---|
| citations: precision (90) | n/s | 0.847 | 0.881 |
| citations: recall (90) | n/s | 0.754 | 0.778 |
| figure mentions: precision (86) | 0.866 | 0.866 | 0.695 |
| figure mentions: recall (87) | 0.861 | 0.861 | 0.754 |
| table mentions: precision (29) | 0.853 | 0.853 | 0.744 |
| table mentions: recall (30) | 0.821 | 0.821 | 0.617 |
| citation markers found (90) | n/s | 0.764 | 0.890 |
| citations resolved to the right reference (90) | n/s | 0.922 | 0.837 |

#### By field

| | field | Prajnya | GROBID | Docling | Marker | MinerU |
|---|---|---|---|---|---|---|
| figures found | biology (44) | 0.984 | 0.890 | 0.903 | 0.682 | 0.737 |
| figures found | physics (23) | 0.962 | 0.875 | 0.917 | 0.621 | 0.768 |
| figures found | chemistry (23) | 0.929 | 0.888 | 0.905 | 0.577 | 0.737 |
| crop right | biology (44) | 0.936 | n/s | 0.898 | 0.682 | 0.276 |
| crop right | physics (23) | 0.888 | n/s | 0.820 | 0.575 | 0.246 |
| crop right | chemistry (23) | 0.826 | n/s | 0.817 | 0.519 | 0.361 |
| table TEDS | biology (44) | 0.888 | 0.566 | 0.878 | 0.906 | 0.869 |
| table TEDS | physics (23) | 0.929 | 0.841 | 0.941 | 0.951 | 0.958 |
| table TEDS | chemistry (23) | 0.929 | 0.719 | 0.843 | 0.943 | 0.971 |
| display formulas | biology (44) | 0.839 | 0.446 | 0.642 | 0.712 | 0.904 |
| display formulas | physics (23) | 0.714 | 0.294 | 0.765 | 0.807 | 0.877 |
| display formulas | chemistry (23) | 0.661 | 0.258 | 0.769 | 0.740 | 0.804 |
| inline formulas | biology (44) | 0.454 | 0.051 | 0.004 | 0.601 | 0.727 |
| inline formulas | physics (23) | 0.687 | 0.007 | 0.000 | 0.826 | 0.676 |
| inline formulas | chemistry (23) | 0.839 | 0.001 | 0.000 | 0.679 | 0.716 |
| body text similarity | biology (44) | 0.880 | 0.889 | 0.628 | 0.790 | 0.795 |
| body text similarity | physics (23) | 0.868 | 0.837 | 0.613 | 0.760 | 0.757 |
| body text similarity | chemistry (23) | 0.926 | 0.929 | 0.641 | 0.827 | 0.816 |
| reference title right | biology (44) | 0.987 | 0.970 | n/s | n/s | n/s |
| reference title right | physics (23) | 0.975 | 0.974 | n/s | n/s | n/s |
| reference title right | chemistry (23) | 0.946 | 0.895 | n/s | n/s | n/s |
| citations: precision | biology (44) | 0.900 | 0.932 | n/s | n/s | n/s |
| citations: precision | physics (23) | 0.758 | 0.844 | n/s | n/s | n/s |
| citations: precision | chemistry (23) | 0.816 | 0.819 | n/s | n/s | n/s |
| citations: recall | biology (44) | 0.855 | 0.826 | n/s | n/s | n/s |
| citations: recall | physics (23) | 0.652 | 0.698 | n/s | n/s | n/s |
| citations: recall | chemistry (23) | 0.663 | 0.765 | n/s | n/s | n/s |
| figure mentions: recall | biology (44) | 0.946 | 0.789 | n/s | n/s | n/s |
| figure mentions: recall | physics (23) | 0.764 | 0.652 | n/s | n/s | n/s |
| figure mentions: recall | chemistry (23) | 0.786 | 0.795 | n/s | n/s | n/s |
| tables found | biology (44) | 0.898 | 0.587 | 0.694 | 0.898 | 0.824 |
| tables found | physics (23) | 0.833 | 1.000 | 0.833 | 0.833 | 1.000 |
| tables found | chemistry (23) | 0.980 | 0.850 | 0.683 | 1.000 | 0.933 |

#### Cost (reported, not ranked)


| | seconds per page | whole corpus | peak GPU memory | runs on |
|---|---|---|---|---|
| GROBID consolidated | 9.41 | 201.5 min | none | CPU + Crossref |
| Docling, formulas on | 1.11 | 23.8 min | 3.9 GB | GPU |
| MinerU | 1.08 | 23.1 min | 7.3 GB | GPU |
| Marker | 3.73 | 79.9 min | 3.1 GB | GPU (llama.cpp) |
| Prajnya local | 7.47 | 159.9 min | 7.6 GB | GPU (llama.cpp) |

Times run from the tool's first launch to its last output over the whole
corpus, so model loading is counted once. **GROBID spent about 6 of its 202
minutes reading** (0.3 s per page) and 195 waiting for Crossref, which answers
anonymous users one request at a time; GROBID can also take several papers at
once, which was not used. Prajnya `online` adds its Crossref and OpenAlex lookups to
the `local` reading: 495 s for the 90 papers, about 0.4 s per page; no page is
read again.

### Failure examples

For every measure and tool, the worst paper and its worst item, chosen by
rule: [`benchmark/results/A14_failures_s3r1.md`](benchmark/results/A14_failures_s3r1.md).

### Strengths and weaknesses

- **Prajnya** has the highest overall score. It finds the most figures, keeps
  them in one piece and crops them most accurately; its body text is as close
  to the published text as GROBID's; it links figure and table mentions most
  completely; and at `online` it has the highest scores for authors, DOI, year,
  journal and references found. **Its weak points are formulas**, where MinerU and
  Marker score higher, **citation links**, missing altogether in 12 papers,
  and **time**: it is the slowest at reading and uses the most GPU memory. Its
  table scores are slightly below Marker's; the 95% ranges of the two overlap.
- **GROBID** gives body text as close to the published text as Prajnya's, and
  the most complete and precise citation links, on CPU and in a fraction of the
  time before its lookup. It leaves the most running heads and table text in the
  body, does not crop figures, and reads tables and formulas less well.
- **Docling** finds the most body paragraphs and leaves the fewest captions in
  the body, at about 1 s per page. It is second in
  figures found and in crops. It often reads a table but not the "Table 1" printed above it; such a table
  does not count as found. It gives almost no inline formulas.
- **Marker** has the highest table and inline formula scores and leaves the
  fewest running heads. It finds the fewest figures under their labels.
- **MinerU** reads display formulas best and is the fastest tool that uses the
  GPU, just ahead of Docling. Its crops are the least accurate: it often cuts a
  figure into its panels.

### Scope

- **One machine, 90 papers**, born-digital research articles in biology, physics
  and chemistry. Nothing here speaks for scanned documents, books or other
  hardware.
- **Small samples in places.** 31 papers are scored on tables, only 3 of them in
  physics; 44 on display and 38 on inline formulas. One paper moves such a
  mean a lot.
- **In physics every tool finds only about two thirds of the paragraphs.** It
  hits all five alike.
- **Tables without a number are not scored**, nor are tables in an appendix.
- **Not scored:** table and formula crops, image quality, downstream use such
  as search or question answering.
- **Prajnya's authors ran this benchmark.** The fixed protocol, the blind
  draw and the published code are there so that anyone can check it. The
  other tools' maintainers are welcome to correct any setting; a correction
  leads to a new run.

### Reproducing round 5

From the repository root, set up as in [Reproducing](#reproducing):

```
python benchmark/corpus_tools/fetch_corpus.py --manifest MANIFEST_S3.tsv
python benchmark/ground_truth/jats_to_common.py MANIFEST_S3.tsv
python benchmark/ground_truth/locate_key_figures.py --manifest MANIFEST_S3.tsv --role scored
python benchmark/runners/run_tools.py --batch --run s3r1 --manifest MANIFEST_S3.tsv --roles scored --tools prajnya,grobid_consolidated,mineru,marker,docling_formula,prajnya_online
python benchmark/harness/run_scoring.py --run s3r1 --manifest MANIFEST_S3.tsv --role scored --a11 --a14 --missing-as-zero
python benchmark/harness/a14_failures.py --run s3r1 --manifest MANIFEST_S3.tsv --role scored
python benchmark/harness/a11_report.py --round 5
python benchmark/harness/overall.py --round 5
python benchmark/harness/by_layout.py --round 5
python benchmark/harness/plots.py --round 5
```

GROBID's request logs, for the time split, are switched on as described in
[`benchmark/tools.lock.md`](benchmark/tools.lock.md).

## Round 4: v6.13.0, 2026-12-14

### At a glance

Each dot is a tool's mean score over the papers that have the item (0 to 1,
higher is better); the line through it is the 95% range of that mean,
resampling the papers. Each tool is shown at its best setting for each
measure; every setting is in the [full tables](#full-tables-1).

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="benchmark/plots/r4_compare_figures_tables_formulas_dark.png">
  <img src="benchmark/plots/r4_compare_figures_tables_formulas_light.png" alt="Round 4 dot plots, five tools, six measures: figures found, figure crops right, tables found, table structure and content, display formulas, inline formulas" width="100%">
</picture>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="benchmark/plots/r4_compare_text_references_links_dark.png">
  <img src="benchmark/plots/r4_compare_text_references_links_light.png" alt="Round 4 dot plots, five tools, six measures: body text similarity, reference titles, citation link precision and recall, figure and table mentions found" width="100%">
</picture>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="benchmark/plots/r4_compare_metadata_dark.png">
  <img src="benchmark/plots/r4_compare_metadata_light.png" alt="Round 4 dot plots of bibliographic metadata for the two tools that extract it: title, authors, author order, DOI, year, journal" width="100%">
</picture>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="benchmark/plots/r4_compare_speed_dark.png">
  <img src="benchmark/plots/r4_compare_speed_light.png" alt="Round 4 bar chart of seconds per page for each tool and setting, each in its own batch mode" width="100%">
</picture>

**A figure crop, on a real page,** chosen by the same rule as in the earlier
rounds (the figure whose Prajnya crop is closest to Prajnya's median crop,
among those every cropping tool cropped):

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="benchmark/plots/r4_compare_crops_dark.png">
  <img src="benchmark/plots/r4_compare_crops_light.png" alt="One Nature Communications page shown four times, with the true figure box and the crop of Prajnya, Docling, Marker and MinerU" width="100%">
</picture>

### What is new in this round

- **A new set of papers, so a new series.** The papers of rounds 1 to 3 are
  now used to develop Prajnya. This round's 90 papers were drawn for
  benchmarks only and are used for nothing else. **Its scores cannot be
  compared with those of rounds 1 to 3:** a difference between the rounds
  mixes the tools with the papers.
- **90 papers instead of 40**, all in the life sciences, 18 from each of five
  publishers. Results are broken down by publisher instead of by field.
- **The newest release of every tool** on 13 December 2026, in place of round
  2's versions.
- **One pass, no determinism measure.** Round 3's is
  [below](#determinism).
- **A missing title, reference list or set of citation links counts as zero**
  (amendment A19, decided *after* this round's scores had been seen). Until
  now a paper for which a tool gave none was left out of that tool's mean. In
  this round the rule changes only Prajnya's scores, and only downwards.

### Method

The answer key, the text clean-up and every measure are as in
[round 3](#method-2). The full protocol is
[`benchmark/PROTOCOL.md`](benchmark/PROTOCOL.md), amendments A17 to A19.

**Corpus.**

| | |
|---|---|
| Papers | 90 research articles, published 2018–2025, CC BY, from the PMC Open Access subset |
| Publishers | Cell Press 18, eLife 18, Frontiers 18, Nature Communications 18, PLOS 18 |
| Journals | Cell Reports 18, eLife 18, Nature Communications 18, PLOS Pathogens 14, Frontiers in Microbiology 9, Frontiers in Immunology 5, Frontiers in Physiology 2, PLOS Biology 2, PLOS Genetics 2, Frontiers in Cell and Developmental Biology 1, Frontiers in Genetics 1 |
| Selection | at random within each publisher, with a fixed seed (`20261211`), drawn before any tool was run; every paper of the earlier rounds and of Prajnya's development is excluded |
| Size | 1,705 pages; 527 figures; 80 tables (in 38 papers); 67 display formulas (in 20 papers) and 520 inline (in 14); 5,578 references |

**Tools.** Prajnya v6.13.0 (processing code of commit `47613d9`, output
contract 1.8) at citation level `local`, plus the `online` row; GROBID 0.9.1
(still its newest release), with and without its Crossref lookup; Docling
2.158.0 with its formula reader on (not its default); Marker 2.2.1; MinerU
4.4.6. Settings are in
[`benchmark/tools.lock.md`](benchmark/tools.lock.md). Every tool ran in its
own batch mode, timed from the first launch to the last output.

### What happened during the round

- **Prajnya lost one paper** (PMC7803741, Nature Communications, 12 pages).
  It took the article for a book, its book route then stopped with an error,
  and the output, marked `failed`, holds no text, figures or references. It
  scores zero on that paper. The fault is in the released version and is
  listed as a known issue in the [changelog](CHANGELOG.md). No other tool
  failed a paper.
- **The round was started twice.** In the first attempt Windows kept the
  programs on the processor's slow cores, about ten times slower than normal
  for some steps. It was stopped during its first tool, before any output was
  read or scored, and the round began again with that power-saving switched
  off for every tool alike.
- **A power cut** (14 December, 08:56) took away mains power and the network.
  Docling, and Prajnya's `online` lookups, fell wholly in it and were run
  again afterwards; their first outputs were not scored. Marker had about 2 of
  its 98 minutes left and finished on battery; its result and time are kept.
- **Marker's OCR server was started by our script.** The version of its OCR
  library that Marker 2.2.1 uses cannot start the server itself on Windows.
  The script uses the library's own command, model files and settings.

### Full tables

The number after each measure is the papers behind the mean (those that
have the item). `n/s`: the tool does not produce it.

#### Metadata

| | Prajnya local | Prajnya online | GROBID | GROBID consol. |
|---|---|---|---|---|
| title exact (90) | 0.978 | 0.989 | 0.900 | 0.978 |
| authors found (surname F1) (90) | 0.946 | 0.987 | 0.936 | 0.998 |
| author list exact, in order (90) | 0.744 | 0.978 | 0.444 | 0.978 |
| DOI (90) | 0.967 | 0.978 | 0.967 | 0.967 |
| year (90) | 0.911 | 0.956 | 0.744 | 0.944 |
| journal (90) | 0.978 | 0.989 | 0.000 | 0.967 |

#### Body text

| | text layer | Prajnya local | Prajnya online | GROBID | GROBID consol. | Docling formulas | Marker | MinerU |
|---|---|---|---|---|---|---|---|---|
| paragraphs found (coverage) (90) | 0.878 | 0.933 | 0.933 | 0.899 | 0.899 | 0.945 | 0.932 | 0.940 |
| text similarity (90) | 0.469 | 0.687 | 0.687 | 0.858 | 0.858 | 0.576 | 0.710 | 0.734 |
| reading order (Kendall τ) (90) | 0.995 | 0.997 | 0.997 | 0.996 | 0.996 | 0.997 | 0.995 | 0.998 |
| paragraphs intact (90) | 0.819 | 0.804 | 0.804 | 0.816 | 0.816 | 0.783 | 0.675 | 0.692 |
| running heads and page numbers in the body, per 10 pages (lower is better) (90) | 22.187 | 1.370 | 1.370 | 1.474 | 1.474 | 0.463 | 0.387 | 0.295 |
| captions in the body (lower is better) (90) | 0.999 | 0.245 | 0.245 | 0.108 | 0.108 | 0.089 | 0.132 | 0.139 |
| table text in the body (lower is better) (38) | 0.970 | 0.170 | 0.170 | 0.310 | 0.310 | 0.182 | 0.131 | 0.126 |

#### Figures

| | Prajnya local | Prajnya online | GROBID | GROBID consol. | Docling formulas | Marker | MinerU |
|---|---|---|---|---|---|---|---|
| found under its printed label (90) | 0.967 | 0.967 | 0.912 | 0.912 | 0.722 | 0.679 | 0.592 |
| found by label or by caption (90) | 0.967 | 0.967 | 0.931 | 0.931 | 0.745 | 0.679 | 0.749 |
| kept in one piece (90) | 0.967 | 0.967 | 0.836 | 0.836 | 0.722 | 0.679 | 0.592 |
| caption similarity (89) | 0.958 | 0.958 | 0.868 | 0.868 | 0.764 | 0.693 | 0.821 |
| crop right (IoU ≥ 0.8) (90) | 0.903 | 0.903 | n/s | n/s | 0.646 | 0.594 | 0.194 |
| crop IoU (90) | 0.894 | 0.894 | n/s | n/s | 0.658 | 0.621 | 0.259 |

#### Tables

| | Prajnya local | Prajnya online | GROBID | GROBID consol. | Docling formulas | Marker | MinerU |
|---|---|---|---|---|---|---|---|
| found under its printed label (38) | 0.991 | 0.991 | 0.818 | 0.818 | 0.697 | 0.864 | 0.891 |
| TEDS (cells and structure) (38) | 0.886 | 0.886 | 0.535 | 0.535 | 0.849 | 0.862 | 0.844 |
| TEDS-S (structure only) (38) | 0.901 | 0.901 | 0.605 | 0.605 | 0.865 | 0.884 | 0.862 |

#### Formulas

| | Prajnya local | Prajnya online | GROBID | GROBID consol. | Docling formulas | Marker | MinerU |
|---|---|---|---|---|---|---|---|
| display formulas (20) | 0.910 | 0.910 | 0.313 | 0.313 | 0.579 | 0.545 | 0.898 |
| inline formulas (14) | 0.538 | 0.538 | 0.014 | 0.014 | 0.000 | 0.582 | 0.632 |

#### References

| | Prajnya online | GROBID | GROBID consol. | MinerU |
|---|---|---|---|---|
| entries found (90) | 0.986 | 0.992 | 0.978 | 0.997 |
| precision (90) | 0.982 | 0.991 | 0.977 | 0.989 |
| title right (89) | 0.961 | 0.991 | 0.975 | n/s |
| year right (89) | 0.987 | 0.987 | 0.989 | n/s |
| DOI right (90) | 0.937 | 0.654 | 0.930 | n/s |
| first author right (90) | 0.985 | 0.985 | 0.989 | n/s |

#### In-text links

| | Prajnya local | Prajnya online | GROBID | GROBID consol. |
|---|---|---|---|---|
| citations: precision (90) | n/s | 0.894 | 0.959 | 0.948 |
| citations: recall (90) | n/s | 0.896 | 0.909 | 0.898 |
| figure mentions: precision (89) | 0.890 | 0.890 | 0.732 | 0.732 |
| figure mentions: recall (90) | 0.910 | 0.910 | 0.801 | 0.801 |
| table mentions: precision (38) | 0.919 | 0.919 | 0.708 | 0.708 |
| table mentions: recall (38) | 0.965 | 0.965 | 0.711 | 0.711 |
| citation markers found (90) | n/s | 0.928 | 0.944 | 0.944 |
| citations resolved to the right reference (90) | n/s | 0.929 | 0.942 | 0.930 |

#### By publisher

| | publisher | Prajnya | GROBID | Docling | Marker | MinerU |
|---|---|---|---|---|---|---|
| figures found | Cell Press (18) | 0.977 | 0.878 | 0.362 | 0.669 | 0.295 |
| figures found | eLife (18) | 1.000 | 0.922 | 0.992 | 0.754 | 0.775 |
| figures found | Frontiers (18) | 0.972 | 0.879 | 0.615 | 0.605 | 0.516 |
| figures found | Nature Comms (18) | 0.899 | 0.880 | 0.829 | 0.562 | 0.710 |
| figures found | PLOS (18) | 0.988 | 1.000 | 0.815 | 0.806 | 0.665 |
| crop right | Cell Press (18) | 0.854 | n/s | 0.324 | 0.653 | 0.041 |
| crop right | eLife (18) | 0.954 | n/s | 0.955 | 0.744 | 0.283 |
| crop right | Frontiers (18) | 0.844 | n/s | 0.403 | 0.225 | 0.248 |
| crop right | Nature Comms (18) | 0.880 | n/s | 0.769 | 0.562 | 0.197 |
| crop right | PLOS (18) | 0.980 | n/s | 0.780 | 0.786 | 0.202 |
| table TEDS | Cell Press (18) | 0.815 | 0.292 | 0.986 | 0.886 | 0.796 |
| table TEDS | eLife (18) | 0.931 | 0.408 | 0.808 | 0.877 | 0.794 |
| table TEDS | Frontiers (18) | 0.911 | 0.738 | 0.870 | 0.910 | 0.927 |
| table TEDS | Nature Comms (18) | 0.903 | 0.593 | 0.934 | 0.883 | 0.878 |
| table TEDS | PLOS (18) | 0.770 | 0.386 | 0.739 | 0.717 | 0.777 |
| display formulas | Cell Press (18) | 0.955 | 0.084 | 0.330 | 0.926 | 0.993 |
| display formulas | eLife (18) | 0.850 | 0.349 | 0.620 | 0.443 | 0.915 |
| display formulas | Frontiers (18) | 0.972 | 0.448 | 0.533 | 0.257 | 0.792 |
| display formulas | Nature Comms (18) | 0.880 | 0.241 | 0.632 | 0.717 | 0.878 |
| display formulas | PLOS (18) | 0.946 | 0.300 | 0.846 | 0.794 | 0.993 |
| inline formulas | Cell Press (18) | n/s | n/s | n/s | n/s | n/s |
| inline formulas | eLife (18) | 0.534 | 0.026 | 0.000 | 0.424 | 0.593 |
| inline formulas | Frontiers (18) | 0.787 | 0.000 | 0.000 | 0.850 | 0.744 |
| inline formulas | Nature Comms (18) | 0.478 | 0.006 | 0.000 | 0.788 | 0.800 |
| inline formulas | PLOS (18) | 0.000 | 0.000 | 0.000 | 0.267 | 0.071 |
| body text similarity | Cell Press (18) | 0.706 | 0.776 | 0.570 | 0.621 | 0.693 |
| body text similarity | eLife (18) | 0.666 | 0.815 | 0.565 | 0.747 | 0.734 |
| body text similarity | Frontiers (18) | 0.732 | 0.889 | 0.554 | 0.784 | 0.787 |
| body text similarity | Nature Comms (18) | 0.698 | 0.871 | 0.677 | 0.728 | 0.770 |
| body text similarity | PLOS (18) | 0.631 | 0.938 | 0.511 | 0.673 | 0.685 |
| reference title right | Cell Press (18) | 0.997 | 0.992 | n/s | n/s | n/s |
| reference title right | eLife (18) | 0.933 | 0.994 | n/s | n/s | n/s |
| reference title right | Frontiers (18) | 0.992 | 0.994 | n/s | n/s | n/s |
| reference title right | Nature Comms (18) | 0.881 | 0.993 | n/s | n/s | n/s |
| reference title right | PLOS (18) | 0.998 | 0.983 | n/s | n/s | n/s |
| citations: precision | Cell Press (18) | 0.910 | 0.972 | n/s | n/s | n/s |
| citations: precision | eLife (18) | 0.899 | 0.938 | n/s | n/s | n/s |
| citations: precision | Frontiers (18) | 0.943 | 0.984 | n/s | n/s | n/s |
| citations: precision | Nature Comms (18) | 0.792 | 0.926 | n/s | n/s | n/s |
| citations: precision | PLOS (18) | 0.926 | 0.974 | n/s | n/s | n/s |
| citations: recall | Cell Press (18) | 0.845 | 0.930 | n/s | n/s | n/s |
| citations: recall | eLife (18) | 0.862 | 0.836 | n/s | n/s | n/s |
| citations: recall | Frontiers (18) | 0.938 | 0.910 | n/s | n/s | n/s |
| citations: recall | Nature Comms (18) | 0.875 | 0.918 | n/s | n/s | n/s |
| citations: recall | PLOS (18) | 0.960 | 0.950 | n/s | n/s | n/s |
| figure mentions: recall | Cell Press (18) | 0.925 | 0.814 | n/s | n/s | n/s |
| figure mentions: recall | eLife (18) | 0.968 | 0.641 | n/s | n/s | n/s |
| figure mentions: recall | Frontiers (18) | 0.920 | 0.767 | n/s | n/s | n/s |
| figure mentions: recall | Nature Comms (18) | 0.830 | 0.830 | n/s | n/s | n/s |
| figure mentions: recall | PLOS (18) | 0.908 | 0.951 | n/s | n/s | n/s |
| tables found | Cell Press (18) | 1.000 | 1.000 | 0.333 | 1.000 | 0.667 |
| tables found | eLife (18) | 1.000 | 0.833 | 0.337 | 0.708 | 0.891 |
| tables found | Frontiers (18) | 0.970 | 0.955 | 1.000 | 0.868 | 0.970 |
| tables found | Nature Comms (18) | 1.000 | 0.889 | 0.739 | 0.967 | 0.750 |
| tables found | PLOS (18) | 1.000 | 0.375 | 1.000 | 1.000 | 1.000 |

#### Cost (reported, not ranked)

| | seconds per page | whole corpus | peak GPU memory | runs on |
|---|---|---|---|---|
| GROBID | 0.20 | 5.7 min | none | CPU |
| GROBID consolidated | 3.03 | 86.0 min | none | CPU + Crossref |
| Docling, formulas on | 0.60 | 16.9 min | 4.0 GB | GPU |
| MinerU | 1.11 | 31.6 min | 6.0 GB | GPU |
| Marker | 3.47 | 98.5 min | 3.1 GB | GPU (llama.cpp) |
| Prajnya local | 6.20 | 176.1 min | 7.6 GB | GPU (llama.cpp) |

Times run from the tool's first launch to its last output over the whole
corpus, so model loading is counted once. GROBID consolidated's time includes
its Crossref lookups. Prajnya `online` adds its Crossref and OpenAlex lookups
to the `local` reading: 346 s for the 90 papers, about 0.2 s per page; no page
is read again.

### Failure examples

For every measure and tool, the worst paper and its worst item, chosen by
rule: [`benchmark/results/A14_failures_s2r1.md`](benchmark/results/A14_failures_s2r1.md).

### Strengths and weaknesses

- **Prajnya** finds the most figures under their printed labels, keeps them
  in one piece and crops them most accurately; finds the most tables and has
  the highest mean for their content, although the ranges of Docling, Marker
  and MinerU overlap its own; links figure and table mentions most
  completely; reads display formulas level with MinerU; and, at `online`, gets
  the DOI, year and journal right most often. **Its body text is its main
  weakness:** similarity to the published text is well below GROBID's and also
  below MinerU's and Marker's, and it leaves more captions in the body than
  any other tool. Its citation links are the least precise of the tools that
  link citations, its author order is right on only 74% of papers without the
  online lookup, it lost one paper outright, and it is the slowest and uses the
  most GPU memory.
- **GROBID** gives the most accurate body text and the most precise citation
  links, on CPU and at a fraction of the time. It does not crop figures and
  reads tables and formulas less well.
- **Docling** finds the most body paragraphs, leaves the fewest captions in
  the body and is the fastest tool that uses the GPU. Its results depend
  strongly on the publisher: it finds 99% of eLife's figures and 36% of Cell
  Press's, where most captions are not attached to their figure.
- **Marker** reads table content about as well as Prajnya, and leaves little
  page furniture in the body. It finds fewer figures and keeps fewer
  paragraphs whole.
- **MinerU** reads inline formulas best, has the highest reading-order score,
  and leaves the fewest running heads, page numbers and table text in the
  body. It finds the fewest figures under their labels, and its crops are the
  least accurate: it often cuts a figure into its panels.

### Scope

- **One machine, 90 papers, life sciences only**, from five publishers.
  Nothing here speaks for physics or chemistry (see
  [round 3](#round-3-v6120-2026-12-04)), scanned documents, books or other
  hardware.
- **Small samples in places.** 38 papers are scored on tables, 20 on display
  formulas and 14 on inline formulas; Cell Press has 3 scored tables. One paper
  moves such a mean a lot.
- **Tables without a number are not scored** (for example Cell Press's "Key
  resources table"), nor are tables in an appendix.
- **Not scored:** table and formula crops, image quality, downstream use such
  as search or question answering.
- **Prajnya's authors ran this benchmark.** The fixed protocol, the blind
  draw and the published code are there so that anyone can check it. The
  other tools' maintainers are welcome to correct any setting; a correction
  leads to a new run.

### Reproducing round 4

From the repository root, set up as in [Reproducing](#reproducing):

```
python benchmark/corpus_tools/fetch_corpus.py --manifest MANIFEST_S2.tsv
python benchmark/ground_truth/jats_to_common.py MANIFEST_S2.tsv
python benchmark/ground_truth/locate_key_figures.py --manifest MANIFEST_S2.tsv --role scored
python benchmark/runners/run_tools.py --batch --run s2r1 --manifest MANIFEST_S2.tsv --roles scored --tools prajnya,grobid,grobid_consolidated,mineru,marker,docling_formula,prajnya_online
python benchmark/harness/run_scoring.py --run s2r1 --manifest MANIFEST_S2.tsv --role scored --a11 --a14 --missing-as-zero
python benchmark/harness/a14_failures.py --run s2r1 --manifest MANIFEST_S2.tsv --role scored
python benchmark/harness/a11_report.py --round 4
python benchmark/harness/plots.py --round 4
```

## Round 3: v6.12.0, 2026-12-04

### At a glance

Each dot is a tool's mean score over the papers that have the item (0 to 1,
higher is better); the line through it is the 95% range of that mean,
resampling the papers. Each tool is shown at its best setting for each
measure; every setting is in the [full tables](#full-tables-2).

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="benchmark/plots/r3_compare_figures_tables_formulas_dark.png">
  <img src="benchmark/plots/r3_compare_figures_tables_formulas_light.png" alt="Round 3 dot plots, five tools, six measures: figures found, figure crops right, tables found, table structure and content, display formulas, inline formulas" width="100%">
</picture>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="benchmark/plots/r3_compare_text_references_links_dark.png">
  <img src="benchmark/plots/r3_compare_text_references_links_light.png" alt="Round 3 dot plots, five tools, six measures: body text similarity, reference titles, citation link precision and recall, figure and table mentions found" width="100%">
</picture>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="benchmark/plots/r3_compare_metadata_dark.png">
  <img src="benchmark/plots/r3_compare_metadata_light.png" alt="Round 3 dot plots of bibliographic metadata for the two tools that extract it: title, authors, author order, DOI, year, journal" width="100%">
</picture>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="benchmark/plots/r3_compare_speed_dark.png">
  <img src="benchmark/plots/r3_compare_speed_light.png" alt="Round 3 bar chart of seconds per page for each tool and setting, each in its own batch mode" width="100%">
</picture>

**A figure crop, on a real page,** chosen by the same rule as in round 2
(the figure whose Prajnya crop is closest to Prajnya's median crop, among
those every cropping tool cropped):

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="benchmark/plots/r3_compare_crops_dark.png">
  <img src="benchmark/plots/r3_compare_crops_light.png" alt="One PLOS Computational Biology page shown four times, with the true figure box and the crop of Prajnya, Docling, Marker and MinerU" width="100%">
</picture>

### What is new in this round

- **More journals.** The same six fields and quotas as round 2, now from
  17 journals instead of 7; 27 of the 40 papers come from journals new to
  the benchmark.
- **More tables and formulas, by design:** at least 15 papers with a table
  and 15 with a display formula. The corpus has twice as many formulas per
  paper as round 2's.
- **Body text, split by what goes wrong:** paragraphs intact, running heads
  and page numbers left in the body, captions in the body, table text in the
  body.
- **Citations, by stage:** whether a citation marker was found, and whether
  it was linked to the right reference.
- **Failure examples, chosen by rule:** for every tool and measure, its
  worst paper and that paper's worst item, published as they are.
- **Every tool in its own batch mode,** timed from the first launch to the
  last output, in seconds per page over the whole corpus.
- **Every tool run twice**, servers restarted in between, for determinism.
- **Prajnya v6.12.0** (output contract 1.8), run before its release on the
  release's processing code. The released commit adds only a fix to how
  Prajnya Studio draws equations on screen, which no measure here reads.
  The other tools are at round 2's versions and settings.

### Method

The answer key, the text clean-up and every measure carried over are as in
[round 2's method](#method-3) and [round 1's](#method-4). The full protocol is
[`benchmark/PROTOCOL.md`](benchmark/PROTOCOL.md), amendments A13 to A16.

**Corpus.**

| | |
|---|---|
| Papers | 40 research articles, published 2018–2025, CC BY, from the PMC Open Access subset |
| Fields | as in round 2: biochemistry 5, biophysics 5, developmental biology 5, computational biology 5, physics 10, chemistry 10 |
| Journals | eLife 8, Chemical Science 3, Communications Biology 3, Communications Physics 3, Light: Science & Applications 3, Nature Communications 3, PNAS 3, Science Advances 3, Communications Chemistry 2, PLOS Computational Biology 2, ACS Central Science 1, Frontiers in Chemistry 1, JACS Au 1, Nucleic Acids Research 1, PLOS Biology 1, PLOS Genetics 1, Scientific Reports 1 |
| Selection | at random, with a fixed seed (`20261203`), one paper at a time across the journal and field cells in turn; papers used in Prajnya's development, in rounds 1 and 2, or in Prajnya's unseen-paper checks are excluded |
| Size | 639 pages; 391 figures; 27 tables (in 18 papers); 282 display formulas (in 16 papers) and 1,803 inline (in 20); 2,319 references |

**Tools.** As in round 2, at the same versions and settings
([`benchmark/tools.lock.md`](benchmark/tools.lock.md)). Prajnya is v6.12.0
(commit `190efea`; the release adds only a Studio display fix), output contract 1.8, citation level `local`, plus the
`online` row; its missing-text repair is off and its cut-code repair on
(both its defaults).

**New measures.** Fixed, and checked on 10 pilot papers, before any scored
paper was run.

- **Paragraphs intact:** the share of the key's body paragraphs that one
  output paragraph covers (at least 80% of it) on its own. A paragraph split
  in two, or only partly found, is not intact.
- **Running heads and page numbers in the body** (lower is better), per 10
  pages. Such a line is a line of the PDF's text in the top or bottom 8% of
  the page that repeats, digits aside, on at least 3 pages.
- **Captions in the body** (lower is better): the share of figure and table
  captions whose opening (first 100 characters) appears in the body text. A
  tool that keeps captions only with their figures scores 0.
- **Table text in the body** (lower is better): the share of tables more
  than half of whose cells appear in the body text.
- **Citation markers found:** among the key's paragraphs that cite
  something, the share where the tool marked at least one citation.
- **Citations resolved right:** among those paragraphs' citations, the share
  the tool linked to the right reference.

**Two passes.** Every tool ran over the 40 papers twice. The published
results are the first pass's for every tool except Prajnya, whose results
come from the second pass (below, and amendment A15). The second pass ran
overnight with the laptop on mains power throughout, logged once a minute.

### What happened during the round

- **Prajnya failed one paper in the first pass** (PMC12407556, 38 pages): it
  read every page and then could not save the file. A mathematical letter
  outside the basic character range had reached it as two stray halves
  (UTF-16 surrogates), which cannot be written as UTF-8. The fix (halves
  joined into their letter; a lone half replaced by U+FFFD) was designed from
  the error message alone, without opening the paper, and changes none of
  1,737 stored outputs. It ships in v6.12.0, so **the second pass ran
  Prajnya with the fix and the published Prajnya numbers are the second
  pass's**. On the other 39 papers the two passes are identical (see
  [Determinism](#determinism)), so the fix changed nothing else. The first
  pass's failure is part of the record; with that paper scored as empty, the
  first pass's display-formula score was 0.684 and its tables found 0.631.
  No other tool failed a paper in either pass.
- **Docling with its formula reader stalled once** in the first pass: one
  paper (PMC8942373) took 436 s, against 21 s in the second pass; the other
  39 took the same time in both. Its published time (first pass) includes
  the stall; without it, 2.27 s per page becomes about 1.6 s.
- **A network outage** stopped the step that locates figures in the
  publisher's images during scoring; it was rerun before any score was used.

### Full tables

The number after each measure is the papers behind the mean (those that
have the item). `n/s`: the tool does not produce it. Prajnya's columns are
from the second pass; every other tool's from the first.

#### Metadata

| | Prajnya local | Prajnya online | GROBID | GROBID consol. |
|---|---|---|---|---|
| title exact (40) | 0.975 | 0.925 | 0.769 | 0.900 |
| authors found (surname F1) (40) | 0.972 | 0.992 | 0.909 | 0.988 |
| author list exact, in order (40) | 0.825 | 0.950 | 0.550 | 0.925 |
| DOI (40) | 0.850 | 1.000 | 0.825 | 0.825 |
| year (40) | 0.975 | 0.975 | 0.500 | 0.925 |
| journal (40) | 0.875 | 0.925 | 0.000 | 0.825 |

#### Body text

| | text layer | Prajnya local | Prajnya online | GROBID | GROBID consol. | Docling | Docling formulas | Marker | MinerU |
|---|---|---|---|---|---|---|---|---|---|
| paragraphs found (coverage) (40) | 0.829 | 0.867 | 0.867 | 0.868 | 0.868 | 0.905 | 0.905 | 0.872 | 0.857 |
| text similarity (40) | 0.522 | 0.737 | 0.737 | 0.880 | 0.880 | 0.630 | 0.630 | 0.797 | 0.812 |
| reading order (Kendall τ) (40) | 0.993 | 0.993 | 0.993 | 1.000 | 1.000 | 0.998 | 0.998 | 0.996 | 1.000 |
| paragraphs intact (40) | 0.783 | 0.744 | 0.744 | 0.767 | 0.767 | 0.717 | 0.717 | 0.604 | 0.596 |
| running heads and page numbers in the body, per 10 pages (lower is better) (40) | 21.274 | 2.114 | 2.114 | 0.959 | 0.959 | 0.521 | 0.521 | 0.426 | 0.439 |
| captions in the body (lower is better) (40) | 0.979 | 0.151 | 0.151 | 0.145 | 0.145 | 0.045 | 0.045 | 0.080 | 0.043 |
| table text in the body (lower is better) (14) | 1.000 | 0.262 | 0.262 | 0.476 | 0.476 | 0.095 | 0.095 | 0.024 | 0.024 |

#### Figures

| | Prajnya local | Prajnya online | GROBID | GROBID consol. | Docling | Docling formulas | Marker | MinerU |
|---|---|---|---|---|---|---|---|---|
| found under its printed label (40) | 0.972 | 0.972 | 0.868 | 0.868 | 0.921 | 0.921 | 0.655 | 0.767 |
| found by label or by caption (40) | 0.972 | 0.972 | 0.886 | 0.886 | 0.921 | 0.921 | 0.655 | 0.906 |
| kept in one piece (40) | 0.972 | 0.972 | 0.780 | 0.780 | 0.921 | 0.921 | 0.655 | 0.767 |
| caption similarity (40) | 0.886 | 0.886 | 0.864 | 0.864 | 0.900 | 0.900 | 0.887 | 0.909 |
| crop right (IoU ≥ 0.8) (40) | 0.894 | 0.894 | n/s | n/s | 0.838 | 0.838 | 0.631 | 0.304 |
| crop IoU (40) | 0.892 | 0.892 | n/s | n/s | 0.856 | 0.856 | 0.617 | 0.415 |

#### Tables

| | Prajnya local | Prajnya online | GROBID | GROBID consol. | Docling | Docling formulas | Marker | MinerU |
|---|---|---|---|---|---|---|---|---|
| found under its printed label (14) | 0.702 | 0.702 | 0.619 | 0.619 | 0.738 | 0.738 | 0.845 | 0.845 |
| TEDS (cells and structure) (13) | 0.850 | 0.850 | 0.653 | 0.653 | 0.826 | 0.826 | 0.831 | 0.840 |
| TEDS-S (structure only) (13) | 0.892 | 0.892 | 0.690 | 0.690 | 0.898 | 0.898 | 0.861 | 0.848 |

#### Formulas

| | Prajnya local | Prajnya online | GROBID | GROBID consol. | Docling | Docling formulas | Marker | MinerU |
|---|---|---|---|---|---|---|---|---|
| display formulas (15) | 0.725 | 0.725 | 0.285 | 0.285 | 0.000 | 0.749 | 0.679 | 0.925 |
| inline formulas (16) | 0.511 | 0.511 | 0.013 | 0.013 | 0.000 | 0.000 | 0.660 | 0.546 |

#### References

| | Prajnya online | GROBID | GROBID consol. | MinerU |
|---|---|---|---|---|
| entries found (40) | 0.971 | 0.922 | 0.956 | 0.998 |
| precision (40) | 0.966 | 0.921 | 0.955 | 0.985 |
| title right (35) | 0.982 | 0.985 | 0.974 | n/s |
| year right (37) | 1.000 | 0.993 | 0.995 | n/s |
| DOI right (40) | 0.917 | 0.406 | 0.886 | n/s |
| first author right (40) | 0.991 | 0.976 | 0.981 | n/s |

#### In-text links

| | Prajnya local | Prajnya online | GROBID | GROBID consol. |
|---|---|---|---|---|
| citations: precision (40) | n/s | 0.816 | 0.866 | 0.880 |
| citations: recall (40) | n/s | 0.840 | 0.793 | 0.829 |
| figure mentions: precision (40) | 0.865 | 0.865 | 0.675 | 0.675 |
| figure mentions: recall (40) | 0.878 | 0.878 | 0.660 | 0.660 |
| table mentions: precision (10) | 0.690 | 0.690 | 0.758 | 0.758 |
| table mentions: recall (12) | 0.589 | 0.589 | 0.423 | 0.423 |
| citation markers found (40) | n/s | 0.865 | 0.898 | 0.898 |
| citations resolved to the right reference (40) | n/s | 0.910 | 0.837 | 0.875 |

#### By field

| | field | Prajnya | GROBID | Docling | Marker | MinerU |
|---|---|---|---|---|---|---|
| figures found | biology (20) | 0.966 | 0.906 | 0.885 | 0.703 | 0.703 |
| figures found | physics (10) | 0.963 | 0.745 | 0.963 | 0.560 | 0.828 |
| figures found | chemistry (10) | 0.992 | 0.917 | 0.950 | 0.655 | 0.832 |
| crop right | biology (20) | 0.841 | n/s | 0.854 | 0.704 | 0.294 |
| crop right | physics (10) | 0.923 | n/s | 0.826 | 0.519 | 0.239 |
| crop right | chemistry (10) | 0.971 | n/s | 0.819 | 0.596 | 0.389 |
| table TEDS | biology (20) | 0.833 | 0.603 | 0.712 | 0.830 | 0.756 |
| table TEDS | physics (10) | 0.930 | n/s | 0.971 | 0.957 | 0.718 |
| table TEDS | chemistry (10) | 0.863 | 0.678 | 0.912 | 0.806 | 0.944 |
| display formulas | biology (20) | 0.779 | 0.290 | 0.617 | 0.590 | 0.957 |
| display formulas | physics (10) | 0.686 | 0.287 | 0.821 | 0.797 | 0.894 |
| display formulas | chemistry (10) | 0.703 | 0.260 | 0.891 | 0.533 | 0.933 |
| inline formulas | biology (20) | 0.403 | 0.004 | 0.000 | 0.552 | 0.430 |
| inline formulas | physics (10) | 0.627 | 0.022 | 0.000 | 0.837 | 0.715 |
| inline formulas | chemistry (10) | 0.333 | 0.000 | 0.000 | 0.000 | 0.000 |
| body text similarity | biology (20) | 0.739 | 0.867 | 0.620 | 0.770 | 0.807 |
| body text similarity | physics (10) | 0.690 | 0.851 | 0.607 | 0.763 | 0.775 |
| body text similarity | chemistry (10) | 0.780 | 0.935 | 0.670 | 0.884 | 0.858 |
| reference title right | biology (20) | 0.990 | 0.988 | n/s | n/s | n/s |
| reference title right | physics (10) | 0.970 | 0.992 | n/s | n/s | n/s |
| reference title right | chemistry (10) | 0.972 | 0.975 | n/s | n/s | n/s |
| citations: precision | biology (20) | 0.906 | 0.947 | n/s | n/s | n/s |
| citations: precision | physics (10) | 0.623 | 0.880 | n/s | n/s | n/s |
| citations: precision | chemistry (10) | 0.791 | 0.795 | n/s | n/s | n/s |
| citations: recall | biology (20) | 0.928 | 0.851 | n/s | n/s | n/s |
| citations: recall | physics (10) | 0.591 | 0.801 | n/s | n/s | n/s |
| citations: recall | chemistry (10) | 0.915 | 0.860 | n/s | n/s | n/s |
| figure mentions: recall | biology (20) | 0.925 | 0.704 | n/s | n/s | n/s |
| figure mentions: recall | physics (10) | 0.777 | 0.535 | n/s | n/s | n/s |
| figure mentions: recall | chemistry (10) | 0.886 | 0.697 | n/s | n/s | n/s |

#### Cost (reported, not ranked)

| | seconds per page | whole corpus | peak GPU memory | runs on |
|---|---|---|---|---|
| GROBID | 0.28 | 3.0 min | none | CPU |
| GROBID consolidated | 4.23 | 45.1 min | none | CPU + Crossref |
| Docling | 0.61 | 6.5 min | 3.6 GB | GPU |
| Docling, formulas on | 2.27 | 24.2 min | 4.0 GB | GPU |
| MinerU | 1.32 | 14.1 min | 4.5 GB | GPU |
| Marker | 3.95 | 42.0 min | 3.1 GB | GPU (llama.cpp) |
| Prajnya local | 6.80 | 72.4 min | 7.6 GB | GPU (llama.cpp) |

Times run from the tool's first launch to its last output over the whole
corpus (A13), so model loading is counted once. GROBID consolidated's time
includes its Crossref lookups. Prajnya `online` adds its Crossref and
OpenAlex lookups to the `local` reading: 192 s for the 40 papers, about
0.3 s per page; no page is read again. The by-field sub-fields (5 papers
each) are in [`benchmark/results/A14_tables.md`](benchmark/results/A14_tables.md).

### Determinism

| | papers | identical output | every score the same | largest score change | what changed |
|---|---|---|---|---|---|
| Raw text layer | 40 | 40 | 40 | 0 | |
| Prajnya local | 39 | 39 | 39 | 0 | |
| Prajnya online | 39 | 39 | 39 | 0 | |
| GROBID | 40 | 40 | 40 | 0 | |
| GROBID consolidated | 40 | 13 | 18 | 0.087 | reference lists (Crossref's answers) |
| Docling | 40 | 9 | 18 | < 0.001 | figure boxes, by about a thousandth of a point |
| Docling, formulas on | 40 | 10 | 17 | < 0.001 | figure boxes, as above |
| Marker | 40 | 19 | 23 | 0.200 | body text, figures, formulas, tables |
| MinerU | 40 | 25 | 32 | 0.040 | body text, formulas |

Each tool processed the 40 papers twice, its servers restarted in between.
**Identical output** counts the papers whose converted output was exactly the
same both times; **every score the same** counts those where no score moved.
Prajnya is compared on the 39 papers it saved in the first pass (the 40th
failed then; see above).

### Prajnya over time, judged fairly

A change in a tool's mean from round 2 to round 3 mixes the tool with the
papers: every tool scored lower on round 3's. So Prajnya's change is judged
two other ways (amendment A16, decided after round 3's first scores were
seen).

**The same papers, two versions.** Prajnya v6.12.0 was run on round 2's 40
papers and compared, paper by paper, with v6.9.0's output there. Only the
version differs.

- **Unchanged:** every figure, crop, table and table-mention measure (the
  outputs are byte-identical on these) and display formulas.
- **Better:** author names offline 0.897 → 0.955 and author order 0.725 →
  0.825; inline formulas 0.634 → 0.665; at `online`, reference titles 0.864
  → 0.941, reference DOIs 0.812 → 0.878 and the paper's DOI 0.900 → 0.975.
  With 40 papers, the 95% ranges of these gains are wide.
- **Worse:** body-text similarity 0.741 → 0.732, all of it on page 1. Since
  v6.10.0, page 1 comes from the PDF's text layer instead of a vision
  model's reading, which keeps the PDF's line breaks and ORCID icons (as the
  letters "ID"). Putting back the old page 1 restores the old similarity
  (within 0.003 on every paper). Against the publisher's abstracts, the two
  readings of page 1 are equally accurate (0.994 and 0.996).
- Round 2's papers had been seen during development since, which may
  flatter v6.12.0 here. Full table:
  [`benchmark/results/A16_same_papers.md`](benchmark/results/A16_same_papers.md).

**Standing among the tools, paper by paper.** On each paper, Prajnya's score
is placed among the other tools' on that paper (the share of them whose score it is above,
ties counting half), so a paper's difficulty cancels. Most of Prajnya's
standings held or rose from round 2 to round 3: figure mentions found 0.57 →
0.70, reference first authors 0.54 → 0.68, reference titles 0.40 → 0.52.
Two fell: **display formulas** 0.76 → 0.61 (best on 52% of papers in round
2, 13% in round 3) and table structure 0.71 → 0.58 (11 papers; the ranges
overlap widely). Since Prajnya's own display formulas did not change on the
same papers, this is the corpus: on round 3's formulas, other tools do
relatively better. Full table, with 95% ranges:
[`benchmark/results/A16_standing.md`](benchmark/results/A16_standing.md).

### Failure examples

For every measure and tool, the worst paper and its worst item, chosen by
rule: [`benchmark/results/A14_failures_a14.md`](benchmark/results/A14_failures_a14.md)
(first pass, every tool) and
[`benchmark/results/A14_failures_a14b.md`](benchmark/results/A14_failures_a14b.md)
(second pass, which holds Prajnya's published results).

### Strengths and weaknesses

- **Prajnya** finds the most figures under their printed labels, keeps them
  in one piece and crops them most accurately; links figure and table
  mentions most completely; and, at `online`, gets the DOI, year, journal and
  author order right most often, links the most citations, resolves the
  largest share to the right reference and has the most reference DOIs
  right. Its table structure is level with the best. It trails on body-text
  cleanliness: the most running heads and page numbers left in the body,
  captions in the body as often as GROBID's, and table text in the body more
  often than Docling, Marker or MinerU; its body-text similarity is below
  GROBID's, Marker's and MinerU's. It finds fewer tables than Marker or
  MinerU, reads display formulas less well than MinerU and inline formulas
  less well than Marker, has the lowest citation-link precision of the three
  tools that link citations (in physics above all), and is the slowest and
  uses the most GPU memory.
- **GROBID** gives the most accurate body text and the most precise citation
  links, on CPU and at a fraction of the time. It does not crop figures,
  reads tables and formulas less well, and its consolidated setting's
  reference lists change from run to run with Crossref's answers.
- **Docling** finds the most body paragraphs and crops figures well; with its
  formula reader on, it reads display formulas about as well as Prajnya. It
  marks no inline formulas.
- **Marker** finds the most tables (with MinerU), keeps the least table text
  in the body and reads inline formulas best. It finds fewer figures, its
  crops are less accurate, and its output changed between the two passes on
  21 of 40 papers.
- **MinerU** reads display formulas best, finds the most tables (with
  Marker) and reference entries, and leaves the fewest captions in the body.
  Its figure crops are the least accurate.

### Scope

- **One machine, 40 papers, three fields.** Born-digital research articles
  from 17 journals. Nothing here speaks for scanned documents, books, other
  fields or other hardware.
- **Small samples.** 14 papers are scored on tables, 15 on display formulas
  and 16 on inline formulas; one paper moves such a mean a lot. The ranges in
  the plots show this.
- **Prajnya's published row comes from a second pass that carries a fix**
  found in the first. The fix is in the released version, which is what the
  row describes; the first pass's failure is reported above.
- **Not scored:** table and formula crops, image quality, downstream use such
  as search or question answering.
- **Prajnya's authors ran this benchmark.** The fixed protocol, the blind
  draw and the published code are there so that anyone can check it. The
  other tools' maintainers are welcome to correct any setting; a correction
  leads to a new run.

### Reproducing round 3

From the repository root, set up as in [Reproducing](#reproducing):

```
python benchmark/corpus_tools/fetch_corpus.py --manifest MANIFEST_A14.tsv
python benchmark/ground_truth/jats_to_common.py MANIFEST_A14.tsv
python benchmark/ground_truth/locate_key_figures.py --manifest MANIFEST_A14.tsv --role scored
python benchmark/runners/run_tools.py --batch --run a14 --manifest MANIFEST_A14.tsv --roles scored
python benchmark/runners/run_tools.py --batch --run a14b --manifest MANIFEST_A14.tsv --roles scored
python benchmark/harness/run_scoring.py --run a14 --manifest MANIFEST_A14.tsv --role scored --a11 --a14
python benchmark/harness/run_scoring.py --run a14b --manifest MANIFEST_A14.tsv --role scored --a11 --a14
python benchmark/harness/a14_failures.py --run a14b --manifest MANIFEST_A14.tsv --role scored
python benchmark/harness/report.py --run a14 --second a14b --key key_a14
python benchmark/harness/a11_report.py --round 3
python benchmark/harness/plots.py --round 3
python benchmark/harness/standing.py
python benchmark/harness/compare_versions.py --old a11 --new a16
```

## Round 2: v6.9.0, 2026-11-23

### At a glance

Each dot is a tool's mean score over the papers that have the item (0 to 1,
higher is better); the line through it is the 95% range of that mean,
resampling the papers. Where two tools' lines overlap a lot, the gap between
them could be chance. Each tool is shown at its best setting for each measure
(Prajnya `local` or `online`, GROBID with or without consolidation, Docling
with or without its formula reader); every setting is in the
[full tables](#full-tables-3).

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="benchmark/plots/compare_figures_tables_formulas_dark.png">
  <img src="benchmark/plots/compare_figures_tables_formulas_light.png" alt="Dot plots, five tools, six measures: figures found, figure crops right, tables found, table structure and content, display formulas, inline formulas" width="100%">
</picture>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="benchmark/plots/compare_text_references_links_dark.png">
  <img src="benchmark/plots/compare_text_references_links_light.png" alt="Dot plots, five tools, six measures: body text similarity, reference titles, citation link precision and recall, figure and table mentions found" width="100%">
</picture>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="benchmark/plots/compare_metadata_dark.png">
  <img src="benchmark/plots/compare_metadata_light.png" alt="Dot plots of bibliographic metadata for the two tools that extract it: title, authors, author order, DOI, year, journal" width="100%">
</picture>

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="benchmark/plots/compare_speed_dark.png">
  <img src="benchmark/plots/compare_speed_light.png" alt="Bar chart of seconds per page for each tool and setting" width="100%">
</picture>

**A figure crop, on a real page.** The page is chosen by a fixed rule, not
by eye: among the figures every cropping tool cropped, the one whose Prajnya
crop is closest to Prajnya's median crop. It shows a typical crop, not a
favourable one.

<picture>
  <source media="(prefers-color-scheme: dark)" srcset="benchmark/plots/compare_crops_dark.png">
  <img src="benchmark/plots/compare_crops_light.png" alt="One page shown four times, with the true figure box and the crop of Prajnya, Docling, Marker and MinerU" width="100%">
</picture>

### What is new in this round

- **Three fields.** 20 biology papers (5 each in biochemistry, biophysics,
  developmental biology and computational biology), 10 physics and 10
  chemistry, from seven journals.
- **Figure crops.** Each figure's true box is found by matching the
  publisher's own image of the figure against the rendered PDF page; each
  tool's crop is compared with it.
- **Formulas.** Display and inline formulas, against the publisher's MathML.
- Prajnya v6.9.0 (output contract 1.6) in place of v6.7.0. The other tools
  are the same versions as in round 1.

### Method

The answer key, the text clean-up and the definitions of every measure
carried over from round 1 are as in [round 1's method](#method-4). Only what is
new or different is listed here; the full protocol is
[`benchmark/PROTOCOL.md`](benchmark/PROTOCOL.md) (amendments A11 and A12).

**Corpus.**

| | |
|---|---|
| Papers | 40 research articles, published 2018–2025, CC BY, from the PMC Open Access subset |
| Fields | a paper's field is the publisher's own subject label: biochemistry 5, biophysics 5, developmental biology 5, computational biology 5, physics 10, chemistry 10 |
| Journals | Nature Communications 9, PNAS 9, Science Advances 6, Scientific Reports 6, PLOS Computational Biology 5, Frontiers in Chemistry 3, Nature 2 |
| Selection | at random, with a fixed seed (`20261123`), from every eligible paper of each journal and field; papers used in Prajnya's development or in round 1 are excluded |
| Size | 509 pages; 249 figures; 20 tables (in 12 papers); 127 display and 719 inline formulas; 2,320 references |

**Tools.**

| configuration | version | licence | network |
|---|---|---|---|
| Prajnya `local` | v6.9.0 (output contract 1.6), llama.cpp b12035 | Apache-2.0 | none |
| Prajnya `online` | same, `--citations online` | | sends the DOI or title to Crossref and OpenAlex |
| GROBID | 0.9.1, CPU | Apache-2.0 | none |
| GROBID consolidated | 0.9.1, header and citation consolidation on | | sends extracted fields to Crossref |
| Docling | 2.151.1, default settings | MIT | none |
| Docling, formulas on | 2.151.1, `--enrich-formula` (amendment A12) | | none |
| Marker | marker-pdf 2.2.0, without the LLM option | Apache-2.0 (code; model weights under their own licence) | none |
| MinerU | 4.2.3 | MinerU Open Source License | none |
| Raw text layer | the PDF's own text, page by page (no tool) | | none |

Settings, as in round 1, are listed in
[`benchmark/tools.lock.md`](benchmark/tools.lock.md).

**Docling's formula reader (amendment A12).** Docling's formula reader is
off by default, and the round's protocol ran every tool at its round-1
settings, so Docling first scored 0 on formulas. That measured a setting,
not what Docling can do. After the scores had been seen, Docling was run
again on the same papers with the reader on. Both runs are reported; they
differ only in the formula scores and the time.

**New measures.**

- **Crop IoU:** the overlap of a tool's crop with the figure's true box,
  divided by the area the two cover together (intersection over union). 1
  is a perfect crop. A figure cropped in several pieces is scored on the box
  around all of them.
- **Crop right:** the share of figures whose crop has an IoU of at least
  0.8.
- A figure's true box is found by sliding the publisher's figure image over
  the page at many sizes; a match below 0.6 counts as "not located" and the
  figure is left out for every tool. 2 of the 249 figures were not located.
  The threshold was fixed on 10 pilot papers, checked by eye, before any
  tool was scored.
- **Display and inline formulas:** each formula is reduced to a sequence of
  symbols (letters, numbers, operators), a tool's LaTeX being converted to
  MathML first, and compared with the key's: 1 minus the edit distance over
  the longer sequence. A tool's formulas are matched to the key's by their
  position in the text. A paper counts only when it has a formula of that
  kind. A tool that marks no formula as such scores 0 on it.

### Full tables

The number after each measure is the papers behind the mean (those that
have the item). `n/s`: the tool does not produce it.

#### Metadata

| | Prajnya local | Prajnya online | GROBID | GROBID consol. |
|---|---|---|---|---|
| title exact (40) | 1.000 | 1.000 | 0.897 | 0.975 |
| authors found (surname F1) (40) | 0.897 | 0.922 | 0.911 | 0.970 |
| author list exact, in order (40) | 0.725 | 0.900 | 0.550 | 0.750 |
| DOI (40) | 0.750 | 0.900 | 0.675 | 0.675 |
| year (40) | 1.000 | 1.000 | 0.550 | 0.900 |
| journal (40) | 0.750 | 0.775 | 0.000 | 0.625 |

#### Body text

| | text layer | Prajnya local | Prajnya online | GROBID | GROBID consol. | Docling | Docling formulas | Marker | MinerU |
|---|---|---|---|---|---|---|---|---|---|
| paragraphs found (coverage) (40) | 0.823 | 0.889 | 0.889 | 0.891 | 0.891 | 0.917 | 0.917 | 0.881 | 0.870 |
| text similarity (40) | 0.544 | 0.741 | 0.741 | 0.874 | 0.874 | 0.656 | 0.656 | 0.812 | 0.824 |
| reading order (Kendall τ) (40) | 0.990 | 0.995 | 0.995 | 0.994 | 0.994 | 0.993 | 0.993 | 0.993 | 0.995 |

#### Figures

| | Prajnya local | Prajnya online | GROBID | GROBID consol. | Docling | Docling formulas | Marker | MinerU |
|---|---|---|---|---|---|---|---|---|
| found under its printed label (40) | 0.973 | 0.973 | 0.938 | 0.938 | 0.873 | 0.873 | 0.629 | 0.766 |
| found by label or by caption (40) | 0.973 | 0.973 | 0.959 | 0.959 | 0.882 | 0.882 | 0.629 | 0.918 |
| kept in one piece (40) | 0.973 | 0.973 | 0.926 | 0.926 | 0.873 | 0.873 | 0.629 | 0.766 |
| caption similarity (40) | 0.874 | 0.874 | 0.903 | 0.903 | 0.848 | 0.848 | 0.834 | 0.886 |
| crop right (IoU ≥ 0.8) (40) | 0.911 | 0.911 | n/s | n/s | 0.835 | 0.835 | 0.610 | 0.335 |
| crop IoU (40) | 0.907 | 0.907 | n/s | n/s | 0.837 | 0.837 | 0.591 | 0.424 |

#### Tables

| | Prajnya local | Prajnya online | GROBID | GROBID consol. | Docling | Docling formulas | Marker | MinerU |
|---|---|---|---|---|---|---|---|---|
| found under its printed label (12) | 0.778 | 0.778 | 0.625 | 0.625 | 0.764 | 0.764 | 0.931 | 0.889 |
| TEDS (cells and structure) (12) | 0.923 | 0.923 | 0.692 | 0.692 | 0.867 | 0.867 | 0.920 | 0.881 |
| TEDS-S (structure only) (12) | 0.982 | 0.982 | 0.787 | 0.787 | 0.905 | 0.905 | 0.951 | 0.930 |

#### Formulas

| | Prajnya local | Prajnya online | GROBID | GROBID consol. | Docling | Docling formulas | Marker | MinerU |
|---|---|---|---|---|---|---|---|---|
| display formulas (21) | 0.889 | 0.889 | 0.289 | 0.289 | 0.000 | 0.757 | 0.635 | 0.906 |
| inline formulas (19) | 0.634 | 0.634 | 0.022 | 0.022 | 0.000 | 0.000 | 0.784 | 0.643 |

#### References

| | Prajnya online | GROBID | GROBID consol. | MinerU |
|---|---|---|---|---|
| entries found (40) | 0.996 | 0.989 | 0.951 | 0.994 |
| precision (40) | 0.996 | 0.982 | 0.944 | 0.995 |
| title right (37) | 0.864 | 0.988 | 0.978 | n/s |
| year right (37) | 0.999 | 0.993 | 0.998 | n/s |
| DOI right (40) | 0.812 | 0.240 | 0.847 | n/s |
| first author right (40) | 0.986 | 0.985 | 0.985 | n/s |

#### In-text links

| | Prajnya local | Prajnya online | GROBID | GROBID consol. |
|---|---|---|---|---|
| citations: precision (40) | n/s | 0.795 | 0.930 | 0.897 |
| citations: recall (40) | n/s | 0.736 | 0.816 | 0.785 |
| figure mentions: precision (40) | 0.870 | 0.870 | 0.714 | 0.714 |
| figure mentions: recall (40) | 0.880 | 0.880 | 0.815 | 0.815 |
| table mentions: precision (11) | 0.773 | 0.773 | 0.660 | 0.660 |
| table mentions: recall (12) | 0.642 | 0.642 | 0.492 | 0.492 |

#### By field

Each tool at its best setting for each measure. The number after a field is
its papers; for tables and formulas only those with the item count.

| | field | Prajnya | GROBID | Docling | Marker | MinerU |
|---|---|---|---|---|---|---|
| figures found | biology (20) | 0.964 | 0.924 | 0.843 | 0.528 | 0.729 |
| figures found | physics (10) | 1.000 | 0.964 | 0.876 | 0.802 | 0.926 |
| figures found | chemistry (10) | 0.963 | 0.941 | 0.930 | 0.659 | 0.680 |
| crop right | biology (20) | 0.932 | n/s | 0.844 | 0.515 | 0.355 |
| crop right | physics (10) | 0.950 | n/s | 0.836 | 0.802 | 0.303 |
| crop right | chemistry (10) | 0.829 | n/s | 0.816 | 0.606 | 0.327 |
| table TEDS | biology (20) | 0.904 | 0.820 | 0.839 | 0.925 | 0.907 |
| table TEDS | physics (10) | 0.908 | 0.688 | 0.884 | 0.957 | 0.894 |
| table TEDS | chemistry (10) | 0.955 | 0.630 | 0.897 | 0.886 | 0.843 |
| display formulas | biology (20) | 0.925 | 0.365 | 0.823 | 0.490 | 0.893 |
| display formulas | physics (10) | 0.880 | 0.218 | 0.783 | 0.802 | 0.956 |
| display formulas | chemistry (10) | 0.845 | 0.281 | 0.610 | 0.598 | 0.848 |
| inline formulas | biology (20) | 0.610 | 0.031 | 0.000 | 0.834 | 0.704 |
| inline formulas | physics (10) | 0.558 | 0.023 | 0.000 | 0.708 | 0.516 |
| inline formulas | chemistry (10) | 0.917 | 0.000 | 0.000 | 0.897 | 0.885 |
| body text similarity | biology (20) | 0.740 | 0.881 | 0.649 | 0.799 | 0.823 |
| body text similarity | physics (10) | 0.672 | 0.809 | 0.609 | 0.783 | 0.771 |
| body text similarity | chemistry (10) | 0.814 | 0.926 | 0.718 | 0.865 | 0.877 |
| reference title right | biology (20) | 0.924 | 0.989 | n/s | n/s | n/s |
| reference title right | physics (10) | 0.852 | 0.988 | n/s | n/s | n/s |
| reference title right | chemistry (10) | 0.738 | 0.985 | n/s | n/s | n/s |
| citations: precision | biology (20) | 0.860 | 0.941 | n/s | n/s | n/s |
| citations: precision | physics (10) | 0.539 | 0.864 | n/s | n/s | n/s |
| citations: precision | chemistry (10) | 0.933 | 0.975 | n/s | n/s | n/s |
| citations: recall | biology (20) | 0.742 | 0.849 | n/s | n/s | n/s |
| citations: recall | physics (10) | 0.577 | 0.741 | n/s | n/s | n/s |
| citations: recall | chemistry (10) | 0.885 | 0.826 | n/s | n/s | n/s |
| figure mentions: recall | biology (20) | 0.902 | 0.839 | n/s | n/s | n/s |
| figure mentions: recall | physics (10) | 0.785 | 0.781 | n/s | n/s | n/s |
| figure mentions: recall | chemistry (10) | 0.930 | 0.799 | n/s | n/s | n/s |

#### Cost (reported, not ranked)

| | seconds per page | median seconds per paper | peak GPU memory | runs on |
|---|---|---|---|---|
| GROBID | 0.21 | 2.7 | none | CPU |
| GROBID consolidated | 4.74 | 61.7 | none | CPU + Crossref |
| Docling | 1.45 | 16.3 | 3.3 GB | GPU |
| Docling, formulas on | 2.43 | 26.4 | 3.8 GB | GPU |
| MinerU | 1.91 | 20.7 | 3.0 GB | GPU |
| Marker | 7.43 | 85.5 | 3.1 GB | GPU (llama.cpp) |
| Prajnya local | 16.50 | 194.2 | 7.8 GB | GPU (llama.cpp) |

Times run from handing the tool a PDF to its finished output, so GROBID
consolidated's time includes its Crossref lookups (consolidation runs inside
GROBID's request). Prajnya `online` adds its Crossref and OpenAlex lookups to
the `local` reading: 372 s for the 50 papers of the round (636 pages), about
0.6 s per page or 7 s per paper; no page is read again. Turning on Docling's
formula reader raises its time from 1.45 to 2.43 s per page.

The sub-fields (5 papers each, too few for firm conclusions) are in
[`benchmark/results/A11_by_field.md`](benchmark/results/A11_by_field.md).

### Determinism

No benchmark paper was run twice in this round (protocol §8: a full
determinism run at every major version of Prajnya). Between major versions,
Prajnya's determinism is checked on its pre-release corpus: for v6.9.0, the
8 research articles of that corpus were processed twice, with the model
server restarted in between, and all 8 outputs were identical. Round 1's
table below covers every tool.

### Strengths and weaknesses

- **Prajnya** finds the most figures under their printed labels and crops
  them most accurately; reads table cells and structure well; reads display
  formulas well in every field; links figure and table mentions most
  completely; and, at `online`, gets title, year, DOI and author order right
  most often. It trails on body-text cleanliness, reference titles, citation
  links (in physics above all) and inline formulas outside chemistry, finds
  fewer tables than Marker or MinerU, and is the slowest and uses the most GPU
  memory.
- **GROBID** gives the cleanest body text, the most accurate reference titles
  and the best citation links, on CPU and at a fraction of the time. It does
  not crop figures, and reads formulas and tables less well.
- **Docling** finds the most body paragraphs and crops figures well. With
  its formula reader on, it reads display formulas; it marks no inline
  formulas.
- **Marker** finds the most tables and reads inline formulas best; it finds
  fewer figures, and its crops are less accurate.
- **MinerU** reads display formulas best and finds most tables; its figure
  crops are the least accurate.

### Scope

- **One machine, 40 papers, three fields.** Born-digital research articles
  from seven journals. Nothing here speaks for scanned documents, books,
  other fields or other hardware.
- **Small samples.** 12 papers have tables, 21 display formulas, 19 inline
  formulas; a mean over few papers moves a lot with one paper. The ranges in
  the plots show this.
- **Three physics papers** have low body-text coverage for every tool
  (0.23 to 0.68 for Prajnya, close to that for the others); the key there
  holds text the PDF does not show as body text.
- **Not scored:** table and formula crops, image quality, downstream use
  such as search or question answering.
- **Prajnya's authors ran this benchmark.** The fixed protocol, the blind
  draw and the published code are there so that anyone can check it. The
  other tools' maintainers are welcome to correct any setting; a correction
  leads to a new run.

### Reproducing round 2

From the repository root, set up as in [Reproducing](#reproducing):

```
python benchmark/corpus_tools/fetch_corpus.py --manifest MANIFEST_A11.tsv
python benchmark/ground_truth/jats_to_common.py MANIFEST_A11.tsv
python benchmark/ground_truth/locate_key_figures.py --manifest MANIFEST_A11.tsv --role scored
python benchmark/runners/run_tools.py --run a11 --manifest MANIFEST_A11.tsv
python benchmark/harness/run_scoring.py --run a11 --manifest MANIFEST_A11.tsv --role scored --a11
python benchmark/harness/a11_report.py
python benchmark/harness/by_field.py
python benchmark/harness/plots.py
```

## Round 1: v6.7.0, 2026-11-20

40 biology papers from five publishers, Prajnya v6.7.0. Kept as published; its method section defines the measures both rounds share.

### Method

**Answer key.** For every paper in PubMed Central, the publisher deposits a
structured version of the article (JATS XML) next to the PDF. It marks the
title, authors, every paragraph, figure, table and reference, and which
reference each in-text citation points to. That XML is the answer key. Every
tool's output is converted to one common format and compared with it.

**Corpus.**

| | |
|---|---|
| Papers | 40 research articles in biology, published 2018–2025, CC BY, from the PMC Open Access subset |
| Publishers | Frontiers, PLOS, eLife, Nature Communications, Cell Press: 8 papers each |
| Selection | at random, with a fixed seed (`20261120`), from every eligible paper of each publisher; papers used at any point in Prajnya's development are excluded |
| Blind | the papers were drawn after the protocol and the scoring code were fixed; nobody looked at them, or at any tool's output on them, before the scores were written |
| Size | 761 pages; 1,755 body paragraphs; 264 figures; 24 tables (in 17 papers); 2,750 references; 4,137 in-text citations; 1,438 figure mentions; 50 table mentions |
| Layouts | 23 two-column and 17 one-column papers; 20 with numbered and 20 with author-year citations |

**Tools.** Each tool is run as its maintainers ship it, with its default
settings; the few settings needed to run on this machine are listed in
[`benchmark/tools.lock.md`](benchmark/tools.lock.md).

| configuration | version | network |
|---|---|---|
| Prajnya `local` | v6.7.0 (output contract 1.3), llama.cpp b12035 | none |
| Prajnya `online` | same, `--citations online` | sends the DOI or title to Crossref and OpenAlex |
| GROBID | 0.9.1, CPU | none |
| GROBID consolidated | 0.9.1, header and citation consolidation on | sends extracted fields to Crossref |
| Docling | 2.151.1 | none |
| Marker | marker-pdf 2.2.0, without the LLM option | none |
| MinerU | 4.2.3 | none |
| Raw text layer | the PDF's own text, page by page (no tool) | none |

- *Prajnya `local`* reads everything from the PDF on the machine. *Prajnya
  `online`* adds the reference list and in-text citation links, looked up from
  the paper's DOI. Both levels read the same pages, so their body, figure and
  table scores are identical.
- *GROBID consolidated* checks the header and each reference against Crossref
  and corrects them from its answers.
- The *raw text layer* is a reference row for body text: what plain text
  extraction gives with no tool.

**Machine.** One laptop: Intel Core i7-13620H, 32 GB RAM, NVIDIA RTX 4070
Laptop GPU (8 GB), Windows 11. Each tool ran alone, with no other model loaded.

**Reading the numbers.**

- Every score is between 0 and 1 (1 is a perfect match with the key) and is a
  **mean over papers**: each paper is scored, then the 40 scores are averaged.
  The number of papers behind each mean is in the full tables.
- Text is compared after the same clean-up on both sides: Unicode normalised,
  ligatures expanded, dashes and quotation marks unified, words broken at a
  line end rejoined, whitespace collapsed, markup removed.
- **Text similarity** is 1 minus the edit distance (the number of characters
  inserted, deleted or changed to turn one text into the other) divided by
  the length of the longer text.
- **`n/s` means not supported**: the tool does not produce that field. It is
  not a zero and is not averaged as one.
- A paper a tool fails on counts as an empty output, against that tool. No
  tool failed on any of the 40 papers.
- **Cost is reported, not ranked.** The tools differ in size and design.
- A low score in a field a tool was not built for is not a verdict on the tool.

### Results

#### Metadata

| | Prajnya local | Prajnya online | GROBID | GROBID consol. |
|---|---|---|---|---|
| title exact | 0.975 | 1.000 | 0.825 | 0.975 |
| authors found (surname F1) | 0.945 | 0.952 | 0.943 | 1.000 |
| author list exact, in order | 0.650 | 0.650 | 0.450 | 1.000 |
| DOI | 0.975 | 0.975 | 0.975 | 0.975 |
| year | 1.000 | 1.000 | 0.800 | 1.000 |
| journal | 1.000 | 1.000 | 0.000 | 0.975 |

- **Title exact:** 1 if the title matches the key's exactly, ignoring case
  and punctuation; otherwise 0.
- **Authors found (surname F1):** the tool's author surnames compared with
  the key's, ignoring case and accents. *Precision* is the share of the
  tool's surnames that are in the key; *recall* is the share of the key's
  surnames the tool found; *F1* combines the two (2PR / (P + R)), so it is 1
  only when every author is found and none is added.
- **Author list exact, in order:** 1 only when the whole list matches, every
  surname in the published order; one misread, missing or extra name makes it
  0.
- **DOI:** 1 if the paper's DOI is exactly right.
- **Year:** 1 if the year matches the earliest publication date in the key
  (usually the online date).
- **Journal:** 1 if the journal's name matches its full title or one of its
  official abbreviations.

Docling, Marker and MinerU do not extract bibliographic metadata.

#### Body text

| | text layer | Prajnya | GROBID | Docling | Marker | MinerU |
|---|---|---|---|---|---|---|
| paragraphs found (coverage) | 0.884 | 0.960 | 0.891 | 0.956 | 0.919 | 0.949 |
| text similarity | 0.473 | 0.727 | 0.846 | 0.542 | 0.715 | 0.734 |
| reading order (Kendall τ) | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 | 1.000 |

- **Paragraphs found (coverage):** the share of the key's body paragraphs
  that appear in the tool's text in one piece, with a text similarity of at
  least 0.8. The tool may split or merge paragraphs differently; each key
  paragraph is located in the tool's text wherever it falls.
- **Text similarity:** the tool's whole body text compared with the key's
  whole body text. Unlike coverage, it also counts against a tool everything
  mixed into the body that is not body text: running heads, page numbers,
  footnotes, figure captions, the reference list.
- **Reading order (Kendall τ):** whether the paragraphs found come in the
  key's order. 1 means the same order; 0 would mean no relation.

Only GROBID returns a separate abstract (similarity 0.701, 39 papers).

#### Figures

| | Prajnya | GROBID | Docling | Marker | MinerU |
|---|---|---|---|---|---|
| found under its printed label | 0.935 | 0.876 | 0.746 | 0.684 | 0.635 |
| found by label or by caption | 0.935 | 0.914 | 0.768 | 0.689 | 0.806 |
| multi-panel figure kept in one piece | 0.935 | 0.801 | 0.746 | 0.684 | 0.635 |
| caption similarity | 0.785 | 0.831 | 0.672 | 0.646 | 0.762 |

- **Found under its printed label:** the share of the paper's figures that
  the tool returns with the right label ("Figure 3"). This is what lets a
  reader, or a search system, find "Figure 3" when the text cites it.
- **Found by label or by caption:** as above, but a figure the tool returned
  without a label also counts when its caption matches the key's (similarity
  of at least 0.8).
- **Kept in one piece:** the share of the paper's figures that the tool
  returns as exactly one object, not split into its panels and not merged
  with a neighbour.
- **Caption similarity:** for each figure found, the tool's caption compared
  with the key's (the label itself is left out), averaged over figures.

Every tool scored 1.000 on precision: none gave a figure a label the paper
does not have.

#### Tables

17 of the 40 papers have tables (24 tables, all with cells in the key).

| | Prajnya | GROBID | Docling | Marker | MinerU |
|---|---|---|---|---|---|
| found under its printed label | 0.892 | 0.706 | 0.696 | 0.892 | 0.814 |
| TEDS (cells and structure) | 0.942 | 0.606 | 0.960 | 0.883 | 0.947 |
| TEDS-S (structure only) | 0.974 | 0.648 | 0.964 | 0.921 | 0.958 |

- **Found under its printed label:** the share of the paper's tables that the
  tool returns with the right label ("Table 2").
- **TEDS (cells and structure):** Tree-Edit-Distance-based Similarity, the
  standard table measure. Both tables are written as trees of rows and cells;
  the score is 1 minus the number of edits (cells added, removed, or with
  different text) needed to turn one into the other, relative to the larger
  table. 1 means the same rows, columns, merged cells and cell text.
- **TEDS-S (structure only):** the same, ignoring the text in the cells: are
  the rows, columns and merged cells right?

TEDS is computed on the tables a tool found, so a tool that finds fewer
tables is scored on fewer (Prajnya 16 papers, Docling 13, MinerU 15). All
tools scored 1.000 on precision.

#### References

| | Prajnya online | GROBID | GROBID consol. | MinerU |
|---|---|---|---|---|
| entries found | 0.997 | 0.991 | 0.972 | 0.999 |
| precision | 0.994 | 0.983 | 0.965 | 0.988 |
| title right | 0.963 | 0.988 | 0.977 | n/s |
| year right | 0.998 | 0.982 | 0.982 | n/s |
| DOI right | 0.915 | 0.663 | 0.935 | n/s |
| first author right | 0.998 | 0.985 | 0.988 | n/s |

- **Entries found:** the share of the key's reference list that the tool
  returns. A tool's entry is paired with a key entry by DOI; failing that, by
  title (similarity of at least 0.9) and year; failing that, by the entry's
  whole text (at least 0.8 of its words in common).
- **Precision:** the share of the tool's entries that pair with a real entry
  (an entry split in two, or text that is not a reference, lowers it).
- **Title, year, DOI, first author right:** over the paired entries, the
  share whose field is right (a title counts as right at a similarity of at
  least 0.9).

MinerU lists reference entries as printed text without splitting them into
fields, so it is scored on finding them only. Prajnya builds its reference
list at the `online` level, from the publisher's deposit checked against the
list printed in the PDF; at `local` it builds none.

#### In-text links

| | Prajnya | GROBID | GROBID consol. |
|---|---|---|---|
| citations: precision | 0.939 (online) | 0.964 | 0.948 |
| citations: recall | 0.829 (online) | 0.894 | 0.880 |
| figure mentions: precision | 0.896 | 0.728 | 0.728 |
| figure mentions: recall | 0.919 | 0.788 | 0.788 |
| table mentions: precision | 0.896 | 0.643 | 0.643 |
| table mentions: recall | 0.826 | 0.596 | 0.596 |

A *link* ties a place in the text to what it points at: a citation such as
"[12]" or "(Smith et al., 2020)" to its entry in the reference list, a
mention such as "Fig. 3B" to Figure 3, "Table 2" to Table 2. These links are
what let a reader, or a search system, follow a claim to its source or its
evidence.

- **Precision:** of the links the tool made, the share that point to the
  right target *in the right paragraph*.
- **Recall:** of the links in the key, the share the tool made correctly.
- A citation of several sources ("[3–7]") counts as one link per source.
  A link to the right target in the wrong paragraph counts as wrong.

Prajnya links citations at `online` only, and figure and table mentions at
both levels. Its citation precision is over 36 papers: on 4 (three Frontiers,
one Nature Communications) it linked no citation, which counts against its
recall.

#### By publisher

The publisher matters as much as the tool. Two examples (each cell is a mean
over that publisher's 8 papers, or over those of them with tables):

| citation recall | Cell Press | Frontiers | Nature Comms | PLOS | eLife |
|---|---|---|---|---|---|
| Prajnya online | 0.834 | 0.591 | 0.829 | 0.970 | 0.919 |
| GROBID | 0.907 | 0.904 | 0.799 | 0.988 | 0.873 |

| table TEDS | Cell Press | Frontiers | Nature Comms | PLOS | eLife |
|---|---|---|---|---|---|
| Prajnya | 0.983 | 0.939 | 0.868 | 0.978 | 0.973 |
| GROBID | 0.926 | 0.692 | 0.590 | 0.354 | 0.215 |
| Docling | – | 0.979 | 0.945 | 0.946 | 0.936 |
| Marker | 1.000 | 0.923 | 0.782 | 0.953 | 0.732 |
| MinerU | 0.983 | 0.943 | 0.824 | 0.995 | 0.999 |

Frontiers prints author-year citations, and Prajnya misses many of them
there. Docling did not find the one Cell Press table, so it has no TEDS
there. The full tables break body text, figures, references and citations
down by publisher for every tool.

#### Cost (reported, not ranked)

| | seconds per page | median seconds per paper | peak GPU memory | runs on |
|---|---|---|---|---|
| GROBID | 0.17 | 3.1 | none | CPU |
| GROBID consolidated | 3.15 | 59.6 | none | CPU + Crossref |
| Docling | 1.06 | 20.1 | 2.9 GB | GPU |
| MinerU | 1.22 | 21.0 | 3.3 GB | GPU |
| Marker | 6.28 | 116.5 | 3.3 GB | GPU (llama.cpp) |
| Prajnya local | 11.08 | 174.8 | 7.9 GB | GPU (llama.cpp) |

- **Seconds per page:** the tool's total time over the 40 papers divided by
  their 761 pages, timed from handing the tool a PDF to its finished output.
- **Median seconds per paper:** half the papers took less, half more.
- **Peak GPU memory:** the most GPU memory in use while the tool ran, read
  every second, for the whole card.

Prajnya `online` adds about 5 s per paper (Crossref and OpenAlex lookups; no
page is read again). GROBID consolidated's time is mostly waiting for
Crossref.

#### Determinism

| | identical outputs (of 40) | what changed |
|---|---|---|
| Raw text layer | 40 | |
| Prajnya local | 40 | |
| Prajnya online | 40 | |
| GROBID | 40 | |
| GROBID consolidated | 22 | reference lists (Crossref's answers) |
| Docling | 40 | |
| Marker | 21 | body text, figures, tables |
| MinerU | 37 | body text, figures |

Every tool processed the same 40 papers a second time, with its server
restarted in between. **Identical outputs** counts the papers whose converted
output was exactly the same both times; **what changed** names the parts that
differed on the others. A tool that gives the same answer every time can be
checked once and trusted; one that does not needs its output kept.

On 10 further papers used while building the benchmark, Prajnya's output
differed on one page of one paper: which of two overlapping captions was
marked as outside the body text depended on the order in which Python
iterates a set of strings. Its body similarity moved by 0.0005.

### Strengths and weaknesses

- **Prajnya** finds figures and tables under their printed labels most
  often, reads table cells and structure well, links figure and table
  mentions most completely, and gets title, year and journal right offline.
  It trails on body-text cleanliness, author order, citation recall
  (author-year styles above all) and caption completeness. It is also the
  slowest and uses the most GPU memory.
- **GROBID** gives the cleanest body text, the highest citation-link scores,
  and, with consolidation, every author in order, on CPU and at a small
  fraction of the cost. Its tables are weaker, and offline it returns no
  journal.
- **Docling** and **MinerU** read table cells very well and find most
  paragraphs, at about 1 s per page. MinerU's text is cleaner and it lists
  references; neither extracts metadata or in-text links.
- **Marker** finds tables as often as Prajnya, and its body text is close to
  MinerU's. Its output changed between the two runs on about half the papers.

### Scope

- **One machine, 40 papers, one field.** Born-digital biology research
  articles from five publishers. Nothing here speaks for scanned documents,
  books, other fields or other hardware.
- **The answer key is the publisher's XML, not the PDF.** Where the two differ
  (a footnote, a formula, a supplementary item), every tool is scored against
  the XML.
- **Not scored in this version:** the image quality of figure and table
  crops, formulas, and downstream use such as search or question answering.
  Figures are scored on whether they are found, labelled, captioned and kept
  in one piece; tables on their cells and structure.
- **Prajnya's authors ran this benchmark.** The fixed protocol, the blind
  selection and the published code are there so that anyone can check it.
  The other tools' maintainers are welcome to correct any setting; a
  correction leads to a new run.

**The next version** ([round 2](#round-2-v690-2026-11-23)) will score figure crops (against the publisher's own
figure images) and formulas (against the publisher's MathML), and will draw
from several fields: 20 biology, 10 physics and 10 chemistry papers.

### Reproducing

Everything needed is in [`benchmark/`](benchmark/):

| path | what it holds |
|---|---|
| `PROTOCOL.md` | the full protocol: answer key, normalisation, every metric's definition |
| `tools.lock.md` | each tool's version, licence, environment and settings |
| `corpus/MANIFEST.tsv` | every paper: PMC version, DOI, publisher, licence, pages, layout flags and role (`scored`: the 40 reported here; `pilot`: 10 papers used to build the harness; `seen`: an earlier draw used during development, not reported) |
| `corpus_tools/fetch_corpus.py` | downloads each listed paper's PDF and XML, by exact version, from PMC |
| `corpus_tools/build_manifest.py` | the random draw itself (listing, eligibility checks, seed) |
| `ground_truth/jats_to_common.py` | turns each paper's XML into the answer key |
| `runners/run_tools.py` | runs each tool on each paper, alone, and logs time, GPU and RAM; `run_mineru.py` is MinerU's wrapper |
| `adapters/` | one converter per tool, from its own output to the common format |
| `harness/` | scoring (`run_scoring.py`, `metrics.py`), text alignment (`align.py`), table similarity (`teds.py`) and the tables (`report.py`) |
| `results/` | every metric for every tool, overall and by publisher |

From the repository root, with each tool installed as in `tools.lock.md` and
its location given in `.env` or the environment (`BENCH_ENV_ROOT`, the folder
holding one environment per tool; `BENCH_PRAJNYA_ENV`; `BENCH_LLAMA_SERVER`;
optionally `BENCH_DOCKER`):

```
python benchmark/corpus_tools/fetch_corpus.py
python benchmark/ground_truth/jats_to_common.py
python benchmark/runners/run_tools.py --run 1 --roles scored
python benchmark/runners/run_tools.py --run 2 --roles scored
python benchmark/harness/run_scoring.py --run 1 --role scored
python benchmark/harness/report.py --run 1 --role scored --key key --second 2
```

The two runs give the determinism table. Raw outputs and per-paper scores are
written to `benchmark/outputs/`.
