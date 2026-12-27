"""The overall score of a benchmark round (PROTOCOL A23)."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "benchmark"))

from harness import overall  # noqa: E402


def test_percentile_counts_a_tie_as_half():
    assert overall.percentiles({"a": 1.0, "b": 0.5, "c": 0.5}) == {"a": 1.0, "b": 0.25, "c": 0.25}


def test_undelivered_is_zero_and_a_paper_without_the_item_is_left_out():
    papers = {"P1": {"prajnya_online": {"teds": 0.8}, "marker": {"teds": None}},
              "P2": {"prajnya_online": {"teds": None}, "marker": {"teds": None}}}
    tools = ["Prajnya", "Marker"]
    assert overall.paper_values(papers, "teds", tools) == {"P1": {"Prajnya": 0.8, "Marker": 0.0}}
    assert overall.paper_values(papers, "teds", tools, zero=False)["P1"]["Marker"] is None


def test_shares_left_in_the_body_are_turned_around():
    assert overall.number({"body_caption_leak": 0.25}, "body_caption_leak") == 0.75
    assert overall.number({"teds": 0.25}, "teds") == 0.25


def test_groups_weigh_the_same_whatever_their_number_of_measures():
    papers = {"P": {"prajnya_online": {"a": 1.0, "b": 1.0, "c": 0.0}}}
    groups = {"two": ["a", "b"], "one": ["c"]}
    tables = overall.tables_for(papers, groups, ["Prajnya"])
    assert overall.scores(tables, groups, ["Prajnya"], ["P"])["Prajnya"]["overall"] == pytest.approx(0.5)
