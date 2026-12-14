# Benchmark series 2, run s2r1: complete results

90 papers, one pass. Scores are averages over papers, 0 to 1, higher is better unless marked (lower is better). Bold = best tool in the row (the raw PDF text is a reference, not a tool). `–` = the tool does not produce this. A title, reference list or citation links missing for one paper count as zero (amendment A19; in this round only for Prajnya, which took PMC7803741 for a book).

Not comparable with rounds 1 to 3: the papers are different.

## Time

| Tool | Total | Seconds per page |
|---|---|---|
| Prajnya | 176 min | 6.2 |
| GROBID | 6 min | 0.2 |
| GROBID online | 86 min | 3.0 |
| MinerU | 32 min | 1.1 |
| Marker | 98 min | 3.5 |
| Docling | 17 min | 0.6 |
| Prajnya online (lookups only, on top of Prajnya) | 6 min | – |

## Title page

| Measure | Prajnya | Prajnya online | GROBID | GROBID online | Docling | Marker | MinerU | Raw PDF text |
|---|---|---|---|---|---|---|---|---|
| Title exactly right | 0.978 | **0.989** | 0.900 | 0.978 | – | – | – | – |
| Title similarity | **0.989** | **0.989** | 0.987 | 0.979 | – | – | – | – |
| Authors right | 0.946 | 0.987 | 0.936 | **0.998** | – | – | – | – |
| Author list right and in order | 0.744 | **0.978** | 0.444 | **0.978** | – | – | – | – |
| DOI right | 0.967 | **0.978** | 0.967 | 0.967 | – | – | – | – |
| Year right | 0.911 | **0.956** | 0.744 | 0.944 | – | – | – | – |
| Journal right | 0.978 | **0.989** | 0.000 | 0.967 | – | – | – | – |
| Abstract similarity | – | – | **0.809** | **0.809** | – | – | – | – |

## Body text

| Measure | Prajnya | Prajnya online | GROBID | GROBID online | Docling | Marker | MinerU | Raw PDF text |
|---|---|---|---|---|---|---|---|---|
| Paragraphs found | 0.933 | 0.933 | 0.899 | 0.899 | **0.945** | 0.932 | 0.940 | 0.878 |
| Text similarity | 0.687 | 0.687 | **0.858** | **0.858** | 0.576 | 0.710 | 0.734 | 0.469 |
| Paragraphs kept whole | 0.804 | 0.804 | **0.816** | **0.816** | 0.783 | 0.675 | 0.692 | 0.819 |
| Reading order | 0.997 | 0.997 | 0.996 | 0.996 | 0.997 | 0.995 | **0.998** | 0.995 |
| Page headers/footers left in the text, per 10 pages (lower is better) | 1.370 | 1.370 | 1.474 | 1.474 | 0.463 | 0.387 | **0.295** | 22.187 |
| Share of captions mixed into the text (lower is better) | 0.245 | 0.245 | 0.108 | 0.108 | **0.089** | 0.132 | 0.139 | 0.999 |
| Share of tables mixed into the text (lower is better) | 0.170 | 0.170 | 0.310 | 0.310 | 0.182 | 0.131 | **0.126** | 0.970 |

## Figures

| Measure | Prajnya | Prajnya online | GROBID | GROBID online | Docling | Marker | MinerU | Raw PDF text |
|---|---|---|---|---|---|---|---|---|
| Figures found | **0.967** | **0.967** | 0.912 | 0.912 | 0.722 | 0.679 | 0.592 | – |
| Found figures that are real | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** | **1.000** | – |
| Caption similarity | **0.958** | **0.958** | 0.868 | 0.868 | 0.764 | 0.693 | 0.821 | – |
| Multi-panel figures kept together | **0.967** | **0.967** | 0.836 | 0.836 | 0.722 | 0.679 | 0.592 | – |
| Figures found, also matching by caption text | **0.967** | **0.967** | 0.931 | 0.931 | 0.745 | 0.679 | 0.749 | – |
| Overlap of the crop with the true figure | **0.894** | **0.894** | – | – | 0.658 | 0.621 | 0.259 | – |
| Crops that are right | **0.903** | **0.903** | – | – | 0.646 | 0.594 | 0.194 | – |

## Tables

| Measure | Prajnya | Prajnya online | GROBID | GROBID online | Docling | Marker | MinerU | Raw PDF text |
|---|---|---|---|---|---|---|---|---|
| Tables found | **0.991** | **0.991** | 0.818 | 0.818 | 0.697 | 0.864 | 0.891 | – |
| Found tables that are real | **1.000** | **1.000** | 0.993 | 0.993 | **1.000** | **1.000** | **1.000** | – |
| Table content and structure | **0.886** | **0.886** | 0.535 | 0.535 | 0.849 | 0.862 | 0.844 | – |
| Table structure only | **0.901** | **0.901** | 0.605 | 0.605 | 0.865 | 0.884 | 0.862 | – |

## References and in-text citations

| Measure | Prajnya | Prajnya online | GROBID | GROBID online | Docling | Marker | MinerU | Raw PDF text |
|---|---|---|---|---|---|---|---|---|
| References found | – | 0.986 | 0.992 | 0.978 | – | – | **0.997** | – |
| Found references that are real | – | 0.982 | **0.991** | 0.977 | – | – | 0.989 | – |
| Reference title right | – | 0.961 | **0.991** | 0.975 | – | – | – | – |
| Reference year right | – | 0.987 | 0.987 | **0.989** | – | – | – | – |
| Reference DOI right | – | **0.937** | 0.654 | 0.930 | – | – | – | – |
| Reference first author right | – | 0.985 | 0.985 | **0.989** | – | – | – | – |
| In-text citations noticed | – | 0.928 | **0.944** | **0.944** | – | – | – | – |
| Noticed citations linked to the right reference | – | 0.929 | **0.942** | 0.930 | – | – | – | – |
| In-text citations found and linked | – | 0.896 | **0.909** | 0.898 | – | – | – | – |
| Citation links that are right | – | 0.894 | **0.959** | 0.948 | – | – | – | – |

## Mentions of figures and tables in the text

| Measure | Prajnya | Prajnya online | GROBID | GROBID online | Docling | Marker | MinerU | Raw PDF text |
|---|---|---|---|---|---|---|---|---|
| Figure mentions found | **0.910** | **0.910** | 0.801 | 0.801 | – | – | – | – |
| Figure mention links right | **0.890** | **0.890** | 0.732 | 0.732 | – | – | – | – |
| Table mentions found | **0.965** | **0.965** | 0.711 | 0.711 | – | – | – | – |
| Table mention links right | **0.919** | **0.919** | 0.708 | 0.708 | – | – | – | – |

## Formulas

| Measure | Prajnya | Prajnya online | GROBID | GROBID online | Docling | Marker | MinerU | Raw PDF text |
|---|---|---|---|---|---|---|---|---|
| Formulas on their own line | **0.910** | **0.910** | 0.313 | 0.313 | 0.579 | 0.545 | 0.898 | – |
| Formulas inside the text | 0.538 | 0.538 | 0.014 | 0.014 | 0.000 | 0.582 | **0.632** | – |

## By publisher

### Paragraphs found

| Publisher | Prajnya | Prajnya online | GROBID | GROBID online | Docling | Marker | MinerU |
|---|---|---|---|---|---|---|---|
| CellPress | **0.941** | **0.941** | 0.857 | 0.857 | 0.918 | 0.893 | 0.909 |
| Frontiers | 0.974 | 0.974 | 0.886 | 0.886 | 0.979 | 0.948 | **0.981** |
| NatureComms | 0.861 | 0.861 | 0.879 | 0.879 | **0.924** | 0.908 | 0.918 |
| PLOS | 0.951 | 0.951 | 0.954 | 0.954 | 0.967 | **0.969** | 0.954 |
| eLife | 0.941 | 0.941 | 0.920 | 0.920 | 0.937 | **0.942** | 0.936 |

### Text similarity

| Publisher | Prajnya | Prajnya online | GROBID | GROBID online | Docling | Marker | MinerU |
|---|---|---|---|---|---|---|---|
| CellPress | 0.706 | 0.706 | **0.776** | **0.776** | 0.570 | 0.621 | 0.693 |
| Frontiers | 0.732 | 0.732 | **0.889** | **0.889** | 0.554 | 0.784 | 0.787 |
| NatureComms | 0.698 | 0.698 | **0.871** | **0.871** | 0.677 | 0.728 | 0.770 |
| PLOS | 0.631 | 0.631 | **0.938** | **0.938** | 0.511 | 0.673 | 0.685 |
| eLife | 0.666 | 0.666 | **0.815** | **0.815** | 0.565 | 0.747 | 0.734 |

### Figures found

| Publisher | Prajnya | Prajnya online | GROBID | GROBID online | Docling | Marker | MinerU |
|---|---|---|---|---|---|---|---|
| CellPress | **0.977** | **0.977** | 0.878 | 0.878 | 0.362 | 0.669 | 0.295 |
| Frontiers | **0.972** | **0.972** | 0.879 | 0.879 | 0.615 | 0.605 | 0.516 |
| NatureComms | **0.899** | **0.899** | 0.880 | 0.880 | 0.829 | 0.562 | 0.710 |
| PLOS | 0.988 | 0.988 | **1.000** | **1.000** | 0.815 | 0.806 | 0.665 |
| eLife | **1.000** | **1.000** | 0.922 | 0.922 | 0.992 | 0.754 | 0.775 |

### Crops that are right

| Publisher | Prajnya | Prajnya online | Docling | Marker | MinerU |
|---|---|---|---|---|---|
| CellPress | **0.854** | **0.854** | 0.324 | 0.653 | 0.041 |
| Frontiers | **0.844** | **0.844** | 0.403 | 0.225 | 0.248 |
| NatureComms | **0.880** | **0.880** | 0.769 | 0.562 | 0.197 |
| PLOS | **0.980** | **0.980** | 0.780 | 0.786 | 0.202 |
| eLife | 0.954 | 0.954 | **0.955** | 0.744 | 0.283 |

### Tables found

| Publisher | Prajnya | Prajnya online | GROBID | GROBID online | Docling | Marker | MinerU |
|---|---|---|---|---|---|---|---|
| CellPress | **1.000** | **1.000** | **1.000** | **1.000** | 0.333 | **1.000** | 0.667 |
| Frontiers | 0.970 | 0.970 | 0.955 | 0.955 | **1.000** | 0.868 | 0.970 |
| NatureComms | **1.000** | **1.000** | 0.889 | 0.889 | 0.739 | 0.967 | 0.750 |
| PLOS | **1.000** | **1.000** | 0.375 | 0.375 | **1.000** | **1.000** | **1.000** |
| eLife | **1.000** | **1.000** | 0.833 | 0.833 | 0.337 | 0.708 | 0.891 |

### Table content and structure

| Publisher | Prajnya | Prajnya online | GROBID | GROBID online | Docling | Marker | MinerU |
|---|---|---|---|---|---|---|---|
| CellPress | 0.815 | 0.815 | 0.292 | 0.292 | **0.986** | 0.886 | 0.796 |
| Frontiers | 0.911 | 0.911 | 0.738 | 0.738 | 0.870 | 0.910 | **0.927** |
| NatureComms | 0.903 | 0.903 | 0.593 | 0.593 | **0.934** | 0.883 | 0.878 |
| PLOS | 0.770 | 0.770 | 0.386 | 0.386 | 0.739 | 0.717 | **0.777** |
| eLife | **0.931** | **0.931** | 0.408 | 0.408 | 0.808 | 0.877 | 0.794 |

### References found

| Publisher | Prajnya online | GROBID | GROBID online | MinerU |
|---|---|---|---|---|
| CellPress | **1.000** | 0.993 | 0.985 | 0.995 |
| Frontiers | 0.998 | 0.993 | 0.982 | **1.000** |
| NatureComms | 0.944 | 0.992 | 0.972 | **0.998** |
| PLOS | **1.000** | 0.994 | 0.987 | 0.996 |
| eLife | 0.990 | 0.987 | 0.965 | **0.995** |

### In-text citations found and linked

| Publisher | Prajnya online | GROBID | GROBID online |
|---|---|---|---|
| CellPress | 0.845 | **0.930** | 0.924 |
| Frontiers | **0.938** | 0.910 | 0.905 |
| NatureComms | 0.875 | **0.918** | 0.899 |
| PLOS | **0.960** | 0.950 | 0.942 |
| eLife | **0.862** | 0.836 | 0.821 |

## How many papers are behind each average

A paper without, for example, any table is left out of the table scores.

| Measure | Prajnya | Prajnya online | GROBID | GROBID online | Docling | Marker | MinerU | Raw PDF text |
|---|---|---|---|---|---|---|---|---|
| Title exactly right | 90 | 90 | 90 | 90 | – | – | – | – |
| Title similarity | 90 | 90 | 90 | 90 | – | – | – | – |
| Authors right | 90 | 90 | 90 | 90 | – | – | – | – |
| Author list right and in order | 90 | 90 | 90 | 90 | – | – | – | – |
| DOI right | 90 | 90 | 90 | 90 | – | – | – | – |
| Year right | 90 | 90 | 90 | 90 | – | – | – | – |
| Journal right | 90 | 90 | 90 | 90 | – | – | – | – |
| Abstract similarity | – | – | 87 | 87 | – | – | – | – |
| Paragraphs found | 90 | 90 | 90 | 90 | 90 | 90 | 90 | 90 |
| Text similarity | 90 | 90 | 90 | 90 | 90 | 90 | 90 | 90 |
| Paragraphs kept whole | 90 | 90 | 90 | 90 | 90 | 90 | 90 | 90 |
| Reading order | 89 | 89 | 90 | 90 | 90 | 90 | 90 | 90 |
| Page headers/footers left in the text, per 10 pages | 90 | 90 | 90 | 90 | 90 | 90 | 90 | 90 |
| Share of captions mixed into the text | 90 | 90 | 90 | 90 | 90 | 90 | 90 | 90 |
| Share of tables mixed into the text | 38 | 38 | 38 | 38 | 38 | 38 | 38 | 38 |
| Figures found | 90 | 90 | 90 | 90 | 90 | 90 | 90 | – |
| Found figures that are real | 89 | 89 | 88 | 88 | 81 | 86 | 81 | – |
| Caption similarity | 89 | 89 | 88 | 88 | 81 | 86 | 81 | – |
| Multi-panel figures kept together | 90 | 90 | 90 | 90 | 90 | 90 | 90 | – |
| Figures found, also matching by caption text | 90 | 90 | 90 | 90 | 90 | 90 | 90 | – |
| Overlap of the crop with the true figure | 90 | 90 | – | – | 90 | 90 | 90 | – |
| Crops that are right | 90 | 90 | – | – | 90 | 90 | 90 | – |
| Tables found | 38 | 38 | 38 | 38 | 38 | 38 | 38 | – |
| Found tables that are real | 38 | 38 | 34 | 34 | 29 | 35 | 36 | – |
| Table content and structure | 38 | 38 | 34 | 34 | 29 | 35 | 36 | – |
| Table structure only | 38 | 38 | 34 | 34 | 29 | 35 | 36 | – |
| References found | – | 90 | 90 | 90 | – | – | 90 | – |
| Found references that are real | – | 90 | 90 | 90 | – | – | 90 | – |
| Reference title right | – | 89 | 89 | 89 | – | – | – | – |
| Reference year right | – | 89 | 89 | 89 | – | – | – | – |
| Reference DOI right | – | 90 | 90 | 90 | – | – | – | – |
| Reference first author right | – | 90 | 90 | 90 | – | – | – | – |
| In-text citations noticed | – | 90 | 90 | 90 | – | – | – | – |
| Noticed citations linked to the right reference | – | 90 | 90 | 90 | – | – | – | – |
| In-text citations found and linked | – | 90 | 90 | 90 | – | – | – | – |
| Citation links that are right | – | 90 | 90 | 90 | – | – | – | – |
| Figure mentions found | 90 | 90 | 90 | 90 | – | – | – | – |
| Figure mention links right | 89 | 89 | 88 | 88 | – | – | – | – |
| Table mentions found | 38 | 38 | 38 | 38 | – | – | – | – |
| Table mention links right | 38 | 38 | 32 | 32 | – | – | – | – |
| Formulas on their own line | 20 | 20 | 20 | 20 | 20 | 20 | 20 | – |
| Formulas inside the text | 14 | 14 | 14 | 14 | 14 | 14 | 14 | – |

## Failure examples

The worst paper for every measure and tool: [A14_failures_s2r1.md](A14_failures_s2r1.md).
