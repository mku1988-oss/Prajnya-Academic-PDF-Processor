#!/usr/bin/env python
"""
Draw benchmark round 3's 40 scored papers (PROTOCOL.md amendment A14).

For biology researchers: the same six fields as round 2, from round 2's
journals plus eleven more. A paper's field comes from the publisher's own
label (A14's field rules), never from any tool. Each (field, journal)
candidate list is shuffled once with the seed fixed in A14, and the cells
are filled one paper at a time, in turn. While filling, at least 15 papers
must have a table with cells and 15 a display formula in MathML: a paper is
passed over only when the minimums would otherwise be missed.

Every paper used before is excluded, including the researcher's own local
U2 and U4 papers (by DOI, read at run time from the folders that `.env`'s
BENCH_LOCAL_EXCLUDE names, separated by ";"; nothing of them, and no path,
is written to the repository).

Run (from src/v6):
    python benchmark/corpus_tools/build_manifest_a14.py

Writes benchmark/corpus/MANIFEST_A14.tsv and DRAW_REPORT_A14.json. Listings,
records, XML and PDFs are cached (corpus/cache/), so a re-run gives the
identical draw.
"""
from __future__ import annotations

import csv
import json
import sys
from dataclasses import asdict
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
import build_manifest as base  # noqa: E402
import build_manifest_a11 as a11  # noqa: E402
from subject_tree import SubjectTree  # noqa: E402

# --- Fixed by amendment A14. Changing any of these is a new amendment. ------
SEED = 20261203
QUOTAS = [   # (field, [(journal, papers), ...]) in table order
    ("biochemistry", [("eLife", 2), ("Commun Biol", 1), ("PLoS Biol", 1),
                      ("Proc Natl Acad Sci U S A", 1)]),
    ("biophysics", [("eLife", 2), ("Commun Biol", 1), ("Sci Adv", 1), ("Nat Commun", 1)]),
    ("developmental biology", [("eLife", 2), ("Commun Biol", 1), ("PLoS Genet", 1),
                               ("Proc Natl Acad Sci U S A", 1)]),
    ("computational biology", [("eLife", 2), ("Nucleic Acids Res", 1), ("PLoS Comput Biol", 2)]),
    ("physics", [("Commun Phys", 3), ("Light Sci Appl", 3), ("Proc Natl Acad Sci U S A", 1),
                 ("Sci Adv", 1), ("Nat Commun", 1), ("Sci Rep", 1)]),
    ("chemistry", [("Chem Sci", 3), ("Commun Chem", 2), ("JACS Au", 1), ("ACS Cent Sci", 1),
                   ("Front Chem", 1), ("Nat Commun", 1), ("Sci Adv", 1)]),
]
MIN_TABLE_PAPERS, MIN_FORMULA_PAPERS = 15, 15
NATURE_TAXONOMY = {"Commun Biol", "Commun Phys", "Commun Chem", "Light Sci Appl"}
WHOLE_JOURNAL_CHEMISTRY = {"Chem Sci", "JACS Au", "ACS Cent Sci"}
ELIFE = {"Biochemistry and Chemical Biology": "biochemistry",
         "Structural Biology and Molecular Biophysics": "biophysics",
         "Physics of Living Systems": "biophysics",
         "Developmental Biology": "developmental biology",
         "Computational and Systems Biology": "computational biology"}
PLOS = {"Biochemistry": "biochemistry", "Biophysics": "biophysics",
        "Developmental Biology": "developmental biology",
        "Computational Biology": "computational biology"}
#: Folders of the researcher's local runs, from .env (machine-specific, never committed).
LOCAL_SETS_ENV = "BENCH_LOCAL_EXCLUDE"
MANIFEST = a11.CORPUS_DIR / "MANIFEST_A14.tsv"
REPORT = a11.CORPUS_DIR / "DRAW_REPORT_A14.json"


def main() -> int:
    """List, shuffle and fill every cell one paper at a time; write the manifest."""
    a11.SEED = SEED                          # the shuffle key uses a11.SEED
    a11.TREE = SubjectTree()
    a11.field_of = field_of_a14              # a11.check looks field_of up at call time
    a11.counts = counts_a14
    excluded = a11.exclusions() | every_manifest_doi() | local_dois()
    print(f"excluded DOIs: {len(excluded)}")
    walkers = {(f, j): a11.Walker(f, j, excluded) for f, cells in QUOTAS for j, _ in cells}
    drawn, passed_over, ended = fill_in_turn(walkers)
    write_outputs(drawn, walkers, passed_over, ended)
    return 0


# --- helpers (after the main function) ---------------------------------------

def fill_in_turn(walkers):
    """One paper per cell per turn (rows, then cells, in table order), minimums kept."""
    need = {(f, j): n for f, cells in QUOTAS for j, n in cells}
    drawn, passed_over, ended = [], {"table": 0, "formula": 0}, []
    while any(need.values()):
        for field_name, cells in QUOTAS:
            for journal, _ in cells:
                cell = (field_name, journal)
                if need[cell] and cell not in ended:
                    paper = next_allowed(walkers[cell], drawn, sum(need.values()), passed_over)
                    if paper is None:
                        ended.append(cell)
                        need[cell] = 0
                        print(f"  cell ended: {field_name} / {journal}")
                        continue
                    drawn.append(paper)
                    need[cell] -= 1
                    print(f"{len(drawn):2d} {field_name:22s} {journal:26s} {paper.pmcid} "
                          f"T{int(has_table(paper))} F{int(has_formula(paper))}", flush=True)
    return drawn, passed_over, ended


def next_allowed(walker, drawn, slots_left, passed_over):
    """The cell's next eligible paper that keeps both minimums reachable (A14)."""
    while True:
        paper = walker.next()
        if paper is None:
            return None
        owed_table = max(0, MIN_TABLE_PAPERS - sum(has_table(p) for p in drawn))
        owed_formula = max(0, MIN_FORMULA_PAPERS - sum(has_formula(p) for p in drawn))
        tight_table = owed_table >= slots_left and not has_table(paper)
        tight_formula = owed_formula >= slots_left and not has_formula(paper)
        if tight_table or tight_formula:
            passed_over["table" if tight_table else "formula"] += 1
            continue
        return paper


def has_table(paper) -> bool:
    return paper.counts.get("tables_with_cells", 0) > 0


def has_formula(paper) -> bool:
    return paper.counts.get("display_formulas", 0) > 0


def field_of_a14(root, journal: str):
    """A14's field rules for the new journals; A11's for its own."""
    groups = a11.subject_groups(root)
    if journal == "eLife":
        return only({ELIFE[s] for s in groups.get("heading", []) if s in ELIFE})
    if journal in ("PLoS Biol", "PLoS Genet"):
        return only({PLOS[s] for s in groups.get("Discipline-v3", []) if s in PLOS})
    if journal == "Nucleic Acids Res":
        return "computational biology" if "Computational Biology" in groups.get("heading", []) else None
    if journal in WHOLE_JOURNAL_CHEMISTRY:
        return "chemistry"
    if journal in NATURE_TAXONOMY:
        return a11.TREE.field_of([k.text for k in root.iter("kwd") if k.text])
    return ORIGINAL_FIELD_OF(root, journal)


ORIGINAL_FIELD_OF = a11.field_of
ORIGINAL_COUNTS = a11.counts


def only(fields: set):
    """The one field reached, or None (none, or two)."""
    return fields.pop() if len(fields) == 1 else None


def counts_a14(root) -> dict:
    """A11's counts, plus tables whose cells are in the JATS (A14 minimum)."""
    found = ORIGINAL_COUNTS(root)
    found["tables_with_cells"] = sum(1 for wrap in root.iter("table-wrap")
                                     if wrap.find(".//table") is not None)
    return found


def every_manifest_doi() -> set:
    """Every DOI of every earlier manifest (A14). `base.manifest_dois` reads
    only round 1's MANIFEST.tsv, so round 2, its confirmations, the unseen
    sets and CC are added here. A14's own manifest is not an exclusion, or a
    re-run would skip its own papers."""
    found = set()
    for manifest in sorted(a11.CORPUS_DIR.glob("MANIFEST*.tsv")):
        if manifest.name == MANIFEST.name:
            continue
        with open(manifest, encoding="utf-8") as handle:
            found |= {base.clean_doi(r["doi"]) for r in csv.DictReader(handle, delimiter="	")
                      if r.get("doi")}
    print(f"earlier manifests' DOIs: {len(found)}")
    return found


def local_dois() -> set:
    """DOIs of the researcher's local U2 and U4 papers, read here, never written."""
    import os
    from dotenv import load_dotenv
    load_dotenv(Path(__file__).resolve().parents[2] / ".env")
    found = set()
    folders = [Path(f) for f in os.environ.get(LOCAL_SETS_ENV, "").split(";") if f.strip()]
    for folder in folders:
        for path in folder.glob("*.v6.json"):
            doc = json.loads(path.read_text(encoding="utf-8"))
            doi = (doc.get("metadata_final") or {}).get("doi") or ""
            if doi:
                found.add(base.clean_doi(doi))
    print(f"local papers excluded by DOI: {len(found)} (not written anywhere)")
    return found


def write_outputs(drawn, walkers, passed_over, ended) -> None:
    columns = ["role", "field", "journal", "pmcid", "version", "doi", "licence", "pages", "draw_rank",
               "figures", "tables", "tables_with_cells", "display_formulas", "inline_formulas",
               "references", "title"]
    with open(MANIFEST, "w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, delimiter="\t", lineterminator="\n")
        writer.writerow(columns)
        for paper in drawn:
            record = {**asdict(paper), **paper.counts}
            writer.writerow([record.get(c, "") for c in columns])
    report = {
        "amendment": "A14", "seed": SEED, "scored": len(drawn),
        "per_field": {f: sum(1 for p in drawn if p.field == f) for f, _ in QUOTAS},
        "per_journal": {j: sum(1 for p in drawn if p.journal == j) for j in sorted({p.journal for p in drawn})},
        "papers_with_tables": sum(has_table(p) for p in drawn),
        "papers_with_display_formulas": sum(has_formula(p) for p in drawn),
        "passed_over_for_minimums": passed_over,
        "cells_that_ended": [f"{f} / {j}" for f, j in ended],
        "skipped": {f"{f} / {j}": w.skipped for (f, j), w in walkers.items()},
        "candidates": {f"{f} / {j}": len(w.candidates) for (f, j), w in walkers.items()},
    }
    REPORT.write_text(json.dumps(report, indent=2), encoding="utf-8", newline="")
    print(json.dumps({k: report[k] for k in ("scored", "per_field", "papers_with_tables",
                                             "papers_with_display_formulas", "passed_over_for_minimums",
                                             "cells_that_ended")}))


if __name__ == "__main__":
    sys.exit(main())
