"""
The table title's padding-correct fallback (v6.12.0; gate
`eval/table_caption/GATE.md`, Amendment 1).

For biology researchers: the page image has a 25 px white border. The table
title lookup ignored it, which put the table's box ~3.5 pt too low and lost
PMC8244857's Table 5 caption. The corrected box is used ONLY when the old
lookup finds nothing, so a caption found today can never change.
"""
from __future__ import annotations

from types import SimpleNamespace

from src.processing.strategies.research_article import tables
from src.processing.strategies.research_article.rendering import RENDER_PADDING_PX

PAGE = SimpleNamespace(size=(612.0, 792.0))
IMAGE = SimpleNamespace(width=2600)
BOX = (151, 541, 2443, 1200)


def lookup(monkeypatch, answers):
    """_printed_title with a stand-in title finder; returns (title, boxes asked)."""
    asked = []

    def find(lines, box):
        asked.append(box)
        return answers[len(asked) - 1]
    monkeypatch.setattr(tables, "build_text_lines", lambda words, width: [])
    monkeypatch.setattr(tables, "label_words", lambda page: [])
    monkeypatch.setattr(tables, "find_table_title", find)
    return tables._printed_title(PAGE, IMAGE, BOX), asked


def test_a_title_found_today_is_kept_and_the_fallback_never_runs(monkeypatch):
    title, asked = lookup(monkeypatch, ["Table 2. Gene-level statistics ... data."])
    assert title == "Table 2. Gene-level statistics ... data." and len(asked) == 1
    assert asked[0][1] == BOX[1] * 612.0 / 2600          # today's conversion, unchanged


def test_no_title_today_tries_the_padding_correct_box(monkeypatch):
    title, asked = lookup(monkeypatch, [None, "Table 5. Impact of normal tissue-specificity"])
    assert title == "Table 5. Impact of normal tissue-specificity" and len(asked) == 2
    assert asked[1][1] < asked[0][1]                      # the corrected box sits higher


def test_box_in_points_takes_the_padding_off_first():
    content = 2600 - 2 * RENDER_PADDING_PX
    x0, y0, x1, y1 = tables._box_in_points(BOX, 612.0, 2600)
    assert round(y0, 2) == round((541 - RENDER_PADDING_PX) * 612.0 / content, 2)
    assert tables._box_in_points((RENDER_PADDING_PX,) * 4, 612.0, 2600) == (0.0, 0.0, 0.0, 0.0)
