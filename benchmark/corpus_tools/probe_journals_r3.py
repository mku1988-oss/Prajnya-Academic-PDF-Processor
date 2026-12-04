#!/usr/bin/env python
"""
Round 3 (draft amendment A14): can a candidate journal give papers a field label?

For each candidate journal: how many CC BY papers PMC lists for 2023, and,
for the first 4 of them (PMC's own order, not a draw), whether the PMC OA
bucket has them as CC BY research articles with a body, and which subject
labels their JATS carries (subj-group types and subjects, and keyword count
for the Springer Nature taxonomy). Nothing here is drawn or scored: it only
decides which journals CAN be used, before the amendment is written.

Run (from src/v6):  python benchmark/corpus_tools/probe_journals_r3.py
"""
from __future__ import annotations

import sys
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import build_manifest as base  # noqa: E402
import build_manifest_a11 as a11  # noqa: E402

CANDIDATES = ["eLife", "Commun Biol", "Commun Phys", "Commun Chem", "ACS Cent Sci", "JACS Au",
              "Chem Sci", "Light Sci Appl", "PLoS Biol", "Cell Rep", "Nucleic Acids Res",
              "PLoS Genet", "Phys Rev Res", "New J Phys"]
SAMPLE = 4


def main() -> int:
    sys.stdout.reconfigure(encoding="utf-8")
    for journal in CANDIDATES:
        try:
            listing = a11.esearch_page(journal, "2023[pdat]", "r3probe_2023")
        except Exception as error:
            print(f"\n## {journal}: esearch failed ({error})")
            continue
        print(f"\n## {journal}: {listing['count']} CC BY papers listed in 2023")
        for number in listing["idlist"][:SAMPLE]:
            print("  ", describe(number))
    return 0


# --- helpers (after the main function) ---------------------------------------

def describe(number: str) -> str:
    import json
    pmcid = f"PMC{number}"
    version = base.latest_version(pmcid)
    if not version:
        return f"{pmcid}: not in the OA bucket"
    record = json.loads(base.fetch_cached(f"{base.BUCKET}/{version}/{version}.json", f"{version}.json"))
    root = base.parse_jats(base.fetch_cached(f"{base.BUCKET}/{version}/{version}.xml", f"{version}.xml"))
    if root is None:
        return f"{pmcid}: XML does not parse"
    groups = a11.subject_groups(root)
    keywords = sum(1 for k in root.iter("kwd") if k.text)
    body = root.find(".//body") is not None
    return (f"{pmcid}: {record.get('license_code')}, {root.get('article-type')}, body {body}, "
            f"{keywords} kwd, subjects {dict((k, v[:6]) for k, v in groups.items())}")


if __name__ == "__main__":
    sys.exit(main())
