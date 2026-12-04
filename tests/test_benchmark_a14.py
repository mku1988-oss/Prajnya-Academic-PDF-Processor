"""
The measures amendment A14 adds to the benchmark (round 3).

For biology researchers: these check the new body-text and citation-stage
scores on made-up inputs whose right answer is known, before any real paper
is scored: a paragraph kept whole or split, a caption or a table that leaks
into the body, a running head, citations found but linked wrongly. Nothing
here needs a model, a GPU or a real paper.
"""
import sys
from pathlib import Path

import pytest

pytest.importorskip("rapidfuzz")         # a benchmark package, not a Prajnya dependency

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "benchmark"))
from harness import a14_measures as a14                       # noqa: E402
from harness.align import align_paragraphs, build_stream      # noqa: E402

KEY_PARAGRAPHS = [
    "Cells were grown in a rich medium and imaged every ten minutes under the microscope.",
    "The mutant embryos showed a clear delay in somite formation compared with the controls.",
]


def aligned(output_paragraphs):
    stream = build_stream(output_paragraphs)
    return align_paragraphs(KEY_PARAGRAPHS, stream), stream


# --- 3a: paragraphs intact --------------------------------------------------------

def test_paragraphs_kept_whole_are_intact():
    spans, stream = aligned(KEY_PARAGRAPHS)
    assert a14.paragraphs_intact(spans, stream) == 1.0


def test_a_paragraph_split_in_two_is_not_intact():
    first = KEY_PARAGRAPHS[0]
    half = len(first) // 2
    spans, stream = aligned([first[:half], first[half:], KEY_PARAGRAPHS[1]])
    assert a14.paragraphs_intact(spans, stream) == 0.5


def test_no_body_is_not_supported():
    assert a14.paragraphs_intact(None, None) is None


# --- 3a: furniture, captions, tables in the body ------------------------------------

def test_a_running_head_in_the_body_is_counted_per_ten_pages():
    head = a14.without_digits(a14.normalise_paragraph("Nature Communications 12, 345 (2021)"))
    _, stream = aligned([KEY_PARAGRAPHS[0] + " Nature Communications 12, 346 (2021)",
                         KEY_PARAGRAPHS[1]])
    assert a14.furniture_rate(stream, [head], pages=5) == 2.0     # 1 found in 5 pages


def test_a_caption_inside_the_body_leaks_and_one_outside_does_not():
    caption_in = "Somite boundaries in wild type and mutant embryos at the ten somite stage."
    caption_out = "Growth curves of the three strains measured over forty eight hours."
    key = {"figures": [{"caption": caption_in}, {"caption": caption_out}], "tables": []}
    _, stream = aligned([KEY_PARAGRAPHS[0], caption_in, KEY_PARAGRAPHS[1]])
    assert a14.caption_leak(key, stream) == 0.5


def test_a_table_whose_cells_are_in_the_body_leaks():
    html = ("<table><tr><th>Strain</th><th>Growth rate</th></tr>"
            "<tr><td>wildtype</td><td>fast growth</td></tr></table>")
    key = {"tables": [{"html": html}]}
    _, kept_out = aligned(KEY_PARAGRAPHS)
    _, leaked = aligned(KEY_PARAGRAPHS + ["Strain Growth rate wildtype fast growth"])
    assert a14.table_leak(key, kept_out) == 0.0
    assert a14.table_leak(key, leaked) == 1.0


def test_no_captions_or_tables_is_not_applicable():
    _, stream = aligned(KEY_PARAGRAPHS)
    assert a14.caption_leak({"figures": [], "tables": []}, stream) is None
    assert a14.table_leak({"tables": []}, stream) is None


# --- 3b: citation stages ---------------------------------------------------------------

def test_markers_found_and_resolved_are_scored_apart():
    key = {"citation_links": [{"paragraph_index": 0, "reference_ids": ["k1", "k2"]},
                              {"paragraph_index": 1, "reference_ids": ["k3"]}]}
    spans, stream = aligned(KEY_PARAGRAPHS)
    tool = {"citation_links": [
        {"paragraph_index": 0, "offset": 10, "reference_ids": ["t1", "t9"]}]}   # t9 wrong
    result = a14.citation_stages(key, tool, spans, stream, {"t1": "k1", "t9": "k9"})
    assert result["citation_markers_found"] == 0.5            # paragraph 0 only
    assert result["citation_resolved_right"] == 0.5           # k1 of k1, k2


def test_a_tool_without_citation_links_is_not_supported():
    spans, stream = aligned(KEY_PARAGRAPHS)
    result = a14.citation_stages({"citation_links": []}, {"citation_links": None},
                                 spans, stream, {})
    assert result == {"citation_markers_found": None, "citation_resolved_right": None}


def test_cells_of_reads_th_and_td():
    assert a14.cells_of("<table><tr><th>Alpha</th><td>be</td><td>gamma ray</td></tr></table>") == \
        ["alpha", "gamma ray"]
