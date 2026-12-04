"""
Wrong-character flags (v6.12.0; gate `eval/wrong_char_flags/GATE.md`).

For biology researchers: some PDFs give no character for a printed symbol
(the "~" of "~4%"), or give "¼" for "=" in a maths font. These cannot be
repaired from the PDF, so they are LISTED in the output, never changed.
"""
from __future__ import annotations

import contextlib
from pathlib import Path
from types import SimpleNamespace

from src.processing.pdf.base import SuspectChar
from src.processing.pdf.pypdfium_backend import _is_suspect, _suspect_context
from src.processing.text_repair import suspect_character_record


def test_control_characters_are_lost_symbols_but_line_end_hyphens_are_not():
    assert _is_suspect("about \x014%", 6)
    assert _is_suspect("4 \x03 5", 2)
    assert _is_suspect("bad � here", 4)
    assert not _is_suspect("spon\x02taneous", 4)            # a line-end hyphen
    assert _is_suspect("Goa\x02403726", 3)                  # not between letters
    assert not _is_suspect("a\r\nb", 1)


def test_the_six_maths_font_characters_are_suspects_and_others_are_not():
    for character in "¼½¾ðÞþ":
        assert _is_suspect(f"x {character} y", 2)
    assert not _is_suspect("x = y", 2)
    assert not _is_suspect("café", 3)


def test_a_lost_symbol_is_shown_as_a_marker_in_its_context():
    assert _suspect_context("representing \x014% of the\r\nmolecule", 13) == \
        "representing [?]4% of the molecule"


def document(pages):
    """A stand-in PDF whose pages return the given SuspectChar lists."""
    @contextlib.contextmanager
    def opener(path):
        yield SimpleNamespace(page_count=len(pages),
                              page=lambda i: SimpleNamespace(suspect_characters=lambda: pages[i]))
    return opener


def profile(stored_pages):
    pages = [SimpleNamespace(page_number=n, content=c, metadata=m)
             for n, (c, m) in enumerate(stored_pages, start=1)]
    return SimpleNamespace(pdf_path=Path("x.pdf"),
                           processing_result=SimpleNamespace(pages=pages, citation_references=None))


TEXT_LAYER = {"processing_method": "pymupdf"}
MODEL = {"processing_method": "glm_fullpage"}


def test_lost_symbols_are_listed_only_for_pages_read_from_the_text_layer():
    lost = SuspectChar("\x01", "AdvP4C4E74", False, "about [?]4% of")
    record = suspect_character_record(
        profile([("about 4% of", TEXT_LAYER), ("about ~4% of", MODEL)]),
        document([[lost], [lost]]))
    assert record["lost_symbols"] == [{"page": 1, "count": 1, "codes": {"U+0001": 1},
                                       "fonts": ["AdvP4C4E74"], "contexts": ["about [?]4% of"]}]


def test_maths_font_characters_are_counted_where_they_reach_stored_text():
    maths = SuspectChar("¼", "TeX_CM_Maths_Symbols", False, "N ¼ 1, 4")
    body = SuspectChar("½", "Times", True, "1½ hours")        # the main text font: not flagged
    record = suspect_character_record(
        profile([("N ¼ 1, 4 and 1½ hours", TEXT_LAYER), ("N = 1, 4", MODEL)]),
        document([[maths, body], [maths]]))
    assert record["maths_font_characters"] == [{
        "character": "¼", "code": "U+00BC", "font": "TeX_CM_Maths_Symbols", "in_pdf": 2,
        "in_stored_text": 1, "pages": [1, 2], "contexts": ["N ¼ 1, 4", "N ¼ 1, 4"]}]


def test_a_flag_that_never_reaches_stored_text_is_not_listed():
    maths = SuspectChar("þ", "AdvP4C4E74", False, "hb þ hc")
    record = suspect_character_record(profile([("hb + hc", MODEL)]), document([[maths]]))
    assert record == {"lost_symbols": [], "maths_font_characters": []}


def test_a_failure_is_recorded_not_raised():
    def broken(path):
        raise OSError("cannot open")
    record = suspect_character_record(profile([("x", TEXT_LAYER)]), broken)
    assert record == {"error": "OSError: cannot open"}
