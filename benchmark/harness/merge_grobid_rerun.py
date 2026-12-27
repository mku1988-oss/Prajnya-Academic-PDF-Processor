#!/usr/bin/env python
"""
Put GROBID's rerun papers in place of the ones a power cut spoiled (PROTOCOL.md A22, power cuts).

For biology researchers: 25 papers lost their Crossref lookups when the
internet went down, and were run again on their own. This script
  1. keeps a full copy of the first GROBID outputs and of the time records,
  2. replaces the outputs of the rerun papers in the main run,
  3. corrects GROBID's total time: first total - the papers' first times + their new times,
  4. splits that time into reading and waiting for Crossref, and saves it.
It stops, changing nothing, if a rerun paper is missing or lost a request again.

Run: python benchmark/harness/merge_grobid_rerun.py --run s3r1 --rerun s3r1g
"""
import argparse
import json
import shutil
from pathlib import Path

from grobid_lookup_time import split_time

OUTPUTS = Path(__file__).resolve().parents[1] / "outputs"
TOOL = "grobid_consolidated"


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", required=True)
    parser.add_argument("--rerun", required=True)
    parser.add_argument("--outputs", type=Path, default=OUTPUTS)
    args = parser.parse_args()
    main_run, rerun = args.outputs / f"run{args.run}", args.outputs / f"run{args.rerun}"
    kept = args.outputs / f"run{args.run}_powercut"
    if kept.exists():
        raise SystemExit(f"{kept} exists: this run was merged before")

    first, again = paper_seconds(main_run / TOOL), paper_seconds(rerun / TOOL)
    split = joined_split(main_run / TOOL, rerun / TOOL, set(first) - set(again), set(again))
    check_rerun(rerun, first, again, split)

    shutil.copytree(main_run / TOOL, kept / TOOL)
    shutil.copy2(main_run / "timings.jsonl", kept / "timings.jsonl")
    for pmcid in again:
        shutil.copy2(rerun / TOOL / f"{pmcid}.tei.xml", main_run / TOOL / f"{pmcid}.tei.xml")
    total = correct_total(main_run / "timings.jsonl", first, again)
    split.update(total_seconds=total, rerun_papers=sorted(again))
    (main_run / "grobid_time_split.json").write_text(json.dumps(split, indent=1), encoding="utf-8")
    print(json.dumps(split, indent=1))
    return 0


# --- helpers (after the main function) ----------------------------------------

def paper_seconds(folder: Path) -> dict:
    lines = (folder / "papers.jsonl").read_text(encoding="utf-8").splitlines()
    return {p["pmcid"]: p["seconds"] for p in map(json.loads, lines)}


def joined_split(first_folder: Path, rerun_folder: Path, keep: set, again: set) -> dict:
    """The time split over the good papers of the first run plus the rerun papers."""
    parts = [split_time(first_folder, keep), split_time(rerun_folder, again)]
    joined = {key: round(sum(p[key] for p in parts), 1)
              for key in ("papers", "requests", "reading_seconds", "waiting_seconds")}
    return {**joined, "problems": parts[0]["problems"] + parts[1]["problems"]}


def check_rerun(rerun: Path, first: dict, again: dict, split: dict) -> None:
    """Every rerun paper belongs to the run, has an output, and every request was answered."""
    missing = [p for p in again if p not in first or not (rerun / TOOL / f"{p}.tei.xml").exists()]
    if missing or split["problems"] or not (rerun / TOOL / "batch.done").exists():
        raise SystemExit(f"not merged. missing: {missing}; problems: {split['problems']}; "
                         f"rerun finished: {(rerun / TOOL / 'batch.done').exists()}")


def correct_total(timings: Path, first: dict, again: dict) -> float:
    """Rewrite GROBID's one total in the time records; every other line stays as it is."""
    lines, total = [], None
    for line in timings.read_text(encoding="utf-8").splitlines():
        record = json.loads(line)
        if record.get("tool") == TOOL and "seconds" in record:
            record["seconds_before_rerun"] = record["seconds"]
            total = record["seconds"] = round(record["seconds"] - sum(first[p] for p in again) + sum(again.values()), 2)
            line = json.dumps(record)
        lines.append(line)
    timings.write_text("\n".join(lines) + "\n", encoding="utf-8")
    return total


if __name__ == "__main__":
    raise SystemExit(main())
