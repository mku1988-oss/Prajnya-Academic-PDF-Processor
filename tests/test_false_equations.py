"""
False-equation routing (v6.12.0; gate `eval/false_equations/GATE.md`).

For biology researchers: the classifier counts a short, centred line as a
possible display equation, and one such line keeps a page off the cheap
text-layer route. An indented first line or a heading that runs to the
column's edge is prose, not an equation. The tighter test is used only where
the PDF's text can be trusted (not on scans, not where a symbol was lost).
"""
from __future__ import annotations

from types import SimpleNamespace

from src.processing.pdf.base import Rect
from src.processing.utils import page_classifier as clf

# A one-column page: body lines run from 61 to 369 pt.
BODY = [Rect(61.3, 100 + 12 * row, 369.1, 110 + 12 * row) for row in range(6)]


def centred(rect, text="x = y + z"):
    return clf._is_centred_in_its_column(rect, text, BODY + [rect])


def test_an_indented_first_line_reaching_the_right_edge_is_prose():
    assert not centred(Rect(72.2, 200, 369.2, 210), "Collagens are a large family of")


def test_a_short_heading_left_of_centre_is_prose():
    assert not centred(Rect(87.8, 200, 185.9, 210), "TO FIBRIL ARRAYS")


def test_a_display_equation_centred_in_its_column_stays():
    assert centred(Rect(160.0, 200, 270.0, 210))


def test_a_numbered_equation_at_the_right_edge_stays():
    assert centred(Rect(150.0, 200, 369.1, 210), "E = mc2 (3)")
    assert centred(Rect(150.0, 200, 369.1, 210), "E = mc2 (12a)")


def test_with_no_known_column_the_line_passes():
    lonely = Rect(160.0, 200, 270.0, 210)
    assert clf._is_centred_in_its_column(lonely, "a + b", [lonely])


def page(text, image_area=0.0):
    images = [SimpleNamespace(rect=SimpleNamespace(area=image_area))] if image_area else []
    return SimpleNamespace(size=(612.0, 792.0), images=lambda: images, text=lambda: text)


def test_the_column_test_needs_a_trustworthy_text_layer():
    assert clf._column_test_applies(page("ordinary spon\x02taneous text"))
    assert not clf._column_test_applies(page("representing \x014% of the molecule"))
    assert not clf._column_test_applies(page("4 \x03 5-stranded"))
    assert not clf._column_test_applies(page("a lone \x02 code"))
    assert not clf._column_test_applies(page("scanned text", image_area=612.0 * 792.0))
