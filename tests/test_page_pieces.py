"""
Tests for `utils/page_pieces.py` and its hook in the body pipeline: a page
whose read ran out of room is read again in pieces (eval/looped_reads/GATE.md).
"""
import logging
from types import SimpleNamespace

from PIL import Image, ImageDraw

from src.processing.layout.base import Detection
from src.processing.strategies.research_article import body_pipeline as bp_module
from src.processing.utils.page_pieces import join_pieces, page_pieces, read_in_pieces

LEFT, RIGHT = (60, 200, 480, 900), (520, 200, 940, 900)


def _page(*ink):
    """A white 1000 x 1000 page with black blocks."""
    image = Image.new("RGB", (1000, 1000), "white")
    for box in ink:
        ImageDraw.Draw(image).rectangle(box, fill="black")
    return image


def _found(*boxes, label="text"):
    return [Detection(label, box, 0.9) for box in boxes]


def _answer(text, finish="stop", quality=0.9):
    return {"success": True, "content": text, "finish_reason": finish, "quality_score": quality}


# --- where the cuts go ------------------------------------------------------

def test_two_columns_are_cut_in_the_gap_left_first():
    pieces = page_pieces(_found(RIGHT, LEFT), _page(LEFT, RIGHT))
    assert len(pieces) == 2
    assert 480 < pieces[0][2] == pieces[1][0] < 520
    assert pieces[0][0] == 0 and pieces[1][2] == 1000


def test_a_full_width_table_is_its_own_piece():
    table = (60, 40, 940, 180)
    found = _found(LEFT, RIGHT) + _found(table, label="table")
    pieces = page_pieces(found, _page(table, LEFT, RIGHT))
    assert len(pieces) == 3
    assert pieces[0][:3] == (0, 0, 1000) and 180 <= pieces[0][3] <= 200


def test_one_column_is_cut_between_blocks():
    top, bottom = (60, 50, 940, 480), (60, 520, 940, 950)
    pieces = page_pieces(_found(top, bottom), _page(top, bottom))
    assert pieces == [(0, 0, 1000, 500.0), (0, 500.0, 1000, 1000)]


def test_a_text_box_drawn_over_both_columns_does_not_cut_them():
    wrong = (60, 400, 940, 500)                    # the gap runs through it
    pieces = page_pieces(_found(LEFT, RIGHT, wrong), _page(LEFT, RIGHT))
    assert len(pieces) == 2


def test_formulas_and_running_heads_do_not_count():
    found = _found(LEFT, RIGHT) + _found((300, 20, 700, 40), label="header")
    assert len(page_pieces(found, _page(LEFT, RIGHT))) == 2


def test_a_short_page_with_two_columns_is_cut_between_them():
    left, right = (60, 50, 480, 150), (520, 50, 940, 150)
    pieces = page_pieces(_found(left, right), _page(left, right))
    assert len(pieces) == 2 and pieces[0][3] == 1000


def test_references_below_the_body_in_both_columns_are_read_after_it():
    body = [(60, 50, 480, 480), (520, 50, 940, 480)]
    refs = [(60, 520, 480, 950), (520, 520, 940, 950)]
    pieces = page_pieces(_found(*body) + _found(*refs, label="reference"), _page(*body, *refs))
    assert [(p[0] > 0, p[1] > 0) for p in pieces] == [
        (False, False), (True, False), (False, True), (True, True)]


def test_references_starting_part_way_down_a_column_do_not_cut_the_page():
    body, refs = [LEFT, (520, 200, 940, 500)], [(520, 520, 940, 900)]
    pieces = page_pieces(_found(*body) + _found(*refs, label="reference"), _page(*body, *refs))
    assert len(pieces) == 2


# --- reading and joining ----------------------------------------------------

def test_pieces_are_joined_and_the_lowest_quality_kept():
    answers = iter([_answer("First column."), _answer("Second column.", quality=0.5)])
    answer, count = read_in_pieces(_page(LEFT, RIGHT), _found(LEFT, RIGHT), lambda _: next(answers))
    assert count == 2
    assert answer["content"] == "First column.\n\nSecond column."
    assert answer["quality_score"] == 0.5 and answer["finish_reason"] == "stop"


def test_one_piece_out_of_room_means_no_answer_and_no_more_reads():
    reads = []

    def read(_):
        reads.append(1)
        return _answer("x", finish="length")
    assert read_in_pieces(_page(LEFT, RIGHT), _found(LEFT, RIGHT), read) == (None, 2)
    assert len(reads) == 1


def test_a_page_that_cannot_be_cut_is_not_read():
    assert read_in_pieces(_page(LEFT), _found(LEFT), None) == (None, 1)


def test_a_paragraph_running_over_is_joined():
    assert join_pieces(["the cells were", "grown overnight."]) == "the cells were grown overnight."
    assert join_pieces(["the exper-", "iment ended."]) == "the experiment ended."
    assert join_pieces(["It ended.", "", "new text"]) == "It ended.\n\nnew text"
    assert join_pieces(["It ended", "Results"]) == "It ended\n\nResults"


# --- the hook in the body pipeline ------------------------------------------

def _pipeline(answers, on_cpu=True):
    pipeline = object.__new__(bp_module.BodyPipeline)
    queue = iter(answers)
    pipeline.logger = logging.getLogger("test_page_pieces")
    pipeline.extraction_provider = SimpleNamespace(process_page=lambda image: next(queue))
    pipeline.layout_detector = SimpleNamespace(
        runs_on_cpu=on_cpu, detect=lambda image, page=None: _found(LEFT, RIGHT))
    return pipeline


def test_a_finished_read_is_left_alone():
    read = _answer("whole page")
    assert _pipeline([])._reread_in_pieces(None, 0, _page(), read) == (read, None)


def test_a_read_out_of_room_is_replaced_by_the_pieces():
    pipeline = _pipeline([_answer("One."), _answer("Two.")])
    read, record = pipeline._reread_in_pieces(None, 0, _page(LEFT, RIGHT), _answer("On", "length"))
    assert read["content"] == "One.\n\nTwo." and read["finish_reason"] == "stop"
    assert record == {"pieces": 2, "used": True}


def test_the_first_read_is_kept_when_a_piece_runs_out_too():
    first = _answer("On", "length")
    pipeline = _pipeline([_answer("One."), _answer("T", "length")])
    assert pipeline._reread_in_pieces(None, 0, _page(LEFT, RIGHT), first) == (
        first, {"pieces": 2, "used": False})


def test_no_second_read_with_a_layout_model_on_the_gpu():
    first = _answer("On", "length")
    assert _pipeline([], on_cpu=False)._reread_in_pieces(None, 0, _page(), first) == (first, None)
