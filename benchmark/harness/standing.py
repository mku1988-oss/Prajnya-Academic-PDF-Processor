#!/usr/bin/env python
"""
Where Prajnya stands among the other tools, paper by paper (amendment A16, part 2).

For biology researchers: a hard paper lowers every tool's score, so comparing
raw means across rounds with different papers mixes the tool with the corpus.
Here, on each paper, Prajnya's score is placed among the other tools' scores
on THAT paper: its percentile (the share of other tools whose score it is above, a tie
counting half) and whether it is the best (a tie for best counts). Difficulty
cancels, so the standing can be compared across rounds.

Other tools: GROBID, GROBID consolidated, Docling with its formula reader,
Marker, MinerU (plain Docling is left out: it repeats Docling-with-formulas
apart from formulas). Prajnya is taken at its `local` setting, or `online`
for measures only `online` produces. Each mean has a bootstrap 95% interval
over papers; a measure on fewer than 10 papers is marked.

    python harness/standing.py [--out results/A16_standing.md]
"""
from __future__ import annotations

import argparse
import random
import sys
from collections import defaultdict
from pathlib import Path

BENCH = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(BENCH))
from harness import round_data   # noqa: E402

OTHERS = ("grobid", "grobid_consolidated", "docling_formula", "marker", "mineru")
LOWER_IS_BETTER = {"body_furniture_per_10p", "body_caption_leak", "body_table_leak"}
NOT_SCORES = {"formula_display_count", "formula_inline_count", "crops_scored", "figures_unlocated",
              "tables_image_only_in_key", "tables_unlabelled", "references_recall_frozen_rule"}
DRAWS, SEED = 10_000, 20261204


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--out", default=str(BENCH / "results" / "A16_standing.md"))
    out = parser.parse_args().out
    by_round = {n: _standing(round_data.load_rows(n)) for n in (2, 3)}
    lines = _report(by_round)
    Path(out).write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print("\n".join(lines))


def _standing(rows: list[dict]) -> dict:
    """measure -> (list of per-paper percentiles, list of per-paper best flags)."""
    by_paper = defaultdict(dict)
    for row in rows:
        by_paper[row["pmcid"]][row["tool"]] = row
    result = defaultdict(lambda: ([], []))
    for tools in by_paper.values():
        for measure in _measures(tools):
            mine = _prajnya_value(tools, measure)
            theirs = [_number(tools.get(t, {}).get(measure)) for t in OTHERS]
            theirs = [v for v in theirs if v is not None]
            if mine is None or not theirs:
                continue
            sign = -1 if measure in LOWER_IS_BETTER else 1
            mine, theirs = sign * mine, [sign * v for v in theirs]
            beaten = sum(v < mine for v in theirs) + 0.5 * sum(v == mine for v in theirs)
            result[measure][0].append(beaten / len(theirs))
            result[measure][1].append(1.0 if mine >= max(theirs) - 1e-9 else 0.0)
    return result


def _measures(tools: dict) -> set:
    names = set(tools.get("prajnya", {})) | set(tools.get("prajnya_online", {}))
    return {m for m in names if m not in NOT_SCORES and m not in ("tool", "pmcid", "role",
                                                                     "stratum", "failed")}


def _prajnya_value(tools: dict, measure: str):
    for tool in ("prajnya", "prajnya_online"):
        value = _number(tools.get(tool, {}).get(measure))
        if value is not None:
            return value
    return None


def _number(value):
    return value if isinstance(value, (int, float)) and not isinstance(value, bool) else None


def _report(by_round: dict) -> list[str]:
    lines = ["# Prajnya's standing among the other tools, paper by paper (A16)", "",
             "Percentile: share of the other tools whose score Prajnya is above on a paper (tie = half), "
             "averaged over papers; 0.5 = middle of the field. Best: share of papers where "
             "Prajnya is best or tied for best. [95% interval, papers resampled]. "
             "Lower-is-better measures are turned around, so higher is always better here.", "",
             "| measure | papers r2 | percentile r2 | percentile r3 | best r2 | best r3 | papers r3 |",
             "|---|---|---|---|---|---|---|"]
    measures = sorted(set(by_round[2]) | set(by_round[3]),
                      key=lambda m: -_mean(by_round[3].get(m, ([0], []))[0]))
    for measure in measures:
        cells = []
        for n in (2, 3):
            pct, best = by_round[n].get(measure, ([], []))
            cells.append((len(pct), _with_interval(pct), _with_interval(best)))
        flag = " (few papers)" if min(c[0] for c in cells if c[0]) < 10 else ""
        lines.append(f"| {measure}{flag} | {cells[0][0] or '-'} | {cells[0][1]} | {cells[1][1]} | "
                     f"{cells[0][2]} | {cells[1][2]} | {cells[1][0] or '-'} |")
    return lines


def _with_interval(values: list[float]) -> str:
    if not values:
        return "-"
    generator = random.Random(SEED)
    means = sorted(_mean([generator.choice(values) for _ in values]) for _ in range(DRAWS))
    return f"{_mean(values):.2f} [{means[int(0.025 * DRAWS)]:.2f}, {means[int(0.975 * DRAWS) - 1]:.2f}]"


def _mean(values: list[float]) -> float:
    return sum(values) / len(values) if values else 0.0


if __name__ == "__main__":
    main()
