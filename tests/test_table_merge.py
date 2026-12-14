#!/usr/bin/env python3
"""
Tests for `merge_table_parts`: one table on the page becomes ONE table box.

For biology researchers: a layout model sometimes boxes a long table in
pieces (the whole table plus row boxes inside it, or an upper and a lower
half). These hand-built pages check the two joining rules and, just as
important, the cases that must stay apart (two real tables). The rule and
its constants are fixed in `eval/table_merge/GATE.md`.

Page size: an A4 page at 300 dpi, 2480 x 3508 px, so 2% of the width is
49.6 px and 1.5% of the height is 52.6 px.
"""

from src.processing.layout import (
    LABEL_IMAGE,
    LABEL_TABLE,
    LABEL_TABLE_CAPTION,
    LABEL_TEXT,
    Detection,
    detections_with_label,
    merge_table_parts,
)

PAGE = (2480, 3508)


def _table(box, score=0.9):
    return Detection(label=LABEL_TABLE, box_px=box, score=score)


def _tables(detections):
    return [d.box_px for d in detections_with_label(detections, LABEL_TABLE)]


# --- R1: a table box inside a larger table box is a piece of it -------------

def test_row_boxes_inside_a_whole_table_are_dropped():
    """The PMC8425951 p8 pattern: the whole table plus row boxes inside it."""
    whole = _table((141, 368, 2406, 2725), 0.71)
    rows = [_table((143, 1138, 2394, 1372), 0.54),
            _table((146, 2478, 2397, 2722), 0.87)]
    result = merge_table_parts([rows[0], whole, rows[1]], PAGE)
    assert _tables(result) == [(141, 368, 2406, 2725)]
    assert result[0].score == 0.87  # the joined table keeps the best confidence


def test_nested_threshold_is_ninety_percent_of_the_inner_box():
    """0.91 of the small box inside: dropped. 0.89 inside: kept (and the two
    boxes are not stacked parts either, their edges do not line up)."""
    big = _table((0, 0, 1000, 1000))
    # 100 px wide box; 91 px of its width inside the big box.
    inside_91 = _table((909, 100, 1009, 200))
    inside_89 = _table((911, 100, 1011, 200))
    assert _tables(merge_table_parts([big, inside_91], PAGE)) == [(0, 0, 1000, 1000)]
    assert len(_tables(merge_table_parts([big, inside_89], PAGE))) == 2


def test_an_outer_box_around_two_tables_with_a_heading_between_is_dropped():
    """Round 2 (GATE_R2.md), the olmOCR 8ec7ac2f p1 pattern: V4 boxed the
    "Attendees" and "Apologies" lists AND a box around both, with the
    "Apologies" heading (labelled a table caption) between them. The outer
    box is the wrong one: it goes, the two lists stay."""
    outer = _table((445, 773, 1720, 2208), 0.56)
    attendees = _table((440, 812, 1595, 1771), 0.51)
    heading = Detection(label=LABEL_TABLE_CAPTION, box_px=(451, 1812, 663, 1873),
                        score=0.66)
    apologies = _table((447, 1914, 1738, 2200), 0.55)
    result = merge_table_parts([outer, attendees, heading, apologies], PAGE)
    assert _tables(result) == [(440, 812, 1595, 1771), (447, 1914, 1738, 2200)]


def test_row_pieces_with_nothing_between_still_fold_into_the_outer_box():
    """Two row boxes inside one table with no separator between them: the
    outer box is the table, the pieces fold into it as in round 1."""
    outer = _table((100, 100, 2000, 2000))
    upper_rows = _table((110, 200, 1990, 800))
    lower_rows = _table((110, 900, 1990, 1500))
    side_note = Detection(label=LABEL_TEXT, box_px=(2100, 820, 2400, 880), score=0.9)
    result = merge_table_parts([outer, upper_rows, side_note, lower_rows], PAGE)
    assert _tables(result) == [(100, 100, 2000, 2000)]


# --- R2: upper and lower halves of one table ---------------------------------

def test_stacked_halves_with_aligned_edges_join():
    """The PMC8880865 p11 pattern: same edges, a 33 px gap, nothing between."""
    upper = _table((142, 2393, 2398, 2648), 0.98)
    lower = _table((141, 2681, 2403, 2908), 0.82)
    result = merge_table_parts([upper, lower], PAGE)
    assert _tables(result) == [(141, 2393, 2403, 2908)]
    assert result[0].score == 0.98


def test_a_caption_between_two_tables_keeps_them_apart():
    upper = _table((142, 1000, 2398, 1500))
    caption = Detection(label=LABEL_TABLE_CAPTION, box_px=(142, 1505, 900, 1540))
    lower = _table((142, 1545, 2398, 2000))
    assert len(_tables(merge_table_parts([upper, caption, lower], PAGE))) == 2


def test_a_text_block_in_the_other_column_does_not_separate_them():
    """Only a block overlapping the tables horizontally counts as between."""
    upper = _table((142, 1000, 1200, 1500))
    side_text = Detection(label=LABEL_TEXT, box_px=(1300, 1505, 2398, 1540))
    lower = _table((142, 1545, 1200, 2000))
    assert len(_tables(merge_table_parts([upper, side_text, lower], PAGE))) == 1


def test_offset_edges_stay_apart():
    """A left edge 60 px off (more than 2% of the width) is another table."""
    upper = _table((142, 1000, 2398, 1500))
    lower = _table((202, 1520, 2398, 2000))
    assert len(_tables(merge_table_parts([upper, lower], PAGE))) == 2


def test_a_wide_gap_keeps_tables_apart():
    """A 60 px gap is more than 1.5% of the page height."""
    upper = _table((142, 1000, 2398, 1500))
    lower = _table((142, 1560, 2398, 2000))
    assert len(_tables(merge_table_parts([upper, lower], PAGE))) == 2


def test_side_by_side_tables_stay_apart():
    left = _table((100, 1000, 1200, 1500))
    right = _table((1280, 1000, 2380, 1500))
    assert len(_tables(merge_table_parts([left, right], PAGE))) == 2


# --- what must not change ----------------------------------------------------

def test_other_labels_pass_through_in_order():
    figure = Detection(label=LABEL_IMAGE, box_px=(100, 100, 400, 400))
    text = Detection(label=LABEL_TEXT, box_px=(100, 3000, 2000, 3100))
    upper = _table((142, 1000, 2398, 1500))
    lower = _table((142, 1510, 2398, 2000))
    result = merge_table_parts([figure, upper, lower, text], PAGE)
    assert [d.label for d in result] == [LABEL_IMAGE, LABEL_TABLE, LABEL_TEXT]
    assert result[0] is figure and result[2] is text


def test_each_joined_table_takes_its_first_pieces_place():
    """Two separate tables keep their order relative to the text between."""
    t1 = _table((142, 300, 2398, 800))
    t1_row = _table((150, 400, 2390, 500))
    caption = Detection(label=LABEL_TABLE_CAPTION, box_px=(142, 1500, 900, 1540))
    t2 = _table((142, 1600, 2398, 2200))
    result = merge_table_parts([t1, t1_row, caption, t2], PAGE)
    assert result == [t1, caption, t2]


def test_a_single_table_page_is_unchanged():
    detections = [_table((142, 1000, 2398, 1500))]
    assert merge_table_parts(detections, PAGE) == detections
