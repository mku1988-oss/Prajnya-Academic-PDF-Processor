#!/usr/bin/env python3
"""
A figure legend that runs over a page break is read to its end.

For biology researchers: 10% of the corpus's figures had a legend cut short
(eval/cut_captions/GATE.md). These tests pin the two halves of the fix: the
legend's rest is found on the next page, and small print that belongs to
something else is NOT glued on.
"""

from src.processing.pdf.base import TextStyle
from src.processing.utils.caption_continuation import (
    PageText, extend_captions_over_page_breaks, read_legend)
from src.processing.utils.caption_overleaf import recover_overleaf_captions
from src.processing.utils.figure_label_pass import (
    find_label_lines, harvest_caption_block, join_split_rows)
from src.processing.utils.text_style import PageTypography

BODY = TextStyle("Times", 4.6)
LEGEND = TextStyle("Times", 3.7)
HEADER = TextStyle("Helvetica", 4.4)
HEIGHT = 792.0


class Typography(PageTypography):
    """A page whose lines carry a known style, keyed by each line's top."""

    def __init__(self, styles):
        super().__init__(glyphs=(), body=BODY)
        object.__setattr__(self, "styles", styles)

    def style_in(self, rect):
        return self.styles.get(rect[1])


def page(*rows) -> PageText:
    """rows: (text, top, style[, left]) -> a page of 8 pt lines."""
    lines = [(r[0], r[3] if len(r) > 3 else 100.0, float(r[1]), 560.0, r[1] + 8.0) for r in rows]
    return PageText(lines, Typography({float(r[1]): r[2] for r in rows}), HEIGHT)


def reader(*pages):
    return lambda number: pages[number - 1] if 1 <= number <= len(pages) else None


FIRST = page(("Running head", 40, HEADER),
             ("Fig 2. Control of development. (A) Colonies were", 690, LEGEND),
             ("grown on plates and spores were inoculated on", 700, LEGEND),
             ("PLOS Genetics 7 / 30", 750, HEADER))


def legend_of(*pages):
    start = find_label_lines(pages[0].lines)[0]
    return read_legend(start, 1, reader(*pages))


def test_a_legend_that_stops_in_mid_sentence_goes_on_at_the_top_of_the_next_page():
    second = page(("Running head", 40, HEADER),
                  ("GMM plates for 5 days. Scale bar, 1 cm.", 76, LEGEND),
                  ("https://doi.org/10.1371/journal.pgen.1.g002", 90, HEADER),
                  ("The article's own text goes on here.", 110, BODY))
    own, rest = legend_of(FIRST, second)
    assert own.endswith("were inoculated on")
    assert rest == "GMM plates for 5 days. Scale bar, 1 cm."


def test_body_text_at_the_top_of_the_next_page_is_not_taken():
    second = page(("Running head", 40, HEADER), ("The article's own text.", 76, BODY))
    assert legend_of(FIRST, second)[1] == ""


def test_another_figures_legend_is_not_taken():
    second = page(("Fig 3. Another figure altogether.", 76, LEGEND), ("Its legend.", 86, LEGEND))
    assert legend_of(FIRST, second)[1] == ""


def test_small_print_below_body_text_needs_a_printed_notice():
    second = page(("The article's own text.", 76, BODY), ("(C) Mean of 3 samples.", 700, LEGEND))
    assert legend_of(FIRST, second)[1] == ""
    noticed = page(("Figure 2. Memory cells. (A) Staining is shown.", 690, LEGEND),
                   ("(legend continued on next page)", 703, HEADER))
    assert legend_of(noticed, second)[1] == "(C) Mean of 3 samples."


def test_a_finished_legend_is_not_continued():
    done = page(("Fig 2. Control of development. Scale bar, 1 cm.", 690, LEGEND))
    second = page(("Values are means of three samples.", 76, LEGEND))
    assert legend_of(done, second)[1] == ""


def test_elife_heading_marks_the_rest():
    first = page(("Figure 1. Traffic. (A) Images of cells, where", 690, LEGEND),
                 ("Figure 1 continued on next page", 703, LEGEND))
    second = page(("Figure 1 continued", 53, LEGEND), ("n>58 cells for each sample.", 66, LEGEND),
                  ("The article's own text.", 90, BODY))
    assert legend_of(first, second)[1] == "n>58 cells for each sample."


def test_stored_caption_is_extended_only_where_it_stops_with_the_text_layer():
    second = page(("GMM plates for 5 days.", 76, LEGEND))
    whole = "Fig 2. Control of development. (A) Colonies were grown on plates and spores were inoculated on"
    good = {"caption": whole, "label_key": "figure 2"}
    other = {"caption": "Fig 2. Something the page does not say.", "label_key": "figure 2"}
    assert extend_captions_over_page_breaks({1: [good, other]}, reader(FIRST, second)) == 1
    assert good["caption"] == whole + " GMM plates for 5 days."
    assert other["caption"] == "Fig 2. Something the page does not say."


def test_an_overleaf_figure_gets_the_whole_legend_not_its_first_line():
    figure = {"caption": "", "printed_label": None, "label_key": None}
    starts = find_label_lines(FIRST.lines)
    recover_overleaf_captions({1: [figure]}, {2: starts}, read_caption=lambda number, line: "Fig 2. Whole.")
    assert figure["caption"] == "Fig 2. Whole."


def test_pieces_of_one_printed_line_are_rejoined_and_columns_are_not():
    pieces = [("(B) Ca2+ e-induced", 59.8, 403.3, 115.6, 411.9), ("NFAT responses.", 117.6, 404.7, 355.3, 411.2)]
    assert [line[0] for line in join_split_rows(pieces)] == ["(B) Ca2+ e-induced NFAT responses."]
    columns = [("left column", 40.0, 282.0, 293.4, 290.0), ("right column", 306.1, 282.0, 561.0, 290.0)]
    assert len(join_split_rows(columns)) == 2


def test_small_print_article_text_after_a_gap_ends_the_legend():
    other = TextStyle("Legend", 3.9)
    text = page(("Fig. 6 Drug inhibits disease. Mean of", 400, other), ("five animals.", 409, other),
                ("3-8% gels were used for detection.", 428, TextStyle("Times", 3.4)))
    caption = harvest_caption_block(find_label_lines(text.lines)[0], text.lines, text.typography)
    assert caption.endswith("five animals.")


def test_a_legend_line_of_unmeasurable_size_does_not_end_it():
    bold = TextStyle("Times-Bold", 4.0)
    text = page(("Figure 1. B cell loss", 400, bold), ("(C) Proportion of cells", 409, LEGEND),
                ("CD19+ CD93+ IGM", 418, TextStyle("Times", 0.0)), ("in mice.", 427, LEGEND))
    caption = harvest_caption_block(find_label_lines(text.lines)[0], text.lines, text.typography)
    assert caption.endswith("IGM in mice.")


def test_a_legend_beside_its_figure_goes_on_across_the_page_below_it():
    side = [(f"legend line {i} and", 300 + 10 * i, LEGEND, 396) for i in range(1, 7)]
    text = page(("Figure 4. Sorting of cells", 300, LEGEND, 396), *side,
                ("(E) Side view of the complex.", 371, LEGEND, 60),
                ("The article's own text.", 395, BODY, 60))
    caption = harvest_caption_block(find_label_lines(text.lines)[0], text.lines, text.typography)
    assert caption.endswith("line 6 and (E) Side view of the complex.")


def test_a_running_foot_in_the_legends_type_is_not_part_of_it():
    text = page(("Fig. 7. Methyl groups show", 600, LEGEND), ("a transition. The fit to", 610, LEGEND),
                ("a model gives the states", 620, LEGEND), ("at all temperatures.", 630, LEGEND),
                ("Author et al., Sci. Adv. 7 (2021)", 650, LEGEND))
    caption = harvest_caption_block(find_label_lines(text.lines)[0], text.lines, text.typography)
    assert caption.endswith("at all temperatures.")


def test_box_text_that_is_not_from_the_legend_is_replaced():
    from types import SimpleNamespace
    from src.processing.strategies.research_article.figures import _repair_caption
    legend = "Fig. 6. Recognition of purines by riboswitches. A, chemical structure of guanine."
    asset = SimpleNamespace(caption="B Riboswitch Classes for Derivatives", printed_label=None, label_key=None)
    found = SimpleNamespace(caption=legend, opening="Fig. 6. Recognition of purines", key="figure 6", beside=False)
    assert _repair_caption(asset, found) == legend


def test_box_text_missing_both_ends_is_replaced_by_the_whole_legend():
    from types import SimpleNamespace
    from src.processing.strategies.research_article.figures import _repair_caption
    middle = "Microscopy of cells with the receptor. (A) Diagram of the receptor with its tag."
    legend = f"Figure 4. Mutations slow uptake {middle} (B) Time taken by each mutant."
    asset = SimpleNamespace(caption=middle, printed_label=None, label_key=None)
    found = SimpleNamespace(caption=legend, opening="Figure 4. Mutations slow uptake", key="figure 4", beside=False)
    assert _repair_caption(asset, found) == legend


def test_a_second_crop_holding_only_the_start_of_the_legend_gets_all_of_it():
    short = {"caption": "Fig 2. Control of development. (A) Colonies were", "label_key": "figure 2"}
    second = page(("GMM plates for 5 days.", 76, LEGEND))
    assert extend_captions_over_page_breaks({1: [short]}, reader(FIRST, second)) == 1
    assert short["caption"].endswith("were inoculated on GMM plates for 5 days.")


def test_the_next_pages_running_header_is_not_the_legends_rest():
    second = page(("JOURNAL | DOI: 10.1000/1", 30, LEGEND), ("The article's own text.", 76, BODY))
    assert legend_of(FIRST, second)[1] == ""


def test_a_finished_legend_goes_on_only_when_plos_prints_that_figures_link_below_it():
    done = page(("Fig 2. Control of development. Scale bar, 1 cm.", 690, LEGEND))

    def second(link):
        return page(("Tests were two-tailed.", 76, LEGEND), (link, 90, HEADER))
    assert legend_of(done, second("https://doi.org/10.1371/journal.pgen.1.g002"))[1] == "Tests were two-tailed."
    assert legend_of(done, second("https://doi.org/10.1371/journal.pgen.1.g003"))[1] == ""


def test_a_legend_line_that_begins_with_a_citation_does_not_end_it():
    text = page(("Fig. 2 | Maps of pores (Extended Data", 400, LEGEND), ("Figs. 1 and 2). The bar is 10 um.", 409, LEGEND),
                ("Fig. 3 | Another figure.", 418, LEGEND))
    caption = harvest_caption_block(find_label_lines(text.lines)[0], text.lines, text.typography)
    assert caption.endswith("The bar is 10 um.")


def test_a_label_set_apart_from_its_legend_keeps_the_reading_order():
    lines = [("Fig. 5.", 38.8, 396.2, 71.3, 407.1), ("Structure of the subunit", 83.3, 398.0, 541.9, 407.1),
             ("and its interactions.", 38.8, 407.0, 542.0, 416.0)]
    caption = harvest_caption_block(find_label_lines(lines)[0], lines, Typography({line[2]: LEGEND for line in lines}))
    assert caption == "Fig. 5. Structure of the subunit and its interactions."


def test_frontiers_reprints_the_label_before_the_rest():
    first = page(("FIGURE 1 | Expression of the gene. Spearman's correlation", 690, LEGEND),
                 ("(Continued )", 700, HEADER), ("Frontiers in Genetics", 742, LEGEND))
    second = page(("FIGURE 1 | analysis and coefficient are shown.", 76, LEGEND),
                  ("The article's own text.", 110, BODY), ("Frontiers in Genetics", 742, LEGEND))
    assert legend_of(first, second)[1] == "analysis and coefficient are shown."


def test_the_next_pages_foot_is_not_the_legends_rest():
    first = page(("FIGURE 1 | Expression of the gene. Spearman's correlation", 690, LEGEND),
                 ("(Continued )", 700, HEADER))
    second = page(("The article's own text.", 110, BODY), ("Frontiers in Genetics", 742, LEGEND))
    assert legend_of(first, second)[1] == ""


def test_a_tall_formula_line_stays_in_the_legend_and_a_tall_heading_does_not():
    start = ("Fig 1. The time to accrue a", 200.0, 267.0, 558.0, 275.0)
    formula = ("genome size and rate, Ts = [Length x Rate] -1 against", 200.0, 270.5, 558.0, 302.7)
    end = ("the resolution.", 200.0, 287.0, 575.0, 295.0)
    heading = ("■ RESULTS AND DISCUSSION", 200.0, 276.0, 340.0, 308.0)

    def read(*lines):
        styles = Typography({line[2]: LEGEND for line in lines})
        return harvest_caption_block(find_label_lines(lines)[0], lines, styles)
    assert read(start, formula, end).endswith("against the resolution.")
    assert read(start, heading) == start[0]


def test_article_text_that_cites_a_figure_is_never_taken_for_its_legend():
    from src.processing.utils.caption_continuation import is_truncation_of
    cited = "Fig. 15). Remarkably, the interface was found to be metallic"
    assert not is_truncation_of(cited, cited + " with a finite density of states.")
    assert is_truncation_of("Fig. 15. Remarkable interface", "Fig. 15. Remarkable interface of two films.")
