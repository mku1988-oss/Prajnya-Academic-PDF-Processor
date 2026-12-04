"""
The loop guard (v6.12.0; gate `eval/loop_guard/GATE.md`).

For biology researchers: a page-reading model can get stuck writing the same
few characters until it runs out of room. Such a run is cut back to one copy;
blank lines, empty table cells and short dotted leaders are left alone.
"""
from __future__ import annotations

from types import SimpleNamespace

from src.llm.providers.backends.local import _finish_reason
from src.processing.text_repair import loop_record
from src.processing.utils.loop_guard import MIN_CHARACTERS, cut_loops, find_loops

BEFORE = "Table 2. Solubility of the salts at 25 °C\n\n| Salt | g/L |\n"
TABLE = "<table><tr><td>NaCl</td><td>359</td></tr></table>"


def test_the_saturated_solutions_loop_is_cut_to_one_copy():
    text = BEFORE + " ..." * 4072 + "\n\n" + TABLE
    cut, records = cut_loops(text)
    assert cut == BEFORE + " ..." + "\n\n" + TABLE          # before and after kept
    assert records == [{"unit": " ...", "repeats": 4072, "start": len(BEFORE),
                        "characters_removed": 4071 * 4}]


def test_ordinary_text_is_returned_unchanged():
    text = "The cells were washed twice. " * 5 + TABLE
    assert cut_loops(text) == (text, [])
    assert cut_loops("") == ("", [])


def test_a_short_repeat_is_not_a_loop():
    leaders = "Introduction " + "." * (MIN_CHARACTERS - 1) + " 1"
    assert find_loops(leaders) == []
    assert len(find_loops("Introduction " + "." * MIN_CHARACTERS + " 1")) == 1


def test_fewer_than_ten_copies_is_not_a_loop():
    unit = "abcdefghijklmnopqrstuvwxyz0123456789ABCD"          # 40 characters
    assert find_loops(unit * 9) == []
    assert find_loops(unit * 10)[0]["repeats"] == 10


def test_blank_space_and_empty_table_cells_are_real():
    assert find_loops("\n" * 500) == []
    assert find_loops(" " * 500) == []
    assert find_loops("<td></td>" * 100) == []
    assert find_loops("<tr><td></td><td></td></tr>" * 40) == []


def test_two_loops_are_both_cut_and_recorded_in_text_order():
    text = "a" + "ab" * 200 + " middle " + "word " * 100 + "end"
    cut, records = cut_loops(text)
    assert cut == "a" + "ab" + " middle " + "word " + "end"
    assert [r["unit"] for r in records] == ["ab", " word"]   # the first full copy


def test_finish_reason_is_read_from_the_server_answer():
    assert _finish_reason({"choices": [{"finish_reason": "length"}]}) == "length"
    assert _finish_reason({"choices": [{}]}) is None
    assert _finish_reason({}) is None


def test_the_document_record_lists_each_cut_with_its_page():
    cut = {"unit": " ...", "repeats": 4072, "start": 98, "characters_removed": 16284}
    pages = [SimpleNamespace(page_number=2, metadata={}),
             SimpleNamespace(page_number=3, metadata={"loop_removed": [cut]})]
    profile = SimpleNamespace(processing_result=SimpleNamespace(pages=pages))
    assert loop_record(profile) == [{"page": 3, **cut}]
    assert loop_record(SimpleNamespace(processing_result=None)) == []
