#!/usr/bin/env python3
"""
Keep the two columns of a figure legend apart.

For biology researchers: many journals and books set a long legend in two
side-by-side columns under the figure. Two things went wrong with them until
v6.13.0 (eval/two_column_legends/GATE.md):

    1. The space between the columns can be narrow (Springer books: 11.4
       points, about one letter height). The line builder then reads each
       printed line straight across both columns and the two halves come out
       mixed. `split_fused_columns` cuts such lines at that space.
    2. The layout model boxes each column separately, and a figure is paired
       with one box only, so half of the legend was stored. `stands_whole_in`
       recognises a stored half inside the whole legend.

THE TRAP: a wide word space is not a gutter. A line is cut only when at least
`MIN_ROWS` rows, one under the other from the legend's label down, have a
space at the SAME place, with the text right of it starting at the same margin.
Rows the line builder already cut there count too: in Nature Communications
only a line made tall by a symbol is read across (PMC11043347 Fig. 2).
"""
from __future__ import annotations

import re
import statistics
from difflib import SequenceMatcher
from typing import List, Optional, Sequence, Tuple

from src.processing.utils import figure_label_pass as label_pass

#: One text line: (text, x0, y0, x1, y1), page units.
Line = Tuple[str, float, float, float, float]

#: A gutter is at least this many text heights wide (an ordinary word space is
#: about 0.3; the book's legend gutter is 1.1).
MIN_GUTTER_HEIGHTS = 0.8
#: Printed rows that must show the same gutter, the label's row included.
MIN_ROWS = 3
#: The right column's lines start within this many points of one another.
MARGIN_TOLERANCE = 1.5
#: Each column holds at least this share of the line's width.
MIN_COLUMN_SHARE = 0.25

#: A stored half counts as part of the whole legend when at least this share
#: of its words is found there, in order, in runs of at least three words ...
MIN_SHARE_FOUND = 0.9
#: ... and those runs stand together: the stretch they cover is at most this
#: many times the half's own length. (Columns mixed line by line cover twice it.)
MAX_STRETCH = 1.2
#: Shorter texts are not judged.
MIN_WORDS = 8


def split_fused_columns(lines: Sequence[Line], words: Sequence[tuple]) -> List[Line]:
    """
    Cut the lines of every legend that was read across its two columns.

    Args:
        lines: the page's text lines (`build_text_lines`).
        words: the words they were built from (`label_words`).

    Returns:
        The lines, each fused legend line replaced by its left and right part.
        The same lines when no legend on the page has fused columns.
    """
    cut = {}
    for label in label_pass.find_label_lines(lines):
        for line, parts in _fused_rows(label, lines, words):
            cut[line] = parts
    if not cut:
        return list(lines)
    return [part for line in lines for part in cut.get(tuple(line), [line])]


def narrowed_to_column(label_line, lines: Sequence[Line]):
    """
    The label line as it stands after `split_fused_columns`: its left part.

    Label lines are found before the split, because a crop is paired with its
    legend by the legend's full width.
    """
    x0, y0, x1, _ = label_line.rect
    for line in lines:
        text = label_pass.ORNAMENT_PREFIX.sub("", line[0])
        if (abs(line[1] - x0) < 0.5 and abs(line[2] - y0) < label_pass.ROW_TOLERANCE_PT
                and line[3] < x1 - 1.0 and label_line.text.startswith(text)
                and text.startswith(label_line.printed)):
            return label_pass.replace(label_line, text=text, rect=tuple(line[1:5]))
    return label_line


def reads_in_two_columns(taken: Sequence[Line]) -> bool:
    """Whether a legend's lines, in reading order, go back up to a second column."""
    return any(after[2] < before[2] - (before[4] - before[2]) and after[1] > before[1]
               for before, after in zip(taken, taken[1:]))


def stands_whole_in(half: str, legend: str) -> bool:
    """Whether `half` is one unbroken stretch of the longer text `legend`."""
    part, whole = _words(half), _words(legend)
    if len(part) < MIN_WORDS or len(whole) <= len(part):
        return False
    runs = [run for run in SequenceMatcher(None, part, whole, autojunk=False).get_matching_blocks()
            if run.size >= 3]
    if sum(run.size for run in runs) < MIN_SHARE_FOUND * len(part):
        return False
    return runs[-1].b + runs[-1].size - runs[0].b <= MAX_STRETCH * len(part)


# --- helpers (after the main functions, per CLAUDE.md) -----------------------

def _fused_rows(label, lines: Sequence[Line], words: Sequence[tuple]) -> List[tuple]:
    """[(line, [left part, right part])] for one legend, [] when it is not fused."""
    first = next((line for line in lines if tuple(line[1:5]) == tuple(label.rect)), None)
    if first is None:
        return []
    rows = [(first, _row_of(first, lines, words))]
    gutters = _wide_spaces(rows[0][1])
    previous = first
    for line in sorted(lines, key=lambda l: l[2]):
        if line[2] <= previous[2] + 1.0 or abs(line[1] - first[1]) > MARGIN_TOLERANCE:
            continue
        if line[2] - previous[4] > (line[4] - line[2]) * label_pass.CAPTION_LINE_GAP:
            break
        own = _row_of(line, lines, words)
        kept = [g for g in gutters if _keeps_clear(own, g)]
        if not kept:
            break
        gutters, previous = kept, line
        rows.append((line, own))
    for gutter in gutters:
        cut = [(line, own) for line, own in rows if _has_gutter(own, gutter)]
        if len(cut) >= MIN_ROWS:
            return [(tuple(line), _parts(_words_of(line, words), gutter)) for line, _ in cut
                    if line[3] > gutter[1] + 1.0]
    return []


def _row_of(line: Line, lines: Sequence[Line], words: Sequence[tuple]) -> List[tuple]:
    """The words of `line` and of the lines standing to its right at its height."""
    beside = [other for other in lines if other[1] >= line[3] and other is not line
              and min(line[4], other[4]) - max(line[2], other[2])
              >= label_pass.SPLIT_ROW_OVERLAP * min(line[4] - line[2], other[4] - other[2])]
    parts = [_words_of(part, words) for part in (line, *beside)]
    return sorted((word for part in parts for word in part), key=lambda w: w[1]) if parts[0] else []


def _words_of(line: Line, words: Sequence[tuple]) -> List[tuple]:
    """The words printed in `line`, left to right; [] when they do not add up to it."""
    _, x0, y0, x1, y1 = line[:5]
    own = [w for w in words if x0 - 0.1 <= w[1] and w[3] <= x1 + 0.1 and y0 - 0.1 <= w[2] and w[4] <= y1 + 0.1]
    if sorted(" ".join(w[0] for w in own).split()) != sorted(line[0].split()):
        return []
    return sorted(own, key=lambda w: w[1])


def _wide_spaces(own: Sequence[tuple]) -> List[Tuple[float, float]]:
    """(left edge, right edge) of every gutter-wide space well inside the line."""
    if not own:
        return []
    height = statistics.median(w[4] - w[2] for w in own)
    x0, x1 = own[0][1], max(w[3] for w in own)
    margin = MIN_COLUMN_SHARE * (x1 - x0)
    return [(left[3], right[1]) for left, right in zip(own, own[1:])
            if right[1] - left[3] >= MIN_GUTTER_HEIGHTS * height
            and left[3] - x0 >= margin and x1 - right[1] >= margin]


def _keeps_clear(own: Sequence[tuple], gutter: Tuple[float, float]) -> bool:
    """No word of the line stands in the gutter, and the right part starts at its margin."""
    if not own or any(w[1] < gutter[1] - MARGIN_TOLERANCE and w[3] > gutter[1] - 1.0 for w in own):
        return False
    right = _right_start(own, gutter)
    if right is None:
        return True                 # a short last line: nothing in the right column
    left_end = max((w[3] for w in own if w[1] < right), default=right)
    height = statistics.median(w[4] - w[2] for w in own)
    return abs(right - gutter[1]) <= MARGIN_TOLERANCE and right - left_end >= MIN_GUTTER_HEIGHTS * height


def _has_gutter(own: Sequence[tuple], gutter: Tuple[float, float]) -> bool:
    """The line has words on both sides of the gutter."""
    return _right_start(own, gutter) is not None and own[0][1] < gutter[0]


def _right_start(own: Sequence[tuple], gutter: Tuple[float, float]) -> Optional[float]:
    """Where the line's text right of the gutter starts."""
    return min((w[1] for w in own if w[1] >= gutter[1] - MARGIN_TOLERANCE), default=None)


def _parts(own: Sequence[tuple], gutter: Tuple[float, float]) -> List[Line]:
    """The line's left and right part, as lines of their own."""
    edge = gutter[1] - MARGIN_TOLERANCE
    return [label_pass._as_line([w for w in own if (w[1] >= edge) == right]) for right in (False, True)]


def _words(text: str) -> List[str]:
    """Letters and digits only, lower case; a word broken at a line end counts as one."""
    joined = re.sub(r"(?<=\w)[-\x02\xad\ufffe]\s*(?=\w)", "", text or "")
    return re.findall(r"[^\W_]+", joined.lower())
