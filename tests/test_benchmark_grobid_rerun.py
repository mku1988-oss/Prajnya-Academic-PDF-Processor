"""GROBID's time split and the merge of the papers rerun after a power cut (benchmark PROTOCOL A22)."""
import json
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "benchmark" / "harness"))

import merge_grobid_rerun as merge  # noqa: E402
from grobid_lookup_time import REQUEST_ENDED, REQUEST_MADE, split_time, waiting_seconds  # noqa: E402

TOOL = merge.TOOL


def test_overlap_of_the_first_two_requests_counts_once():
    assert waiting_seconds([0, 1], [5, 9]) == 9          # asked again at 1 s, first answer at 5 s
    assert waiting_seconds([0, 4], [1, 9]) == 6          # 3 s of reading in between are not waiting
    assert waiting_seconds([2], [5]) == 3
    assert waiting_seconds([], []) == 0


def write_run(folder: Path, papers: dict, text: str, drop_answer: bool = False) -> None:
    """One GROBID run: per paper one request made at :00 and answered at :10."""
    out = folder / TOOL
    out.mkdir(parents=True)
    made = ended = ""
    records = []
    for minute, (pmcid, seconds) in enumerate(papers.items()):
        made += f"2026-12-27 10:{minute:02d}:00,000 {REQUEST_MADE}\n"
        ended += "" if drop_answer else f"2026-12-27 10:{minute:02d}:10,000 {REQUEST_ENDED}\n"
        records.append(json.dumps({"pmcid": pmcid, "seconds": seconds,
                                   "crossref_bytes": len(made), "http_bytes": len(ended)}))
        (out / f"{pmcid}.tei.xml").write_text(text, encoding="utf-8")
    (out / "crossref.log").write_bytes(made.encode())
    (out / "http.log").write_bytes(ended.encode())
    (out / "papers.jsonl").write_text("\n".join(records), encoding="utf-8")
    (out / "batch.done").write_text("ok", encoding="utf-8")


@pytest.fixture
def outputs(tmp_path):
    write_run(tmp_path / "runa", {"P1": 20, "P2": 30, "P3": 40}, "first")
    lines = [{"tool": "marker", "seconds": 7}, {"event": "tool_start", "tool": TOOL}, {"tool": TOOL, "seconds": 95, "pages": 3}]
    (tmp_path / "runa" / "timings.jsonl").write_text("\n".join(map(json.dumps, lines)), encoding="utf-8")
    return tmp_path


def run_merge(outputs, monkeypatch):
    monkeypatch.setattr(sys, "argv", ["merge", "--run", "a", "--rerun", "b", "--outputs", str(outputs)])
    return merge.main()


def test_merge_replaces_only_the_rerun_papers(outputs, monkeypatch):
    write_run(outputs / "runb", {"P2": 50}, "again")
    assert run_merge(outputs, monkeypatch) == 0
    texts = {p: (outputs / "runa" / TOOL / f"{p}.tei.xml").read_text() for p in ("P1", "P2", "P3")}
    assert texts == {"P1": "first", "P2": "again", "P3": "first"}
    assert (outputs / "runa_powercut" / TOOL / "P2.tei.xml").read_text() == "first"
    records = [json.loads(line) for line in (outputs / "runa" / "timings.jsonl").read_text().splitlines()]
    assert records[0]["seconds"] == 7 and records[2]["seconds"] == 95 - 30 + 50
    split = json.loads((outputs / "runa" / "grobid_time_split.json").read_text())
    assert (split["papers"], split["waiting_seconds"], split["reading_seconds"]) == (3, 30, 80)


def test_merge_changes_nothing_when_a_lookup_was_lost_again(outputs, monkeypatch):
    write_run(outputs / "runb", {"P2": 50}, "again", drop_answer=True)
    with pytest.raises(SystemExit):
        run_merge(outputs, monkeypatch)
    assert (outputs / "runa" / TOOL / "P2.tei.xml").read_text() == "first"
    assert not (outputs / "runa_powercut").exists()


def test_split_over_some_papers_only(outputs):
    assert split_time(outputs / "runa" / TOOL, {"P3"})["reading_seconds"] == 30
