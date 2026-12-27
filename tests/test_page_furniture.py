"""Page furniture labelled in page text (`utils/page_furniture.py`, fix 1).

Every case is a line form seen in the benchmark pilots, the corpus or the
Springer book.
"""
from src.processing.utils.page_furniture import label_page_furniture

PROSE = ["The cells were grown in DMEM with ten per cent serum.",
         "Each sample was read twice by two observers.",
         "Counts were compared with a two-sided test.",
         "The results are shown below in the next section.",
         "No sample was excluded from the analysis.",
         "Means and standard deviations are given.",
         "The protocol was approved by the local committee."]


def page(number, top=(), bottom=(), prose=PROSE, newline="\r\n"):
    """A page whose prose differs from every other page's, as real pages do."""
    words = "alpha beta gamma delta epsilon zeta eta theta iota kappa lambda mu".split()
    tag = " ".join(words[int(d)] for d in str(number))       # no digits: prose does
    text = [f"{line[:-1]}, {tag} {words[i % 12]}." for i, line in enumerate(prose)]
    return {"page_number": number,
            "content": newline.join(list(top) + text + list(bottom)),
            "metadata": {}}


def labelled_text(pages):
    return {n: [s["text"] for s in spans] for n, spans in label_page_furniture(pages).items()}


class TestArticles:
    def test_frontiers_folio_and_author_line(self):
        pages = [page(n, bottom=[f"Frontiers in Genetics {n:02d} frontiersin.org",
                                 "Liang et al. 10.3389/fgene.2023.1219297"]) for n in range(2, 8)]
        found = labelled_text(pages)
        assert found[2] == ["Frontiers in Genetics 02 frontiersin.org",
                            "Liang et al. 10.3389/fgene.2023.1219297"]
        assert set(found) == set(range(2, 8))

    def test_cell_reports_folio_alternates_sides(self):
        """'1055' ends the line on odd pages, '1056 Cell Reports ...' starts it on even."""
        pages = []
        for n in range(2, 9):
            folio = 1053 + n
            line = (f"Cell Reports 22, 1054-1066, January 23, 2018 {folio}" if n % 2
                    else f"{folio} Cell Reports 22, 1054-1066, January 23, 2018")
            pages.append(page(n, bottom=[line]))
        assert all(len(spans) == 1 for spans in label_page_furniture(pages).values())
        assert len(label_page_furniture(pages)) == 7

    def test_a_line_on_few_pages_is_not_furniture(self):
        """PLOS '(TIF)' after two supporting-information items, eLife 'Appendix 3'."""
        pages = [page(n, bottom=["Journal of Things | 2020 | " + str(n)]) for n in range(1, 11)]
        pages[3] = page(4, bottom=["(TIF)"])
        pages[5] = page(6, bottom=["(TIF)"])
        for n in (7, 8, 9):
            pages[n - 1] = page(n, top=[f"Appendix {n - 4}"],
                                bottom=["Journal of Things | 2020 | " + str(n)])
        found = labelled_text(pages)
        assert all("(TIF)" not in lines for lines in found.values())
        assert all(not line.startswith("Appendix") for lines in found.values() for line in lines)

    def test_figure_labels_that_step_with_the_page_are_not_folios(self):
        """Frontiers 'FIGURE 1' on page 4 and 'FIGURE 6' on page 9."""
        pages = [page(4, top=["FIGURE 1"]), page(9, top=["FIGURE 6"])]
        assert label_page_furniture(pages) == {}

    def test_lines_in_the_middle_are_never_furniture(self):
        """The same line on every page, but deep inside the text."""
        pages = [page(n) for n in range(1, 6)]
        for p in pages:
            lines = p["content"].split("\r\n")
            p["content"] = "\r\n".join(lines[:6] + ["Repeated Line Text"] + lines * 2)
        assert all(span["text"] != "Repeated Line Text"
                   for spans in label_page_furniture(pages).values() for span in spans)

    def test_placeholders_are_not_page_text(self):
        placeholder = "[[FIGURE p4_fig1 | Figure 1. Growth | figures/x/p4_fig1.png]]"
        pages = [page(n, bottom=["<!-- figure crop (layout detection) -->", placeholder])
                 for n in range(1, 6)]
        assert label_page_furniture(pages) == {}


class TestBooks:
    def test_chapter_headers_are_dense_in_their_chapter(self):
        """Each chapter has its own running head; 'Abstract' opens every chapter."""
        pages = []
        for n in range(1, 61):
            chapter = (n - 1) // 20
            top = ["Abstract"] if (n - 1) % 20 == 0 else (
                [f"M. J. Author{chapter} et al."] if n % 2 else [f"{chapter + 2} Chapter {chapter} Title"])
            pages.append(page(n, top=top))
        found = labelled_text(pages)
        assert "M. J. Author0 et al." in found[3]
        assert "2 Chapter 0 Title" in found[4]
        assert all("Abstract" not in lines for lines in found.values())

    def test_bare_page_numbers_shift_between_chapters(self):
        """A book stitched from chapters: printed = page - 9, later page - 7."""
        pages = [page(n, top=[str(n - 9 if n < 30 else n - 7)]) for n in range(12, 50)]
        found = label_page_furniture(pages)
        assert len(found) == len(pages)
        assert found[20][0]["kind"] == "page_number" and found[20][0]["text"] == "11"

    def test_a_stray_number_is_not_a_page_number(self):
        pages = [page(n, top=[str(n - 9)]) for n in range(12, 30)]
        pages[5]["content"] += "\r\n3"            # page 17: a table cell's last line
        assert [span["text"] for span in label_page_furniture(pages)[17]] == ["8"]


class TestBookHeaderPairs:
    """Fix T-RH: a chapter's two running headers on facing pages, and headers
    the PDF glued to running text (Springer, "Tendon assembly 2021").

    The book has three 40-page chapters, so no header is frequent in the
    whole book: only the chapter rules can find them. Chapter 2 (pages
    41-80) is the one examined."""

    VERSO = "A. Author et al."
    RECTO = "3 Chapter Three Title: Paradigms"

    def headers(self, chapter):
        if chapter == 2:
            return self.VERSO, self.RECTO
        return f"B. Writer{chapter} et al.", f"{chapter} Chapter {chapter} Heading"

    def book(self, glued=(), method=None, top_of=None):
        """Each chapter: its verso header on pages 1, 5, 9, ... of the
        chapter, its recto header on 2, 6, 10, ...: each alone on about a
        quarter of the chapter (the other pages lost it), both on half."""
        pages = []
        for n in range(1, 121):
            verso, recto = self.headers((n - 1) // 40 + 1)
            top = (top_of or {}).get(n)
            if top is None:
                top = [verso] if n % 4 == 1 else [recto] if n % 4 == 2 else []
            pages.append(page(n, top=top))
            if method:
                pages[-1]["metadata"] = {"processing_method": method(n)}
        for n, line, where in glued:
            pages[n - 1] = page(n, **{where: [line]})
        return pages

    def test_facing_headers_count_together(self):
        found = labelled_text(self.book())
        assert found[45] == [self.VERSO] and found[46] == [self.RECTO]
        assert len(found) == 60

    def test_two_headers_on_the_same_side_are_not_a_pair(self):
        """Chapter 2's second line stands on the verso side too: no pair."""
        top_of = {n: ["Second line"] for n in range(43, 81, 4)}
        top_of.update({n: [] for n in range(42, 81, 4)})
        found = labelled_text(self.book(top_of=top_of))
        assert all(n not in found for n in range(41, 81))

    def test_model_read_pages_without_the_header_are_not_counted(self):
        """Chapter 2 keeps only its verso header, on a quarter of its pages:
        furniture when the pages without it were model-read, not when they
        were read from the text layer."""
        top_of = {n: [] for n in range(42, 81, 4)}
        text_layer = self.book(top_of=top_of, method=lambda n: "pymupdf")
        assert all(n not in label_page_furniture(text_layer) for n in range(41, 81))
        model_read = self.book(top_of=top_of, method=lambda n: (
            "pymupdf" if n % 4 == 1 or not 41 <= n <= 80 else "glm_fullpage"))
        found = labelled_text(model_read)
        assert found[45] == [self.VERSO] and len([n for n in found if 41 <= n <= 80]) == 10

    def test_header_glued_at_the_end_of_the_last_line(self):
        line = "the cells formed giant bladder diverticula and VUR lead-A. Author\xa0et al."
        pages = self.book(glued=[(53, line, "bottom")], method=lambda n: "pymupdf")
        span = label_page_furniture(pages)[53][0]
        content = pages[52]["content"]
        assert span["text"] == "A. Author\xa0et al."
        assert content[:span["start"]].endswith("VUR lead-")      # the hyphen stays
        assert content[span["end"]:] == ""

    def test_header_glued_with_a_space_before_it(self):
        line = "the increased deposition of abnor 3 Chapter Three Title: Paradigms"
        pages = self.book(glued=[(54, line, "bottom")])
        span = label_page_furniture(pages)[54][0]
        assert pages[53]["content"][:span["start"]].endswith("of abnor")
        assert span["text"] == self.RECTO

    def test_header_glued_at_the_start_of_the_first_line(self):
        line = "3 Chapter Three Title: Paradigms in the cells we grew the samples"
        pages = self.book(glued=[(58, line, "top")])
        span = label_page_furniture(pages)[58][0]
        assert span["text"] == self.RECTO
        assert pages[57]["content"][span["end"]:].startswith("in the cells")

    def test_a_glued_header_is_looked_for_on_its_own_side_only(self):
        """Page 56 is on the recto side; the verso header there is text."""
        line = "as shown in the paper by A. Author et al."
        assert 56 not in label_page_furniture(self.book(glued=[(56, line, "bottom")]))

    def test_a_glued_header_is_looked_for_in_its_chapter_only(self):
        """Page 101 (chapter 3, verso side) cites chapter 2's authors."""
        line = "as shown in the paper by A. Author et al."
        found = labelled_text(self.book(glued=[(101, line, "bottom")]))
        assert 101 not in found

    def test_article_header_glued_to_text_is_left_alone(self):
        """Articles are unchanged: the glued-header rule is for book chapters."""
        pages = [page(n, bottom=["Liang et al. 10.3389/fgene.2023.1219297"]) for n in range(2, 8)]
        pages[3] = page(5, bottom=["the angles Liang et al. 10.3389/fgene.2023.1219297"])
        found = labelled_text(pages)
        assert 5 not in found and len(found) == 5
