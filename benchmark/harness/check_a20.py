#!/usr/bin/env python
"""
Amendment A20's check: does reading a page's `body` change the body text?

For biology researchers: A20 says the benchmark now reads Prajnya's own `body`
instead of rebuilding the page text from `content`. That is only safe if the
two are the same text on every paper already on disk, apart from the one
change Prajnya makes on purpose (a drop capital rejoined on the article's
first line). This script compares, page by page and after §5 normalisation,
the OLD body text (the adapter's `body_text` run on the page with `body`
removed, which is exactly the pre-A20 path) with the NEW text (the adapter's
`body_text` on the page as it stands), and lists every page that differs.

Nothing is changed to make the pages agree: the differences are reported, and
the researcher decides what they mean.

Usage (CPU only, no model, no PDF): it exits 0 when every page agrees and 1
when any page differs:

    python benchmark/harness/check_a20.py
    python benchmark/harness/check_a20.py --root <the tree holding the outputs>

`--root` says where the outputs are read from (default: this repository); the
report is always written to this repository's `benchmark/results/A20_check.md`.
Only `*.v6.json` documents are read, and the script refuses to read anything
(exit 2) when a path it would read is a series 2 path (`runs2`) or a document
of a paper listed in `benchmark/corpus/MANIFEST_S2.tsv`.
"""
from __future__ import annotations

import argparse
import json
import re
import sys
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]          # this is benchmark/harness/check_a20.py
sys.path.insert(0, str(REPO_ROOT / "benchmark"))

from adapters import prajnya                              # noqa: E402
from harness.text_utils import normalise_for_scoring      # noqa: E402

#: The three sets of Prajnya outputs to check (protocol A20 point 3).
OUTPUT_FOLDERS = ("benchmark/outputs/runa14b/prajnya",
                  "benchmark/outputs/runa16/prajnya",
                  "run_outputs_v6.13.0/documents")
#: Never read: the series 2 corpus is a different round, and A18's rule.
NEVER_READ = "runs2"
SERIES_2_MANIFEST = "benchmark/corpus/MANIFEST_S2.tsv"
REPORT = REPO_ROOT / "benchmark" / "results" / "A20_check.md"
#: How much of a differing page is shown (both texts, from their first difference).
SHOWN = 80


def main(argv: list[str] | None = None) -> int:
    """Refuse what must not be read, then compare every document and write the
    report. Exit 2 when a read is refused, 0 when every page agrees, 1 when
    any page differs."""
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--root", default=str(REPO_ROOT),
                        help="the tree whose outputs are read (default: this repository)")
    args = parser.parse_args(argv)
    root = Path(args.root)
    refused = refusal(root)
    if refused:
        print(refused, file=sys.stderr)
        return 2
    documents = output_documents(root)
    series_2 = series_2_pmcids(root)
    for path in documents:
        listed = pmcids_of(path) & series_2
        if listed:
            print(f"refused: {path.name} is a paper of the series 2 manifest "
                  f"({', '.join(sorted(listed))}); that corpus is never read",
                  file=sys.stderr)
            return 2
    with ProcessPoolExecutor(max_workers=12) as pool:
        results = list(pool.map(compare_file, documents))
    write_report(results)
    pages = sum(r["pages"] for r in results)
    equal = sum(r["equal"] for r in results)
    differing = sum(len(r["differences"]) for r in results)
    print(f"{len(results)} documents, {pages} pages compared, {equal} equal, "
          f"{differing} differ -> {REPORT.relative_to(REPO_ROOT)}")
    # A check that finds a difference fails, so a run cannot pass by ignoring one.
    return 1 if differing else 0


# --- helpers (after the main function, per CLAUDE.md) ------------------------

def refusal(root: Path) -> str | None:
    """Why the check must not run, or None: a series 2 path (`runs2`) among
    the paths it would read. Nothing is read before this passes."""
    paths = [root, *(root / folder for folder in OUTPUT_FOLDERS),
             root / SERIES_2_MANIFEST]
    for path in paths:
        if NEVER_READ in path.as_posix():
            return (f"refused: {path.as_posix()} is a series 2 path; the series 2 "
                    "corpus is a different round and is never read")
    return None


def output_documents(root: Path) -> list[Path]:
    """Every Prajnya document (`*.v6.json`) under the three folders, in a
    stable order. Run summaries and other JSON are not documents."""
    found = []
    for folder in OUTPUT_FOLDERS:
        directory = root / folder
        if not directory.is_dir():
            continue
        found.extend(sorted(directory.rglob("*.v6.json")))
    return found


def series_2_pmcids(root: Path) -> set[str]:
    """The PMCID column of the series 2 manifest, so those papers are refused."""
    manifest = root / SERIES_2_MANIFEST
    if not manifest.is_file():
        return set()
    ids = set()
    for line in manifest.read_text(encoding="utf-8").splitlines()[1:]:
        columns = line.split("\t")
        if len(columns) > 2 and columns[2].strip():
            ids.add(columns[2].strip())
    return ids


def pmcids_of(path: Path) -> set[str]:
    """Every PMC id the path carries - from the file name or from any parent
    folder name - so a series 2 paper cannot hide under a folder name."""
    return set(re.findall(r"PMC\d+", path.as_posix()))


def compare_file(path: Path) -> dict:
    """One document: how many pages were compared, how many are equal, the
    differences (file, page, the first differing characters of each text), and
    how many pages Prajnya itself rewrote (a rejoined drop capital)."""
    data = json.loads(path.read_text(encoding="utf-8"))
    contract = (data.get("document_info") or {}).get("contract_version")
    differences, compared, equal, plain, rewritten = [], 0, 0, 0, 0
    for page in data.get("pages") or []:
        if not isinstance(page, dict):
            continue
        # The adapter's own old path: the same `body_text` on the page with
        # `body` removed - no hand-copied rebuild that could drift.
        old_page = {key: value for key, value in page.items() if key != "body"}
        old_text, new_text = prajnya.body_text(old_page), prajnya.body_text(page)
        old = normalise_for_scoring(old_text)
        new = normalise_for_scoring(new_text)
        compared += 1
        plain += old_text != new_text          # differs before §5 normalisation
        rewritten += _rewritten_by_prajnya(page)
        if old == new:
            equal += 1
        else:
            differences.append({"file": path.name, "page": page.get("page_number"),
                                "old": first_difference(old, new),
                                "new": first_difference(new, old)})
    return {"file": path.name, "contract": contract, "pages": compared, "equal": equal,
            "plain_differences": plain, "rewritten_pages": rewritten,
            "differences": differences}


def _rewritten_by_prajnya(page: dict) -> int:
    """1 when the page's `body` is not the plain removal rebuild of its
    `content` - Prajnya's own change (a rejoined drop capital, contract 1.10),
    else 0."""
    body = page.get("body")
    if not isinstance(body, str):
        return 0
    content = page.get("content") or ""
    metadata = page.get("metadata") or {}
    stretches = prajnya._removed_stretches(content, (metadata.get("furniture") or [])
                                           + (metadata.get("outside_body") or []))
    return int(prajnya._text_without(content, stretches) != body)


def first_difference(text: str, other: str) -> str:
    """`text` from where it stops agreeing with `other` (80 characters), so a
    reader sees what is on each side at the first difference."""
    shared = 0
    while shared < min(len(text), len(other)) and text[shared] == other[shared]:
        shared += 1
    return text[shared:shared + SHOWN]


def write_report(results: list[dict]) -> None:
    """`benchmark/results/A20_check.md`: what was compared, what agrees, and
    every page that differs. No machine paths in the report: it names the
    output folders and file names only."""
    pages = sum(r["pages"] for r in results)
    equal = sum(r["equal"] for r in results)
    plain = sum(r["plain_differences"] for r in results)
    differences = [d for r in results for d in r["differences"]]
    folders = ", ".join(f"`{folder}`" for folder in OUTPUT_FOLDERS)
    lines = ["# A20 check: does reading `body` change the body text?", "",
             "Per page over the Prajnya documents (`*.v6.json`) in " + folders +
             ": the OLD body text (the adapter's `body_text` on the page with "
             "`body` removed, the pre-A20 path) compared with the NEW text "
             "(the adapter's `body_text` on the page as it stands), after "
             "§5 normalisation (`harness/text_utils.normalise_for_scoring`).", "",
             f"- documents compared: {len(results)}",
             f"- pages compared: {pages}",
             f"- pages equal: {equal}",
             f"- pages differing: {len(differences)}",
             f"- pages whose text differs BEFORE §5 normalisation: {plain} "
             "(the old rebuild blanks a left-out span with spaces, `body` removes "
             "it; §5 step 4 collapses both to the same text)"]
    if not any(r["rewritten_pages"] for r in results):
        contracts = sorted({str(r["contract"]) for r in results if r["contract"]})
        lines.append(f"No page in these folders has a rejoined drop capital "
                     f"(all are contract {'/'.join(contracts)} outputs), so that "
                     "exception is not exercised here.")
    lines.append("")
    if differences:
        lines += ["## Every page that differs", "",
                  "| file | page | old rebuild | new (`body`) |", "|---|---|---|---|"]
        for entry in differences:
            lines.append("| {} | {} | {} | {} |".format(
                entry["file"], entry["page"],
                entry["old"].replace("|", "\\|"), entry["new"].replace("|", "\\|")))
    else:
        lines.append("No page differs: `body` is the same text as the old rebuild "
                     "on every page checked.")
    lines.append("")
    REPORT.parent.mkdir(parents=True, exist_ok=True)
    REPORT.write_text("\n".join(lines), encoding="utf-8", newline="")


if __name__ == "__main__":
    raise SystemExit(main())
