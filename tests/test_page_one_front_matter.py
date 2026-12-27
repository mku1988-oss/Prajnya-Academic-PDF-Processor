"""Page 1's title block and abstract leave the body (`utils/front_matter.py`,
`utils/line_types.py`, contract 1.10, gate T-P1).

Every case is a page form seen in the 80 development papers
(`eval/page_one/SURVEY.md`): an "Introduction" heading (PLOS, eLife,
Frontiers), a PNAS keyword line, and Nature's abstract that runs straight
into the body, told apart only by its type.
"""
from types import SimpleNamespace

from src.processing.utils.front_matter import abstract_text
from src.processing.utils.line_types import page_line_types
from src.processing.utils.page_body import outside_body_spans, pages_with_body

ABSTRACT = ("We show that the protein forms a heptameric complex on the nuclear envelope, "
            "and that its loss blocks development in the light. The complex is needed for "
            "the expression of the secondary metabolism genes, and its scaffold holds three "
            "subcomplexes together during vegetative growth and early development. A real "
            "abstract is longer than the 300 letters the rule asks of one without a heading.")
BODY = ("Signalling pathways that regulate development are conserved from yeast to human, "
        "and many of them meet at the nuclear envelope, where scaffold proteins gather "
        "kinases and phosphatases into large assemblies.")


def page(number, lines, types=None):
    metadata = {} if types is None else {"line_types": types}
    return {"page_number": number, "content": "\n".join(lines) + "\n", "metadata": metadata}


def kinds(pages):
    """{page number: [(kind, text), ...]} for the abstract and front_matter spans."""
    by_number = {p["page_number"]: p["content"] for p in pages}
    return {number: [(s["kind"], by_number[number][s["start"]:s["end"]]) for s in spans
                     if s["kind"] in ("abstract", "front_matter")]
            for number, spans in outside_body_spans(pages).items()}


def written(pages):
    return pages_with_body(pages)


class TestWhereTheArticleStarts:
    def test_an_introduction_heading_stays_in_the_body(self):
        pages = [page(1, ["Title of the paper", "A. Author", "Abstract", ABSTRACT, "Introduction", BODY])]
        assert written(pages)[0]["body"] == "Introduction\n" + BODY + "\n"
        assert abstract_text(written(pages)) == ABSTRACT

    def test_a_numbered_heading_with_a_square(self):
        pages = [page(1, ["Title", "Abstract", ABSTRACT, "■ INTRODUCTION", BODY])]
        assert written(pages)[0]["body"].startswith("■ INTRODUCTION\n")

    def test_a_pnas_keyword_line(self):
        pages = [page(1, ["Title", "Edited by A. Editor; received May 1", ABSTRACT,
                          "turbulence | dynamical systems | machine learning", BODY])]
        assert written(pages)[0]["body"] == BODY + "\n"

    def test_a_keyword_line_never_takes_a_drop_capital_line(self):
        pages = [page(1, ["Title", ABSTRACT, "origin of life | chemomics | peptides",
                          "M$^{odern}$ $^{synthetic}$ chemistry takes a closed approach", BODY])]
        assert written(pages)[0]["body"].startswith("Modern synthetic chemistry")   # part B rejoins it

    def test_the_type_change_from_abstract_to_body(self):
        lines = ["Title", "Authors", ABSTRACT, BODY, BODY]
        pages = [page(1, lines, ["t1", "t2", "t3", "body", "body"])]
        assert written(pages)[0]["body"] == BODY + "\n" + BODY + "\n"
        assert abstract_text(written(pages)) == ABSTRACT

    def test_no_sign_marks_nothing(self):
        pages = [page(1, ["Title", "Authors", ABSTRACT, BODY])]
        assert kinds(pages) == {}
        assert written(pages)[0]["body"] == pages[0]["content"]
        assert abstract_text(written(pages)) is None

    def test_page_three_is_never_front_matter(self):
        pages = [page(1, ["Title"]), page(2, ["More"]), page(3, ["Abstract", ABSTRACT, "Introduction", BODY])]
        assert kinds(pages) == {}


class TestTheAbstract:
    def test_it_ends_at_keywords(self):
        pages = [page(1, ["Title", "Abstract", ABSTRACT, "Keywords: cells, nuclei", "Introduction", BODY])]
        found = kinds(pages)[1]
        assert ("abstract", ABSTRACT) in found
        assert ("front_matter", "Keywords: cells, nuclei") in found

    def test_it_ends_at_an_author_summary(self):
        pages = [page(1, ["Title", "Abstract", ABSTRACT, "Author summary", "A plain summary."]),
                 page(2, ["Introduction", BODY])]
        assert abstract_text(written(pages)) == ABSTRACT
        assert written(pages)[0]["body"] == ""

    def test_a_run_in_heading_is_removed_from_the_text(self):
        pages = [page(1, ["Title", "ABSTRACT: " + ABSTRACT, "■ INTRODUCTION", BODY])]
        assert abstract_text(written(pages)) == ABSTRACT

    def test_a_heading_at_the_end_of_an_affiliation_line(self):
        pages = [page(1, ["Title", "Pasadena, United States Abstract", ABSTRACT, "Introduction", BODY])]
        assert abstract_text(written(pages)) == ABSTRACT

    def test_without_a_heading_footnotes_are_not_the_abstract(self):
        footnote = "Author contributions: " + "A.B. designed research and wrote the paper; " * 12
        lines = ["Title", footnote, ABSTRACT, "cells | nuclei | development", BODY]
        pages = [page(1, lines, ["t1", "t5", "t3", "t4", "body"])]
        assert abstract_text(written(pages)) == ABSTRACT


class TestRoundTwo:
    """Round 2 of the gate (eval/page_one/GATE.md, R2a and R2b)."""

    def test_graphical_abstract_is_not_the_abstract_heading(self):
        # Cell Press: a summary page with "Graphical Abstract" and Highlights,
        # then the article's own title page with its SUMMARY.
        pages = [page(1, ["Article", "Title", "Graphical Abstract", "Highlights",
                          "d Inhibitors target the protein " * 12]),
                 page(2, ["Title", "Authors", "SUMMARY", ABSTRACT, "INTRODUCTION", BODY])]
        assert abstract_text(written(pages)) == ABSTRACT
        assert written(pages)[0]["body"] == ""

    def test_a_side_box_after_the_start_is_front_matter(self):
        # Frontiers: the box sits inside the first paragraph in reading order.
        lines = ["Title", "Abstract", ABSTRACT, "1 Introduction", BODY,
                 "OPEN ACCESS", "EDITED BY", "A. Editor,", "RECEIVED 10 June 2025", "after the box"]
        types = ["t1", "t2", "t3", "t7", "body", "t8", "t5", "t3", "t5", "body"]
        pages = [page(1, lines, types)]
        found = kinds(pages)[1]
        assert ("front_matter", "OPEN ACCESS\nEDITED BY\nA. Editor,\nRECEIVED 10 June 2025") in found
        assert written(pages)[0]["body"] == "1 Introduction\n" + BODY + "\nafter the box\n"

    def test_a_side_box_ends_at_the_next_section_heading(self):
        lines = ["Title", "Abstract", ABSTRACT, "1 Introduction", BODY,
                 "COPYRIGHT", "a licence line", "2 Methods", "method text"]
        types = ["t1", "t2", "t3", "t7", "body", "t5", "t3", "t7", "body"]
        body = written([page(1, lines, types)])[0]["body"]
        assert "a licence line" not in body
        assert "2 Methods\nmethod text" in body

    def test_a_marker_word_in_body_type_is_not_a_side_box(self):
        lines = ["Title", "Abstract", ABSTRACT, "Introduction", BODY, "Received samples were frozen."]
        types = ["t1", "t2", "t3", "t2", "body", "body"]
        assert "Received samples were frozen." in written([page(1, lines, types)])[0]["body"]


class TestDropCapital:
    """Part B (eval/page_one/GATE.md, "Part B, drop capitals")."""

    @staticmethod
    def first_line(opening, extra=""):
        pages = [page(1, ["Title", "Abstract", ABSTRACT, "Introduction", opening, BODY + extra])]
        return written(pages)[0]["body"].splitlines()[1]

    def test_the_rest_of_the_first_word(self):
        assert self.first_line("T$^{he}$ germline is the only cell lineage") == "The germline is the only cell lineage"

    def test_a_whole_line_of_superscripts(self):
        line = "M$^{odern}$ $^{synthetic}$ $^{chemistry}$ $^{takes}$"
        assert self.first_line(line) == "Modern synthetic chemistry takes"

    def test_a_superscript_ending_inside_a_word(self):
        line = "T$^{he}$ $^{response}$ $^{is}$ $^{in }$termittent, featuring smooth episodes"
        assert self.first_line(line) == "The response is intermittent, featuring smooth episodes"

    def test_a_lone_a_joins_only_a_word_the_document_uses(self):
        assert self.first_line("A$^{ll}$ $^{living}$ $^{cells}$", " all cells") == "All living cells"
        assert self.first_line("A$^{long-standing}$ $^{question}$") == "A long-standing question"

    def test_a_missing_capital_is_left_alone(self):
        line = "$^{n}$ $^{many}$ $^{plasma}$ $^{systems}$"
        assert self.first_line(line) == line

    def test_superscripts_elsewhere_are_untouched(self):
        pages = [page(1, ["Title", "Abstract", ABSTRACT, "Introduction",
                          "T$^{he}$ cells", "Smith$^{1}$ showed T$^{he}$ same"])]
        body = written(pages)[0]["body"]
        assert "The cells" in body and "Smith$^{1}$ showed T$^{he}$ same" in body

    def test_no_front_matter_no_rewrite(self):
        pages = [page(1, ["T$^{he}$ cells divide"])]
        assert written(pages)[0]["body"] == "T$^{he}$ cells divide\n"

    def test_content_and_spans_are_unchanged(self):
        pages = [page(1, ["Title", "Abstract", ABSTRACT, "Introduction", "T$^{he}$ cells"])]
        out = written(pages)[0]
        assert out["content"] == pages[0]["content"]
        assert "T$^{he}$ cells" in out["content"]


class TestReadingOrder:
    def test_body_text_placed_before_the_abstract_stays_body(self):
        lines = ["Title", BODY, BODY, "Abstract", ABSTRACT, "Introduction", BODY]
        pages = [page(1, lines, ["t1", "body", "body", "t2", "t3", "t2", "body"])]
        body = written(pages)[0]["body"]
        assert body.startswith(BODY + "\n" + BODY + "\n")
        assert ABSTRACT not in body


def char(text, font, height):
    return SimpleNamespace(text=text, font=font, rect=SimpleNamespace(height=height))


class FakeTypedPage:
    """A PDF page whose characters are given as (text, font, height) runs."""

    def __init__(self, runs):
        self._chars = [char(c, font, height) for text, font, height in runs for c in text if not c.isspace()]

    def characters(self):
        return self._chars


class TestLineTypes:
    def test_body_type_and_other_types(self):
        pdf = FakeTypedPage([("A Title", "Bold", 14.0), ("the abstract text here", "Sans", 10.0),
                             ("the body text here", "Serif", 9.0)])
        types = page_line_types("A Title\nthe abstract text here\nthe body text here\n", pdf, ("Serif", 9.0))
        assert types[2] == "body"
        assert types[0] != types[1] and "body" not in types[:2]

    def test_a_line_not_in_the_text_layer_is_unknown(self):
        pdf = FakeTypedPage([("the body text here", "Serif", 9.0)])
        assert page_line_types("something else entirely\n", pdf, ("Serif", 9.0)) == [""]

    def test_a_wobble_in_size_is_one_type(self):
        pdf = FakeTypedPage([("first abstract line", "Sans", 10.0), ("second abstract line", "Sans", 10.2)])
        types = page_line_types("first abstract line\nsecond abstract line\n", pdf, ("Serif", 9.0))
        assert types[0] == types[1] != "body"
