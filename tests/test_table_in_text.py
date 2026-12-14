"""
Tests for `utils/table_in_text.py`: a table's grid replaces the full-page
read's own copy of the table in the page text (eval/table_in_text/GATE.md).
"""

from src.processing.strategies.research_article.tables import TableAsset
from src.processing.utils.table_in_text import (
    GRID_MARKER, TableForText, place_table_grids,
)

GRID = ("<table><tr><td>Learning activity</td><td>Ects</td><td>Sector</td></tr>"
        "<tr><td>Data Analysis and Statistics</td><td>6</td><td>SECS-S/03</td></tr>"
        "<tr><td>HR Information Systems</td><td>9</td><td>INF/01</td></tr>"
        "<tr><td>Organizational Behaviour</td><td>9</td><td>M-PSI/06</td></tr></table>")

#: What the PDF prints inside the table's reading box.
BOX_TEXT = ("Learning activity Ects Sector "
            "Data Analysis and Statistics 6 SECS-S/03 "
            "HR Information Systems 9 INF/01 "
            "Organizational Behaviour 9 M-PSI/06")

PROSE_BEFORE = ("The programme admits students who hold a first degree in "
                "economics, law or the social sciences.")
CAPTION = "Table 1. Core courses of the first year."
PROSE_AFTER = "Students choose their electives in the second year."


def _table(box_text: str = BOX_TEXT, table_id: str = "p2_tab1") -> TableForText:
    return TableForText(table_id=table_id, grid=GRID, box_text=box_text)


def _marker(table_id: str = "p2_tab1") -> str:
    return GRID_MARKER.format(table_id=table_id)


def test_plain_line_copy_is_replaced_in_place():
    page = "\n".join([
        PROSE_BEFORE, "", CAPTION,
        "Learning activity Ects Sector",
        "Data Analysis and Statistics 6 SECS-S/03",
        "HR Information Systems 9 INF/01",
        "Organizational Behaviour 9 M-PSI/06",
        "", PROSE_AFTER,
    ])
    text, records = place_table_grids(page, [_table()])

    assert "Statistics 6 SECS-S/03" not in text         # the copy is gone
    assert text.count(GRID) == 1
    assert text.index(CAPTION) < text.index(GRID) < text.index(PROSE_AFTER)
    assert PROSE_BEFORE in text and CAPTION in text and PROSE_AFTER in text
    assert records == [{"table_id": "p2_tab1", "placed": "lines",
                        "lines_replaced": 4, "lines_kept": 0}]


def test_markdown_copy_is_replaced():
    page = "\n".join([
        PROSE_BEFORE, "",
        "| Learning activity | Ects | Sector |",
        "|---|---|---|",
        "| Data Analysis and Statistics | 6 | SECS-S/03 |",
        "| HR Information Systems | 9 | INF/01 |",
        "", PROSE_AFTER,
    ])
    text, records = place_table_grids(page, [_table()])

    assert "|---|" not in text and "| 6 |" not in text
    assert "| HR Information Systems" not in text
    assert text.index(PROSE_BEFORE) < text.index(_marker()) < text.index(PROSE_AFTER)
    assert records[0]["placed"] == "markdown"
    assert records[0]["lines_replaced"] == 3            # the |---| row holds no words


def test_prose_with_a_few_table_words_is_kept():
    # Shares "data", "analysis", "and", "statistics" with the table but is
    # mostly other words: it is running text and must stay.
    prose = ("Data analysis and statistics were done in R, following the "
             "protocol described in the methods section of this report.")
    page = "\n".join([prose, "Learning activity Ects Sector",
                      "Data Analysis and Statistics 6 SECS-S/03",
                      "HR Information Systems 9 INF/01",
                      "Organizational Behaviour 9 M-PSI/06"])
    text, _ = place_table_grids(page, [_table()])

    assert prose in text
    assert "9 INF/01" not in text


def test_scan_without_text_layer_gets_the_grid_appended():
    page = "\n".join([PROSE_BEFORE, "Data Analysis and Statistics 6 SECS-S/03"])
    text, records = place_table_grids(page, [_table(box_text="")])

    assert text.startswith(page)                         # nothing removed
    assert text.endswith(_marker() + "\n" + GRID)
    assert records[0]["placed"] == "appended"


def test_too_little_of_the_table_is_not_a_copy():
    # One table line alone is not the table: the grid is appended instead.
    page = "\n".join([PROSE_BEFORE, "HR Information Systems 9 INF/01", PROSE_AFTER])
    text, records = place_table_grids(page, [_table()])

    assert "HR Information Systems 9 INF/01" in text
    assert records[0]["placed"] == "appended"


def test_two_tables_never_claim_the_same_lines():
    page = "\n".join(["Learning activity Ects Sector",
                      "Data Analysis and Statistics 6 SECS-S/03",
                      "HR Information Systems 9 INF/01",
                      "Organizational Behaviour 9 M-PSI/06"])
    text, records = place_table_grids(
        page, [_table(), _table(table_id="p2_tab2")])

    assert [r["placed"] for r in records] == ["lines", "appended"]
    assert text.count(GRID) == 2


def test_no_tables_leaves_the_text_unchanged():
    assert place_table_grids("some text", []) == ("some text", [])


def test_repair_path_table_is_not_placed_again():
    asset = TableAsset(table_id="p4_tab1", image_path="x.png", caption="", page=4,
                       bbox=(0, 0, 10, 10), grid=GRID, box_text=BOX_TEXT,
                       grid_in_text=True)
    assert asset.for_text() is None


def test_internal_fields_never_reach_the_output():
    asset = TableAsset(table_id="p4_tab1", image_path="x.png", caption="", page=4,
                       bbox=(0, 0, 10, 10), grid=GRID, box_text=BOX_TEXT)
    record = asset.to_dict()
    assert "box_text" not in record and "grid_in_text" not in record
    assert asset.for_text() == TableForText("p4_tab1", GRID, BOX_TEXT)


def test_a_line_the_grid_lacks_stays_in_place():
    # Amendment 1: prose inside the table box that the crop read left out
    # (here a note between the rows) must not be deleted with the copy.
    note = "Students choose two courses from the list"
    box = BOX_TEXT + " " + note
    page = "\n".join([
        PROSE_BEFORE, "",
        "Learning activity Ects Sector",
        "Data Analysis and Statistics 6 SECS-S/03",
        note,
        "HR Information Systems 9 INF/01",
        "Organizational Behaviour 9 M-PSI/06",
        "", PROSE_AFTER,
    ])
    text, records = place_table_grids(page, [_table(box_text=box)])

    assert note in text and "INF/01</td>" in text and "9 INF/01" not in text
    assert text.index(GRID) < text.index(note) < text.index(PROSE_AFTER)
    assert records[0]["lines_replaced"] == 4 and records[0]["lines_kept"] == 1


def test_grid_with_glued_commas_still_covers_the_copy():
    grid = "<table><tr><td>CHEM 200,CHEM 201,CHEM 210</td><td>(3)+4</td></tr></table>"
    box = "CHEM 200, CHEM 201, CHEM 210 (3)+4"
    page = "\n".join([PROSE_BEFORE, "| CHEM 200, CHEM 201, CHEM 210 | (3)+4 |",
                      "|---|---|", PROSE_AFTER])
    table = TableForText(table_id="p2_tab1", grid=grid, box_text=box)
    text, records = place_table_grids(page, [table])

    assert "| CHEM" not in text and "|---|" not in text
    assert records[0]["placed"] == "markdown"


# --- round 2 (eval/table_in_text/GATE_R2.md) --------------------------------

ROWS = ["Learning activity Ects Sector",
        "Data Analysis and Statistics 6 SECS-S/03",
        "HR Information Systems 9 INF/01",
        "Organizational Behaviour 9 M-PSI/06"]

#: A line the full-page read misread: too few of its words are the box's.
MISREAD = "Dta Anlysis an Statstics 6 SECS-S/O3"


def test_one_misread_line_does_not_cut_the_copy():
    page = "\n".join([PROSE_BEFORE, ROWS[0], ROWS[1], MISREAD, ROWS[2], ROWS[3], PROSE_AFTER])
    text, records = place_table_grids(page, [_table()])

    assert "9 M-PSI/06" not in text and "9 INF/01" not in text   # whole copy replaced
    assert MISREAD in text                                          # the grid lacks it: kept
    assert records[0]["placed"] == "lines"


def test_three_misread_lines_end_the_copy():
    page = "\n".join([ROWS[0], ROWS[1], ROWS[2], MISREAD, MISREAD + " x", MISREAD + " y",
                      ROWS[3]])
    text, _ = place_table_grids(page, [_table()])

    assert "Organizational Behaviour 9 M-PSI/06" in text            # past the gap: left


def test_prose_caught_in_a_gap_is_kept():
    page = "\n".join([ROWS[0], ROWS[1], PROSE_BEFORE, ROWS[2], ROWS[3]])
    text, _ = place_table_grids(page, [_table()])

    assert PROSE_BEFORE in text
    assert "9 INF/01" not in text and "9 M-PSI/06" not in text


def test_markdown_blocks_joined_across_a_section_row():
    box = BOX_TEXT + " Electives"
    page = "\n".join([
        PROSE_BEFORE, "",
        "| Learning activity | Ects | Sector |",
        "|---|---|---|",
        "| Data Analysis and Statistics | 6 | SECS-S/03 |",
        "Electives",
        "| HR Information Systems | 9 | INF/01 |",
        "| Organizational Behaviour | 9 | M-PSI/06 |",
        "", PROSE_AFTER,
    ])
    text, records = place_table_grids(page, [_table(box_text=box)])

    assert "| HR Information Systems" not in text and "| Data Analysis" not in text
    assert "Electives" in text                     # the grid lacks the section row: kept
    assert records[0]["placed"] == "markdown"


def test_markdown_rows_without_a_leading_pipe_are_rows():
    # GATE_R2.md, Amendment 1: after a section row the pipe at the start goes.
    box = BOX_TEXT + " Electives"
    page = "\n".join([
        "| Learning activity | Ects | Sector |",
        "| :--- | :--- | :--- |",
        "| Data Analysis and Statistics | 6 | SECS-S/03 |",
        "", "Electives", "",
        "HR Information Systems | 9 | INF/01 |",
        "Organizational Behaviour | 9 | M-PSI/06",
        "", PROSE_AFTER,
    ])
    text, _ = place_table_grids(page, [_table(box_text=box)])

    assert "HR Information Systems | 9" not in text
    assert "Organizational Behaviour | 9" not in text
    assert PROSE_AFTER in text


def test_a_single_markdown_row_is_not_a_copy():
    page = "\n".join([PROSE_BEFORE, "| HR Information Systems | 9 | INF/01 |", PROSE_AFTER])
    _, records = place_table_grids(page, [_table()])
    assert records[0]["placed"] != "markdown"


# --- round 3 (eval/table_in_text/GATE_R3.md) --------------------------------

def _grid(*rows):
    return "<table>" + "".join(
        "<tr>" + "".join(f"<td>{cell}</td>" for cell in row) + "</tr>" for row in rows) + "</table>"


def test_one_table_split_over_three_boxes():
    # The layout model cut one table into three boxes; the middle one holds
    # half rows only. All three copies' rows go, each grid where its rows were.
    rows = [f"Antibody Anti-Gene{n} (mouse) DSHB cat #{n}A{n}" for n in range(1, 10)]
    page = "\n".join([PROSE_BEFORE] + rows + [PROSE_AFTER])
    tables = [
        TableForText("p20_tab1", _grid(*[r.split(" DSHB ") for r in rows[0:4]]), " ".join(rows[0:4])),
        TableForText("p20_tab2", _grid(*[r.split(" DSHB ") for r in rows[4:6]]), "cat #5A5 " + rows[5]),
        TableForText("p20_tab3", _grid(*[r.split(" DSHB ") for r in rows[6:9]]), " ".join(rows[6:9])),
    ]
    text, records = place_table_grids(page, tables)

    assert not any(row in text for row in rows)
    assert [r["placed"] for r in records] == ["lines", "lines", "lines"]
    assert text.index("p20_tab1") < text.index("p20_tab2") < text.index("p20_tab3")


def test_accents_stored_apart_in_the_pdf_still_match():
    box = ("Funder Grant reference number Author Asociacio\u00b4 n Espan\u02dc ola Contra el "
           "Ca\u00b4ncer AIO2014 Gwenvael Le Dre\u00b4 au Consejo Nacional de Ciencia y "
           "Tecnologi\u00b4a Rene\u00b4 Escalona")
    page = "\n".join([PROSE_BEFORE, "Funder Grant reference number Author",
                      "Asociación Española Contra el Cáncer AIO2014 Gwenvael Le Dréau",
                      "Consejo Nacional de Ciencia y Tecnología René Escalona", PROSE_AFTER])
    grid = _grid(["Funder", "Grant reference number", "Author"],
                 ["Asociación Española Contra el Cáncer", "AIO2014", "Gwenvael Le Dréau"],
                 ["Consejo Nacional de Ciencia y Tecnología", "", "René Escalona"])
    text, records = place_table_grids(page, [TableForText("p25_tab1", grid, box)])

    assert "AIO2014 Gwenvael" not in text and records[0]["placed"] == "lines"


def test_a_copy_written_twice_is_removed_twice():
    block = ["| Learning activity | Ects | Sector |", "|---|---|---|",
             "| Data Analysis and Statistics | 6 | SECS-S/03 |",
             "| HR Information Systems | 9 | INF/01 |"]
    page = "\n".join([PROSE_BEFORE, "", *block, "", "Electives heading in prose here today", "",
                      *block, "", PROSE_AFTER])
    text, _ = place_table_grids(page, [_table()])

    assert "| HR Information Systems" not in text
    assert text.count(GRID) == 1


def test_last_row_outside_the_box_goes_with_the_copy():
    box = " ".join(ROWS[:3])                        # the box cut off the last row
    page = "\n".join([PROSE_BEFORE, *ROWS, "", PROSE_AFTER])
    text, _ = place_table_grids(page, [_table(box_text=box)])

    assert "Organizational Behaviour 9 M-PSI/06" not in text
    assert PROSE_AFTER in text


def test_an_article_heading_next_to_the_copy_is_kept():
    # "Learning" and "activity" are grid words, but the heading as a whole
    # is not inside the grid: the strict edge-row test leaves it.
    heading = "Learning outcomes and activity"
    page = "\n".join([*ROWS, heading, PROSE_AFTER])
    text, _ = place_table_grids(page, [_table()])

    assert heading in text


# --- T-C amendment 2: HTML and LaTeX copies (eval/table_on_full_reads/GATE.md) --

HTML_COPY = ("<table><thead><tr><th>Learning activity</th><th>Ects</th><th>Sector</th></tr>"
             "</thead><tbody><tr><td>Data Analysis and Statistics</td><td>6</td>"
             "<td>SECS-S/03</td></tr><tr><td>HR Information Systems</td><td>9</td>"
             "<td>INF/01</td></tr><tr><td>Organizational Behaviour</td><td>9</td>"
             "<td>M-PSI/06</td></tr></tbody></table>")

#: A crop-read grid of a small probability table, with LaTeX in its cells.
LATEX_GRID = ("<table><tr><td></td><td>$\\omega_{1}$</td><td>$\\omega_{2}$</td></tr>"
              "<tr><td>P</td><td>0.2</td><td>0.8</td></tr>"
              "<tr><td>$\\Delta R^{1}$</td><td>-0.5</td><td>1.2</td></tr></table>")

LATEX_COPY = ["$$\\begin{array}{c|cc}",
              "& \\omega_1 & \\omega_2 \\\\",
              "\\hline",
              "P & 0.2 & 0.8 \\\\",
              "\\Delta R^1 & -0.5 & 1.2",
              "\\end{array}$$"]


def _latex_table() -> TableForText:
    return TableForText(table_id="p2_tab1", grid=LATEX_GRID, box_text="ω1 ω2 P 0.2 0.8 ΔR1 −0.5 1.2")


def test_html_copy_is_replaced_on_a_t_c_page():
    page = "\n".join([PROSE_BEFORE, "", CAPTION, HTML_COPY, "", PROSE_AFTER])
    text, records = place_table_grids(page, [_table()], full_read_forms=True)
    assert HTML_COPY not in text
    assert text.count(_marker()) == 1
    assert text.index(_marker()) < text.index(PROSE_AFTER)
    assert PROSE_BEFORE in text and CAPTION in text
    assert records[0]["placed"] == "html"


def test_html_block_the_grid_covers_too_little_is_kept():
    extra = "".join(f"<tr><td>Elective course number {n}</td><td>3</td></tr>"
                    for n in range(12))
    html = HTML_COPY.replace("</tbody>", extra + "</tbody>")
    box = BOX_TEXT + " " + " ".join(f"Elective course number {n} 3" for n in range(12))
    page = "\n".join([PROSE_BEFORE, html, PROSE_AFTER])
    text, records = place_table_grids(page, [_table(box_text=box)], full_read_forms=True)
    assert html in text                                  # nothing removed
    assert records[0]["placed"] == "appended"


def test_latex_array_copy_is_kept_and_its_grid_left_out():
    page = "\n".join([PROSE_BEFORE, "", *LATEX_COPY, "", PROSE_AFTER])
    text, records = place_table_grids(page, [_latex_table()], full_read_forms=True)
    assert text == page
    assert records == [{"table_id": "p2_tab1", "placed": "kept_latex",
                        "lines_replaced": 0, "lines_kept": 0}]


def test_latex_matrix_matching_no_table_is_untouched():
    matrix = ["$$M = \\begin{array}{cc}", "3 & 1 \\\\", "1 & 3", "\\end{array}$$"]
    page = "\n".join([PROSE_BEFORE, *matrix, PROSE_AFTER])
    text, records = place_table_grids(page, [_latex_table()], full_read_forms=True)
    assert "\n".join(matrix) in text
    assert records[0]["placed"] != "kept_latex"


def test_switch_off_is_todays_behaviour_on_html_and_latex():
    html_page = "\n".join([PROSE_BEFORE, HTML_COPY, PROSE_AFTER])
    text, records = place_table_grids(html_page, [_table()])
    assert HTML_COPY in text and records[0]["placed"] == "appended"
    latex_page = "\n".join([PROSE_BEFORE, *LATEX_COPY, PROSE_AFTER])
    text, records = place_table_grids(latex_page, [_latex_table()])
    assert records[0]["placed"] != "kept_latex"
    assert _marker() in text


# --- broken HTML pieces inside a copy (eval/broken_table_line/GATE.md) ------

def _markdown_page(first_row: str) -> str:
    return "\n".join([
        PROSE_BEFORE, "", first_row, "|---|---|---|",
        "| Data Analysis and Statistics | 6 | SECS-S/03 |",
        "| HR Information Systems | 9 | INF/01 |",
        "| Organizational Behaviour | 9 | M-PSI/06 |", "", PROSE_AFTER])


def test_row_with_broken_html_is_removed_when_the_grid_holds_its_words():
    page = _markdown_page('| | colspan="8">Learning activity</|')
    text, records = place_table_grids(page, [_table()])

    assert "colspan" not in text and "</|" not in text
    assert text.count(GRID) == 1
    assert records[0]["lines_kept"] == 0


def test_kept_row_loses_its_broken_html_pieces():
    page = _markdown_page('| | colspan="8">Electives taught abroad</|')
    text, _ = place_table_grids(page, [_table()])

    assert "| | Electives taught abroad|" in text       # kept: no grid holds it
    assert "colspan" not in text and "</|" not in text


def test_less_than_signs_in_a_kept_row_are_untouched():
    row = "| Students aged <20 years | p < 0.05 | a </ b <LOD |"
    text, _ = place_table_grids(_markdown_page(row), [_table()])

    assert row in text


def test_broken_html_outside_a_copy_is_untouched():
    line = 'The cell was written as colspan="8">total</'
    page = line + "\n\n" + _markdown_page("| Learning activity | Ects | Sector |")
    text, _ = place_table_grids(page, [_table()])

    assert line in text
