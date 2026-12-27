# Contract examples

Two kinds of example live here. Both follow `../prajnya_document.schema.json`.

| file | what it is |
|---|---|
| `citations_online.json` | hand-written: a reference list and linked in-text marks |
| `citations_local_file_name.json` | hand-written: a document cited by its file name |
| `frontiers_acidovorax_hrp/` | **real output**, one open-access paper processed end to end |

## `frontiers_acidovorax_hrp/`: a real document

Prajnya's output for one 12-page research article, exactly as the run wrote it,
except one value: `profile.pdf_path` (the PDF's location on the machine that
ran it) is replaced by a placeholder. The paper is one of the 40 scored papers
of round 1 of the benchmark ([`../../BENCHMARK.md`](../../BENCHMARK.md)); this
is the v6.14.0 output.

```
frontiers_acidovorax_hrp/
├── PMC5880930.v6.json                   the document JSON (contract 1.13)
├── figures/PMC5880930/manifest.json     all 8 figures (captions, boxes, labels)
├── figures/PMC5880930/p*_fig*.png       their 10 crops (Figure 7 has one per panel)
├── tables/PMC5880930/manifest.json      the table, with its rebuilt grid
└── tables/PMC5880930/p3_tab1.png        its crop
```

The folder keeps the layout of a run directory, so every `image_path` in the
manifests is relative to this folder, and every crop is included. The PDF
itself is not: get it from the link below.

Processed by v6.14.0 at citation level `online`, with the shipped model
presets. In it:

- **pages:** the title page (`two_shot_title_page`: its text from the text
  layer, its metadata read by a vision model), 4 pages from the text layer
  (`pymupdf`), 6 full-page vision reads (`glm_fullpage`), and 1 page
  repaired from its table's own crop (`glm_repair`);
- **status:** `success`, no failed pages;
- **abstract and running text:** the abstract is in its own `abstract` field.
  Page 1's `body` begins at the Introduction: the title block and the abstract
  are marked in `outside_body`, and so are the acknowledgements and the other
  notes after the article. `content` keeps all of it;
- **metadata:** title, journal, year and DOI, confirmed by Crossref; 8
  authors in order (each with its surname apart in `author_names`), taken
  from Crossref's record and the same as the printed list. (Versions 6.9 to
  6.12 wrote "Tingchang Zhao" for the second author, Mei Zhao: a fault in
  Prajnya's handling of co-authors who share a surname, corrected in v6.13.0.
  An earlier version of this page blamed Crossref's record, which is right);
- **figures and tables:** all 8 figures under their printed labels, and
  Table 1 with its grid;
- **mentions:** 12 figure mentions and 1 table mention, every one linked;
  6 mentions of supplementary figures are counted and left unlinked, as the
  contract specifies;
- **citations:** a reference list of 65 entries (Crossref, checked against the
  65 printed in the PDF), and 100 author–year citations, each linked to its
  entries; 8 of them carry `content_offset: null` (allowed by the contract: the
  citation was not found exactly once in its page's text);
- **text repairs** (`document_info.text_repairs`): nothing repaired; two
  symbols the font gave no character for (pages 5 and 11) are listed, not
  changed.

**Crops.** Every crop holds its whole figure or panel and no caption text.
Figure 7 is stored as three crops, one per panel, under one printed label;
v6.12.0 stored it as one. In the
v6.7.0 output four did not (Figure 1 included its caption, Figure 3 cut off
the labels of its leaf photograph, Figure 6 cut panel B in half, Figure 7 held
only panel C); the crop fit of v6.8.0 corrected them. Crop accuracy is scored
by the benchmark from round 2 on.

### Attribution

Zhang X, Zhao M, Yan J, Yang L, Yang Y, Guan W, Walcott R, Zhao T (2018).
Involvement of hrpX and hrpG in the Virulence of *Acidovorax citrulli* Strain
Aac5, Causal Agent of Bacterial Fruit Blotch in Cucurbits. *Front. Microbiol.*
9:507. doi:[10.3389/fmicb.2018.00507](https://doi.org/10.3389/fmicb.2018.00507).
Licence: [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/).

Original: <https://www.frontiersin.org/articles/10.3389/fmicb.2018.00507/full>,
also in PubMed Central as PMC5880930.

The text, figures and table derived from the article remain under CC BY 4.0;
the derivation is the processing described above.
