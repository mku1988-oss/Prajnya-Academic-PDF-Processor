"""Amendment A19: a field a tool gives for other papers, missing for one, scores zero."""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "benchmark"))
from harness.run_scoring import absent_fields, count_missing_as_zero  # noqa: E402


def row(absent=(), recall=None, title=None):
    return {"absent": list(absent), "references_recall": recall, "ref_title": title}


def test_missing_list_scores_zero_only_where_the_paper_has_one():
    papers = {"P1": {"prajnya_online": row(recall=1.0, title=1.0), "grobid": row(recall=0.9, title=0.9)},
              "P2": {"prajnya_online": row(["references"]), "grobid": row(recall=0.9)}}
    count_missing_as_zero(papers)
    assert papers["P2"]["prajnya_online"]["references_recall"] == 0.0
    assert papers["P2"]["prajnya_online"]["ref_title"] is None     # no tool could be scored on it


def test_a_field_the_tool_gives_for_no_paper_stays_not_supported():
    papers = {p: {"docling": row(["references"]), "grobid": row(recall=0.9)} for p in ("P1", "P2")}
    count_missing_as_zero(papers)
    assert papers["P1"]["docling"]["references_recall"] is None


def test_absent_fields():
    assert absent_fields({"metadata": {"title": None}, "references": None, "citation_links": None}) \
        == ["references", "citation_links", "title"]
    assert absent_fields({"metadata": {"title": ""}, "references": [], "citation_links": []}) == []
