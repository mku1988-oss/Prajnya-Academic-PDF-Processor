#!/usr/bin/env python
"""
Body text on two-column and one-column papers (PROTOCOL.md A25).

For biology researchers: in a two-column paper a parser can read straight across
the gutter and mix two sentences. Kendall's tau hardly shows it, because it only
orders the paragraphs that were found, and a mixed paragraph is simply not found.
So this looks at sentences, on stored outputs (no tool is run again):

  * not found: the sentence is not in the tool's text (similarity below 0.8);
  * split by other text: not found whole, but both its halves are there, apart;
  * neighbours kept: of two sentences that follow each other in the publisher's
    text and were both found, how often nothing else found stands between them.

A page break or a figure can split a sentence in a one-column paper too, so the
one-column papers are the comparison. The two sets come from different journals:
a difference between them is not proof that the columns caused it.

    python benchmark/harness/by_layout.py --round 5 > benchmark/results/S3R1_by_layout.md
"""
from __future__ import annotations

import argparse
import json
import re
import statistics
import sys
from concurrent.futures import ProcessPoolExecutor
from functools import partial
from pathlib import Path

BENCH = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(BENCH), str(BENCH / "corpus_tools")]
from harness import round_data                                                # noqa: E402
from harness.align import align_paragraphs, build_stream, normalise_paragraph  # noqa: E402
from harness.cores import performance_slots                                    # noqa: E402
from harness.metrics import COVERAGE_THRESHOLD                                 # noqa: E402
from harness.overall import TOOLS                                              # noqa: E402

MIN_WORDS = 14             # each half still has 7 words, enough to place it
TOUCHING = range(-5, 41)   # characters between two halves that still count as together
PUBLISHED = {"text similarity": "body_similarity", "paragraphs found": "body_coverage",
             "paragraphs intact": "body_paragraphs_intact", "reading order (Kendall τ)": "reading_order_tau"}


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--round", type=int, default=5, choices=sorted(round_data.ROUNDS))
    number = parser.parse_args().round
    sys.stdout.reconfigure(encoding="utf-8", newline="\n")
    papers = [r for r in round_data.manifest_rows(number) if r["role"] == "scored"]
    with ProcessPoolExecutor(performance_slots()) as pool:
        counted = list(pool.map(partial(count_paper, number), papers))
    layouts = {"two-column": [p for p in counted if p["two_column"]],
               "one-column": [p for p in counted if not p["two_column"]]}
    print("\n".join(sentence_table(layouts) + published_table(layouts, round_data.load_rows(number))))
    return 0


# --- helpers (after the main function) ----------------------------------------

def count_paper(number: int, paper: dict) -> dict:
    """One paper's layout and, per tool, its sentence counts."""
    from build_manifest import pdf_layout           # needs the PDF in corpus/cache
    key = json.loads((BENCH / "outputs" / "key" / f"{paper['pmcid']}.json").read_text(encoding="utf-8"))
    sentences = long_sentences(key["body_paragraphs"])
    counts = {}
    for name, tool in TOOLS.items():
        common = json.loads(round_data.common_output(number, tool, paper["pmcid"]).read_text(encoding="utf-8"))
        counts[name] = count_sentences(sentences, common["body_paragraphs"] or [])
    return {"pmcid": paper["pmcid"], "two_column": pdf_layout(paper["version"])[1], "counts": counts}


def long_sentences(paragraphs: list[str]) -> list[str]:
    """The key's sentences of at least MIN_WORDS words, in order."""
    return [s for p in paragraphs for s in re.split(r"(?<=[.!?])\s+(?=[A-Z])", p)
            if len(normalise_paragraph(s).split()) >= MIN_WORDS]


def count_sentences(sentences: list[str], paragraphs: list[str]) -> dict:
    stream = build_stream(paragraphs)
    spans = align_paragraphs(sentences, stream)
    found = [i for i, span in enumerate(spans) if span.score >= COVERAGE_THRESHOLD]
    place = {i: n for n, i in enumerate(sorted(found, key=lambda i: spans[i].start))}
    neighbours = [(a, b) for a, b in zip(found, found[1:]) if b == a + 1]
    lost = [s for s, span in zip(sentences, spans) if span.score < COVERAGE_THRESHOLD]
    return {"sentences": len(sentences), "lost": len(lost), "split": count_split(lost, stream),
            "neighbours": len(neighbours), "kept": sum(place[b] == place[a] + 1 for a, b in neighbours)}


def count_split(lost: list[str], stream) -> int:
    """Lost sentences whose two halves are both in the text, but not next to each other."""
    words = [normalise_paragraph(s).split() for s in lost]
    first = align_paragraphs([" ".join(w[:len(w) // 2]) for w in words], stream)
    second = align_paragraphs([" ".join(w[len(w) // 2:]) for w in words], stream)
    return sum(a.score >= COVERAGE_THRESHOLD and b.score >= COVERAGE_THRESHOLD
               and b.start - a.end not in TOUCHING for a, b in zip(first, second))


def share(papers: list[dict], tool: str, part: str, whole: str) -> float:
    total = sum(p["counts"][tool][whole] for p in papers)
    return 100 * sum(p["counts"][tool][part] for p in papers) / total if total else 0.0


def sentence_table(layouts: dict) -> list[str]:
    sizes = ", ".join(f"{len(p)} {name} papers ({sum(x['counts']['Prajnya']['sentences'] for x in p):,} sentences)"
                      for name, p in layouts.items())
    lines = ["#### Sentences, by page layout", "", f"{sizes}. Percent of sentences.", "",
             "| | " + " | ".join(f"{what}, {name}" for what in ("not found", "split by other text", "neighbours kept")
                                 for name in layouts) + " |", "|---" * (3 * len(layouts) + 1) + "|"]
    for tool in TOOLS:
        cells = [f"{share(papers, tool, part, whole):.{digits}f}"
                 for part, whole, digits in (("lost", "sentences", 1), ("split", "sentences", 2), ("kept", "neighbours", 1))
                 for papers in layouts.values()]
        lines.append(f"| {tool} | " + " | ".join(cells) + " |")
    return lines + [""]


def published_table(layouts: dict, rows: list[dict]) -> list[str]:
    """The round's own body-text measures, split the same way (mean over papers)."""
    lines = ["#### The published body-text measures, by page layout", "",
             "| | | " + " | ".join(TOOLS) + " |", "|---" * (len(TOOLS) + 2) + "|"]
    for label, measure in PUBLISHED.items():
        for name, papers in layouts.items():
            chosen = {p["pmcid"] for p in papers}
            means = [statistics.fmean([r[measure] for r in rows if r["tool"] == tool and r["pmcid"] in chosen
                                       and r[measure] is not None]) for tool in TOOLS.values()]
            lines.append(f"| {label} | {name} | " + " | ".join(f"{m:.3f}" for m in means) + " |")
    return lines + [""]


if __name__ == "__main__":
    raise SystemExit(main())
