"""Legends the exact-match pass leaves in the page body (fix T-LG).

Every case is one of the three measured causes in `eval/legends_in_body/
GATE.md`: the record's caption comes from the PDF's text layer while the page
was read by a vision model that writes the maths in LaTeX; the legend prints
on the page after its record's; a legend is split across two pages, under a
"(continued)" line or with none.
"""
from src.processing.utils.page_body import outside_body_spans, pages_with_body, text_without

#: A reading route whose page text was written by a vision model: a legend
#: stands as its own paragraph, with blank lines around it.
MODEL = "glm_fullpage"


def page(number, content, figures=(), tables=(), method=None):
    """A page with figure and table records as Prajnya stores them. Without
    `method` the page is a text-layer page (the legend is appended after the
    last running line, no blank lines)."""
    metadata = {"figures": list(figures), "tables": list(tables)}
    if method is not None:
        metadata["processing_method"] = method
    return {"page_number": number, "content": content, "metadata": metadata}


def figure(object_id, caption):
    """A figure record: its id and the caption its legend is stored under."""
    return {"figure_id": object_id, "caption": caption}


def table(object_id, caption):
    """A table record: its id and the caption its legend is stored under."""
    return {"table_id": object_id, "caption": caption}


def written(pages):
    """`pages_with_body`, plus the contract check on every page: the body is
    the page's content with every marked span (furniture and outside_body)
    left out. Returns {page_number: written page}."""
    result = pages_with_body(pages)
    for one in result:
        spans = one["metadata"]["furniture"] + one["metadata"]["outside_body"]
        assert one["body"] == text_without(one["content"], spans), one["page_number"]
    return {one["page_number"]: one for one in result}


def captions(one):
    """The caption spans of one written page, in text order."""
    return [s for s in one["metadata"]["outside_body"] if s["kind"] == "caption"]


class TestMathsWrittenDifferently:
    """Cause 1: the record's caption says "T1" and "κ"; the vision model's
    reading of the same page says "$T_1$" and "$\\kappa$". The exact six-word
    head matches only inside Prajnya's placeholder comment, so the plain
    comparison must find it."""

    def test_a_latex_legend_matches_the_records_plain_text(self):
        caption = "Fig. 1. T1 analysis of the binding curve at 25 degrees."
        content = ("Intro text.\n\nFig. 1. $T_1$ analysis of the binding curve at 25 "
                   "degrees.\n\nRunning text after.\n")
        one = written([page(1, content, [figure("p1_fig1", caption)], method=MODEL)])[1]
        assert one["body"] == "Intro text.\n\n\nRunning text after.\n"
        assert [s["figure_ids"] for s in captions(one)] == [["p1_fig1"]]

    def test_a_latex_command_matches_the_records_greek_letter(self):
        caption = "The unit twist \u03ba analysis of the bend state."
        content = "Intro.\n\nThe unit twist $\\kappa$ analysis of the bend state.\n\nAfter.\n"
        one = written([page(1, content, [figure("p1_fig1", caption)], method=MODEL)])[1]
        assert one["body"] == "Intro.\n\n\nAfter.\n"
        assert "\\kappa" not in one["body"]

    def test_panel_paragraphs_join_the_legend_but_the_running_text_does_not(self):
        """On a model-read page the legend's panel paragraphs ("b | ...",
        "(A-E) ...") follow as further paragraphs; the running paragraph
        after them stays in the body."""
        caption = ("Fig. 9. Representative images of the hierarchical network structure. "
                   "b | The hierarchical structure of the network. Representative traces "
                   "of the response.")
        content = ("Intro.\n\nFig. 9. Representative images of the hierarchical network "
                   "structure.\n\nb | The hierarchical structure of the network.\n\n"
                   "(A\u2013E) Representative traces of the response.\n\n"
                   "The running text continues here.\n")
        one = written([page(1, content, [figure("p1_fig1", caption)], method=MODEL)])[1]
        assert one["body"] == "Intro.\n\n\nThe running text continues here.\n"
        assert len(captions(one)) == 1

    def test_a_start_found_only_inside_a_placeholder_comment_is_not_marked(self):
        """The placeholder repeats the record's caption; it is not the page's
        legend and must be left to the placeholder span."""
        caption = "Fig. 1. T1 analysis of the binding curve at 25 degrees."
        content = f"Body text here.\n[[FIGURE p1_fig1 | {caption} | figures/x/p1_fig1.png]]"
        found = outside_body_spans([page(1, content, [figure("p1_fig1", caption)], method=MODEL)])
        assert [s["kind"] for s in found[1]] == ["placeholder"]


class TestRecordOnAnotherPage:
    """Cause 2: the legend prints on the page after its record (Hydration-
    induced Fig. 7: record on p10, legend on p11)."""

    def test_a_legend_of_the_previous_page_record_is_marked(self):
        caption = "Fig. 7. Hydration induces the twist state at low humidity."
        pages = [page(10, "Some running text about hydration.\n", [figure("p10_fig2", caption)]),
                 page(11, "Running text about the samples here.\n"
                      "Fig. 7. Hydration induces the twist state at low humidity.")]
        result = written(pages)
        assert result[11]["body"] == "Running text about the samples here.\n"
        assert [s["figure_ids"] for s in captions(result[11])] == [["p10_fig2"]]
        assert result[10]["body"] == "Some running text about hydration.\n"


class TestSplitLegends:
    """Cause 3: the legend continues on the next page, under a continuation
    line or with none."""

    def test_a_split_legend_runs_to_the_page_end_and_continues_on_the_next(self):
        caption = ("Fig. 13.1 The hierarchical structure of the network shows strong "
                   "coupling under load across all samples.")
        pages = [page(1, "Running text.\n\nFig. 13.1 The hierarchical structure of the "
                         "network shows strong coupling.\n",
                      [figure("p1_fig1", caption)], method=MODEL),
                 page(2, "Fig. 13.1 (continued) strong coupling under load across all "
                         "samples.\n\nRunning text after.\n", method=MODEL)]
        result = written(pages)
        assert "Fig. 13.1" not in result[1]["body"]
        assert result[2]["body"] == "\nRunning text after.\n"
        assert [s["figure_ids"] for s in captions(result[2])] == [["p1_fig1"]]

    def test_a_split_legend_continues_without_the_continued_word(self):
        """No "continued" word: the next page's first text holds a stretch of
        the record's caption, so the legend continues here."""
        caption = ("Fig. 13.1 The hierarchical structure of the network shows strong "
                   "coupling under load across all samples.")
        pages = [page(1, "Running text.\n\nFig. 13.1 The hierarchical structure of the "
                         "network shows strong coupling.\n",
                      [figure("p1_fig1", caption)], method=MODEL),
                 page(2, "The hierarchical structure of the network shows strong coupling "
                         "under load across all samples.\n\nRunning text after.\n",
                      method=MODEL)]
        result = written(pages)
        assert result[2]["body"] == "\nRunning text after.\n"
        assert [s["figure_ids"] for s in captions(result[2])] == [["p1_fig1"]]

    def test_each_continuation_form_is_marked(self):
        caption = "Fig. 3. The binding curve shows a clear plateau at high concentration."
        for form in ("Fig. 3 (continued)", "Fig. 3 Continued", "Fig. 3 Cont'd",
                     "Fig. 3\u2014Cont\u2019d"):
            pages = [page(1, "Text here.\n", [figure("p1_fig1", caption)]),
                     page(2, f"{form}\n\nRunning text after.\n")]
            result = written(pages)
            assert "Fig. 3" not in result[2]["body"], form
            assert result[2]["body"] == "\nRunning text after.\n", form

    def test_a_bare_table_continuation_line_is_marked_by_itself(self):
        """A "Table 9.1 (continued)" line with no legend text after it is a
        caption span on its own, tied by its label."""
        caption = "Table 9.1. The sample table of mutants used in the study."
        pages = [page(1, "Text.\n", tables=[table("p1_tab1", caption)]),
                 page(2, "Table 9.1 (continued)\n\nRunning text.\n")]
        result = written(pages)
        assert result[2]["body"] == "\nRunning text.\n"
        assert [s["table_ids"] for s in captions(result[2])] == [["p1_tab1"]]

    def test_an_extended_data_continuation_is_not_tied_to_the_main_figure(self):
        """An "Extended Data Fig. 1 (continued)" names no "Fig. 1" record:
        the tie is the whole label key, never the number alone."""
        caption = "Fig. 1. The binding curve shows a clear plateau at high concentration."
        pages = [page(1, "Text here.\n", [figure("p1_fig1", caption)]),
                 page(2, "Extended Data Fig. 1 (continued) with more detail here.\n\nMore text.\n")]
        assert outside_body_spans(pages) == {}


class TestObjectIds:
    """Contract 1.11: every caption span carries the records' ids."""

    def test_three_crops_share_one_caption_and_give_three_ids(self):
        caption = "Fig. 2. BHRF1 stimulates MT hyperacetylation in HeLa cells over 24 hours."
        content = "Text.\n" + caption + "\nMore."
        pages = [page(1, content, [figure("p1_fig1", caption), figure("p1_fig2", caption),
                                   figure("p1_fig3", caption)])]
        one = written(pages)[1]
        assert [s["figure_ids"] for s in captions(one)] == \
            [["p1_fig1", "p1_fig2", "p1_fig3"]]

    def test_a_new_pass_span_carries_the_object_ids(self):
        """The ids ride on the legend the new pass finds, not only on the
        exact-match pass's."""
        caption = "Fig. 1. T1 analysis of the binding curve at 25 degrees."
        content = "Intro.\n\nFig. 1. $T_1$ analysis of the binding curve at 25 degrees.\n"
        one = written([page(1, content, [figure("p1_fig1", caption)], method=MODEL)])[1]
        assert [s["figure_ids"] for s in captions(one)] == [["p1_fig1"]]

    def test_a_record_without_an_id_gives_no_key(self):
        caption = "Fig. 2. BHRF1 stimulates MT hyperacetylation in HeLa cells over 24 hours."
        one = written([page(1, "Text.\n" + caption + "\nMore.", [{"caption": caption}])])[1]
        span = captions(one)[0]
        assert "figure_ids" not in span and "table_ids" not in span

    def test_a_legend_span_never_overlaps_a_span_already_marked(self):
        """The placeholder comment wins where it repeats the caption; the
        same legend printed again outside it is still found, and no two
        spans overlap."""
        caption = "Fig. 1. T1 analysis of the binding curve at 25 degrees."
        content = ("Body text.\n[[FIGURE p1_fig1 | " + caption + " | figures/x/p1_fig1.png]]\n\n"
                   "Fig. 1. $T_1$ analysis of the binding curve at 25 degrees.\n")
        found = outside_body_spans([page(1, content, [figure("p1_fig1", caption)], method=MODEL)])
        spans = sorted(found[1], key=lambda s: s["start"])
        assert [s["kind"] for s in spans] == ["placeholder", "caption"]
        assert all(first["end"] <= second["start"] for first, second in zip(spans, spans[1:]))


class TestReviewFixes:
    """Round 2 of the review, on real-shaped pages: the walk stops at the
    next taken span, a bare continuation needs a real split on the previous
    page and the record's tail here, "continued" must be a label word, a
    continuation line can carry its legend on the next lines, and a span
    placed without the record's tail is size-guarded."""

    def test_a_legend_before_the_placeholder_comment_is_marked_up_to_it(self):
        """The vision model writes the legend, ONE newline, then Prajnya's
        placeholder comment (which repeats the caption): the span ends at
        the comment, not past it (the whole span would otherwise be lost)."""
        caption = "Fig. 1. T1 analysis of the binding curve at 25 degrees."
        content = ("Intro.\n\nFig. 1. $T_1$ analysis of the binding curve at 25 degrees.\n"
                   "<!-- figure crop -->\n"
                   f"[[FIGURE p1_fig1 | {caption} | figures/x/p1_fig1.png]]")
        one = written([page(1, content, [figure("p1_fig1", caption)], method=MODEL)])[1]
        spans = sorted(one["metadata"]["outside_body"], key=lambda s: s["start"])
        assert [s["kind"] for s in spans[:2]] == ["caption", "placeholder"]
        assert spans[0]["figure_ids"] == ["p1_fig1"]
        assert spans[0]["end"] <= spans[1]["start"]
        assert one["body"] == "Intro.\n\n"

    def test_running_prose_quoting_the_next_page_caption_is_not_marked(self):
        """Page 1's prose quotes eight consecutive words of the caption of
        the record on page 2, but page 1 split no legend: a bare
        continuation is accepted only after a real split, so nothing on
        page 1 is marked."""
        caption = ("Fig. 12. The fibril banding shows a periodicity of 67 nm in every "
                   "sample at every hydration level tested here.")
        prose = ("The fibril banding shows a periodicity of 67 nm in every sample at "
                 "every hydration level tested here, as measured by polarised light.\n")
        pages = [page(1, prose),
                 page(2, "Some running text about the samples here.\n",
                      [figure("p2_fig12", caption)])]
        result = written(pages)
        assert captions(result[1]) == []
        assert result[1]["body"] == prose
        assert result[2]["body"] == "Some running text about the samples here.\n"

    def test_a_continued_word_in_running_text_is_not_a_continuation(self):
        """"Fig. 3 continued to rise in all samples" is a sentence: "continued"
        followed by running text is not a continuation line."""
        caption = "Fig. 3. The binding curve shows a clear plateau at high concentration."
        pages = [page(1, "Text here.\n", [figure("p1_fig1", caption)]),
                 page(2, "Fig. 3 continued to rise in all samples of the series.\n\n"
                         "More text.\n")]
        assert outside_body_spans(pages) == {}

    def test_a_continued_line_followed_by_legend_lines_marks_all_of_them(self):
        """"Figure 1. Continued" alone on its line, then the legend on the
        next lines: the label line AND the following text are marked, up to
        the record's last six plain words."""
        caption = ("Fig. 1. Cross sections of the fibril show the banding pattern "
                   "with a periodicity of 67 nm.")
        pages = [page(1, "Some running text about the fibril.\n", [figure("p1_fig1", caption)]),
                 page(2, "Figure 1. Continued\n"
                         "10 mm scale bar. Dashed white arrows mark the cross sections.\n"
                         "The banding pattern with a periodicity of 67 nm.\n\n"
                         "Running text after.\n")]
        result = written(pages)
        assert [s["figure_ids"] for s in captions(result[2])] == [["p1_fig1"]]
        assert "10 mm" not in result[2]["body"]
        assert "banding pattern" not in result[2]["body"]
        assert result[2]["body"] == "\nRunning text after.\n"

    def test_a_split_continuation_without_the_tail_marks_nothing(self):
        """Page 1 split a legend (its tail is not on page 1), but page 2's
        first text holds only part of the caption and never the record's
        last six words: the continuation is marked as nothing."""
        caption = ("Fig. 13.1 The hierarchical structure of the network shows strong "
                   "coupling under load across all samples.")
        pages = [page(1, "Running text.\n\nFig. 13.1 The hierarchical structure of the "
                         "network shows strong coupling.\n",
                      [figure("p1_fig1", caption)], method=MODEL),
                 page(2, "The hierarchical structure of the network shows strong "
                         "coupling under load.\n\nRunning text after.\n", method=MODEL)]
        result = written(pages)
        assert captions(result[2]) == []
        assert result[2]["body"] == ("The hierarchical structure of the network shows "
                                     "strong coupling under load.\n\n"
                                     "Running text after.\n")

    def test_the_size_guard_rejects_a_span_without_the_tail(self):
        """A legend cannot be much longer than its own record: the split
        span here would run over a page of running text far longer than the
        caption, so it is rejected and the text stays in the body."""
        caption = "Fig. 1. The binding curve shows a clear plateau at high concentration."
        content = caption + "\n" + "Unrelated running text about the samples. " * 12
        one = written([page(1, content)])[1]
        assert captions(one) == []
        assert one["body"] == content

    def test_a_supplementary_label_continuation_is_marked(self):
        """"Fig. S1 (continued)" is a continuation line for the record whose
        caption opens "Fig. S1" — the supplementary label is a label too."""
        caption = ("Fig. S1. Supplementary dose response curves for the wild type "
                   "and mutant samples.")
        pages = [page(1, "Text.\n", [figure("p1_fs1", caption)]),
                 page(2, "Fig. S1 (continued) measured for the wild type and mutant "
                         "samples.\n\nRunning text.\n")]
        result = written(pages)
        assert [s["figure_ids"] for s in captions(result[2])] == [["p1_fs1"]]
        assert result[2]["body"] == "\nRunning text.\n"

    def test_the_tail_search_stops_at_a_word_boundary(self):
        """The record's tail "... the cell surface" must not end on "the
        cell surfaces": the tail stands as whole words, so it is not found
        on this page. (The page writes "$cell$", so the exact-match pass
        cannot match it either.) The legend would be split and marked to the
        page's end, but the size guard rejects that long a span."""
        caption = "Fig. 4. The gel front reaches the cell surface at 25 degrees."
        content = ("Fig. 4. The gel front reaches the $cell$ surfaces at 25 degrees.\n"
                   + "Unrelated running text about the samples. " * 8)
        one = written([page(1, content, [figure("p1_fig4", caption)])])[1]
        assert captions(one) == []
        assert one["body"] == content


class TestOpusFixes:
    """Round 3 (Opus, after the development replay): a legend opens its line;
    it ends at the record's last words even when the model ran the next
    sentence into its paragraph; eLife's continuation forms."""

    def test_a_record_caption_matched_mid_line_is_not_marked(self):
        """A record whose stored caption is really running text (PMC7293213
        p17) must not take a sentence out of the middle of a paragraph. The
        record writes "2–4" (en dash) and the page "2-4", so the exact pass
        does not match; only the plain comparison could."""
        caption = ("2–4 mice were housed in each cage at 21 °C under a 12 h light/dark "
                   "cycle with food and water ad libitum.")
        content = ("Behavior. 2-4 mice were housed in each cage at 21 $^{\\circ}$C under a 12 h "
                   "light/dark cycle with food and water ad libitum.\n\nOpen field test. Mice were placed.\n")
        pages = [page(1, content, [figure("p1_fig1", caption)], method=MODEL)]
        assert written(pages)[1]["body"] == content

    def test_the_legend_ends_at_the_records_last_words_inside_its_paragraph(self):
        """The model ran the article's next sentence into the legend's
        paragraph (PMC8295268 p5): only the legend leaves the body."""
        caption = ("Figure 5. Absorbance in malachite green solutions measured by the "
                   "conventional method and the scattering cavity method.")
        content = ("Figure 5. Absorbance in malachite green solutions measured by the "
                   "conventional method and the scattering cavity method. Furthermore, the "
                   "proposed method may be improved by optimizing the cavity.\n\nNext paragraph.\n")
        pages = [page(1, content, [figure("p1_fig1", caption)], method=MODEL)]
        body = written(pages)[1]["body"]
        assert "Absorbance" not in body
        assert "Furthermore, the proposed method may be improved" in body

    def test_an_elife_continued_on_next_page_stub_is_marked_alone(self):
        caption = "Figure 5. The tree inferred by the model for the tumour sample shows clones."
        content = "Running text of the page.\n\nFigure 5 continued on next page\n"
        pages = [page(1, content, [figure("p1_fig1", caption)], method=MODEL)]
        body = written(pages)[1]["body"]
        assert "continued on next page" not in body
        assert "Running text of the page." in body

    def test_an_elife_continued_line_opening_the_page_with_legend_text(self):
        """eLife: "Figure 1 continued <the legend's own words>" as the page's
        first text is a continuation; its legend text leaves the body."""
        caption = ("Figure 1. Fitness estimates of protein pairs. The blue and red lines "
                   "represent the median of the replicate estimates.")
        pages = [page(1, "Running text.\n\n" + caption + "\n", [figure("p1_fig1", caption)],
                      method=MODEL),
                 page(2, "Figure 1 continued estimates of protein pairs. The blue and red lines "
                         "represent the median of the replicate estimates.\n\nThe next section.\n",
                      method=MODEL)]
        body = written(pages)[2]["body"]
        assert "estimates of protein pairs" not in body
        assert "The next section." in body


class TestRoundFour:
    """Round 4 (Opus, after the round-3 replay): LaTeX tokens, a record caption
    that ran on into a section, eLife's stub glued to the legend, the announced
    continuation, and a record caption cut short on a text-layer page."""

    def test_a_latex_token_with_a_subscript_matches_the_records_greek_letter(self):
        """"$\\phi^2$" leaves nothing, as the record's "φ2" does (PMC10209100 p3)."""
        caption = ("Figure 2. The PSD of \u03c62 is shown with \u03c9 = 10, and r is a "
                   "random field in the range of the run.")
        content = ("Running text.\n\n**Figure 2.** The PSD of $\\phi^2$ is shown with "
                   "$\\omega = 10$, and $r$ is a random field in the range of the run.\n\n"
                   "More running text.\n")
        body = written([page(1, content, [figure("p1_fig1", caption)], method=MODEL)])[1]["body"]
        assert "PSD" not in body
        assert "More running text." in body

    def test_a_paragraph_opening_with_a_heading_does_not_join_the_legend(self):
        """The record's caption ran on into "Conclusion In summary ..."
        (PMC8295268 p5; its last word carries a citation number, "OPL24", so
        the old exact pass misses it): the section stays in the body."""
        caption = ("Figure 5. (a) Absorbance of malachite green solutions measured by the "
                   "cavity. The criterion (\u03bc0+3\u03c30) is marked. Conclusion In summary, "
                   "we present a scattering cavity for absorption spectroscopy24.")
        content = ("Figure 5. (a) Absorbance of malachite green solutions measured by the "
                   "cavity. The criterion $(\\mu_0 + 3\\sigma_0)$ is marked.\n\nConclusion\n"
                   "In summary, we present a scattering cavity for absorption spectroscopy.\n")
        body = written([page(1, content, [figure("p1_fig1", caption)], method=MODEL)])[1]["body"]
        assert "Absorbance" not in body
        assert "In summary, we present a scattering cavity" in body

    def test_a_plain_paragraph_continuing_the_legend_still_joins_it(self):
        """No panel mark, no heading: a paragraph of the record's own words joins."""
        caption = ("Fig 5. Loss evolution for different strengths of balance. This happens "
                   "approximately at the critical value of the balance strength.")
        content = ("Fig 5. Loss evolution for different strengths of balance.\n\nThis happens "
                   "approximately at the critical value of the balance strength.\n\n"
                   "Running text resumes.\n")
        body = written([page(1, content, [figure("p1_fig1", caption)], method=MODEL)])[1]["body"]
        assert "This happens" not in body
        assert "Running text resumes." in body

    def test_a_stub_glued_to_the_legend_is_marked_and_announces_the_next_page(self):
        """The model glued "Figure 4 continued on next page" to the legend's
        last line (PMC7577743 p9); the text-layer next page's "Figure 4
        continued" legend is longer than the record and is marked anyway."""
        caption = ("Figure 4. Properties of mutable PPIs. (A) The co-expression rank. (C) "
                   "Spearman correlation between the score and")
        page_one = ("Running text one.\n\n" + caption + " Figure 4 continued on next page\n")
        tail = " ".join(["other gene features binned by degree."] * 20)
        page_two = ("The running sentence ends here.\nFigure 4 continued\n" + tail + "\n")
        pages = [page(1, page_one, [figure("p1_fig1", caption)], method=MODEL),
                 page(2, page_two)]
        result = written(pages)
        assert "continued on next page" not in result[1]["body"]
        assert "Running text one." in result[1]["body"]
        assert "gene features" not in result[2]["body"]
        assert "The running sentence ends here." in result[2]["body"]

    def test_an_unannounced_long_continuation_is_still_held_to_the_size_guard(self):
        caption = "Figure 4. Properties of mutable PPIs measured in nine environments."
        tail = " ".join(["other gene features binned by degree."] * 20)
        pages = [page(1, "Running text.\n\n" + caption + "\n", [figure("p1_fig1", caption)],
                      method=MODEL),
                 page(2, "The running sentence ends here.\nFigure 4 continued\n" + tail + "\n")]
        assert "gene features" in written(pages)[2]["body"]

    def test_a_record_cut_short_on_a_text_layer_page_runs_to_the_page_end(self):
        """The record kept only the legend's first lines ("... were stimulated
        at", PMC7293213 p5); the rest of the legend leaves the body."""
        caption = ("Fig. 2 Autophagy inhibition is required for LTD induction. Acute "
                   "hippocampal slices were stimulated at")
        content = ("Running text of the page ends here.\r\n"
                   "Fig. 2 Autophagy inhibition is required for LTD induction. Acute\r\n"
                   "hippocampal slices were stimulated at\r\nthe Schaffer collateral pathway. "
                   "a, b Wild-type slices were perfused with vehicle.\r\n")
        # As on the real page, the record sits on the page before (the old
        # exact pass reads only the page's own records).
        pages = [page(1, "Previous page.\n", [figure("p1_fig1", caption)]), page(2, content)]
        body = written(pages)[2]["body"]
        assert "Schaffer" not in body
        assert "Running text of the page ends here." in body

    def test_a_complete_record_caption_does_not_run_on(self):
        caption = ("Fig. 2 Autophagy inhibition is required for LTD induction in acute "
                   "hippocampal slices.")
        content = ("Fig. 2 Autophagy inhibition is required for LTD induction in acute\r\n"
                   "hippocampal slices.\r\nThe running text continues after the legend.\r\n")
        pages = [page(1, "Previous page.\n", [figure("p1_fig1", caption)]), page(2, content)]
        body = written(pages)[2]["body"]
        assert "Autophagy" not in body
        assert "The running text continues after the legend." in body


class TestRoundFourReview:
    """Sonnet's review of round 4 (brief S5): each case broke round 4's first
    version on a synthetic page."""

    def test_a_latex_font_command_keeps_its_letters(self):
        """"$\\mathrm{CO}_2$" compares as the record's "CO2" (finding 1)."""
        caption = ("Figure 3. Effect of CO2 on growth of the cell culture over ten days "
                   "of treatment with the drug.")
        content = ("Running text.\n\n**Figure 3.** Effect of $\\mathrm{CO}_2$ on growth of the "
                   "cell culture over ten days of treatment with the drug $k_{\\text{cat}}$.\n\n"
                   "More running text.\n")
        body = written([page(1, content, [figure("p1_fig1", caption)], method=MODEL)])[1]["body"]
        assert "Effect of" not in body
        assert "More running text." in body

    def test_a_complete_caption_without_a_full_stop_does_not_run_on(self):
        """A record ending "(scale bar, 20 um)" is complete; the sentences
        after its legend stay (finding 2)."""
        caption = ("Fig. 2 Autophagy inhibition is required for LTD induction in acute "
                   "hippocampal slices (scale bar, 20 um)")
        content = ("Fig. 2 Autophagy inhibition is required for LTD induction in acute\r\n"
                   "hippocampal slices (scale bar, 20 um)\r\nThe running text continues "
                   "after the legend. It goes on. And on.\r\n")
        pages = [page(1, "Previous page.\n", [figure("p1_fig1", caption)]), page(2, content)]
        body = written(pages)[2]["body"]
        assert "Autophagy" not in body
        assert "The running text continues after the legend." in body

    def test_a_cut_short_legend_stops_at_the_next_legend(self):
        """The stretch of a cut-short legend stops at the next legend's label,
        which keeps its own span and id (finding 3)."""
        first = ("Fig. 2 Autophagy inhibition is required for LTD induction. Acute "
                 "hippocampal slices were stimulated at")
        second = "Fig. 3 Autophagy inhibitors induce synaptic depression in the slices."
        content = ("Running text ends here.\r\n" + first.replace(" Acute", "\r\nAcute") +
                   "\r\nthe pathway. a, b Panels of the slices.\r\n" + second + "\r\n")
        pages = [page(1, "Previous page.\n", [figure("p1_fig1", first), figure("p1_fig2", second)]),
                 page(2, content)]
        spans = captions(written(pages)[2])
        assert [s.get("figure_ids") for s in spans] == [["p1_fig1"], ["p1_fig2"]]

    def test_a_split_continuation_without_a_stub_keeps_the_size_guard(self):
        """Only a stub's announcement lifts the size guard; a record the
        previous page merely split does not (finding 4)."""
        caption = ("Figure 4. Properties of mutable PPIs measured in nine environments "
                   "with the co-expression rank of each pair")
        # Page 1 holds only the legend's first words: the tail is missing, so
        # page 1 splits the record (marked to its end).
        page_one = "Running text one.\nFigure 4. Properties of mutable PPIs measured in nine environments\n"
        tail = " ".join(["The running paragraph of the next page goes on."] * 15)
        pages = [page(1, page_one, [figure("p1_fig1", caption)]),
                 page(2, "Figure 4 (continued)\n" + tail + "\n")]
        assert "running paragraph" in written(pages)[2]["body"]

    def test_a_wrapped_panel_paragraph_still_joins_the_legend(self):
        """A panel paragraph whose first line is short is not a heading (question 5)."""
        caption = ("Fig. 4. Western blots of the treated cells. (b) Quantification of band "
                   "intensity in lysates from treated cells over time.")
        # "$\\alpha$" in the head keeps the old exact pass from matching.
        caption = caption.replace("treated cells.", "treated \u03b1 cells.", 1)
        content = ("Fig. 4. Western blots of the treated $\\alpha$ cells.\n\n(b) Quantification of band "
                   "intensity in lysates\nfrom treated cells over time.\n\nRunning text.\n")
        body = written([page(1, content, [figure("p1_fig1", caption)], method=MODEL)])[1]["body"]
        assert "Quantification" not in body
        assert "Running text." in body

    def test_a_record_ending_on_a_preposition_is_cut_short_before_a_capital(self):
        """"... hematopoiesis via" / "Dhrs3 expression": the record stopped
        mid-sentence though the next line opens with a capital (PMC10480477)."""
        caption = ("Fig. 4 | Retinoic acid signaling is suppressed in endocardial "
                   "hematopoiesis via")
        content = ("Running text ends here.\r\nFig. 4 | Retinoic acid signaling is suppressed "
                   "in endocardial hematopoiesis via\r\nDhrs3 expression. a Schematic "
                   "presentation of the networks.\r\n")
        pages = [page(1, "Previous page.\n", [figure("p1_fig1", caption)]), page(2, content)]
        body = written(pages)[2]["body"]
        assert "Schematic" not in body
        assert "Running text ends here." in body

    def test_a_caption_ending_with_a_capital_a_is_complete(self):
        """"... in Group A" ends a sentence; the running text after the
        legend stays (Sonnet's re-review of round 4b)."""
        caption = "Fig. 2 Survival of the treated mice in Group A"
        content = ("Fig. 2 Survival of the treated mice in Group A\r\nThe running text "
                   "continues after the legend.\r\n")
        pages = [page(1, "Previous page.\n", [figure("p1_fig1", caption)]), page(2, content)]
        assert "The running text continues after the legend." in written(pages)[2]["body"]
