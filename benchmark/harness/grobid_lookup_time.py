#!/usr/bin/env python
"""
Split GROBID's one online run into reading time and Crossref waiting time (PROTOCOL.md A22, 6a).

For biology researchers: GROBID asks Crossref about the paper itself, then,
after it has read the reference list, about every reference. While it waits it
does nothing else for that paper, and papers are sent one at a time. So

    time before the lookup = total time - the stretches spent waiting.

Two logs give those stretches (switched on in runners/grobid/grobid_s3.yaml):
crossref.log has a line when each request is made, http.log a line when each
request's connection is closed. Per paper there are two stretches: the first
request (the paper itself), and from the second request to the last answer (the
references, pauses between requests included, since GROBID makes them on purpose
to respect Crossref's limits).

Run: python benchmark/harness/grobid_lookup_time.py --run <run>/grobid_consolidated
"""
import argparse
import json
import sys
from datetime import datetime
from pathlib import Path

REQUEST_MADE = "New request in the pool"
REQUEST_ENDED = "Connection manager shut down"


def main() -> int:
    """Print the split over the run; stop if the logs do not account for every request."""
    parser = argparse.ArgumentParser()
    parser.add_argument("--run", required=True, type=Path, help="GROBID's output folder of the run")
    split = split_time(parser.parse_args().run)
    print(json.dumps(split, indent=1))
    return 1 if split["problems"] else 0


# --- helpers (after the main function) ----------------------------------------

def split_time(folder: Path, only: set | None = None) -> dict:
    """Reading and waiting seconds of the run in `folder`, over all its papers or `only` those named."""
    papers = [json.loads(line) for line in (folder / "papers.jsonl").read_text(encoding="utf-8").splitlines()]
    crossref, http = ((folder / name).read_bytes() for name in ("crossref.log", "http.log"))
    waiting = reading = requests = 0.0
    counted = 0
    problems, before = [], {"crossref": 0, "http": 0}
    for paper in papers:
        made = stamps(crossref[before["crossref"]:paper["crossref_bytes"]], REQUEST_MADE)
        ended = stamps(http[before["http"]:paper["http_bytes"]], REQUEST_ENDED)
        before = {"crossref": paper["crossref_bytes"], "http": paper["http_bytes"]}
        if only is not None and paper["pmcid"] not in only:
            continue
        counted += 1
        if len(made) != len(ended):
            problems.append(f"{paper['pmcid']}: {len(made)} requests made, {len(ended)} ended")
        wait = waiting_seconds(made, ended)
        if wait > paper["seconds"]:
            problems.append(f"{paper['pmcid']}: waited {wait:.1f} s of {paper['seconds']:.1f} s")
        waiting, reading, requests = waiting + wait, reading + paper["seconds"] - wait, requests + len(made)
    return {"papers": counted, "requests": int(requests), "reading_seconds": round(reading, 1),
            "waiting_seconds": round(waiting, 1), "problems": problems}


def stamps(log: bytes, text: str) -> list:
    """The times (seconds) of the log lines that hold `text`. A reference's own line
    breaks can put `text` on a later line than the time, so the last time seen counts."""
    found, last = [], None
    for line in log.decode("utf-8", errors="replace").splitlines():
        try:
            last = datetime.fromisoformat(line[:23]).timestamp()
        except ValueError:
            pass
        if text in line and last is not None:
            found.append(last)
    return found


def waiting_seconds(made: list, ended: list) -> float:
    """The first request alone, then everything from the second request to the last answer.
    When the first answer comes after the second request was made, the overlap counts once."""
    if not made or not ended:
        return 0.0
    if len(made) == 1:
        return ended[0] - made[0]
    return min(ended[0], made[1]) - made[0] + ended[-1] - made[1]


if __name__ == "__main__":
    sys.exit(main())
