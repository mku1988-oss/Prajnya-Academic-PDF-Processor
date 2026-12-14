"""Figure legends printed in two side-by-side columns (`utils/legend_columns.py`)."""
from types import SimpleNamespace

from src.processing.strategies.research_article.figures import _repair_caption
from src.processing.utils.figure_label_pass import build_text_lines, find_label_lines
from src.processing.utils.legend_columns import (narrowed_to_column, reads_in_two_columns,
                                                 split_fused_columns, stands_whole_in)

LEFT = ["Fig. 2.5 Modification of collagen", "molecules and triple helices then", "then they are transported onwards"]
RIGHT = ["assembly into triple helices that", "leave the cell through exocytosis", "and cross-link to form the fibrils"]


def words_at(text, x, y, height=10.0):
    """One printed line as `label_words` gives it: 5 pt a letter, 3 pt a space."""
    found = []
    for word in text.split():
        found.append((word, x, y, x + 5 * len(word), y + height, y + 8))
        x = found[-1][3] + 3
    return found


def page(rows, right_x):
    words = []
    for n, (left, right) in enumerate(rows):
        words += words_at(left, 50, 100 + 11 * n) + (words_at(right, right_x[n], 100 + 11 * n) if right else [])
    return words, build_text_lines(words, 450)


def gutter_start(gap=11.0):
    return 50 + max(sum(5 * len(w) + 3 for w in left.split()) - 3 for left in LEFT) + gap


def test_lines_read_across_a_narrow_gutter_are_cut():
    words, lines = page(list(zip(LEFT, RIGHT)), [gutter_start()] * 3)
    assert len(lines) == 3                              # each line fused
    cut = split_fused_columns(lines, words)
    assert [line[0] for line in cut] == [t for pair in zip(LEFT, RIGHT) for t in pair]


def test_wide_word_spaces_at_different_places_are_no_gutter():
    words, lines = page(list(zip(LEFT, RIGHT)), [gutter_start(d) for d in (9, 13, 11.2)])
    assert split_fused_columns(lines, words) == lines


def test_two_rows_are_not_enough():
    words, lines = page(list(zip(LEFT, RIGHT))[:2], [gutter_start()] * 2)
    assert split_fused_columns(lines, words) == lines


def test_rows_already_apart_are_evidence_for_the_one_read_across():
    words, lines = page(list(zip(LEFT, RIGHT)), [gutter_start(16)] * 3)
    assert len(lines) == 6                              # 16 pt: the line builder cut them
    tall = [(*w[:4], w[4] + 3, w[5]) if 110 < w[2] < 115 else w for w in words]
    lines = build_text_lines(tall, 450)
    assert len(lines) == 5                              # the tall row is read across
    assert len(split_fused_columns(lines, tall)) == 6


def test_the_label_line_is_narrowed_to_its_own_column():
    words, lines = page(list(zip(LEFT, RIGHT)), [gutter_start()] * 3)
    label = find_label_lines(lines)[0]
    assert narrowed_to_column(label, split_fused_columns(lines, words)).text == LEFT[0]
    assert narrowed_to_column(label, lines) is label


def test_reading_order_goes_back_up_for_a_second_column():
    left, right = [("a", 50, y, 200, y + 9) for y in (100, 111)], [("b", 220, y, 400, y + 9) for y in (100, 111)]
    assert reads_in_two_columns(left + right) and not reads_in_two_columns(left)


WHOLE = " ".join(LEFT + RIGHT)


def test_a_half_stands_whole_in_the_legend_but_not_in_mixed_lines():
    half = " ".join(RIGHT)
    assert stands_whole_in(half, WHOLE)
    assert not stands_whole_in(half, " ".join(t for pair in zip(LEFT, RIGHT) for t in pair))
    assert not stands_whole_in("some other text about tendon cells in a quite different tissue", WHOLE)


def repair(stored, label_key, two_columns):
    asset = SimpleNamespace(caption=stored, printed_label=None, label_key=label_key)
    return _repair_caption(asset, SimpleNamespace(caption=WHOLE, key="figure 2.5", beside=False,
                                                  opening=LEFT[0], two_columns=two_columns))


def test_a_stored_second_column_is_replaced_by_the_whole_legend():
    assert repair(" ".join(RIGHT), None, True) == WHOLE


def test_a_stored_first_column_is_replaced_only_when_the_legend_has_two():
    altered = " ".join(LEFT).replace("onwards", "onwards " + "x" * 40)      # its end disagrees: no plain truncation
    assert repair(altered, "figure 2.5", True) == WHOLE
    assert repair(altered, "figure 2.5", False) is None
