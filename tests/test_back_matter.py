"""Back matter leaves the body (`utils/back_matter.py`, contract 1.9, gate T-BM).

Every case is a page form seen in the 80 development papers
(`eval/back_matter/GATE.md`): Nature and eLife put the headings on their own
line, PNAS and Science Advances run them into the paragraph, PLOS prints a
"Funding:" box beside the article's start.
"""
from src.processing.utils.page_body import outside_body_spans, pages_with_body

BODY = "Cells divided twice as fast at 37 degrees than at 30 degrees."


def page(number, content):
    return {"page_number": number, "content": content, "metadata": {}}


def back_matter(pages):
    """{page number: [text of each back_matter span]}."""
    by_number = {p["page_number"]: p["content"] for p in pages}
    return {number: [by_number[number][s["start"]:s["end"]] for s in spans
                     if s["kind"] == "back_matter"]
            for number, spans in outside_body_spans(pages).items()
            if any(s["kind"] == "back_matter" for s in spans)}


def body_of(pages, number):
    return next(p for p in pages_with_body(pages) if p["page_number"] == number)["body"]


class TestWhereBackMatterStarts:
    def test_a_heading_on_its_own_line(self):
        pages = [page(1, "Title"), page(2, BODY + "\nAcknowledgements\nWe thank the lab.\n")]
        assert back_matter(pages) == {2: ["Acknowledgements\nWe thank the lab.\n"]}
        assert body_of(pages, 2) == BODY + "\n"

    def test_a_heading_run_into_its_paragraph(self):
        content = BODY + "\nACKNOWLEDGMENTS. We thank members of the lab.\nFunding: NIH grant 1.\n"
        pages = [page(1, "Title"), page(2, content)]
        assert body_of(pages, 2) == BODY + "\n"

    def test_a_heading_with_markdown(self):
        pages = [page(1, "Title"), page(2, BODY + "\n## **Data availability**\nAll data are public.")]
        assert body_of(pages, 2) == BODY + "\n"

    def test_page_one_starts_nothing(self):
        """eLife's page-1 box: 'Competing interest: See page 21'."""
        pages = [page(1, "Competing interest: See page 21\n" + BODY), page(2, BODY)]
        assert back_matter(pages) == {}

    def test_a_mention_is_not_a_heading(self):
        content = (BODY + "\nSupplementary Fig. S2B shows the same.\n"
                   "Funding acquisition: A. Author.\nacknowledge support from the lab.\n")
        assert back_matter([page(1, "Title"), page(2, content)]) == {}


class TestWhereBackMatterEnds:
    def test_at_a_body_heading_after_it(self):
        """Nature main papers print their Methods after the back matter."""
        content = "Online content\nAny methods are available online.\nMethods\nCells were grown."
        pages = [page(1, "Title"), page(2, BODY), page(3, content)]
        assert back_matter(pages) == {3: ["Online content\nAny methods are available online.\n"]}
        assert body_of(pages, 3) == "Methods\nCells were grown."

    def test_it_runs_on_over_the_next_page(self):
        pages = [page(1, "Title"), page(2, BODY + "\nAuthor contributions\nA.B. wrote it."),
                 page(3, "C.D. measured it.\nCompeting interests\nNone.")]
        assert back_matter(pages)[3] == ["C.D. measured it.\nCompeting interests\nNone."]

    def test_it_stops_where_a_reference_list_starts(self):
        content = ("Acknowledgements\nWe thank the lab.\nReferences\n"
                   "1. Lee AJ, Doi K. Cell growth. Nature. 2019;5:1-9.\n"
                   "2. Kim B. Cell death. Science. 2020;6:2-8.\n"
                   "3. Ono C. Cell size. Cell. 2021;7:3-7.\n")
        spans = outside_body_spans([page(1, "Title"), page(2, BODY), page(3, content)])[3]
        assert [s["kind"] for s in spans] == ["back_matter", "reference_list"]

    def test_a_box_before_the_articles_own_sections_is_not_back_matter(self):
        """PLOS prints 'Funding:' beside the start of the article on page 2.
        It is not back matter; from contract 1.10 it is front matter (T-P1)."""
        pages = [page(1, "Title"),
                 page(2, "Funding: This work was supported by the DFG.\nIntroduction\n" + BODY),
                 page(3, "Results\n" + BODY + "\nAcknowledgments\nWe thank the lab.")]
        assert back_matter(pages) == {3: ["Acknowledgments\nWe thank the lab."]}
        kinds = [s["kind"] for s in outside_body_spans(pages)[2]]
        assert kinds == ["front_matter"]
