#!/usr/bin/env python
"""
One overall score per tool (PROTOCOL.md A23 and A24, both made AFTER round 5's scores were seen).

For biology researchers: the round has some 40 measures. This boils them down
by one rule, with nothing picked by hand:

  * only what EVERY tool produces counts: body text, figures, tables, formulas
    (the title page, references and links are made by two tools only: see
    `document_data`; time is never part of a score);
  * within a group, the plain mean of every published 0-to-1 measure;
  * the overall score is the plain mean of the four groups;
  * something a paper has and a tool did not deliver counts as zero.

That is A23, the score round 5 was published with. From the next round on a FIFTH
group counts, title and abstract (A24): a parser of scientific papers should say
which text they are, and one that does not scores zero there. Both are printed.

A score is only as good as its rule, so the same papers are also counted in
other ways (`ALTERNATIVES`), percentiles among them. If the order of the tools
changed with the rule, the overall score would mean little.

    python benchmark/harness/overall.py --round 5 > benchmark/results/S3R1_overall.md
"""
from __future__ import annotations

import argparse
import random
import statistics
import sys
from collections import Counter, defaultdict
from pathlib import Path

BENCH = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BENCH))
from harness import round_data   # noqa: E402

TOOLS = {"Prajnya": "prajnya_online", "GROBID": "grobid_consolidated", "Docling": "docling_formula",
         "Marker": "marker", "MinerU": "mineru"}
#: Lower is better for these two shares: they count as 1 - share.
TURNED = {"body_caption_leak", "body_table_leak"}
GROUPS = {
    "body text": ["body_coverage", "body_similarity", "reading_order_tau", "body_paragraphs_intact",
                  "body_caption_leak", "body_table_leak"],
    "figures": ["figures_recall", "figures_recall_with_caption_match", "figures_kept_together",
                "figure_caption_similarity"],
    "tables": ["tables_recall", "teds", "teds_structure"],
    "formulas": ["formula_display", "formula_inline"],
}
#: A24: zero when not given, for every tool (metrics.score_title_abstract).
WITH_TITLE = {**GROUPS, "title and abstract": ["title_counted", "abstract_counted"]}
ONE_EACH = {"body text": ["body_similarity"], "figures": ["figures_recall"], "tables": ["teds"],
            "formulas": ["formula_display"]}
WITH_CROPS = {**GROUPS, "figures": GROUPS["figures"] + ["crop_right"]}
DOCUMENT_DATA = {
    "title page": ["title_exact", "authors_f1", "authors_order", "doi", "year", "journal"],
    "references": ["references_recall", "references_precision", "ref_title", "ref_year", "ref_doi", "ref_first_author"],
    "citation links": ["citation_recall", "citation_precision"],
    "figure and table mentions": ["figure_mention_recall", "figure_mention_precision",
                                  "table_mention_recall", "table_mention_precision"],
}
#: name -> (measures, percentile instead of score, what was not delivered counts as zero)
ALTERNATIVES = {
    "the overall score": (GROUPS, False, True),
    "percentile among the tools, paper by paper": (GROUPS, True, True),
    "one main measure per group": (ONE_EACH, False, True),
    "figure crops counted too": (WITH_CROPS, False, True),
    "what was not delivered left out, not zero": (GROUPS, False, False),
}
DRAWS, SEED = 2000, 20261227


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--round", type=int, default=5, choices=sorted(round_data.ROUNDS))
    papers = by_paper(round_data.load_rows(parser.parse_args().round))
    print("\n".join(group_report(papers) + title_report(papers) + alternatives_report(papers) + document_report(papers)))
    return 0


# --- helpers (after the main function) ----------------------------------------

def by_paper(rows: list[dict]) -> dict:
    papers = defaultdict(dict)
    for row in rows:
        papers[row["pmcid"]][row["tool"]] = row
    return dict(papers)


def number(row: dict, measure: str):
    value = (row or {}).get(measure)
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        return None
    return 1 - min(value, 1.0) if measure in TURNED else float(value)


def paper_values(papers: dict, measure: str, tools: list, percentile=False, zero=True) -> dict:
    """paper -> {tool: value} for the papers that have the item (some tool has a score there)."""
    table = {}
    for pmcid, rows in papers.items():
        values = {t: number(rows.get(TOOLS[t]), measure) for t in tools}
        if all(v is None for v in values.values()):
            continue
        if zero:
            values = {t: 0.0 if v is None else v for t, v in values.items()}
        table[pmcid] = percentiles(values) if percentile else values
    return table


def percentiles(values: dict) -> dict:
    """Share of the other tools a tool scores above on this paper; a tie counts half."""
    result = {}
    for tool, mine in values.items():
        others = [v for t, v in values.items() if t != tool]
        result[tool] = sum((v < mine) + 0.5 * (v == mine) for v in others) / len(others)
    return result


def scores(tables: dict, groups: dict, tools: list, pick: list) -> dict:
    """tool -> {group: mean, 'overall': mean of the groups} over the papers in `pick`."""
    result = {}
    for tool in tools:
        means = {}
        for group, measures in groups.items():
            found = []
            for measure in measures:
                values = [tables[measure][p][tool] for p in pick
                          if p in tables[measure] and tables[measure][p][tool] is not None]
                if values:
                    found.append(statistics.fmean(values))
            if found:
                means[group] = statistics.fmean(found)
        means["overall"] = statistics.fmean(means.values())
        result[tool] = means
    return result


def tables_for(papers, groups, tools, percentile=False, zero=True) -> dict:
    return {m: paper_values(papers, m, tools, percentile, zero) for ms in groups.values() for m in ms}


def overall_with_ranges(papers: dict, groups=GROUPS, tools=tuple(TOOLS)) -> tuple[dict, dict, Counter]:
    """The scores, each overall's 95% range over resampled papers, and how often each tool came first."""
    tools, pmcids = list(tools), sorted(papers)
    tables = tables_for(papers, groups, tools)
    generator, draws, first = random.Random(SEED), defaultdict(list), Counter()
    for _ in range(DRAWS):
        drawn = scores(tables, groups, tools, generator.choices(pmcids, k=len(pmcids)))
        for tool in tools:
            draws[tool].append(drawn[tool]["overall"])
        first[max(tools, key=lambda t: drawn[t]["overall"])] += 1
    ranges = {t: (sorted(d)[int(0.025 * DRAWS)], sorted(d)[int(0.975 * DRAWS) - 1]) for t, d in draws.items()}
    return scores(tables, groups, tools, pmcids), ranges, first


def score_table(result: dict, ranges: dict, groups: dict) -> list[str]:
    ordered = sorted(result, key=lambda t: -result[t]["overall"])
    lines = ["| | **overall** | 95% range | " + " | ".join(groups) + " |", "|---" * (len(groups) + 3) + "|"]
    for tool in ordered:
        low, high = ranges[tool]
        cells = " | ".join(f"{result[tool][g]:.3f}" for g in groups)
        lines.append(f"| {tool} | **{result[tool]['overall']:.3f}** | {low:.2f}–{high:.2f} | {cells} |")
    return lines


def group_report(papers) -> list[str]:
    result, ranges, first = overall_with_ranges(papers)
    shares = ", ".join(f"{t} {100 * n / DRAWS:.1f}%" for t, n in first.most_common())
    return ["#### Overall score", ""] + score_table(result, ranges, GROUPS) + [
        "", f"Highest overall score in {DRAWS} resamplings of the papers: {shares}.", ""]


def title_report(papers) -> list[str]:
    """The five-group score (A24); nothing for a round scored before the measures existed."""
    if not any("title_counted" in row for rows in papers.values() for row in rows.values()):
        return []
    result, ranges, first = overall_with_ranges(papers, WITH_TITLE)
    shares = ", ".join(f"{t} {100 * n / DRAWS:.1f}%" for t, n in first.most_common())
    parts = scores(tables_for(papers, WITH_TITLE, list(TOOLS)),
                   {"title": ["title_counted"], "abstract": ["abstract_counted"]}, list(TOOLS), sorted(papers))
    lines = ["#### Overall score with title and abstract (A24)", ""] + score_table(result, ranges, WITH_TITLE)
    lines += ["", "| | title | abstract |", "|---|---|---|"]
    lines += [f"| {t} | {parts[t]['title']:.3f} | {parts[t]['abstract']:.3f} |" for t in TOOLS]
    return lines + ["", f"Highest in {DRAWS} resamplings of the papers: {shares}.", ""]


def alternatives_report(papers) -> list[str]:
    tools = list(TOOLS)
    lines = ["#### The same papers, counted in other ways", "",
             "| rule | " + " | ".join(tools) + " |", "|---" * (len(tools) + 1) + "|"]
    for name, (groups, percentile, zero) in ALTERNATIVES.items():
        result = scores(tables_for(papers, groups, tools, percentile, zero), groups, tools, sorted(papers))
        lines.append(f"| {name} | " + " | ".join(f"{result[t]['overall']:.3f}" for t in tools) + " |")
    return lines + [""]


def document_report(papers) -> list[str]:
    result, ranges, _ = overall_with_ranges(papers, DOCUMENT_DATA, ("Prajnya", "GROBID"))
    return ["#### Title page, references and links (two tools)", ""] + score_table(result, ranges, DOCUMENT_DATA) + [""]


if __name__ == "__main__":
    raise SystemExit(main())
