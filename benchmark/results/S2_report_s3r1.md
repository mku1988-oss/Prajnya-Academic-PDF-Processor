# Benchmark series 3, run s3r1: complete results

90 papers, one pass. Scores are averages over papers, 0 to 1, higher is better unless marked (lower is better). Bold = best tool in the row (the raw PDF text is a reference, not a tool). `–` = the tool does not produce this. A title, reference list or citation links missing for one paper count as zero (amendment A19).

Not comparable with earlier rounds: the papers are different.

## Time

| Tool | Total | Seconds per page |
|---|---|---|
| Prajnya | 160 min | 7.5 |
| GROBID online | 202 min | 9.4 |
| MinerU | 23 min | 1.1 |
| Marker | 80 min | 3.7 |
| Docling | 24 min | 1.1 |
| Prajnya online (lookups only, on top of Prajnya) | 8 min | – |

GROBID online: 6 min before the online lookup, 195 min waiting for Crossref (5384 requests). Papers were sent one at a time, so this is not GROBID's fastest way of working.

## Title page

| Measure | Prajnya | Prajnya online | GROBID online | Docling | Marker | MinerU | Raw PDF text |
|---|---|---|---|---|---|---|---|
| Title exactly right | **0.967** | 0.944 | 0.922 | – | – | – | – |
| Title similarity | **0.984** | 0.983 | 0.962 | – | – | – | – |
| Authors right | 0.971 | **0.998** | 0.995 | – | – | – | – |
| Author list right and in order | 0.867 | **0.978** | 0.944 | – | – | – | – |
| DOI right | 0.900 | **1.000** | 0.867 | – | – | – | – |
| Year right | 0.944 | **0.989** | 0.956 | – | – | – | – |
| Journal right | 0.878 | **0.922** | 0.833 | – | – | – | – |
| Abstract similarity | **0.970** | **0.970** | 0.845 | – | – | – | – |

## Body text

| Measure | Prajnya | Prajnya online | GROBID online | Docling | Marker | MinerU | Raw PDF text |
|---|---|---|---|---|---|---|---|
| Paragraphs found | 0.871 | 0.871 | 0.862 | **0.891** | 0.873 | 0.849 | 0.815 |
| Text similarity | **0.889** | **0.889** | 0.886 | 0.628 | 0.792 | 0.791 | 0.527 |
| Paragraphs kept whole | 0.739 | 0.739 | **0.742** | 0.712 | 0.607 | 0.579 | 0.765 |
| Reading order | 0.996 | 0.996 | **0.997** | **0.997** | **0.997** | 0.996 | 0.996 |
| Page headers/footers left in the text, per 10 pages (lower is better) | 0.392 | 0.392 | 1.241 | 0.365 | **0.276** | 0.338 | 20.357 |
| Share of captions mixed into the text (lower is better) | 0.074 | 0.074 | 0.120 | **0.036** | 0.077 | 0.048 | 0.985 |
| Share of tables mixed into the text (lower is better) | **0.105** | **0.105** | 0.380 | 0.113 | 0.124 | 0.124 | 0.991 |

## Figures

| Measure | Prajnya | Prajnya online | GROBID online | Docling | Marker | MinerU | Raw PDF text |
|---|---|---|---|---|---|---|---|
| Figures found | **0.965** | **0.965** | 0.886 | 0.907 | 0.642 | 0.745 | – |
| Found figures that are real | 0.997 | 0.997 | **1.000** | **1.000** | **1.000** | **1.000** | – |
| Caption similarity | **0.936** | **0.936** | 0.874 | 0.881 | 0.879 | 0.904 | – |
| Multi-panel figures kept together | **0.965** | **0.965** | 0.818 | 0.907 | 0.642 | 0.745 | – |
| Figures found, also matching by caption text | **0.965** | **0.965** | 0.911 | 0.907 | 0.642 | 0.908 | – |
| Overlap of the crop with the true figure | **0.887** | **0.887** | – | 0.852 | 0.597 | 0.383 | – |
| Crops that are right | **0.898** | **0.898** | – | 0.859 | 0.616 | 0.288 | – |

## Tables

| Measure | Prajnya | Prajnya online | GROBID online | Docling | Marker | MinerU | Raw PDF text |
|---|---|---|---|---|---|---|---|
| Tables found | 0.918 | 0.918 | 0.712 | 0.704 | **0.925** | 0.876 | – |
| Found tables that are real | **1.000** | **1.000** | 0.981 | **1.000** | **1.000** | **1.000** | – |
| Table content and structure | 0.893 | 0.893 | 0.647 | 0.892 | **0.923** | 0.905 | – |
| Table structure only | 0.924 | 0.924 | 0.706 | 0.916 | **0.947** | 0.925 | – |

## References and in-text citations

| Measure | Prajnya | Prajnya online | GROBID online | Docling | Marker | MinerU | Raw PDF text |
|---|---|---|---|---|---|---|---|
| References found | – | **0.980** | 0.942 | – | – | 0.965 | – |
| Found references that are real | – | 0.960 | 0.930 | – | – | **0.990** | – |
| Reference title right | – | **0.973** | 0.952 | – | – | – | – |
| Reference year right | – | **0.998** | 0.995 | – | – | – | – |
| Reference DOI right | – | **0.903** | 0.835 | – | – | – | – |
| Reference first author right | – | **0.986** | **0.986** | – | – | – | – |
| In-text citations noticed | – | 0.764 | **0.890** | – | – | – | – |
| Noticed citations linked to the right reference | – | **0.922** | 0.837 | – | – | – | – |
| In-text citations found and linked | – | 0.754 | **0.778** | – | – | – | – |
| Citation links that are right | – | 0.847 | **0.881** | – | – | – | – |

## Mentions of figures and tables in the text

| Measure | Prajnya | Prajnya online | GROBID online | Docling | Marker | MinerU | Raw PDF text |
|---|---|---|---|---|---|---|---|
| Figure mentions found | **0.861** | **0.861** | 0.754 | – | – | – | – |
| Figure mention links right | **0.866** | **0.866** | 0.695 | – | – | – | – |
| Table mentions found | **0.821** | **0.821** | 0.617 | – | – | – | – |
| Table mention links right | **0.853** | **0.853** | 0.744 | – | – | – | – |

## Formulas

| Measure | Prajnya | Prajnya online | GROBID online | Docling | Marker | MinerU | Raw PDF text |
|---|---|---|---|---|---|---|---|
| Formulas on their own line | 0.741 | 0.741 | 0.332 | 0.730 | 0.766 | **0.871** | – |
| Formulas inside the text | 0.636 | 0.636 | 0.019 | 0.001 | **0.745** | 0.695 | – |

## By field

### Paragraphs found

| Field | Prajnya | Prajnya online | GROBID online | Docling | Marker | MinerU |
|---|---|---|---|---|---|---|
| Biology | **0.956** | **0.956** | 0.924 | **0.956** | 0.940 | 0.929 |
| Physics | 0.678 | 0.678 | 0.675 | **0.706** | 0.683 | 0.661 |
| Chemistry | 0.901 | 0.901 | 0.929 | **0.953** | 0.933 | 0.886 |

### Text similarity

| Field | Prajnya | Prajnya online | GROBID online | Docling | Marker | MinerU |
|---|---|---|---|---|---|---|
| Biology | 0.880 | 0.880 | **0.889** | 0.628 | 0.790 | 0.795 |
| Physics | **0.868** | **0.868** | 0.837 | 0.613 | 0.760 | 0.757 |
| Chemistry | 0.926 | 0.926 | **0.929** | 0.641 | 0.827 | 0.816 |

### Figures found

| Field | Prajnya | Prajnya online | GROBID online | Docling | Marker | MinerU |
|---|---|---|---|---|---|---|
| Biology | **0.984** | **0.984** | 0.890 | 0.903 | 0.682 | 0.737 |
| Physics | **0.962** | **0.962** | 0.875 | 0.917 | 0.621 | 0.768 |
| Chemistry | **0.929** | **0.929** | 0.888 | 0.905 | 0.577 | 0.737 |

### Crops that are right

| Field | Prajnya | Prajnya online | Docling | Marker | MinerU |
|---|---|---|---|---|---|
| Biology | **0.936** | **0.936** | 0.898 | 0.682 | 0.276 |
| Physics | **0.888** | **0.888** | 0.820 | 0.575 | 0.246 |
| Chemistry | **0.826** | **0.826** | 0.817 | 0.519 | 0.361 |

### Tables found

| Field | Prajnya | Prajnya online | GROBID online | Docling | Marker | MinerU |
|---|---|---|---|---|---|---|
| Biology | **0.898** | **0.898** | 0.587 | 0.694 | **0.898** | 0.824 |
| Physics | 0.833 | 0.833 | **1.000** | 0.833 | 0.833 | **1.000** |
| Chemistry | 0.980 | 0.980 | 0.850 | 0.683 | **1.000** | 0.933 |

### Table content and structure

| Field | Prajnya | Prajnya online | GROBID online | Docling | Marker | MinerU |
|---|---|---|---|---|---|---|
| Biology | 0.888 | 0.888 | 0.566 | 0.878 | **0.906** | 0.869 |
| Physics | 0.857 | 0.857 | 0.781 | 0.941 | **0.951** | 0.876 |
| Chemistry | 0.913 | 0.913 | 0.719 | 0.901 | 0.943 | **0.971** |

### References found

| Field | Prajnya online | GROBID online | MinerU |
|---|---|---|---|
| Biology | **0.995** | 0.974 | 0.984 |
| Physics | **0.960** | 0.928 | 0.948 |
| Chemistry | **0.973** | 0.895 | 0.944 |

### In-text citations found and linked

| Field | Prajnya online | GROBID online |
|---|---|---|
| Biology | **0.855** | 0.826 |
| Physics | 0.652 | **0.698** |
| Chemistry | 0.663 | **0.765** |

## How many papers are behind each average

A paper without, for example, any table is left out of the table scores.

| Measure | Prajnya | Prajnya online | GROBID online | Docling | Marker | MinerU | Raw PDF text |
|---|---|---|---|---|---|---|---|
| Title exactly right | 90 | 90 | 90 | – | – | – | – |
| Title similarity | 90 | 90 | 90 | – | – | – | – |
| Authors right | 90 | 90 | 90 | – | – | – | – |
| Author list right and in order | 90 | 90 | 90 | – | – | – | – |
| DOI right | 90 | 90 | 90 | – | – | – | – |
| Year right | 90 | 90 | 90 | – | – | – | – |
| Journal right | 90 | 90 | 90 | – | – | – | – |
| Abstract similarity | 87 | 87 | 83 | – | – | – | – |
| Paragraphs found | 90 | 90 | 90 | 90 | 90 | 90 | 90 |
| Text similarity | 90 | 90 | 90 | 90 | 90 | 90 | 90 |
| Paragraphs kept whole | 90 | 90 | 90 | 90 | 90 | 90 | 90 |
| Reading order | 90 | 90 | 90 | 90 | 90 | 90 | 90 |
| Page headers/footers left in the text, per 10 pages | 90 | 90 | 90 | 90 | 90 | 90 | 90 |
| Share of captions mixed into the text | 87 | 87 | 87 | 87 | 87 | 87 | 87 |
| Share of tables mixed into the text | 31 | 31 | 31 | 31 | 31 | 31 | 31 |
| Figures found | 87 | 87 | 87 | 87 | 87 | 87 | – |
| Found figures that are real | 86 | 86 | 86 | 87 | 82 | 86 | – |
| Caption similarity | 86 | 86 | 86 | 87 | 82 | 86 | – |
| Multi-panel figures kept together | 87 | 87 | 87 | 87 | 87 | 87 | – |
| Figures found, also matching by caption text | 87 | 87 | 87 | 87 | 87 | 87 | – |
| Overlap of the crop with the true figure | 87 | 87 | – | 87 | 87 | 87 | – |
| Crops that are right | 87 | 87 | – | 87 | 87 | 87 | – |
| Tables found | 31 | 31 | 31 | 31 | 31 | 31 | – |
| Found tables that are real | 30 | 30 | 26 | 26 | 31 | 29 | – |
| Table content and structure | 30 | 30 | 25 | 26 | 31 | 29 | – |
| Table structure only | 30 | 30 | 25 | 26 | 31 | 29 | – |
| References found | – | 90 | 90 | – | – | 90 | – |
| Found references that are real | – | 90 | 90 | – | – | 90 | – |
| Reference title right | – | 81 | 79 | – | – | – | – |
| Reference year right | – | 82 | 82 | – | – | – | – |
| Reference DOI right | – | 90 | 90 | – | – | – | – |
| Reference first author right | – | 90 | 90 | – | – | – | – |
| In-text citations noticed | – | 90 | 90 | – | – | – | – |
| Noticed citations linked to the right reference | – | 78 | 90 | – | – | – | – |
| In-text citations found and linked | – | 90 | 90 | – | – | – | – |
| Citation links that are right | – | 78 | 90 | – | – | – | – |
| Figure mentions found | 87 | 87 | 87 | – | – | – | – |
| Figure mention links right | 86 | 86 | 86 | – | – | – | – |
| Table mentions found | 30 | 30 | 30 | – | – | – | – |
| Table mention links right | 29 | 29 | 25 | – | – | – | – |
| Formulas on their own line | 44 | 44 | 44 | 44 | 44 | 44 | – |
| Formulas inside the text | 38 | 38 | 38 | 38 | 38 | 38 | – |

## Failure examples

The worst paper for every measure and tool: [A14_failures_s3r1.md](A14_failures_s3r1.md).
