"""Benchmark amendments A24 (title and abstract count) and A25 (a table in two parts, scores by layout)."""
import sys
from pathlib import Path

from lxml import etree

BENCH = Path(__file__).resolve().parents[1] / "benchmark"
sys.path[:0] = [str(BENCH), str(BENCH / "ground_truth")]

from adapters import marker  # noqa: E402
from adapters.common import empty_document, lone_top_heading  # noqa: E402
from harness import by_layout, metrics, overall  # noqa: E402
from harness.teds import teds  # noqa: E402
from jats_to_common import tables_of  # noqa: E402

GRID_A, GRID_B = "<table><tr><td>a</td><td>1</td></tr></table>", "<table><tr><td>b</td><td>2</td></tr></table>"
WHOLE = "<table><tr><td>a</td><td>1</td></tr><tr><td>b</td><td>2</td></tr></table>"


def key_tables(grids):
    return tables_of(etree.fromstring(f"<body><table-wrap><label>Table 2</label>{grids}</table-wrap></body>"))


def test_the_key_keeps_both_parts_of_a_table():
    assert key_tables(GRID_A + GRID_B)[0]["html"] == WHOLE
    assert key_tables(GRID_A)[0]["html"] == GRID_A


def test_a_table_given_only_as_an_image_has_no_cells():
    table = key_tables("<graphic/>")[0]
    assert table["image_only"] and table["html"] is None


def test_two_grids_from_a_tool_equal_one_grid_with_all_rows():
    assert teds(GRID_A + GRID_B, WHOLE) == 1.0
    assert teds(WHOLE, WHOLE) == 1.0
    assert teds(GRID_A, WHOLE) < 1.0


def test_only_a_single_heading_at_the_highest_level_is_a_title():
    assert lone_top_heading([(1, "The title"), (2, "Methods"), (2, "Results")]) == "The title"
    assert lone_top_heading([(1, "The title"), (1, "Methods")]) is None
    assert lone_top_heading([]) is None


def test_a_subscript_in_a_marker_title_adds_no_space():
    block = {"block_type": "SectionHeader", "html": "<h1>Fixing CO<sub>2</sub> on <i>meta</i>-sites</h1>"}
    assert marker.headings_of({"children": [block]}) == [(1, "Fixing CO2 on meta-sites")]


def test_title_and_abstract_not_given_are_zero():
    key = {"metadata": {"title": "The Title"}, "abstract": "Some words."}
    tool = empty_document("P", "t", "1", "offline")
    assert metrics.score_title_abstract(key, tool) == {"title_counted": 0.0, "abstract_counted": 0.0}
    tool["lone_top_heading"], tool["abstract"] = "The title", "Some words."
    assert metrics.score_title_abstract(key, tool) == {"title_counted": 1.0, "abstract_counted": 1.0}
    # A tool that has a title field is judged on it, not on a heading.
    tool["metadata"]["title"] = "Something else"
    assert metrics.score_title_abstract(key, tool)["title_counted"] == 0.0


def test_a_round_scored_before_a24_prints_no_five_group_score():
    assert overall.title_report({"P": {"marker": {"teds": 1.0}}}) == []


FIRST = "The first sentence of this small paper has quite enough words in it to be counted here."
SECOND = "Another sentence follows it with many different terms so that nothing can be confused between them."


def test_a_sentence_mixed_with_another_column_counts_as_split():
    words = FIRST.split()
    other = "completely unrelated material from the neighbouring column " * 3
    mixed = [" ".join(words[:8]) + " " + other + " ".join(words[8:]) + " " + SECOND]
    counts = by_layout.count_sentences([FIRST, SECOND], mixed)
    assert (counts["lost"], counts["split"]) == (1, 1)


def test_sentences_in_order_are_kept_and_a_missing_one_is_not_split():
    counts = by_layout.count_sentences([FIRST, SECOND], [FIRST + " " + SECOND])
    assert (counts["lost"], counts["neighbours"], counts["kept"]) == (0, 1, 1)
    counts = by_layout.count_sentences([FIRST, SECOND], [SECOND])
    assert (counts["lost"], counts["split"]) == (1, 0)
