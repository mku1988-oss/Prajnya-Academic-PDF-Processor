"""
Paragraph boundaries from the printed layout (`utils/line_layout.py`, contract
1.12, gates `eval/paragraph_boundaries/GATE.md` and `GATE_2.md`).

For biology researchers: each test draws a small page letter by letter, with
the first lines set in, the spaces and the headings a journal would print, and
checks where Prajnya puts the blank lines. No file, no model, no PDF.
"""
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
for folder in (REPO_ROOT, REPO_ROOT / "benchmark"):
    if str(folder) not in sys.path:
        sys.path.insert(0, str(folder))

from src.processing.pdf.base import PrintedChar, Rect               # noqa: E402
from src.processing.utils.line_layout import (FIELDS, annotate_line_layout,  # noqa: E402
                                              page_line_layout)
from src.processing.utils.page_body import pages_with_body          # noqa: E402

HEIGHT, LEADING, LETTER = 10.0, 12.0, 5.0
LEFT, WIDTH = 50.0, 60                     # a column 60 letters wide
BODY, BOLD, ITALIC = "Serif", "Sans-Bold", "Serif-Italic"


class DrawnPage:
    """A PDF page drawn from rows of (text, options)."""

    size = (612.0, 792.0)

    def __init__(self, rows):
        self._characters, self.lines, y = [], [], 100.0
        for row in rows:
            y += LEADING * row.get("gap", 1.0)
            self._draw(row, y)
            self.lines.append(row["text"])

    def _draw(self, row, y):
        x, font = LEFT + row.get("indent", 0.0) * HEIGHT, row.get("font", BODY)
        run_in = row.get("run_in", 0)
        space = False
        for index, letter in enumerate(row["text"]):
            if letter != " ":
                face = BOLD if index < run_in else font
                self._characters.append(PrintedChar(
                    letter, Rect(x, y - 8.0 * row.get("size", 1.0)
                                 - (0.3 if letter in row.get("taller", "") else 0.0),
                                 x + LETTER, y + 2.0 * row.get("size", 1.0)),
                    y, face, space_before=space))
            space = letter == " "
            x += LETTER

    def characters(self):
        return self._characters

    @property
    def content(self):
        return "\r\n".join(self.lines)


def full(seed, **options):
    """One full printed line; every seed gives other words."""
    words, n = [], seed * 7919 + 13
    while sum(len(w) + 1 for w in words) < WIDTH:
        n = (n * 1103515245 + 12345) % 2 ** 31
        words.append("".join(chr(97 + (n >> s) % 26) for s in (3, 7, 11, 15, 19)[:3 + n % 3]))
    return {"text": " ".join(words)[:WIDTH - 1 - int(2 * options.get("indent", 0))] + "x", **options}


def last(seed, length=20, **options):
    """The short last line of a paragraph."""
    line = full(seed, **options)
    return {**line, "text": line["text"][:length - 1] + "x"}


def capital(line):
    """The line opening with a capital letter: then only the layout can say
    whether its page goes on from the page before."""
    return {**line, "text": line["text"][:1].upper() + line["text"][1:]}


def as_one_line(page, first, count):
    """`count` printed lines as a model writes them: one line of text."""
    page.lines[first:first + count] = [" ".join(page.lines[first:first + count])]
    return page


def written(*drawn, method="pymupdf"):
    """The drawn pages after both steps: the facts, then `body`."""
    pages = [{"page_number": i, "content": page.content, "metadata": {"processing_method": method}}
             for i, page in enumerate(drawn, 1)]
    annotate_line_layout(pages, list(drawn))
    return pages_with_body(pages)


def broken_before(page):
    """The first words of every paragraph after the page's first."""
    return [piece.splitlines()[0] for piece in page["body"].split("\n\n")[1:]]


def indented_paragraphs(first=1, count=3, size=5):
    """`count` paragraphs of `size` lines, first lines set in by 1.2 heights."""
    rows = []
    for k in range(count):
        seed = first * 100 + k * 10
        rows += [full(seed, indent=1.2)] + [full(seed + i) for i in range(1, size - 1)]
        rows.append(last(seed + size - 1))
    return rows


class TestWhereParagraphsStart:
    def test_an_indent_starts_a_paragraph(self):
        rows = indented_paragraphs()
        page = written(DrawnPage(rows))[0]
        assert broken_before(page) == [rows[5]["text"], rows[10]["text"]]

    def test_an_indent_below_a_full_line_is_the_documents_usual_one(self):
        rows = indented_paragraphs(count=5)
        rows[14] = full(999)                       # the third paragraph ends at the margin
        page = written(DrawnPage(rows))[0]
        assert rows[15]["text"] in broken_before(page)

    def test_extra_space_starts_a_paragraph_where_nothing_is_set_in(self):
        rows = [full(i) for i in range(6)] + [last(7), full(8, gap=1.6)] + [full(i) for i in range(9, 15)]
        assert broken_before(written(DrawnPage(rows))[0]) == [rows[7]["text"]]

    def test_a_clearly_short_line_is_enough_where_nothing_is_set_in(self):
        rows = [full(i) for i in range(6)] + [last(7)] + [full(i) for i in range(8, 15)]
        assert broken_before(written(DrawnPage(rows))[0]) == [rows[7]["text"]]

    def test_a_ragged_margin_starts_nothing(self):
        rows = [full(i) if i % 2 else last(i, 56) for i in range(16)]
        assert broken_before(written(DrawnPage(rows))[0]) == []

    def test_a_full_stop_at_a_lines_end_starts_nothing(self):
        rows = [full(i) for i in range(14)]
        rows[6] = {"text": rows[6]["text"][:-1] + "."}
        assert broken_before(written(DrawnPage(rows))[0]) == []

    def test_a_line_cut_by_a_superscript_starts_nothing(self):
        """The text layer ends a content line at a raised digit; the rest of the
        printed line is then a content line of its own, far from the edge."""
        rows = indented_paragraphs()
        drawn = DrawnPage(rows)
        text = drawn.lines[6]
        cut = text.index(" ", 20)
        drawn.lines[6:7] = [text[:cut], text[cut + 1:]]
        assert broken_before(written(drawn)[0]) == [rows[5]["text"], rows[10]["text"]]

    def test_two_line_spacings_on_one_page_are_measured_apart(self):
        rows = ([full(i, font="Sans") for i in range(14)] +
                [full(20 + i, gap=1.35) for i in range(14)])
        assert len(broken_before(written(DrawnPage(rows))[0])) <= 1


class TestHeadings:
    def test_a_heading_and_the_text_below_it_stand_apart(self):
        rows = indented_paragraphs(count=2)
        rows += [{"text": "Results and discussion", "font": BOLD, "gap": 2.0}] + \
            [full(700 + i) for i in range(4)]
        page = written(DrawnPage(rows))[0]
        assert broken_before(page)[-2:] == ["Results and discussion", rows[-4]["text"]]

    def test_a_heading_over_two_lines_is_one_paragraph(self):
        rows = indented_paragraphs(count=2)
        rows += [{"text": "Effects of composition and of", "font": BOLD, "gap": 2.0},
                 {"text": "structure on function", "font": BOLD}] + [full(700 + i) for i in range(4)]
        page = written(DrawnPage(rows))[0]
        assert "Effects of composition and of\r\nstructure on function\r\n\n" in page["body"]

    def test_a_run_in_heading_stays_with_its_paragraph(self):
        rows = indented_paragraphs(count=2)
        rows += [full(700, gap=1.5, run_in=14)] + [full(700 + i) for i in range(1, 5)]
        assert broken_before(written(DrawnPage(rows))[0])[-1] == rows[10]["text"]

    def test_a_run_in_heading_that_almost_fills_its_line(self):
        """"... ubiquitylation. As": the last word is the paragraph's first; the
        next line goes on in mid-sentence (code review, PMC6901537 p6)."""
        rows = indented_paragraphs(count=2)
        rows += [full(700, gap=1.5, run_in=57)] + [full(700 + i) for i in range(1, 5)]
        assert broken_before(written(DrawnPage(rows))[0])[-1] == rows[10]["text"]

    def test_an_italic_word_at_a_lines_start_is_no_heading(self):
        rows = indented_paragraphs(count=3)
        rows[6] = last(601, 57)                    # ragged by a little
        rows[7] = {**rows[7], "run_in": 8}
        assert rows[7]["text"] not in broken_before(written(DrawnPage(rows))[0])

    def test_one_font_embedded_under_two_names_is_one_type(self):
        rows = [{**row, "font": "Serif10" if i % 2 else "Serif3"}
                for i, row in enumerate(indented_paragraphs())]
        assert broken_before(written(DrawnPage(rows))[0]) == [rows[5]["text"], rows[10]["text"]]


    def test_letters_of_slightly_other_heights_are_one_type(self):
        """Heights are rounded: a font's "g" can measure 10.3, its "a" 10.0."""
        rows = indented_paragraphs(count=4)
        rows += [{"text": "Growing large aggregates", "font": BOLD, "gap": 2.0, "taller": "g"}] + \
            [full(700 + i) for i in range(4)]
        assert broken_before(written(DrawnPage(rows))[0])[-2:] == \
            ["Growing large aggregates", rows[-4]["text"]]

    def test_a_title_and_its_first_subtitle_are_two_headings(self):
        """One font, 6% apart: two headings, not one over two lines."""
        rows = indented_paragraphs(count=2)
        rows += [{"text": "Materials and methods", "font": BOLD, "gap": 2.0, "size": 1.06},
                 {"text": "General considerations", "font": BOLD}] + [full(700 + i) for i in range(4)]
        assert broken_before(written(DrawnPage(rows))[0])[-3:-1] == \
            ["Materials and methods", "General considerations"]

    def test_a_heading_at_the_top_of_a_column(self):
        """The text's line above it is the other column's last one, full width."""
        left = [row for k in (1, 2, 3) for row in indented_paragraphs(k)]
        left += [full(90, indent=1.2), full(91)]
        right = [{"text": "Abbreviations", "font": BOLD}] + \
            [row for k in (4, 5, 6) for row in indented_paragraphs(k)]
        page = self.two_columns(left, right)
        assert "Abbreviations" in broken_before(written(page)[0])


    def test_a_note_in_the_margin_is_no_row_of_headings(self):
        """PLOS prints its funding note in a condensed font that measures 7.2 in
        one line and 7.4 in the next, its lines ragged: one note all the same."""
        rows = indented_paragraphs(count=4)
        note = [last(800 + i, 40 - i % 2 * 8, font="Condensed", size=0.74 if i % 2 else 0.72,
                     gap=2.0 if i == 0 else 1.0) for i in range(6)]
        broken = broken_before(written(DrawnPage(rows + note))[0])
        assert not {row["text"] for row in note[1:]} & set(broken)


    def two_columns(self, left, right):
        """One page: the rows of `left`, and those of `right` 330 points beside them."""
        page, beside = DrawnPage(left), DrawnPage(right)
        page._characters += [PrintedChar(ch.text, Rect(ch.rect.x0 + 330, ch.rect.y0, ch.rect.x1 + 330,
                                                       ch.rect.y1), ch.baseline, ch.font,
                                         space_before=ch.space_before) for ch in beside.characters()]
        page.lines += beside.lines
        page.size = (760.0, 792.0)
        return page

    def test_text_goes_on_after_a_margin_notes_last_line(self):
        """PMC11991728 p2: the note ends, and the next line of the text is the
        middle of a paragraph in the other column."""
        left = [row for k in (1, 2, 3) for row in indented_paragraphs(k)]
        left += [last(800 + i, 40, font="Condensed", size=0.75, gap=2.0 if i == 0 else 1.0)
                 for i in range(3)]
        right = [full(900), full(901), last(902)] + indented_paragraphs(4) + indented_paragraphs(5)
        page = written(self.two_columns(left, right))[0]
        assert right[0]["text"] not in broken_before(page)

    def test_a_heading_at_a_columns_foot_is_followed_by_a_start(self):
        left = [row for k in (1, 2, 3) for row in indented_paragraphs(k)]
        left += [{"text": "Results and discussion", "font": BOLD, "gap": 2.0}]
        right = [full(900), full(901), last(902)] + indented_paragraphs(4) + indented_paragraphs(5)
        page = written(self.two_columns(left, right))[0]
        assert right[0]["text"] in broken_before(page)

    def test_a_heading_after_the_other_columns_footnote(self):
        left = [row for k in (1, 2, 3) for row in indented_paragraphs(k)]
        left += [last(800, 40, font="Condensed", size=0.75, gap=2.0)]
        right = [{"text": "Conclusion", "font": BOLD}] + \
            [row for k in (4, 5, 6) for row in indented_paragraphs(k)]
        assert "Conclusion" in broken_before(written(self.two_columns(left, right))[0])

    def test_small_print_at_the_top_of_a_column_is_no_heading(self):
        left = [row for k in (1, 2, 3) for row in indented_paragraphs(k)] + [full(90, indent=1.2)]
        right = [last(800, 40, font="Condensed", size=0.75)] + \
            [row for k in (4, 5, 6) for row in indented_paragraphs(k)]
        assert right[0]["text"] not in broken_before(written(self.two_columns(left, right))[0])


class TestListsAndEquations:
    def test_each_item_is_a_start_and_its_hanging_line_is_not(self):
        rows = indented_paragraphs(count=3)
        for k in range(1, 4):
            rows += [{**full(800 + k), "text": f"{k}. " + full(800 + k)["text"][:56]},
                     last(810 + k, 25, indent=1.6)]
        assert broken_before(written(DrawnPage(rows))[0])[-3:] == [rows[i]["text"] for i in (15, 17, 19)]

    def test_an_item_in_brackets_with_a_small_letter(self):
        """Not a citation: only at a page's very top can it be one."""
        items = [{**last(300 + n, 55), "text": f"({n}) the" + last(300 + n, 55)["text"][7:]}
                 for n in (1, 2)]
        rows = indented_paragraphs(count=4) + items
        assert items[1]["text"] in broken_before(written(DrawnPage(rows))[0])

    def test_flush_text_after_a_displayed_equation_continues(self):
        rows = indented_paragraphs(count=3)
        rows += [full(900, indent=1.2), full(901), {"text": "a = bq + cr", "indent": 12.0, "gap": 1.7},
                 full(902, gap=1.7), full(903)]
        assert rows[-2]["text"] not in broken_before(written(DrawnPage(rows))[0])


class TestOutput:
    def test_only_line_breaks_are_added_and_offsets_index_content(self):
        rows = indented_paragraphs()
        page = written(DrawnPage(rows))[0]
        assert page["body"].replace("\r\n\n", "\r\n") == page["content"]
        starts = page["metadata"]["paragraph_starts"]
        assert [page["content"][s:].split("\r\n")[0] for s in starts][-2:] == [
            rows[5]["text"], rows[10]["text"]]

    def test_blanks_before_a_start_stay_below_the_empty_line(self):
        """Splitting on two line breaks must work (code review, PMC12107169)."""
        rows = indented_paragraphs()
        drawn = DrawnPage(rows)
        drawn.lines[5] = "  " + drawn.lines[5]
        page = written(drawn)[0]
        assert "\r\n\n  " + rows[5]["text"] in page["body"]
        assert len(page["body"].split("\n\n")) == 3

    def test_writing_twice_gives_the_same_body(self):
        once = written(DrawnPage(indented_paragraphs()))
        assert pages_with_body(once) == once

    def test_a_document_without_the_facts_keeps_its_body(self):
        page = pages_with_body([{"page_number": 1, "content": "One line\r\nAnother line",
                                 "metadata": {"processing_method": "pymupdf"}}])[0]
        assert page["body"] == page["content"]
        assert page["metadata"]["paragraph_starts"] is None
        assert page["metadata"]["starts_mid_paragraph"] is None

    def test_a_model_read_page_keeps_its_body(self):
        page = written(DrawnPage(indented_paragraphs()), method="glm_fullpage")[0]
        assert page["body"] == page["content"]
        assert page["metadata"]["paragraph_starts"] is None

    def test_facts_that_do_not_fit_the_text_are_ignored(self):
        page = pages_with_body([{"page_number": 1, "content": "One line\r\nAnother line", "metadata": {
            "processing_method": "pymupdf", "line_layout": ["1|2", 7, None, "x"]}}])[0]
        assert page["body"] == page["content"]

    def test_a_font_name_with_the_separator_in_it(self):
        rows = [{**row, "font": "Odd|Name"} if i == 10 else row
                for i, row in enumerate(indented_paragraphs())]
        page = written(DrawnPage(rows))[0]
        assert all(len(entry.split("|")) == len(FIELDS) for entry in page["metadata"]["line_layout"])

    def test_a_line_not_in_the_pdf_has_no_facts(self):
        drawn = DrawnPage(indented_paragraphs())
        facts = page_line_layout("nothing like this is printed here\r\n" + drawn.lines[1], drawn,
                                 (BODY, HEIGHT))
        assert facts[0] == "" and len(facts[1].split("|")) == len(FIELDS)


class TestHowAPageOpens:
    def test_flush_text_continues_and_an_indent_starts(self):
        first = DrawnPage(indented_paragraphs(1) + [full(50, indent=1.2), full(51)])
        second = DrawnPage([capital(full(52)), last(53)] + indented_paragraphs(2))
        rows = indented_paragraphs(3)
        third = DrawnPage([capital(rows[0])] + rows[1:])
        flags = [p["metadata"]["starts_mid_paragraph"] for p in written(first, second, third)]
        assert flags == [False, True, False]

    def test_a_heading_starts(self):
        second = DrawnPage([{"text": "Materials and methods", "font": BOLD}] + indented_paragraphs(2))
        assert written(DrawnPage(indented_paragraphs(1)),
                       second)[1]["metadata"]["starts_mid_paragraph"] is False

    def test_small_print_at_the_foot_of_the_page_before_is_no_heading(self):
        first = DrawnPage(indented_paragraphs(1) + [full(50, indent=1.2), full(51)])
        foot = DrawnPage([{"text": "Department of Biology, Some University", "gap": 3.0}])
        for ch in foot.characters():
            first._characters.append(PrintedChar(
                ch.text, Rect(ch.rect.x0, 600.0, ch.rect.x1, 606.0), 605.0, "Tiny",
                space_before=ch.space_before))
        first.lines += foot.lines
        second = DrawnPage([capital(full(52)), last(53)] + indented_paragraphs(2))
        assert written(first, second)[1]["metadata"]["starts_mid_paragraph"] is True

    def test_a_small_letter_continues_whatever_the_layout_says(self):
        first = DrawnPage(indented_paragraphs(1) + [full(50, indent=1.2), full(51)])
        second = DrawnPage([full(52, indent=1.2), last(53)] + indented_paragraphs(2))
        assert written(first, second)[1]["metadata"]["starts_mid_paragraph"] is True

    def test_a_list_item_that_opens_with_a_small_letter_starts(self):
        second = DrawnPage([{"text": "a) the first of the items"}] + indented_paragraphs(2))
        assert written(DrawnPage(indented_paragraphs(1)),
                       second)[1]["metadata"]["starts_mid_paragraph"] is False

    def test_a_citation_in_brackets_is_no_list_mark(self):
        first = DrawnPage(indented_paragraphs(1) + [full(50, indent=1.2), full(51)])
        second = DrawnPage([{**full(52), "text": "(21) compared" + full(52)["text"][13:]}, last(53)]
                           + indented_paragraphs(2))
        assert written(first, second)[1]["metadata"]["starts_mid_paragraph"] is True

    @pytest.mark.parametrize("indent, continues", [(1.2, False), (0.0, True)])
    def test_a_wide_margin_with_notes_in_it(self, indent, continues):
        """The column's edge is the notes' edge, 15 heights to the left: the
        line below shows whether the first line is set in."""
        first = DrawnPage(indented_paragraphs(1) + [full(50, indent=1.2), full(51)])
        second = DrawnPage([capital(full(52, indent=15 + indent)), full(53, indent=15),
                            full(54, indent=15)] +
                           [full(70 + i) for i in range(4)])
        pages = written(first, second)
        assert float(pages[1]["metadata"]["line_layout"][0].split("|")[1]) > 4     # the wrong edge
        assert pages[1]["metadata"]["starts_mid_paragraph"] is continues

    def test_a_paragraph_that_opens_in_bold_is_no_heading(self):
        """A model-read page: one line is a whole paragraph (a legend left in
        the text), and only its first letters are looked up."""
        rows = [{**full(60 + i), "font": BOLD if i == 0 else BODY} for i in range(4)]
        first = as_one_line(DrawnPage(indented_paragraphs(1) + rows), 15, 4)
        first.lines[-1] = first.lines[-1][:100] + "#" + first.lines[-1][100:].replace("x", "y")
        second = DrawnPage([capital(full(52)), last(53)] + indented_paragraphs(2))
        assert written(first, second)[1]["metadata"]["starts_mid_paragraph"] is True

    def test_a_beginning_the_model_writes_in_greek(self):
        """The PDF stores "b" for a Greek beta; 12 letters before it are enough."""
        drawn = DrawnPage([capital(full(52, indent=1.2)), last(53)] + indented_paragraphs(2))
        line = drawn.lines[0]
        content = line[:20] + "β" + line[21:]
        asked = [page_line_layout(content, drawn, (BODY, HEIGHT), written_by_model=by_model)[0]
                 for by_model in (True, False)]
        assert asked[0].startswith("1|1.2|") and asked[1] == ""

    def test_a_model_read_page_is_looked_up_that_way(self):
        """The same line through the whole first step, by the page's method."""
        drawn = DrawnPage([capital(full(52, indent=1.2)), last(53)] + indented_paragraphs(2))
        drawn.lines[0] = drawn.lines[0][:20] + "β" + drawn.lines[0][21:]
        by_model, from_pdf = (written(drawn, method=how)[0]["metadata"]["line_layout"][0]
                              for how in ("glm_fullpage", "pymupdf"))
        assert by_model and not from_pdf

    def test_a_beginning_that_stands_twice_is_not_looked_up(self):
        rows = [{"text": "Samples were taken from the first group"},
                {"text": "Samples were taken from the other group"}]
        asked = page_line_layout("Samples were taken β", DrawnPage(rows), (BODY, HEIGHT),
                                 written_by_model=True)
        assert asked == [""]

    def test_a_run_in_heading_at_a_pages_top_starts(self):
        first = DrawnPage(indented_paragraphs(1) + [full(50, indent=1.2), full(51)])
        second = DrawnPage([capital(full(52, run_in=14)), full(53), last(54)] + indented_paragraphs(2))
        assert written(first, second)[1]["metadata"]["starts_mid_paragraph"] is False

    @pytest.mark.parametrize("above", ["https://doi.org/10.1371/journal.g003", "viii",
                                       "(legend continued on next page)"])
    def test_a_pages_own_print_above_the_text_is_skipped(self, above):
        rows = indented_paragraphs(2)
        second = DrawnPage([{"text": above}, capital(rows[0])] + rows[1:])
        assert written(DrawnPage(indented_paragraphs(1)),
                       second)[1]["metadata"]["starts_mid_paragraph"] is False

    def test_one_line_far_from_the_edge_claims_no_indent(self):
        """Nothing stands below it, so nothing shows that it is set in."""
        first = DrawnPage(indented_paragraphs(1) + [full(50, indent=1.2), full(51)])
        second = DrawnPage([capital(last(52, indent=15))] + [full(70 + i) for i in range(4)])
        pages = written(first, second)
        assert pages[1]["metadata"]["line_layout"][0].split("|")[9] in ("", "15.0")
        assert pages[1]["metadata"]["starts_mid_paragraph"] is True

    def test_the_usual_indent_is_read_from_model_read_pages_too(self):
        """No text-layer page shows an indent here; the model-read one does."""
        first = DrawnPage([full(i) for i in range(6)] + [last(7, 30)])
        middle = DrawnPage(indented_paragraphs(1, count=5) + [last(99)])
        second = DrawnPage([capital(full(52)), last(53)] + [full(60 + i) for i in range(4)])
        pages = [{"page_number": i, "content": page.content, "metadata": {"processing_method": how}}
                 for i, (page, how) in enumerate([(first, "pymupdf"), (middle, "glm_fullpage"),
                                                  (second, "pymupdf")], 1)]
        annotate_line_layout(pages, [first, middle, second])
        assert pages_with_body(pages)[2]["metadata"]["starts_mid_paragraph"] is True

    def test_a_model_read_page_that_opens_with_a_heading(self):
        pages = [{"page_number": 1, "content": "Some text here", "metadata": {"line_layout": [""]}},
                 {"page_number": 2, "content": "## Results", "metadata": {}}]
        assert pages_with_body(pages)[1]["metadata"]["starts_mid_paragraph"] is False

    def test_a_stamp_and_a_web_address_above_the_text_are_skipped(self):
        first = DrawnPage(indented_paragraphs(1) + [full(50, indent=1.2), full(51)])
        second = DrawnPage([{"text": "www.journal.org/reports", "indent": -4.0},
                            capital(full(52, gap=3.0)),
                            last(53)] + indented_paragraphs(2))
        second.lines.insert(0, "Vol:.(1234567890)")
        page = written(first, second)[1]
        assert page["metadata"]["starts_mid_paragraph"] is True
        assert page["content"].index("www") not in page["metadata"]["paragraph_starts"]

    def test_a_page_whose_text_all_leaves_the_body_is_unknown(self):
        pages = written(DrawnPage(indented_paragraphs(1)), DrawnPage([{"text": "[[TABLE 1: p2]]"}]))
        assert pages[1]["metadata"]["starts_mid_paragraph"] is None


class TestTheBenchmarksOffsets:
    """Amendment A21: an offset into `content` keeps its place in `body`."""

    def test_every_word_is_found_where_the_adapter_says(self):
        pytest.importorskip("rapidfuzz")
        from adapters import prajnya
        page = written(DrawnPage(indented_paragraphs(count=4)))[0]
        for word in (w for w in page["content"].split() if len(w) >= 4):
            at = page["content"].index(word)
            assert page["body"][prajnya.body_offset(page, at):].startswith(word)

    def test_with_a_left_out_line_and_a_rejoined_drop_capital(self):
        pytest.importorskip("rapidfuzz")
        from adapters import prajnya
        content = "Head\r\nT$^{he}$ germline is old\r\nNew words here\r\nLast words there"
        page = {"page_number": 1, "content": content,
                "body": "The germline is old\r\n\nNew words here\r\n\nLast words there",
                "metadata": {"furniture": [{"start": 0, "end": 4}], "outside_body": [],
                             "paragraph_starts": [6, content.index("New"), content.index("Last")]}}
        for word in ("germline", "New", "here", "Last", "there"):
            assert page["body"][prajnya.body_offset(page, content.index(word)):].startswith(word)
