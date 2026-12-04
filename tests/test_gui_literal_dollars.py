"""
v6.12.0 item 4, part B (eval/small_bugs/GATE.md): a dollar sign that is text.

For biology researchers: Studio draws maths between pairs of dollar signs,
so "costs $5 and $10" used to be drawn as the formula "5 and ", and a lone
"$67 nm" (the page prints "~67 nm") swallowed the prose up to the next
formula. A dollar sign followed by a number and then a plain word or
punctuation is now shown as text. Maths written by the page reader
("$22 \\pm 1$", "$0.25 \\times$", "$1.584$") is still drawn.

Each case is checked through the very markdown function `ui.markdown` uses.
"""
from nicegui.elements.markdown import prepare_content

from src.gui.page_text import escape_literal_dollars, prepare_page_markdown

EXTRAS = "fenced-code-blocks tables latex"


def drawn(text):
    return prepare_content(prepare_page_markdown(text), EXTRAS)


class TestTextDollars:
    def test_prices_are_text(self):
        html = drawn("It costs $5 and $10 per sample.")
        assert "<math" not in html
        assert "$5 and $10" in html.replace("&#36;", "$")

    def test_a_lone_sign_for_about_no_longer_swallows_prose(self):
        # CollagenFibrilAssemblyandFunction p7 (stored text, GLM's read)
        text = r"observed to be $14 μm at E15.5 and $100 μm at 6 weeks, with $\alpha$ helices"
        html = drawn(text)
        assert html.count("<math") == 1              # only the real formula
        assert "at E15.5 and" in html

    def test_a_price_before_punctuation_and_in_brackets(self):
        assert escape_literal_dollars("starting at $5,000| and ($1.4), or $0.16.") == \
            "starting at &#36;5,000| and (&#36;1.4), or &#36;0.16."

    def test_degrees(self):
        assert escape_literal_dollars("rotated by $90° with") == "rotated by &#36;90° with"


class TestMathsIsUntouched:
    def test_the_readers_formulas_are_left_alone(self):
        for text in (r"at $22 \pm 1$ °C", r"of $0.25 \times$ here", "Zone 2: $1.584$ g/g",
                     r"$\zeta$1 and $\zeta$1", r"the $ ^{c}$ mark", "tRNA$^{Trp}$ and",
                     r"$2 \times 10^6$ CFU", "$$x = 5$$ 10 nm", "a $5$ b"):
            assert escape_literal_dollars(text) == text, text

    def test_a_number_and_colon_opens_a_formula(self):
        # Unseen round, U2: a GLM formula starting "$1:" was escaped (F1).
        text = r"$p = \exp(-\Delta H/T):\Delta H > 0$; $1:\Delta H \leq 0$"
        assert escape_literal_dollars(text) == text

    def test_a_formula_is_still_drawn(self):
        assert drawn(r"at $22 \pm 1$ °C").count("<math") == 1

    def test_code_is_left_exactly_as_written(self):
        assert escape_literal_dollars("run `echo $5 and $6` now") == "run `echo $5 and $6` now"

    def test_a_page_without_dollars_is_the_same_string(self):
        text = "Collagen fibrils, 67 nm D-period."
        assert prepare_page_markdown(text) is text
