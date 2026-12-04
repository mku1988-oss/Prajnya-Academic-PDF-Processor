"""
v6.12.0 part C item 3 (eval/glued_scripts/GATE.md): on a text-only body page,
sub/superscripts made of LETTERS are marked, everything else is left alone.

For biology researchers: "tRNA" + raised "Trp" is stored in the PDF as
"tRNATrp". These tests build such lines from literal character positions
(no PDF) and check that:
  - letter scripts are marked "tRNA$^{Trp}$", "Bha$_{B}$";
  - raised NUMBERS (citations "stability245", "Zn2+", "cm-1") stay plain;
  - removing the marks gives back the text exactly (gate mark S2);
  - a script inside a display formula is left to the formula's LaTeX (S4);
  - unaligned text gives no marks at all.
"""

from __future__ import annotations

import re

from src.processing.pdf.base import PrintedChar, Rect
from src.processing.utils.script_marking import (
    ScriptGroup, letter_script_groups, splice_with_scripts, without_letter_marks,
)
from tests.fakes import FakePage
from tests.test_script_marking import line


def marked(spec, text, replacements=()):
    """The page text with its letter scripts marked, and how many."""
    page = FakePage(characters=line(spec), text=text)
    scripts = letter_script_groups(page, text)
    return splice_with_scripts(text, list(replacements), scripts.groups), scripts


def unmarked(text):
    """Gate mark S2: the marks removed, nothing else."""
    return re.sub(r"\$[\^_]\{([^{}]*)\}\$", r"\1", text)


class TestLetterScripts:
    def test_a_raised_amino_acid_is_marked(self):
        (text, count), _ = marked([("tRNA", ""), ("Trp", "^"), (" levels", "")],
                                  "tRNATrp levels")
        assert text == "tRNA$^{Trp}$ levels"
        assert count == 1

    def test_a_lowered_letter_is_marked(self):
        (text, _), _ = marked([("Bha", ""), ("B", "_"), (" gene", "")], "BhaB gene")
        assert text == "Bha$_{B}$ gene"

    def test_a_raised_citation_number_stays_plain(self):
        (text, count), scripts = marked([("stability", ""), ("245", "^"), (" and", "")],
                                        "stability245 and")
        assert text == "stability245 and"
        assert count == 0 and scripts.aligned

    def test_a_charge_and_a_mixed_group_stay_plain(self):
        spec = [("Zn", ""), ("2+", "^"), (" and m", ""), ("6A", "^")]
        (text, count), _ = marked(spec, "Zn2+ and m6A")
        assert text == "Zn2+ and m6A"
        assert count == 0

    def test_removing_the_marks_gives_the_text_back(self):
        spec = [("tRNA", ""), ("Trp", "^"), (" in Lan", ""), ("BA", "_"), (" cells", ""),
                ("12", "^")]
        raw = "tRNATrp in LanBA cells12"
        (text, count), _ = marked(spec, raw)
        assert count == 2
        assert unmarked(text) == raw

    def test_a_script_after_a_space_is_left_plain(self):
        # Amendment 1 (a): "BhaB" + raised "Trp" + a stacked lowered "C" that
        # the PDF stores after a space. Only the glued group is marked.
        spec = [("BhaB", ""), ("Trp", "^"), (" ", ""), ("C", "_"), (" was", "")]
        (text, count), _ = marked(spec, "BhaBTrp C was")
        assert text == "BhaB$^{Trp}$ C was"
        assert count == 1

    def test_words_after_a_large_symbol_are_left_plain(self):
        # Amendment 1 (b): S1's first replay "marked" whole words after a
        # large glyph ("■ ASSOCIATED"); a group must hang on a letter or digit.
        characters = line([("■", ""), ("AB", "^")])
        big = characters[0]
        characters[0] = PrintedChar(text="■", rect=Rect(big.rect.x0, 80.0, big.rect.x1, 104.0),
                                    baseline=104.0)
        characters[1] = PrintedChar(text="A", rect=characters[1].rect,
                                    baseline=characters[1].baseline)
        page = FakePage(characters=characters, text="■AB")
        assert letter_script_groups(page, "■AB").groups == []

    def test_a_group_with_a_line_end_hyphen_is_left_plain(self):
        # Amendment 1 (c): PDFium's "\x02" must stay between letters.
        (text, count), _ = marked([("pre", ""), ("s-", "_")], "pres\x02")
        assert count == 0 and text == "pres\x02"

    def test_a_group_beside_a_control_code_is_left_plain(self):
        # Amendment 2: "Ln" + PDFium's "\x02" (a minus) + "Ln"; a mark beside
        # it would change how the text normaliser reads the "\x02".
        spec = [("L", ""), ("n", "_"), ("-L", ""), ("n", "_")]
        (text, count), _ = marked(spec, "Ln\x02Ln")
        assert text == "Ln\x02L$_{n}$"
        assert count == 1

    def test_unaligned_text_gets_no_marks(self):
        (text, count), scripts = marked([("tRNA", ""), ("Trp", "^")], "tRNA Tyr")
        assert not scripts.aligned
        assert text == "tRNA Tyr" and count == 0


class TestPlainForSignals:
    def test_marks_are_written_back_and_formulas_kept(self):
        # Amendment 3: page signals are measured on the printed text.
        text = "tRNA$^{Trp}$ and V$_{max}$ in $$x^{2}$$"
        assert without_letter_marks(text) == "tRNATrp and Vmax in $$x^{2}$$"


class TestWithDisplayFormulas:
    def test_a_script_inside_a_formula_is_left_to_the_formula(self):
        spec = [("x", ""), ("ab", "^"), (" and tRNA", ""), ("Trp", "^")]
        raw = "xab and tRNATrp"
        (text, count), _ = marked(spec, raw, replacements=[(0, 3, "$$x^{ab}$$")])
        assert text == "$$x^{ab}$$ and tRNA$^{Trp}$"
        assert count == 1

    def test_a_mark_next_to_a_formula_does_not_shift_it(self):
        groups = [ScriptGroup(start=4, end=7, kind="^")]
        text, count = splice_with_scripts("tRNATrp E=mc2", [(8, 13, "$$E=mc^2$$")], groups)
        assert text == "tRNA$^{Trp}$ $$E=mc^2$$"
        assert count == 1

    def test_a_group_touching_a_formula_is_left_plain(self):
        groups = [ScriptGroup(start=1, end=2, kind="_")]
        text, count = splice_with_scripts("xay", [(2, 3, "$$y$$")], groups)
        assert text == "xa$$y$$"
        assert count == 0

    def test_two_groups_back_to_back(self):
        groups = [ScriptGroup(1, 2, "^"), ScriptGroup(2, 3, "_")]
        text, count = splice_with_scripts("xab", [], groups)
        assert text == "x$^{a}$$_{b}$"
        assert count == 2
