#!/usr/bin/env python
"""
Draw benchmark series 3: 90 new papers of mixed science (PROTOCOL.md amendment A22).

For biology researchers: round 3's recipe (A14) at a larger size. The fields,
the journals and the way a paper's field is decided (the publisher's own
label) are round 3's. The numbers are scaled from 40 papers to 90, keeping
half biology, a quarter physics and a quarter chemistry: 44, 23 and 23.
Every paper used before, for anything, is excluded.

Only the downloads are new: they run several at a time, before the draw. The
draw itself then reads the cache in A14's fixed order, so the number of
parallel downloads cannot change which papers are chosen.

Run (from src/v6):
    python benchmark/corpus_tools/build_manifest_s3.py

Writes benchmark/corpus/MANIFEST_S3.tsv and DRAW_REPORT_S3.json.
"""
from __future__ import annotations

import csv
import json
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import build_manifest as base  # noqa: E402
import build_manifest_a11 as a11  # noqa: E402
import build_manifest_a14 as a14  # noqa: E402

# --- Fixed by amendment A22. Changing any of these is a new amendment. ------
SEED = 20261227
QUOTAS = [   # (field, [(journal, papers), ...]) in table order
    ("biochemistry", [("eLife", 4), ("Commun Biol", 3), ("PLoS Biol", 2),
                      ("Proc Natl Acad Sci U S A", 2)]),
    ("biophysics", [("eLife", 4), ("Commun Biol", 3), ("Sci Adv", 2), ("Nat Commun", 2)]),
    ("developmental biology", [("eLife", 4), ("Commun Biol", 3), ("PLoS Genet", 2),
                               ("Proc Natl Acad Sci U S A", 2)]),
    ("computational biology", [("eLife", 4), ("Nucleic Acids Res", 3), ("PLoS Comput Biol", 4)]),
    ("physics", [("Commun Phys", 7), ("Light Sci Appl", 7), ("Proc Natl Acad Sci U S A", 3),
                 ("Sci Adv", 2), ("Nat Commun", 2), ("Sci Rep", 2)]),
    ("chemistry", [("Chem Sci", 7), ("Commun Chem", 4), ("JACS Au", 3), ("ACS Cent Sci", 3),
                   ("Front Chem", 2), ("Nat Commun", 2), ("Sci Adv", 2)]),
]
MIN_TABLE_PAPERS, MIN_FORMULA_PAPERS = 34, 34      # A14's 15 of 40, scaled to 90, rounded up
MANIFEST = base.CORPUS_DIR / "MANIFEST_S3.tsv"
REPORT = base.CORPUS_DIR / "DRAW_REPORT_S3.json"
LEDGER = HERE.parents[1] / "eval" / "fix_sets" / "LEDGER.tsv"

# --- Speed only: these do not affect which papers are drawn. ----------------
DOWNLOADS_AT_ONCE = 12
CANDIDATES_FETCHED_AHEAD = 40      # per (field, journal) list; later ones are fetched one by one


def main() -> int:
    """Set A22's numbers, download ahead, draw, write the manifest and report."""
    use_a22_settings()
    excluded = a11.exclusions() | a14.every_manifest_doi() | ledger_dois() | a14.local_dois()
    print(f"excluded DOIs: {len(excluded)}", flush=True)
    fetch_records_ahead()
    fetch_pdfs_ahead(excluded)
    walkers = new_walkers(excluded)
    drawn, passed_over, ended = a14.fill_in_turn(walkers)
    a14.write_outputs(drawn, walkers, passed_over, ended)
    label_report(len(excluded))
    return 0


# --- helpers (after the main function) ---------------------------------------

def use_a22_settings() -> None:
    """The A14 and A11 functions read these names when they are called."""
    a11.SEED = SEED
    a11.TREE = a14.SubjectTree()
    a11.field_of = a14.field_of_a14
    a11.counts = a14.counts_a14
    a14.SEED, a14.QUOTAS = SEED, QUOTAS
    a14.MIN_TABLE_PAPERS, a14.MIN_FORMULA_PAPERS = MIN_TABLE_PAPERS, MIN_FORMULA_PAPERS
    a14.MANIFEST, a14.REPORT = MANIFEST, REPORT


def ledger_dois() -> set:
    """Every paper drawn for any fix, whichever list it came from."""
    with open(LEDGER, encoding="utf-8", newline="") as handle:
        return {base.clean_doi(r["doi"]) for r in csv.DictReader(handle, delimiter="\t") if r["doi"]}


def new_walkers(excluded: set) -> dict:
    """One shuffled list per (field, journal). They share one exclusion set, so
    no paper is drawn twice; a copy, so that each draw starts from the same set."""
    shared = set(excluded)
    return {(f, j): a11.Walker(f, j, shared) for f, cells in QUOTAS for j, _ in cells}


def fetch_records_ahead() -> None:
    """Download the first candidates' records and XML, each paper once."""
    numbers = {n for f, cells in QUOTAS for j, _ in cells
               for n in a11.shuffled_candidates(f, j)[:CANDIDATES_FETCHED_AHEAD]}
    print(f"records fetched ahead: {len(numbers)}", flush=True)
    with ThreadPoolExecutor(DOWNLOADS_AT_ONCE) as pool:
        list(pool.map(fetch_record, sorted(numbers)))


def fetch_record(number: str) -> None:
    version = base.latest_version(f"PMC{number}")
    if not version:
        return
    folder = f"{base.BUCKET}/{version}/{version}"
    record = json.loads(base.fetch_cached(f"{folder}.json", f"{version}.json"))
    if record.get("license_code") == "CC BY" and record.get("xml_url"):
        base.fetch_cached(f"{folder}.xml", f"{version}.xml")


def fetch_pdfs_ahead(excluded: set) -> None:
    """Rehearse the draw without page counts to learn which PDFs it needs,
    then download those together. (A page count never decides a draw.)"""
    real_page_count, a11.page_count = a11.page_count, lambda version: 0
    try:
        drawn, _, _ = a14.fill_in_turn(new_walkers(excluded))
    finally:
        a11.page_count = real_page_count
    print(f"rehearsal drew {len(drawn)}; downloading PDFs, then the real draw", flush=True)
    with ThreadPoolExecutor(DOWNLOADS_AT_ONCE) as pool:
        list(pool.map(fetch_pdf, [p.version for p in drawn]))


def fetch_pdf(version: str) -> None:
    path = base.CACHE_DIR / f"{version}.pdf"
    if not path.exists():
        path.write_bytes(base.http_get(f"{base.BUCKET}/{version}/{version}.pdf"))


def label_report(excluded_count: int) -> None:
    """a14.write_outputs names itself in the report; name this draw instead."""
    report = json.loads(REPORT.read_text(encoding="utf-8"))
    report["amendment"] = "A22"
    report["excluded_dois"] = excluded_count
    REPORT.write_text(json.dumps(report, indent=2), encoding="utf-8", newline="")


if __name__ == "__main__":
    sys.exit(main())
