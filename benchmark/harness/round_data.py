#!/usr/bin/env python
"""
Where each benchmark round's published scores, timings and outputs live.

For biology researchers: round 2 published every tool from one run (`a11`).
Round 3 publishes Prajnya from its SECOND pass (`a14b`, which carries the
surrogate fix, amendment A15) and every other tool from the FIRST pass
(`a14`). This module is the one place that knows that, so the report tables
and the plots cannot disagree about it.

    rows = load_rows(3)                 # one dict per (tool, paper), all measures
    seconds = seconds_per_page(3)       # tool -> seconds per page
    path = common_output(3, "prajnya", "PMC12407556")
"""
from __future__ import annotations

import csv
import json
from pathlib import Path

BENCH = Path(__file__).resolve().parents[1]
OUTPUTS = BENCH / "outputs"

#: The two Prajnya rows (the `online` row is the local run re-cited online).
PRAJNYA_TOOLS = ("prajnya", "prajnya_online")

ROUNDS = {
    2: {"manifest": "MANIFEST_A11.tsv", "run": "a11", "prajnya_run": "a11",
        "scores": "per_paper_scored_key.jsonl", "prefix": "", "date": "2026-11-23"},
    3: {"manifest": "MANIFEST_A14.tsv", "run": "a14", "prajnya_run": "a14b",
        "scores": "per_paper_scored_key_a14.jsonl", "prefix": "r3_", "date": "2026-12-04"},
    # Round 4 = series 2, round 1 (A17, A18): a new corpus of 90 papers, one pass.
    4: {"manifest": "MANIFEST_S2.tsv", "run": "s2r1", "prajnya_run": "s2r1",
        "scores": "per_paper_scored_key_a14.jsonl", "prefix": "r4_", "date": "2026-12-14"},
    # Round 5 = series 3 (A22): 90 new mixed-science papers, one pass, GROBID online only.
    5: {"manifest": "MANIFEST_S3.tsv", "run": "s3r1", "prajnya_run": "s3r1",
        "scores": "per_paper_scored_key_a14.jsonl", "prefix": "r5_", "date": "2026-12-27"},
}

#: The paper groups a round is broken down by: name -> the strata in it.
FIELDS = {"Biology": ["biochemistry", "biophysics", "developmental biology", "computational biology"],
          "Physics": ["physics"], "Chemistry": ["chemistry"]}
PUBLISHERS = {"Cell Press": ["CellPress"], "eLife": ["eLife"], "Frontiers": ["Frontiers"],
              "Nature Comms": ["NatureComms"], "PLOS": ["PLOS"]}


def paper_groups(round_number: int) -> dict[str, list[str]]:
    """Rounds 1 to 3 and 5 were drawn by field, round 4 by publisher (A17)."""
    return PUBLISHERS if round_number == 4 else FIELDS


def load_rows(round_number: int) -> list[dict]:
    """Every published per-paper score row of the round."""
    spec = ROUNDS[round_number]
    rows = [r for r in _rows(spec["run"], spec["scores"]) if r["tool"] not in PRAJNYA_TOOLS]
    rows += [r for r in _rows(spec["prajnya_run"], spec["scores"]) if r["tool"] in PRAJNYA_TOOLS]
    return rows


def run_for(round_number: int, tool: str) -> str:
    """The run whose output is published for this tool."""
    spec = ROUNDS[round_number]
    return spec["prajnya_run"] if tool in PRAJNYA_TOOLS else spec["run"]


def common_output(round_number: int, tool: str, pmcid: str) -> Path:
    """The tool's common-format output for one paper."""
    return OUTPUTS / f"run{run_for(round_number, tool)}" / "common" / tool / f"{pmcid}.json"


def manifest_rows(round_number: int) -> list[dict]:
    with open(BENCH / "corpus" / ROUNDS[round_number]["manifest"], encoding="utf-8") as f:
        return list(csv.DictReader(f, delimiter="\t"))


def scored_pmcids(round_number: int) -> set[str]:
    return {r["pmcid"] for r in manifest_rows(round_number) if r["role"] == "scored"}


def timings(round_number: int, tool: str) -> list[dict]:
    """The tool's timing records from the run that is published for it."""
    path = OUTPUTS / f"run{run_for(round_number, tool)}" / "timings.jsonl"
    return [r for r in (json.loads(line) for line in path.read_text(encoding="utf-8").splitlines()
                        if line) if r.get("tool") == tool]


def seconds_per_page(round_number: int) -> dict:
    """Tool -> seconds per page over the scored papers.

    Round 2 ran one paper at a time (one record per paper); round 3 ran each
    tool in its own batch mode (A13: one record for the whole corpus)."""
    scored = scored_pmcids(round_number)
    result = {}
    for tool in ("prajnya", "grobid", "grobid_consolidated", "docling", "docling_formula",
                 "marker", "mineru"):
        records = timings(round_number, tool)
        batch = [r for r in records if r.get("mode") == "batch" and "seconds" in r]
        if batch:
            result[tool] = batch[-1]["seconds"] / batch[-1]["pages"]
            continue
        own = [r for r in records if r.get("pmcid") in scored and "seconds" in r]
        if own:
            result[tool] = sum(r["seconds"] for r in own) / sum(r["pages"] for r in own)
    return result


def online_recite_seconds(round_number: int) -> float | None:
    """Seconds Prajnya's `online` re-cite took over the round's papers (batch rounds)."""
    records = [r for r in timings(round_number, "prajnya_online") if r.get("event") == "recite"]
    return records[-1]["seconds"] if records else None


def _rows(run: str, name: str) -> list[dict]:
    path = OUTPUTS / f"run{run}" / "scores" / name
    return [json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line]
