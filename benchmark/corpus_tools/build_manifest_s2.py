#!/usr/bin/env python
"""
Draw the series-2 benchmark corpus (PROTOCOL.md amendment A17).

For biology researchers: this picks the 90 papers that benchmark rounds from
v6.13.0 on are scored on, and that nothing else may use. It follows the
first draw's recipe (§7, A1, A3): the same five publishers and journals,
CC BY research articles from 2018-2025, each publisher's candidate list
shuffled once with a seed fixed in A17 before the draw. Differences, all
fixed in A17:
  - 18 papers per publisher, all scored, no pilots;
  - the minimum counts are §7's, scaled from 40 papers to 90;
  - swaps repeat until each minimum is met or the lists run out, and never
    break a minimum that is already met;
  - every paper of every earlier manifest, and the researcher's local U2/U4
    papers, are excluded.

It never looks at any tool's output. The draw reads only licence, article
type, the JATS feature flags and the PDF column test.

Run (from src/v6):
    python benchmark/corpus_tools/build_manifest_s2.py

Writes benchmark/corpus/MANIFEST_S2.tsv and DRAW_REPORT_S2.json. Listings,
records, XML and PDFs are cached (corpus/cache/), so a re-run gives the
identical draw. The PDFs and XML land in that cache as part of the draw;
fetch_corpus.py --manifest can re-fetch them from the manifest.
"""
from __future__ import annotations

import csv
import json
import math
import sys
from dataclasses import asdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import build_manifest as base  # noqa: E402
import build_manifest_a14 as a14  # noqa: E402  (local U2/U4 exclusions)

# --- Fixed by amendment A17. Changing any of these is a new amendment. ------
SEED = 20261211
PAPERS_PER_STRATUM = 18
SCALE = 90 / 40          # §7's minimums were set for 40 scored papers
QUOTAS = {flag: math.ceil(minimum * SCALE) for flag, minimum in base.QUOTAS.items()}
MANIFEST = base.CORPUS_DIR / "MANIFEST_S2.tsv"
REPORT = base.CORPUS_DIR / "DRAW_REPORT_S2.json"


def main() -> int:
    """List, exclude, shuffle, draw 18 per publisher, meet the minimums, write."""
    base.SEED = SEED                         # the shuffle key reads base.SEED
    base.CACHE_DIR.mkdir(parents=True, exist_ok=True)
    # Step 1: everything ever used, by DOI.
    excluded = base.load_exclusion_dois() | earlier_manifest_dois() | a14.local_dois()
    print(f"excluded DOIs: {len(excluded)}", flush=True)
    # Step 2: each publisher's candidates, shuffled once with A17's seed.
    shuffled = {name: base.shuffle_candidates(name, journals)
                for name, journals in base.STRATA.items()}
    walkers = {name: base.EligibleWalker(name, ids, excluded)
               for name, ids in shuffled.items()}
    # Step 3: the first 18 eligible papers of each list.
    drawn = {name: draw_stratum(walker) for name, walker in walkers.items()}
    # Step 4: meet the scaled minimums by swaps (A1 rule 6 as written, A17).
    shortfalls, swaps = meet_minimums(drawn, walkers)
    # Step 5: write the manifest and the report.
    write_outputs(drawn, walkers, shortfalls, swaps, len(excluded))
    return 0


# --- helpers (after the main function) ---------------------------------------

def earlier_manifest_dois() -> set:
    """Every DOI of every earlier manifest. This draw's own manifest is not an
    exclusion, or a re-run would skip its own papers."""
    found = set()
    for manifest in sorted(base.CORPUS_DIR.glob("MANIFEST*.tsv")):
        if manifest.name == MANIFEST.name:
            continue
        with open(manifest, encoding="utf-8") as handle:
            found |= {base.clean_doi(row["doi"])
                      for row in csv.DictReader(handle, delimiter="\t") if row.get("doi")}
    print(f"earlier manifests' DOIs: {len(found)}", flush=True)
    return found


def draw_stratum(walker: base.EligibleWalker) -> list:
    """The first PAPERS_PER_STRATUM eligible papers of one publisher's list."""
    papers = []
    for _ in range(PAPERS_PER_STRATUM):
        paper = walker.next_eligible()
        if paper is None:
            print(f"  {walker.stratum}: list ran out at {len(papers)}", flush=True)
            break
        papers.append(paper)
        print(f"{walker.stratum:12s} {len(papers):2d} {paper.pmcid}", flush=True)
    return papers


def meet_minimums(drawn: dict, walkers: dict) -> tuple[dict, list]:
    """For each minimum, swap stratum by stratum, round after round, until it
    is met or no publisher can supply a paper with the feature."""
    swaps, exhausted = [], set()
    for flag, minimum in QUOTAS.items():
        while count_flag(drawn, flag) < minimum:
            swapped = False
            for stratum in drawn:
                if count_flag(drawn, flag) >= minimum:
                    break
                if (flag, stratum) in exhausted:
                    continue
                if swap_one(drawn, walkers, stratum, flag, swaps):
                    swapped = True
                else:
                    exhausted.add((flag, stratum))
            if not swapped:
                break
    shortfalls = {flag: minimum - count_flag(drawn, flag)
                  for flag, minimum in QUOTAS.items()
                  if count_flag(drawn, flag) < minimum}
    return shortfalls, swaps


def swap_one(drawn: dict, walkers: dict, stratum: str, flag: str, swaps: list) -> bool:
    """One swap in one publisher: its latest-drawn paper that lacks `flag` and
    whose removal breaks no other met minimum goes; the next eligible paper
    with `flag` comes in. False when no such pair exists."""
    papers = drawn[stratum]
    lacking = sorted((p for p in papers if not p.flags.get(flag)),
                     key=lambda p: p.draw_rank, reverse=True)
    if not lacking:
        return False
    replacement = walkers[stratum].next_eligible(needs_flag=flag)
    if replacement is None:
        return False
    victim = next((p for p in lacking if swap_is_safe(drawn, p, replacement)), None)
    if victim is None:
        return False   # the replacement is spent; the walker moves on
    papers[papers.index(victim)] = replacement
    swaps.append({"minimum": flag, "stratum": stratum,
                  "out": victim.pmcid, "in": replacement.pmcid})
    print(f"minimum {flag}: {stratum} swapped {victim.pmcid} -> {replacement.pmcid}",
          flush=True)
    return True


def swap_is_safe(drawn: dict, victim, replacement) -> bool:
    """True when swapping leaves every currently met minimum still met."""
    for flag, minimum in QUOTAS.items():
        now = count_flag(drawn, flag)
        after = now - bool(victim.flags.get(flag)) + bool(replacement.flags.get(flag))
        if now >= minimum and after < minimum:
            return False
    return True


def count_flag(drawn: dict, flag: str) -> int:
    return sum(1 for papers in drawn.values() for p in papers if p.flags.get(flag))


def write_outputs(drawn: dict, walkers: dict, shortfalls: dict, swaps: list,
                  excluded_count: int) -> None:
    """MANIFEST_S2.tsv (one row per paper, the first manifest's columns) and
    DRAW_REPORT_S2.json (counts, swaps, skips, shortfalls)."""
    columns = ["role", "stratum", "pmcid", "version", "doi", "journal", "licence",
               "pages", "draw_rank", "two_column", "has_cell_table",
               "multi_panel_figure", "numbered", "author_year", "reference_count",
               "figure_count", "table_count", "title"]
    papers = [p for ps in drawn.values() for p in ps]
    with open(MANIFEST, "w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, delimiter="\t", lineterminator="\n")
        writer.writerow(columns)
        for paper in papers:
            record = {**asdict(paper), **paper.flags}
            writer.writerow([record.get(c, "") for c in columns])
    report = {
        "amendment": "A17", "series": 2, "seed": SEED, "scored": len(papers),
        "per_stratum": {name: len(ps) for name, ps in drawn.items()},
        "excluded_dois": excluded_count,
        "minimum_counts": {flag: count_flag(drawn, flag) for flag in QUOTAS},
        "minimums": QUOTAS, "shortfalls": shortfalls, "swaps": swaps,
        "candidates_per_stratum": {n: len(w.candidates) for n, w in walkers.items()},
        "skipped_per_stratum": {n: w.skipped for n, w in walkers.items()},
    }
    REPORT.write_text(json.dumps(report, indent=2), encoding="utf-8", newline="")
    print(json.dumps({k: report[k] for k in ("scored", "per_stratum", "minimum_counts",
                                             "shortfalls")}), flush=True)


if __name__ == "__main__":
    sys.exit(main())
