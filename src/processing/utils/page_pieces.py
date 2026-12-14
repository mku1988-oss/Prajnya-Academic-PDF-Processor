"""
Read a page in pieces when reading it whole ran out of room (v6.13.0).

For biology researchers: the reading model sometimes gets stuck on a page and
writes the same words until its output limit, or the page is so dense that it
reaches the limit before the page's end. Either way the rest of the page is
lost. Smaller pictures read fine, so the page is cut up and read again.

The layout model's boxes say where the columns are. The pieces cover the
page in reading order: full-width parts (a title, a wide table) and, between
them, each column from left to right. A one-column page is cut in two at the
blank line nearest its middle. A text box the layout model drew across two
columns is recognised by the blank strip running through it.

The second read is all or nothing: if any piece also runs out of room, the
first read is kept. Gate: `eval/looped_reads/GATE.md`. Columns are taken
left to right, so a page in a right-to-left script is not supported.
"""
from __future__ import annotations

import re
from typing import Any, Callable, Dict, List, Optional, Sequence, Set, Tuple

import numpy as np
from PIL import Image

#: Boxes that say nothing about columns: page furniture and formulas inside lines.
NOT_BLOCKS = frozenset({"header", "footer", "number", "header_image", "footer_image",
                        "aside_text", "inline_formula", "formula_number"})

#: Boxes of running text: the only ones a blank strip may cut (a table's own
#: column gap is blank too, and a table must stay whole).
TEXT_BLOCKS = frozenset({"text", "abstract", "content", "reference", "reference_content"})
#: Half the width of the strip looked at, as a share of the page's width.
STRIP_HALF_WIDTH = 0.004
#: The strip is blank when fewer than this share of its pixel rows hold ink.
BLANK_MAX_ROWS = 0.05
#: A grey value darker than this is ink.
INK = 128

#: What the transport reports when the model stopped by itself.
FINISHED = "stop"
#: What it reports when the output limit stopped it.
OUT_OF_ROOM = "length"
#: A word broken at the end of a column.
WORD_HYPHEN = re.compile(r"[^\W\d_]-$")

Box = Tuple[float, float, float, float]

#: The boxes of a reference list.
REFERENCE_BLOCKS = frozenset({"reference", "reference_content"})
#: A gutter needs boxes on EACH side as tall as this share of the stretch
#: that holds blocks (not of the page: a paper's last page is often short).
SIDE_MIN_HEIGHT = 0.25
#: Where a gutter may be, as shares of the region's width.
GUTTER_RANGE = (0.2, 0.8)
#: How many times a column strip may be cut into columns again (three columns).
MAX_DEPTH = 2


def read_in_pieces(page_image: Image.Image, detections: Sequence,
                   read: Callable[[Image.Image], Dict[str, Any]]
                   ) -> Tuple[Optional[Dict[str, Any]], int]:
    """
    Read the page piece by piece.

    Args:
        page_image: the page as the model was shown it.
        detections: the layout model's boxes on that same image.
        read: reads one picture; returns the provider's answer (`success`,
            `content`, `quality_score`, `finish_reason`).

    Returns:
        (the answer for the whole page, how many pieces it was cut into).
        The answer is None when the page could not be cut or a piece failed
        or ran out of room; the pieces after that one are not read.
    """
    boxes = page_pieces(detections, page_image)
    if len(boxes) < 2:
        return None, len(boxes)
    answers = []
    for box in boxes:
        answer = read(page_image.crop(tuple(int(value) for value in box)))
        if not answer.get("success") or answer.get("finish_reason") != FINISHED:
            return None, len(boxes)
        answers.append(answer)
    return {**answers[0],
            "content": join_pieces([answer.get("content") or "" for answer in answers]),
            "quality_score": min(answer.get("quality_score") or 0.0 for answer in answers),
            "finish_reason": FINISHED}, len(boxes)


def join_pieces(texts: Sequence[str]) -> str:
    """
    The pieces' texts as one page text, a blank line between them.

    A paragraph running over from one column into the next (a letter or comma
    at the end, a small letter at the start) is joined back with a space, or
    directly when the first part ends in a line-end hyphen.
    """
    page = ""
    for text in (piece.strip() for piece in texts):
        if not text:
            continue
        if not page:
            page = text
        elif text[0].islower() and WORD_HYPHEN.search(page):
            page = page[:-1] + text
        elif text[0].islower() and (page[-1].isalpha() or page[-1] == ","):
            page = f"{page} {text}"
        else:
            page = f"{page}\n\n{text}"
    return page


# --- where the cuts go (after the main functions, per CLAUDE.md) ------------

def page_pieces(detections: Sequence, page_image: Image.Image) -> List[Box]:
    """
    The page cut into reading-order pieces (pixel boxes); one piece only when
    the layout model found fewer than two separate blocks.
    """
    whole = (0, 0, page_image.width, page_image.height)
    blocks = [d for d in detections if d.label not in NOT_BLOCKS]
    text = {tuple(d.box_px) for d in blocks if d.label in TEXT_BLOCKS}
    boxes = [tuple(d.box_px) for d in blocks]
    ink = np.asarray(page_image.convert("L")) < INK
    references = [tuple(d.box_px) for d in blocks if d.label in REFERENCE_BLOCKS]
    pieces = []
    for region in cut_at_references(whole, boxes, references):
        inside = [box for box in boxes if centre_in(box, region)]
        pieces += cut_columns(region, inside, text, ink, MAX_DEPTH)
    return pieces if len(pieces) > 1 else cut_in_two(whole, boxes)


def cut_at_references(region: Box, boxes: List[Box], references: List[Box]) -> List[Box]:
    """
    The region cut in two where a reference list starts below all body text.

    When both columns hold body text above and references below, reading the
    left column to its foot would put references inside a sentence. Nothing
    is cut when any other block reaches below the first reference (the list
    starts part-way down one column, the usual case).
    """
    others = [box for box in boxes if box not in references]
    if not references or not others:
        return [region]
    top, above = min(box[1] for box in references), max(box[3] for box in others)
    if above > top:
        return [region]
    cut = (above + top) / 2
    return [(region[0], region[1], region[2], cut), (region[0], cut, region[2], region[3])]


def cut_columns(region: Box, boxes: List[Box], text: Set[Box], ink: np.ndarray,
                depth: int) -> List[Box]:
    """Full-width bands and columns of `region`, top to bottom, left to right."""
    gutter = best_gutter(region, boxes) if depth else None
    if gutter is None:
        return [region]
    boxes = [part for box in boxes for part in
             (split_at(box, gutter) if box in text and is_blank(ink, box, gutter) else [box])]
    x0, _, x1, _ = region
    pieces: List[Box] = []
    for top, bottom, is_wide in bands(region, boxes, gutter):
        if is_wide:
            pieces.append((x0, top, x1, bottom))
            continue
        for left, right in ((x0, gutter), (gutter, x1)):
            part = (left, top, right, bottom)
            inside = [b for b in boxes if centre_in(b, part)]
            if inside:
                pieces += cut_columns(part, inside, text, ink, depth - 1)
    return pieces


def best_gutter(region: Box, boxes: List[Box]) -> Optional[float]:
    """
    The x crossed by the fewest boxes with enough text on both sides, or None.
    Several x equally good and side by side are one gap: its middle is taken.
    """
    if not boxes:
        return None
    x0, _, x1, _ = region
    height = max(box[3] for box in boxes) - min(box[1] for box in boxes)
    crossed: Dict[int, int] = {}
    xs = [x0 + (x1 - x0) * (GUTTER_RANGE[0] + step / 300 * (GUTTER_RANGE[1] - GUTTER_RANGE[0]))
          for step in range(301)]
    for step, x in enumerate(xs):
        left = sum(b[3] - b[1] for b in boxes if b[2] <= x)
        right = sum(b[3] - b[1] for b in boxes if b[0] >= x)
        if min(left, right) < SIDE_MIN_HEIGHT * height:
            continue
        crossing = sum(b[3] - b[1] for b in boxes if b[0] < x < b[2])
        if crossing > min(left, right):
            continue                         # mostly full-width text: not two columns
        crossed[step] = round(crossing)
    if not crossed:
        return None
    gaps = equal_runs([step for step in crossed if crossed[step] == min(crossed.values())])
    widest = max(gaps, key=len)
    return xs[widest[len(widest) // 2]]


def equal_runs(steps: List[int]) -> List[List[int]]:
    """Neighbouring steps grouped together."""
    runs: List[List[int]] = []
    for step in steps:
        if runs and step == runs[-1][-1] + 1:
            runs[-1].append(step)
        else:
            runs.append([step])
    return runs


def is_blank(ink: np.ndarray, box: Box, gutter: float) -> bool:
    """True when the box crosses `gutter` and almost no pixel row has ink there."""
    if not box[0] < gutter < box[2]:
        return False
    half = max(1, round(STRIP_HALF_WIDTH * ink.shape[1]))
    strip = ink[int(box[1]):int(box[3]), max(0, int(gutter) - half):int(gutter) + half]
    return strip.size > 0 and strip.any(axis=1).mean() < BLANK_MAX_ROWS


def split_at(box: Box, gutter: float) -> List[Box]:
    """The box as two, left and right of the gutter."""
    return [(box[0], box[1], gutter, box[3]), (gutter, box[1], box[2], box[3])]


def bands(region: Box, boxes: List[Box], gutter: float) -> List[Tuple[float, float, bool]]:
    """(top, bottom, full width?) stretches tiling the region's height."""
    ordered = sorted(boxes, key=lambda b: (b[1] + b[3]) / 2)
    runs: List[List] = []
    for box in ordered:
        wide = box[0] < gutter < box[2]
        if runs and runs[-1][2] == wide:
            runs[-1][1] = max(runs[-1][1], box[3])
        else:
            runs.append([box[1], box[3], wide])
    edges = [region[1]]
    for above, below in zip(runs, runs[1:]):
        edges.append(max(edges[-1], (above[1] + below[0]) / 2))     # never back up the page
    edges.append(region[3])
    return [(edges[i], edges[i + 1], run[2]) for i, run in enumerate(runs) if edges[i + 1] > edges[i]]


def cut_in_two(region: Box, boxes: List[Box]) -> List[Box]:
    """The region cut at the gap between boxes nearest its middle ([region] if none)."""
    x0, y0, x1, y1 = region
    middle, cuts, bottom = (y0 + y1) / 2, [], None
    for box in sorted(boxes, key=lambda b: b[1]):
        if bottom is not None and box[1] >= bottom:
            cuts.append((bottom + box[1]) / 2)
        bottom = box[3] if bottom is None else max(bottom, box[3])
    if not cuts:
        return [region]
    cut = min(cuts, key=lambda y: abs(y - middle))
    return [(x0, y0, x1, cut), (x0, cut, x1, y1)]


def centre_in(box: Box, region: Box) -> bool:
    """True when the box's centre lies in the region."""
    x, y = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
    return region[0] <= x < region[2] and region[1] <= y < region[3]
