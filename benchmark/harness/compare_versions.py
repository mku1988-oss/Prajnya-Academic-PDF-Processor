#!/usr/bin/env python
"""
Compare two Prajnya versions on the SAME papers (benchmark amendment A16).

For biology researchers: like re-running an assay on the same samples with a
new kit. Because the papers are identical, any difference is the version's
doing, not the corpus's. For each measure this reports the mean of each
version, the mean paired difference with a bootstrap 95% interval (papers
resampled 10,000 times), and how many papers got better or worse.

    python harness/compare_versions.py --old a11 --new a16 [--out results/A16_same_papers.md]
"""
from __future__ import annotations

import argparse
import json
import random
from pathlib import Path
from typing import Dict, List, Tuple

OUTPUTS = Path(__file__).resolve().parents[1] / "outputs"

#: Measures where a LOWER number is better.
LOWER_IS_BETTER = {"body_furniture_per_10p", "body_caption_leak", "body_table_leak", "tables_unlabelled"}
#: Counts of what the key holds, not scores.
NOT_SCORES = {"formula_display_count", "formula_inline_count", "crops_scored", "figures_unlocated",
              "tables_image_only_in_key", "references_recall_frozen_rule"}
#: A change smaller than this on one paper is not counted as better or worse.
TOLERANCE = 0.005
BOOTSTRAP_DRAWS = 10_000


def main() -> None:
    args = _arguments()
    old, new = _scores(args.old), _scores(args.new)
    lines = _report(old, new, args)
    Path(args.out).write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    print("\n".join(lines))


def _arguments() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--old", required=True)
    parser.add_argument("--new", required=True)
    parser.add_argument("--out", default=str(OUTPUTS.parent / "results" / "A16_same_papers.md"))
    return parser.parse_args()


def _scores(run: str) -> Dict[Tuple[str, str], Dict[str, float]]:
    """(tool, pmcid) -> {measure: value}, from the run's A11 and A14 score files."""
    merged: Dict[Tuple[str, str], Dict[str, float]] = {}
    for name in ("per_paper_scored_key.jsonl", "per_paper_scored_key_a14.jsonl"):
        path = OUTPUTS / f"run{run}" / "scores" / name
        if not path.exists():
            continue
        for line in path.read_text(encoding="utf-8").splitlines():
            row = json.loads(line)
            if row["tool"] not in ("prajnya", "prajnya_online"):
                continue
            values = {k: v for k, v in row.items()
                      if isinstance(v, (int, float)) and not isinstance(v, bool)}
            merged.setdefault((row["tool"], row["pmcid"]), {}).update(values)
    return merged


def _report(old, new, args) -> List[str]:
    lines = [f"# Same papers, two versions: run {args.old} (old) against run {args.new} (new)", "",
             "Mean per paper; difference = new minus old, paired by paper, with a bootstrap 95% interval.",
             "Better/worse: papers that moved by more than 0.005 in the good/bad direction "
             "(for furniture and leak measures lower is better). n = papers scored by both.", "",
             "| tool | measure | n | old | new | difference [95% interval] | better | worse |",
             "|---|---|---|---|---|---|---|---|"]
    for tool in ("prajnya", "prajnya_online"):
        measures = sorted({m for (t, _), v in new.items() if t == tool for m in v} - NOT_SCORES)
        for measure in measures:
            row = _measure_row(old, new, tool, measure)
            if row:
                lines.append(row)
    return lines


def _measure_row(old, new, tool: str, measure: str) -> str:
    pairs = [(old[key][measure], new[key][measure]) for key in new
             if key[0] == tool and key in old and measure in old[key] and measure in new[key]]
    if not pairs:
        return ""
    sign = -1 if measure in LOWER_IS_BETTER else 1
    differences = [b - a for a, b in pairs]
    low, high = _bootstrap(differences)
    better = sum(sign * d > TOLERANCE for d in differences)
    worse = sum(sign * d < -TOLERANCE for d in differences)
    mean_old = sum(a for a, _ in pairs) / len(pairs)
    mean_new = sum(b for _, b in pairs) / len(pairs)
    mean_diff = sum(differences) / len(differences)
    flag = " (few papers)" if len(pairs) < 10 else ""
    return (f"| {tool} | {measure}{flag} | {len(pairs)} | {mean_old:.3f} | {mean_new:.3f} | "
            f"{mean_diff:+.3f} [{low:+.3f}, {high:+.3f}] | {better} | {worse} |")


def _bootstrap(differences: List[float]) -> Tuple[float, float]:
    """95% interval of the mean difference, resampling papers (seeded, repeatable)."""
    generator = random.Random(20261203)
    size = len(differences)
    means = sorted(sum(generator.choice(differences) for _ in range(size)) / size
                   for _ in range(BOOTSTRAP_DRAWS))
    return means[int(0.025 * BOOTSTRAP_DRAWS)], means[int(0.975 * BOOTSTRAP_DRAWS) - 1]


if __name__ == "__main__":
    main()
