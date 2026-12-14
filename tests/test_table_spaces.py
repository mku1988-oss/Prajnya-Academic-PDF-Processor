#!/usr/bin/env python3
"""
Tests for `utils/table_spaces.py`: spaces the table reader drops (table fix T-D1).

For biology researchers: the table reader writes "2 (9.5%)" as "2(9.5%)".
These tests pin the rules of `eval/table_cells/GATE.md`: a space comes back
only where the PDF's own words have a boundary and the match is certain;
no character ever changes; a scan (no text layer) is left as read; and the
same rule runs on both roads a grid takes into the output (the table step
and the repair path), so the page text and the stored grid agree.
"""

import logging

from PIL import Image, ImageDraw

from src.processing.layout import Detection
from src.processing.layout.base import LABEL_TABLE
from src.processing.strategies.research_article.tables import extract_page_tables
from src.processing.utils.table_repair import repair_page_tables
from src.processing.utils.table_spaces import respace_grid
from tests.fakes import FakePage, word_row

QUIET = logging.getLogger("test")
QUIET.addHandler(logging.NullHandler())


def grid_of(*cells: str) -> str:
    """A one-row HTML grid holding the given cell contents."""
    return "<table><tr>" + "".join(f"<td>{cell}</td>" for cell in cells) + "</tr></table>"


class BoxTextPage(FakePage):
    """
    A fake page whose text layer prints `box_text` as one line inside the
    detected table box (pixels 100-700 x 300-500 of an 800 x 1000 render of
    a US Letter page are about 61-551 x 224-387 points).
    """

    def __init__(self, box_text: str) -> None:
        super().__init__(words=word_row(box_text.split(), y=300.0, x=100.0)
                         if box_text else ())


class TestRespaceGrid:
    """The rule itself, on hand-made grids and box words."""

    def test_space_before_bracket_and_after_comma_restored(self):
        box = "Age (Month) 2 (9.5%) CRC, HCC, melanoma"
        grid = grid_of("Age(Month)", "2(9.5%)", "CRC,HCC,melanoma")
        assert respace_grid(grid, box) == grid_of("Age (Month)", "2 (9.5%)",
                                                  "CRC, HCC, melanoma")

    def test_cell_already_right_is_unchanged(self):
        grid = grid_of("Mean ± SD", "Wnt 1")
        assert respace_grid(grid, "Mean ± SD Wnt 1") == grid

    def test_existing_space_is_never_removed(self):
        """The PDF has no space in "Wnt1", the read has one: the read is kept."""
        grid = grid_of("Wnt 1a")
        assert respace_grid(grid, "Wnt1a") == grid

    def test_ambiguous_match_is_left_alone(self):
        """"Wnt1" printed both with and without a space: no way to tell."""
        grid = grid_of("Wnt1 cells")
        assert respace_grid(grid, "Wnt 1 cells and Wnt1 cells") == grid

    def test_match_off_word_boundaries_is_left_alone(self):
        """"nt1" sits inside the word "Wnt", not on a word's start."""
        grid = grid_of("nt1x")
        assert respace_grid(grid, "Wnt 1x") == grid

    def test_short_cell_is_left_alone(self):
        """"12" could be two neighbouring cells "1" and "2" in the text layer."""
        grid = grid_of("12")
        assert respace_grid(grid, "1 2") == grid

    def test_scan_with_no_text_layer_is_unchanged(self):
        grid = grid_of("2(9.5%)")
        assert respace_grid(grid, "") == grid
        assert respace_grid(grid, None) == grid
        assert respace_grid(None, "2 (9.5%)") is None

    def test_entities_are_kept_as_written(self):
        grid = grid_of("Literacy&amp;Numeracy", "child&#x27;s(n=21)")
        assert respace_grid(grid, "Literacy & Numeracy child's (n=21)") == grid_of(
            "Literacy &amp; Numeracy", "child&#x27;s (n=21)")

    def test_tagged_cell_is_left_alone(self):
        grid = grid_of("Age(Month)<br>Sex")
        assert respace_grid(grid, "Age (Month) Sex") == grid

    def test_dash_variants_match_but_the_grid_keeps_its_own(self):
        """The PDF prints a minus sign, the reader a hyphen: still a match."""
        grid = grid_of("66-80")
        assert respace_grid(grid, "66 − 80") == grid_of("66 - 80")

    def test_no_space_inside_a_number(self):
        """The PDF splits "98.0" as "98." + "0" (amendment 1): not a print space."""
        grid = grid_of("98.0", "(41.0)", "4.7,6.1")
        assert respace_grid(grid, "98. 0 (41 .0) 4.7, 6.1") == grid_of(
            "98.0", "(41.0)", "4.7, 6.1")

    def test_no_space_between_ellipsis_dots(self):
        assert respace_grid(grid_of("-5,...,+5"), "-5, . . . , +5") == grid_of("-5, ..., +5")

    def test_no_space_after_a_slash_or_hyphen_the_cell_wrapped_at(self):
        grid = grid_of("hands/feet", "early-onset")
        assert respace_grid(grid, "hands/ feet early- onset") == grid

    def test_standalone_dash_gets_its_spaces(self):
        assert respace_grid(grid_of("66-80"), "66 - 80") == grid_of("66 - 80")

    def test_no_space_before_a_closing_superscript_mark(self):
        grid = grid_of("Amp4S+", "0.020**")
        assert respace_grid(grid, "Amp4S + 0.020 **") == grid

    def test_no_space_before_a_closing_mark(self):
        """Round 2: a superscript stored as its own word before ")" ("kg/m2 )")."""
        grid = grid_of("BMI(kg/m2)")
        assert respace_grid(grid, "BMI (kg/m2 )") == grid_of("BMI (kg/m2)")

    def test_no_space_where_a_cell_wraps_inside_a_name(self):
        """Round 2: "pCAGGS:ATOH1_" / "ires_GFP" is one name on two lines."""
        grid = grid_of("pCAGGS:ATOH1_ires_GFP", "pCAGGS:ID2_ires_GFP", "pId2(BREonly):luc")
        box = "pCAGGS:ATOH1_\nires_GFP pCAGGS:ID2_ires\n_GFP pId2(BREonly):\nluc"
        assert respace_grid(grid, box) == grid

    def test_same_line_gap_after_a_colon_is_kept(self):
        """Round 2 changes line breaks only: "RRID: SCR" on one line keeps its space."""
        assert respace_grid(grid_of("RRID:SCR_003070"), "RRID: SCR_003070") == grid_of(
            "RRID: SCR_003070")

    def test_no_space_where_a_sequence_wraps(self):
        """Amendment 2: a primer printed over two lines is one sequence."""
        grid = grid_of("#FW:CAggTggCAggCAgg;#REV:AAgCAgAACgTgggg")
        box = "#FW:CAggTgg\nCAggCAgg; #REV:\nAAgCAgAACg\nTgggg"
        assert respace_grid(grid, box) == grid_of("#FW:CAggTggCAggCAgg; #REV:AAgCAgAACgTgggg")

    def test_line_break_between_words_that_look_like_bases_is_still_a_space(self):
        """Only all-nucleotide runs on BOTH sides count: "Gene" is not one."""
        assert respace_grid(grid_of("CAGGTGenes"), "CAGGT\nGenes") == grid_of("CAGGT Genes")

    def test_line_break_between_words_is_a_space(self):
        grid = grid_of("Transfected construct(Rattusnorvegicus)")
        assert respace_grid(grid, "Transfected construct (Rattus\nnorvegicus)") == grid_of(
            "Transfected construct (Rattus norvegicus)")

    def test_only_spaces_are_inserted(self):
        grid = grid_of("2(9.5%)", "Mean±SD", "Table1.")
        after = respace_grid(grid, "2 (9.5%) Mean ± SD Table 1.")
        assert after.replace(" ", "") == grid.replace(" ", "")

    def test_idempotent(self):
        grid = grid_of("2(9.5%)", "CRC,HCC")
        box = "2 (9.5%) CRC, HCC"
        once = respace_grid(grid, box)
        assert respace_grid(once, box) == once


class TestWired:
    """Both roads a grid takes into the output put the spaces back."""

    BOX_WORDS = "Age (Month) 2 (9.5%)"
    READ = grid_of("Age(Month)", "2(9.5%)")
    RIGHT = grid_of("Age (Month)", "2 (9.5%)")

    def test_table_step_stores_the_respaced_grid(self, tmp_path):
        assets = extract_page_tables(
            BoxTextPage(self.BOX_WORDS), page_with_table(),
            [Detection(LABEL_TABLE, (100, 300, 700, 500))],
            pdf_path=tmp_path / "p.pdf", tables_base_dir=tmp_path / "tables",
            page_idx=0, logger=QUIET, read_table_crop=lambda crop: self.READ)
        assert assets[0].grid == self.RIGHT

    def test_repair_path_splices_the_respaced_grid_and_it_matches_metadata(self, tmp_path):
        page = BoxTextPage(self.BOX_WORDS)
        image = page_with_table()
        detections = [Detection(LABEL_TABLE, (100, 300, 700, 500))]
        repaired = repair_page_tables(
            image, "Prose.", detections, read_table_crop=lambda crop: self.READ,
            logger=QUIET, page=page, box_text_of=lambda box: self.BOX_WORDS)
        assert self.RIGHT in repaired.text
        assets = extract_page_tables(
            page, image, detections, pdf_path=tmp_path / "p.pdf",
            tables_base_dir=tmp_path / "tables", page_idx=0, logger=QUIET,
            recovered=repaired.tables, read_table_crop=lambda crop: self.READ)
        assert assets[0].grid == self.RIGHT       # page text and stored grid agree

    def test_repair_without_box_words_splices_as_read(self):
        repaired = repair_page_tables(
            page_with_table(), "Prose.", [Detection(LABEL_TABLE, (100, 300, 700, 500))],
            read_table_crop=lambda crop: self.READ, logger=QUIET)
        assert self.READ in repaired.text

    def test_scan_keeps_the_grid_as_read(self, tmp_path):
        assets = extract_page_tables(
            BoxTextPage(""), page_with_table(),
            [Detection(LABEL_TABLE, (100, 300, 700, 500))],
            pdf_path=tmp_path / "p.pdf", tables_base_dir=tmp_path / "tables",
            page_idx=0, logger=QUIET, read_table_crop=lambda crop: self.READ)
        assert assets[0].grid == self.READ


def page_with_table() -> Image.Image:
    """A white page with one inked block where the table is detected."""
    image = Image.new("RGB", (800, 1000), "white")
    ImageDraw.Draw(image).rectangle((100, 300, 700, 500), fill="black")
    return image


# --- cells of several lines stored row by row (eval/stacked_cells/GATE.md) --

ROWS = ("PHSX 240 Honors Gen & Mod Phys I (Recommended) 4\n"
        "or PHSX 220 Physics I (w/ calculus)\n"
        "PHSX 343 Modern Physics 3\n"
        "or PHSX 320 Classical Mechanics")


def _one_cell(cell, box):
    return respace_grid(f"<table><tr><td>{cell}</td></tr></table>", box)[len("<table><tr><td>"):
                                                                         -len("</td></tr></table>")]


def test_a_cell_whose_lines_stand_apart_gets_its_spaces():
    assert _one_cell("HonorsGen&amp;ModPhysI(Recommended)PhysicsI(w/calculus)", ROWS) == \
        "Honors Gen &amp; Mod Phys I (Recommended) Physics I (w/calculus)"          # T-D1 adds none after a slash
    assert _one_cell("PHSX343orPHSX320", ROWS) == "PHSX 343 or PHSX 320"


def test_pieces_must_go_down_the_page():
    assert _one_cell("ClassicalMechanicsModernPhysics", ROWS) == "ClassicalMechanicsModernPhysics"


def test_a_footnote_mark_stored_apart_is_not_a_piece():
    assert _one_cell("15B", "15 20\nB C") == "15B"


def test_a_name_broken_across_the_lines_stays_whole():
    assert _one_cell("pCAGGS:ATOH1_ires_GFP", "pCAGGS:ATOH1_ 12\nires_GFP 13") == \
        "pCAGGS:ATOH1_ires_GFP"


def test_two_ways_that_disagree_change_nothing():
    box = "ab cd x\nef y\nabcd z\nef w"
    assert _one_cell("abcdef", box) == "abcdef"
