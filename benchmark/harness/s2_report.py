#!/usr/bin/env python
"""
The complete result tables of a series 2 or 3 round, as one readable Markdown file.

For biology researchers: reads the scores run_scoring.py wrote (nothing is
scored again) and writes, in plain words: every measure for every tool, the
same by publisher (series 2) or by field (series 3), the number of papers behind each average, and the times.

Run (from src/v6):
    python benchmark/harness/s2_report.py --run s2r1
Writes benchmark/results/S2_report_<run>.md.
"""
from __future__ import annotations

import argparse
import json
import statistics
from pathlib import Path

from round_data import FIELDS, PUBLISHERS

BENCH = Path(__file__).resolve().parents[1]
TOOLS = {"prajnya": "Prajnya", "prajnya_online": "Prajnya online", "grobid": "GROBID",
         "grobid_consolidated": "GROBID online", "docling_formula": "Docling",
         "marker": "Marker", "mineru": "MinerU", "pdf_text_layer": "Raw PDF text"}
# (measure, plain name, lower is better)
GROUPS = {
    "Title page": [("title_exact", "Title exactly right", False), ("title_similarity", "Title similarity", False),
                   ("authors_f1", "Authors right", False), ("authors_order", "Author list right and in order", False),
                   ("doi", "DOI right", False), ("year", "Year right", False), ("journal", "Journal right", False),
                   ("abstract_similarity", "Abstract similarity", False)],
    "Body text": [("body_coverage", "Paragraphs found", False), ("body_similarity", "Text similarity", False),
                  ("body_paragraphs_intact", "Paragraphs kept whole", False),
                  ("reading_order_tau", "Reading order", False),
                  ("body_furniture_per_10p", "Page headers/footers left in the text, per 10 pages", True),
                  ("body_caption_leak", "Share of captions mixed into the text", True),
                  ("body_table_leak", "Share of tables mixed into the text", True)],
    "Figures": [("figures_recall", "Figures found", False), ("figures_precision", "Found figures that are real", False),
                ("figure_caption_similarity", "Caption similarity", False),
                ("figures_kept_together", "Multi-panel figures kept together", False),
                ("figures_recall_with_caption_match", "Figures found, also matching by caption text", False),
                ("crop_iou", "Overlap of the crop with the true figure", False),
                ("crop_right", "Crops that are right", False)],
    "Tables": [("tables_recall", "Tables found", False), ("tables_precision", "Found tables that are real", False),
               ("teds", "Table content and structure", False), ("teds_structure", "Table structure only", False)],
    "References and in-text citations": [
        ("references_recall", "References found", False), ("references_precision", "Found references that are real", False),
        ("ref_title", "Reference title right", False), ("ref_year", "Reference year right", False),
        ("ref_doi", "Reference DOI right", False), ("ref_first_author", "Reference first author right", False),
        ("citation_markers_found", "In-text citations noticed", False),
        ("citation_resolved_right", "Noticed citations linked to the right reference", False),
        ("citation_recall", "In-text citations found and linked", False),
        ("citation_precision", "Citation links that are right", False)],
    "Mentions of figures and tables in the text": [
        ("figure_mention_recall", "Figure mentions found", False), ("figure_mention_precision", "Figure mention links right", False),
        ("table_mention_recall", "Table mentions found", False), ("table_mention_precision", "Table mention links right", False)],
    "Formulas": [("formula_display", "Formulas on their own line", False), ("formula_inline", "Formulas inside the text", False)],
}
PUBLISHER_MEASURES = ["body_coverage", "body_similarity", "figures_recall", "crop_right", "tables_recall", "teds",
                      "references_recall", "citation_recall"]


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", default="s2r1")
    run = parser.parse_args().run
    run_dir = BENCH / "outputs" / f"run{run}"
    rows = read_lines(run_dir / "scores" / "per_paper_scored_key_a14.jsonl")
    timings = read_lines(run_dir / "timings.jsonl")
    for tool in [t for t in TOOLS if not any(r["tool"] == t for r in rows)]:
        del TOOLS[tool]                       # e.g. GROBID offline, not run in series 3 (A22)
    papers = len({r["pmcid"] for r in rows})
    by_field = any(r["stratum"] in FIELDS["Biology"] for r in rows)
    series, group_name = (3, "Field") if by_field else (2, "Publisher")
    note = (" (amendment A19)." if by_field else
            " (amendment A19; in this round only for Prajnya, which took PMC7803741 for a book).")
    lines = [f"# Benchmark series {series}, run {run}: complete results", "",
             f"{papers} papers, one pass. Scores are averages over papers, 0 to 1, higher is better unless marked "
             "(lower is better). Bold = best tool in the row (the raw PDF text is a reference, not a tool). "
             "`–` = the tool does not produce this. A title, reference list or citation links missing for one paper "
             "count as zero" + note, "",
             "Not comparable with earlier rounds: the papers are different.", ""]
    lines += time_table(timings) + grobid_split(run_dir / "grobid_time_split.json")
    for title, group in GROUPS.items():
        lines += score_table(title, group, rows)
    lines += group_tables(rows, group_name, FIELDS if by_field else PUBLISHERS) + papers_behind(rows)
    lines += ["## Failure examples", "", "The worst paper for every measure and tool: "
              f"[A14_failures_{run}.md](A14_failures_{run}.md).", ""]
    target = BENCH / "results" / f"S2_report_{run}.md"
    target.write_text("\n".join(lines), encoding="utf-8", newline="")
    print(target)
    return 0


# --- helpers (after the main function) ---------------------------------------

def read_lines(path: Path) -> list[dict]:
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()]


def values(rows, tool, measure) -> list[float]:
    return [r[measure] for r in rows if r["tool"] == tool and isinstance(r.get(measure), (int, float))]


def average(rows, tool, measure):
    found = values(rows, tool, measure)
    return statistics.mean(found) if found else None


def table_row(name: str, numbers: dict, lower: bool) -> str:
    """One row; the best tool in bold (compared as printed, so ties are all bold)."""
    real = [round(v, 3) for t, v in numbers.items() if v is not None and t != "pdf_text_layer"]
    best = (min(real) if lower else max(real)) if real else None
    cells = ["–" if v is None else f"**{v:.3f}**" if round(v, 3) == best and t != "pdf_text_layer" else f"{v:.3f}"
             for t, v in numbers.items()]
    return f"| {name}{' (lower is better)' if lower else ''} | " + " | ".join(cells) + " |"


def header(first: str, tools) -> list[str]:
    return [f"| {first} | " + " | ".join(TOOLS[t] for t in tools) + " |", "|---" * (len(tools) + 1) + "|"]


def score_table(title, group, rows) -> list[str]:
    body = [table_row(name, {t: average(rows, t, m) for t in TOOLS}, lower) for m, name, lower in group]
    return [f"## {title}", ""] + header("Measure", TOOLS) + body + [""]


def time_table(timings) -> list[str]:
    lines = ["## Time", "", "| Tool | Total | Seconds per page |", "|---|---|---|"]
    for t in timings:
        if t.get("pages") and t.get("seconds"):
            lines.append(f"| {TOOLS[t['tool']]} | {t['seconds'] / 60:.0f} min | {t['seconds'] / t['pages']:.1f} |")
        elif t.get("event") == "recite":
            lines.append(f"| Prajnya online (lookups only, on top of Prajnya) | {t['seconds'] / 60:.0f} min | – |")
    return lines + [""]


def grobid_split(path: Path) -> list[str]:
    """GROBID's one online run split into reading and waiting for Crossref (A22, 6a)."""
    if not path.exists():
        return []
    split = json.loads(path.read_text(encoding="utf-8"))
    waiting = split["waiting_seconds"]
    return [f"GROBID online: {(split['total_seconds'] - waiting) / 60:.0f} min before the online lookup, "
            f"{waiting / 60:.0f} min waiting for Crossref ({split['requests']} requests). Papers were sent one at a "
            "time, so this is not GROBID's fastest way of working.", ""]


def group_tables(rows, group_name: str, groups: dict) -> list[str]:
    names = {m: (n, low) for g in GROUPS.values() for m, n, low in g}
    lines = [f"## By {group_name.lower()}", ""]
    for measure in PUBLISHER_MEASURES:
        tools = [t for t in TOOLS if t != "pdf_text_layer" and values(rows, t, measure)]
        lines += [f"### {names[measure][0]}", ""] + header(group_name, tools)
        for group in [g for g, strata in groups.items() if any(r["stratum"] in strata for r in rows)]:
            here = [r for r in rows if r["stratum"] in groups[group]]
            lines.append(table_row(group, {t: average(here, t, measure) for t in tools}, names[measure][1]))
        lines.append("")
    return lines


def papers_behind(rows) -> list[str]:
    lines = ["## How many papers are behind each average", "",
             "A paper without, for example, any table is left out of the table scores.", ""] + header("Measure", TOOLS)
    for group in GROUPS.values():
        for measure, name, _ in group:
            lines.append(f"| {name} | " + " | ".join(str(len(values(rows, t, measure)) or "–") for t in TOOLS) + " |")
    return lines + [""]


if __name__ == "__main__":
    raise SystemExit(main())
