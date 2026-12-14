#!/usr/bin/env python3
"""
Tests for `utils/table_latex.py`: LaTeX in table cells as plain characters (table fix T-L).

For biology researchers: the table reader writes "α1" as `$\\alpha1$` and
"48 with footnote a" as `$48^{a}$`. These tests pin the rules of
`eval/table_latex/GATE.md` (with amendment 1): symbols become characters,
sub- and superscripts keep the project's `$_{..}$` / `$^{..}$` marks, a
real formula is left exactly as read, a cell missing one `$` is repaired
only when the repair converts cleanly, and the same rule runs on both roads
a grid takes into the output, so the page text and the stored grid agree.
"""

import logging

import pytest
from PIL import Image, ImageDraw

from src.processing.layout import Detection
from src.processing.layout.base import LABEL_TABLE
from src.processing.strategies.research_article.tables import extract_page_tables
from src.processing.utils.table_latex import plain_cell_latex
from src.processing.utils.table_repair import repair_page_tables
from tests.fakes import FakePage

QUIET = logging.getLogger("test")
QUIET.addHandler(logging.NullHandler())


def cell(content: str) -> str:
    """One cell, converted, returned without its tags."""
    return plain_cell_latex(f"<td>{content}</td>")[len("<td>"):-len("</td>")]


class TestSymbols:
    """Symbol commands become their characters."""

    @pytest.mark.parametrize("read, plain", [
        (r"Hydra $\alpha1$", "Hydra α1"),
        (r"$\Delta$G", "ΔG"),
        (r"$0.039\pm0.03$", "0.039±0.03"),
        (r"$5.7\times10$", "5.7×10"),
        (r"$\sim8.5$", "~8.5"),
        (r"Post hoc test$\dagger$", "Post hoc test†"),
        (r"E$\leftrightarrow$E·ADP", "E↔E·ADP"),
        (r"$\langle c\rangle$", "⟨c⟩"),
    ])
    def test_symbol_becomes_its_character(self, read, plain):
        assert cell(read) == plain

    def test_wrapper_gives_its_content(self):
        assert cell(r"$8.95\mathrm{\AA}$") == "8.95Å"
        assert cell(r"$\tau[\mathrm{s}]$") == "τ[s]"

    def test_space_that_ends_a_command_is_dropped(self):
        assert cell(r"$\mu m$") == "μm"
        assert cell(r"$h\times Hz$") == "h×Hz"

    def test_other_spaces_are_kept_as_one(self):
        assert cell(r"$\mu m s^{-1}$") == "μm s$^{-1}$"
        assert cell(r"$\mathrm{K Tartrate}^{13}$") == "K Tartrate$^{13}$"
        assert cell(r"$ R_{\mathrm{merge}} $") == "R$_{merge}$"


class TestScripts:
    """Sub- and superscripts keep the project's marks."""

    def test_subscript_and_superscript_marks(self):
        assert cell(r"$\alpha_{5}$(IV)") == "α$_{5}$(IV)"
        assert cell(r"$48^{a}$") == "48$^{a}$"
        assert cell(r"$p_i$") == "p$_{i}$"

    def test_scripts_that_follow_each_other_share_one_mark(self):
        assert cell(r"$FF_i^e$") == "FF$_{i}^{e}$"
        assert "$$" not in cell(r"$\mathrm{CoCl_{2}^{5}}$")

    def test_degree_and_prime_superscripts_are_plain(self):
        assert cell(r"$ 2^{\circ} $") == "2°"
        assert cell(r"Temperature $ ^{\circ} \mathrm{C} $") == "Temperature °C"
        assert cell(r"$\tau^{\prime}[\mathrm{s}]$") == "τ′[s]"

    def test_chemical_formula(self):
        assert cell(r"$\mathrm{CaCl_{2}\cdot 6H_{2}O}$") == "CaCl$_{2}$·6H$_{2}$O"

    def test_script_inside_a_script_is_left_as_read(self):
        assert cell(r"$x^{a_{1}}$") == r"$x^{a_{1}}$"


class TestLeftAsRead:
    """Real formulas and anything uncertain stay exactly as read."""

    @pytest.mark.parametrize("read", [
        r"$1/T_{1}=R_{c}+h_{b}$",          # an equation
        r"$h&gt;24h_{\mathrm{b}}$",         # a relation with letters both sides
        r"$\bar{p}$",                       # a formula command
        r"$\frac{a}{b}$",
        r"$\mathcal{L}$",                   # a command not in the table
        r"$x^{$",                           # unbalanced braces
        r"$$E=mc^2$$",                      # display maths
        r"NaHSO<sub>4}$",                   # a tag inside
        r"a $b$ c $d",                      # three $: not repairable
    ])
    def test_left_as_read(self, read):
        assert cell(read) == read

    def test_relation_without_a_letter_on_one_side_converts(self):
        assert cell(r"$&lt;5\times10^{-4}$") == "&lt;5×10$^{-4}$"

    def test_cell_without_dollar_is_unchanged(self):
        grid = "<table><tr><td>2 (9.5%)</td><td>a_b ^c</td></tr></table>"
        assert plain_cell_latex(grid) == grid

    def test_empty_grids(self):
        assert plain_cell_latex(None) is None
        assert plain_cell_latex("") == ""


class TestRepair:
    """A cell missing one `$` is repaired when the repaired span converts."""

    def test_missing_opening_dollar(self):
        assert cell(r"95\%^{b}$") == "95%$^{b}$"
        assert cell("Complex mixture^{c}$") == "Complex mixture$^{c}$"

    def test_missing_closing_dollar(self):
        assert cell("$52.0") == "52.0"

    def test_repair_that_does_not_convert_is_undone(self):
        assert cell(r"\frac{a}{b}$") == r"\frac{a}{b}$"


class TestOutput:
    """Entities, text around a span, and running twice."""

    def test_entities_are_read_and_escaped_back(self):
        assert cell(r"$\mathrm{A&amp;B}$") == "A&amp;B"

    def test_text_around_the_span_is_untouched(self):
        assert cell(r"Name$ ^{c}$Mouse Gene") == "Name$^{c}$Mouse Gene"

    @pytest.mark.parametrize("read", [
        r"$\alpha_{5}$(IV)", r"$FF_i^e$", r"$48^{a}$", r"95\%^{b}$",
        r"$\mathrm{CaCl_{2}\cdot 6H_{2}O^{1}}$", r"$\mu m s^{-1}$",
    ])
    def test_idempotent(self, read):
        once = cell(read)
        assert cell(once) == once


class TestWired:
    """Both roads a grid takes into the output convert the LaTeX."""

    READ = r"<table><tr><td>$\alpha_{5}$(IV)</td><td>$48^{a}$</td></tr></table>"
    RIGHT = "<table><tr><td>α$_{5}$(IV)</td><td>48$^{a}$</td></tr></table>"

    def test_table_step_stores_the_converted_grid(self, tmp_path):
        assets = extract_page_tables(
            FakePage(), page_with_table(), [Detection(LABEL_TABLE, (100, 300, 700, 500))],
            pdf_path=tmp_path / "p.pdf", tables_base_dir=tmp_path / "tables",
            page_idx=0, logger=QUIET, read_table_crop=lambda crop: self.READ)
        assert assets[0].grid == self.RIGHT

    def test_repair_path_splices_the_converted_grid_and_it_matches_metadata(self, tmp_path):
        page, image = FakePage(), page_with_table()
        detections = [Detection(LABEL_TABLE, (100, 300, 700, 500))]
        repaired = repair_page_tables(
            image, "Prose.", detections, read_table_crop=lambda crop: self.READ,
            logger=QUIET, page=page)
        assert self.RIGHT in repaired.text
        assets = extract_page_tables(
            page, image, detections, pdf_path=tmp_path / "p.pdf",
            tables_base_dir=tmp_path / "tables", page_idx=0, logger=QUIET,
            recovered=repaired.tables, read_table_crop=lambda crop: self.READ)
        assert assets[0].grid == self.RIGHT        # page text and stored grid agree


def page_with_table() -> Image.Image:
    """A white page with one inked block where the table is detected."""
    image = Image.new("RGB", (800, 1000), "white")
    ImageDraw.Draw(image).rectangle((100, 300, 700, 500), fill="black")
    return image
