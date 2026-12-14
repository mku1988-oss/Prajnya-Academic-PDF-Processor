#!/usr/bin/env python3
"""
Give every figure crop the number the paper calls it by — including the crops
that are panels of one printed figure.

For biology researchers: the layout detector finds *panels*, not figures. A
figure printed as "Fig. 11" with three stacked panels comes back as three
separate crops, and only the panel that happens to sit next to the caption
gets the caption. The other two arrive with no caption, no label, and nothing
tying them to the figure they belong to — so a RAG asked for Figure 11 finds
one third of it.

This module fixes that with the standard remedy from the scientific-document
literature (see `docs/layout_detectors_and_parsers.md`): **assume one caption
per printed figure**, find the caption lines in the text layer, and let every
crop between two caption lines belong to the same figure.

WHY THE TEXT LAYER AND NOT THE DETECTOR. Measured over the 57 figures whose
captions failed: 23% got no caption box at all, 49% got a box containing a
panel sub-label ("d", "f", "( A ) Top view…") rather than the caption. No
permissive detector distinguishes those two things. But the caption itself is
sitting in the text layer of the same page, in full, even where the detector
saw nothing.

THE TRAP THIS MUST NOT FALL INTO. A figure is routinely CITED pages away from
where it is PRINTED — the tendon volume's page 20 reads "…packing is affected
(Fig. 2.2). The rigid COL2 domain…" in running prose. Adopting that citation
as a label is confidently wrong, and nothing downstream could tell. Three
constraints separate a caption from a citation, and all three are applied:

1. **Anchoring** — a caption BEGINS its line; a mid-sentence mention does not.
2. **Adjacency** — a caption sits against a figure, within `MAX_GAP_FRACTION`
   of the page height. A citation buried in a column of prose does not.
3. **Uniqueness** — a printed figure has exactly ONE caption in a document but
   may be cited a dozen times, so a label claimed by several pages is resolved
   in favour of the closest claim and dropped everywhere else.

The design rule inherited from `chapter_boundaries` applies here too:
**an unplaceable figure is left unlabelled rather than guessed at.** A missing
label is recoverable; a wrong one silently attaches the wrong image to a
citation.
"""

from __future__ import annotations

import logging
import re
import statistics
from dataclasses import dataclass, replace
from typing import Dict, List, Optional, Sequence, Tuple

from src.processing.utils.figure_labels import parse_printed_label

#: How far from a figure's edge a caption line may sit, as a fraction of page
#: height. A caption is directly against its figure; anything further away is
#: another figure's caption or a citation in body text. 12% of a page is
#: roughly three lines of body text plus the usual figure margin.
MAX_GAP_FRACTION = 0.12

#: A caption line must share this much horizontal span with its figure, as a
#: fraction of the narrower of the two. A single-column caption under a
#: single-column figure overlaps almost completely; a caption in the OTHER
#: column of a two-column paper overlaps not at all.
MIN_HORIZONTAL_OVERLAP = 0.25

#: How far a caption may reach INSIDE its figure's box, as a fraction of page
#: height. Measured, and not optional: the figure crop is snapped outwards to
#: whitespace, which routinely swallows the first line or two of the caption.
#: On the Springer chapter's page 3 the caption begins at y=531.3 while the
#: crop ends at y=533.0 — a gap of −1.7pt. A `gap >= 0` test rejects it, and
#: that single sign error lost 35 of the 50 captions we already trusted.
CAPTION_OVERLAP_TOLERANCE = 0.04

#: A typographic ORNAMENT printed before a caption's label, which must be
#: stripped before the label can be recognised. Nature-family journals set a
#: "◀" before a caption that belongs to the figure on the FACING page --
#: so the very mark meaning "the figure is overleaf" was what stopped the
#: overleaf figure being found.
#:
#: The two backends disagree here and that is why this went unnoticed: PyMuPDF
#: drops the ornament, pypdfium2 returns it as a word. Anything relying on one
#: backend's text will not see the problem at all.
#:
#: MEASURED over the 9-document corpus (485 pages), because the obvious wider
#: rule is actively harmful. Stripping any leading punctuation unblocks 21
#: lines, of which only 2 are captions -- the other 19 are parenthesised
#: CITATIONS ("(Figure 7), whereas ...", "(Fig. 3.3 ) (Kadler et al. 1996 )"),
#: exactly what this module exists to keep out. So "(" and "[" are pointedly
#: NOT in this set: they mark a citation, not an ornament. Restricted to
#: geometric shapes, dingbats and bullets, it unblocks 2 lines and both are
#: real captions.
ORNAMENT_PREFIX = re.compile(
    "^["
    "\\s"
    "■-◿"      # geometric shapes, including U+25C0 BLACK LEFT-POINTING TRIANGLE
    "☀-➿"      # miscellaneous symbols and dingbats
    "•‣"       # bullet, triangular bullet
    "]+"
)

#: Words further apart than this many times the taller word's height are in
#: DIFFERENT COLUMNS, not the same line. Without this, a two-column paper
#: interleaves both columns into one line at each y, and a caption starting
#: "Fig. 1 …" is prefixed with the neighbouring column's prose — so it no
#: longer starts with a label and vanishes from the scan.
#:
#: The same factor `pdf.base.group_words_into_lines` uses: word gaps are about
#: 0.3x the text height, column gutters 1.5-2x. **Until v6.4.0 this was 6% of
#: the page width, 35.7 pt on an A4-wide page, while a two-column gutter is
#: about 18 pt, so the split never fired there.** Captions were found anyway
#: only because the old, gap-erasing word boxes happened to put the two
#: columns' lines into different rows; exact boxes exposed it (Collagen
#: structure p16 "Figure 10", Silberbush p3 "Figure 2": eval/word_boxes/GATE.md).
COLUMN_GAP_HEIGHTS = 1.5

#: Words whose BASELINES are within this distance of the row's first word
#: share a row, when the backend reports baselines (see `_row_level`). On one
#: printed line they agree exactly; two column grids differ by >= 2 pt
#: (book p21: 2.05), and a bold label set a third of a point off still joins.
BASELINE_TOLERANCE_PT = 1.0

#: A run whose baseline is less than this fraction of the line's text height
#: from a line's baseline, inside its span, is a superscript or subscript of
#: that line (`_is_fragment_of`). The next line is a full pitch (> 1.0) away.
FRAGMENT_BASELINE_SHIFT = 0.5

#: Words whose box tops are within this distance of the row's first word
#: share a row (before columns are split), when baselines are unknown.
ROW_TOLERANCE_PT = 3.0

#: A narrow gutter: a gap wider than this many text heights (an ordinary word
#: space is ~0.3) between words whose tops differ by more than
#: `GRID_SHIFT_PT` is a column boundary. Springer's side captions: 11.4 pt
#: gutter at ~10 pt text, baselines 2.05 pt off the body's.
GRID_GAP_HEIGHTS = 0.6
GRID_SHIFT_PT = 1.5


@dataclass(frozen=True)
class LabelLine:
    """
    One line of page text that begins with a figure label.

    Attributes:
        printed: the label as printed, e.g. "Fig. 2.1".
        key: the normalized matching key, e.g. "figure 2.1".
        text: the full line, which is the start of the caption itself.
        rect: (x0, y0, x1, y1) of the line, in the same units as the figures.
        starts_a_block: True when no body line runs directly into this one
            from above at the same left margin. A caption begins a block of
            text; a sentence that happens to open with "Figure 6 and Video S5
            show..." is the continuation of a paragraph. Only used by the
            last-resort pairing in `_adopt_orphan_captions`, which is the one
            place that cannot rely on distance to tell them apart.
    """

    printed: str
    key: str
    text: str
    rect: Tuple[float, float, float, float]
    starts_a_block: bool = True


@dataclass(frozen=True)
class LabelAssignment:
    """
    The outcome for one figure crop.

    Attributes:
        printed: label as printed, or None when nothing could be established.
        key: normalized key, or None.
        caption: the caption as read from the text layer — the whole block
            when `text_lines` was supplied, otherwise its first line only.
        opening: the caption's FIRST line alone, which is the part a
            detector-supplied caption is missing when it begins part way
            down. Kept separate because the two are used for different
            repairs: see `figures._should_replace_caption`.
        shared_with: how many crops on the page carry this same label. Greater
            than 1 means these crops are PANELS OF ONE PRINTED FIGURE.
        distance: gap in page units between the crop and its caption line,
            kept so a document-level pass can resolve competing claims.
        bare_tag: True when the line paired with the crop is a BARE TAG, a
            line holding only the label ("Fig. 4") printed right under its
            figure, with the legend set further down (ledger T27). The
            strongest evidence of which figure a crop is.
        beside: True when the caption was found BESIDE the crop, in a legend
            column level with its top (ledger T28, `_side_caption`).
        two_columns: True when the caption was read down one column and then
            down a second one to its right.
    """

    printed: Optional[str]
    key: Optional[str]
    caption: str
    shared_with: int
    distance: float
    opening: str = ""
    bare_tag: bool = False
    beside: bool = False
    two_columns: bool = False


def label_words(page) -> List[tuple]:
    """
    The page's upright words as `build_text_lines` takes them.

    `(text, x0, y0, x1, y1, baseline)`. Rotated words (the "Downloaded from"
    stamp down the margin) are not caption text, and one sitting beside a
    caption ended it after its first line (eval/word_boxes/GATE.md,
    Addendum 5), so they are left out here, once, for every caller.
    """
    from src.processing.pdf.base import looks_horizontal
    return [(w.text, w.rect.x0, w.rect.y0, w.rect.x1, w.rect.y1, w.baseline)
            for w in page.words() if looks_horizontal(w)]


def build_text_lines(words: Sequence[Tuple[str, float, float, float, float]],
                     page_width: float,
                     ) -> List[Tuple[str, float, float, float, float]]:
    """
    Group words into text lines, keeping columns apart.

    For biology researchers: a research paper is usually printed in two
    columns, so at any given height there are words from BOTH columns at the
    same distance down the page. Joining everything at one height into a
    single line produces nonsense — the left column's prose runs straight into
    the right column's caption — and a caption that no longer *starts* with
    "Fig. 1" becomes invisible to the scan. So words are grouped by height
    and then split wherever a horizontal gap is wide enough to be a column
    boundary.

    Two splits, because columns are told apart in two ways:

    1. a gap wider than `COLUMN_GAP_HEIGHTS` text heights (a normal gutter);
    2. a gap wider than an ordinary word space (`GRID_GAP_HEIGHTS`) whose two
       sides sit on DIFFERENT LINE GRIDS (box tops more than `GRID_SHIFT_PT`
       apart). This is a narrow gutter: Springer prints figure captions in a
       side column 11.4 pt from the body text, and the caption's baselines
       run 2 pt off the body's (book p21, "Fig. 2.3").

    A printed line whose words straddle the row tolerance (its first words in
    one row, the rest in the next) is then rejoined: see
    `_rejoin_straddling_lines`.

    Args:
        words: `(text, x0, y0, x1, y1)` per word, in page units, optionally
            with a sixth element, the word's baseline (`label_words`).
        page_width: the page's width. Kept for its callers; since v6.4.0 the
            column gap is measured in text heights (`COLUMN_GAP_HEIGHTS`).

    Returns:
        `(text, x0, y0, x1, y1)` per line, top-to-bottom then left-to-right.
    """
    if not words:
        return []

    rows_of_runs = []
    for row in _group_rows(words):
        # Reading order is left-to-right, and the grouping cannot supply
        # it: words are sorted by (y, x) globally, so a word sitting a third
        # of a point lower than its neighbours sorts AFTER all of them. A bold
        # "Fig. 1" set slightly off the baseline of its own caption therefore
        # lands at the END of the line — the caption stops beginning with its
        # label, and the whole scan misses it. Measured: this alone accounted
        # for 35 of the 50 trusted captions being lost.
        row = sorted(row, key=lambda w: w[1])
        runs, run = [], [row[0]]
        for previous, word in zip(row, row[1:]):
            if _starts_new_column(previous, word):
                runs.append(run)
                run = [word]
            else:
                run.append(word)
        runs.append(run)
        rows_of_runs.append(runs)

    _rejoin_straddling_lines(rows_of_runs)
    if _uses_baselines(rows_of_runs):
        # Grouped by baseline, a superscript or subscript ("NH3+", the ring
        # of a split "A˚") sits on its own baseline and forms a row of its
        # own; fold it back into the line it is printed inside. ANY row, not
        # only the next one: on a two-column page the rows of the two columns
        # interleave, so a fragment's own line is often two rows away.
        _absorb_fragments(rows_of_runs)
    return [_as_line(run) for runs in rows_of_runs for run in runs]


def find_label_lines(lines: Sequence[Tuple[str, float, float, float, float]]
                     ) -> List[LabelLine]:
    """
    Pick out the text lines that begin with a figure label.

    For biology researchers: given every line of text on a page, this returns
    the ones that look like the start of a figure caption — "Fig. 2.1
    Hierarchical structure of tendon…". A line that merely *mentions* a figure
    part-way through is not returned, because `parse_printed_label` only reads
    the beginning of the text.

    A leading typographic ORNAMENT is stripped first — see `ORNAMENT_PREFIX`.

    Args:
        lines: `(text, x0, y0, x1, y1)` per line, in page units.

    Returns:
        One `LabelLine` per caption-looking line, page order preserved. Its
        text carries no leading ornament, so the caption stored downstream
        begins at the label.
    """
    found: List[LabelLine] = []
    for text, x0, y0, x1, y1 in lines:
        cleaned = ORNAMENT_PREFIX.sub("", text)
        printed, key = parse_printed_label(cleaned)
        if printed and key:
            found.append(LabelLine(
                printed=printed, key=key, text=cleaned,
                rect=(x0, y0, x1, y1),
                starts_a_block=_starts_a_block((x0, y0, x1, y1), lines),
            ))
    return found


#: How far below one caption line the next may begin, as a multiple of the
#: line's own height, and still belong to the same caption. Captions are set
#: solid like body text; the gap to the paragraph AFTER a caption is larger.
CAPTION_LINE_GAP = 1.8

#: How far a continuation line's left edge may sit from the caption's own left
#: margin, in page units. Journals indent nothing inside a caption, but the
#: line reconstruction wobbles by a point or two, and some captions carry a
#: hanging first line.
CAPTION_MARGIN_TOLERANCE = 12.0

#: A line this short (non-space characters) inside a caption is a stray symbol
#: split from its line (a degree sign, a minus in a symbol font), stepped over
#: when typography decides where the caption ends.
FRAGMENT_MAX_CHARS = 3

#: A caption longer than this many lines is not a caption -- the walk has run
#: into body text. Measured: the longest real caption in the 9-document corpus
#: is 21 lines (the tendon volume's Fig. 3.5), so this leaves generous room
#: while still bounding a runaway.
MAX_CAPTION_LINES = 40

#: With typography the body text ends the caption, so the limit only bounds a
#: page where that fails. A legend in a narrow column can pass 40 lines (Cell
#: Reports, PMC5792449 Fig. 7: cut at line 40 with 12% still to come).
MAX_CAPTION_LINES_WITH_TYPOGRAPHY = 80

#: How far a second caption column's x-height may sit from the first
#: column's legend lines and still be the same legend (the 6% of
#: `text_style.SIZE_CHANGE`).
SECOND_COLUMN_SIZE_CHANGE = 0.06


#: A change from the legend's font to the article's, after a gap of more than
#: this many text heights, ends the legend whatever the size: Nature
#: Communications sets Methods smaller than the body (PMC7455562 Fig. 6, gap
#: 1.3 heights). Under a bold TITLE the legend may be in the article's font,
#: but follows at the ordinary line spacing.
FONT_CHANGE_GAP = 0.9

#: After a finished sentence, a line this many times the legend's own line
#: pitch below ends it; after an unfinished one, FOOT_PITCH times
#: (`_ends_before_a_wider_space`).
WIDER_PITCH = 1.6
FOOT_PITCH = 1.8

#: A line in capitals this many times taller than the one above it is a section
#: heading with its ornament ("\u25a0 RESULTS AND DISCUSSION", ACS). Height alone
#: is not enough: a formula makes a legend line as tall (PMC11991728 Fig 1).
TALL_LINE = 2.0

#: A label set apart from its legend on one line ("Fig. 5.   Structure of
#: ...", PNAS): at most this many text heights between them.
BARE_TAG_GAP = 3.0

#: What follows the number when a legend line merely BEGINS with a citation:
#: "(Extended Data | Figs. 1 and 2). The bottom colour bar ...".
CITED_LABEL = re.compile(r"\s*(?:[a-z]\b\s*)?(?:[,)\]]|(?!continue)[a-z]{2,})")
SENTENCE_END = re.compile(r"[.!?][\s)\]”\"’']*$")

#: A legend column beside a figure has at least this many lines before its
#: rest is looked for below the figure (`_rest_below_the_figure`).
MIN_SIDE_COLUMN_LINES = 5

#: Pieces of one printed line (`join_split_rows`): they share at least this
#: much of the shorter piece's height, and the space between them is at most
#: this many text heights (a word space; a column gutter is 1.5 or more).
SPLIT_ROW_OVERLAP = 0.5
SPLIT_ROW_GAP = 0.8


def harvest_caption_block(
    label_line: LabelLine,
    lines: Sequence[Tuple[str, float, float, float, float]],
    typography=None,
) -> str:
    """
    Read a whole caption out of the text layer, not just its first line.

    For biology researchers: the layout detector draws a box around what it
    thinks the caption is, and that box very often starts PART WAY DOWN the
    caption. The stored caption then begins mid-sentence -- "respective
    overlaps and gaps in the fibril. (b) ..." -- and the opening sentence that
    says what the figure actually shows, "Fig. 2.2 Fibril-forming collagens
    and their assembly", is missing. That opening is exactly the part a search
    needs, so 26 of this corpus's 107 captions are unsearchable for their own
    subject.

    The page's text layer has the caption whole. This walks down from the
    label line, taking each following line while it still reads as the same
    block, and stops at the first sign that the caption has ended:

    * a vertical gap larger than `CAPTION_LINE_GAP` -- a new paragraph;
    * a left margin outside `CAPTION_MARGIN_TOLERANCE` -- a different column
      or a different element;
    * a line that begins a caption of its OWN -- the next figure;
    * a line set in the document's BODY type, when `typography` is given --
      the article resuming right after the caption, at the same spacing and
      margin, which none of the geometric stops can see (see
      `utils/text_style.py`; 9 captions in the corpus ran on into body prose
      without it);
    * a line that is only a link (PLOS prints the figure's DOI under it);
    * `MAX_CAPTION_LINES`, so a page whose layout defeats all of these cannot
      swallow the rest of the article.

    A caption set in two columns is read column by column: when typography
    shows a second column starting level with the label in the legend's own
    font and size, the walk continues down it (`_second_caption_column`).

    With `typography`, a stray symbol line (`FRAGMENT_MAX_CHARS` or fewer,
    such as a degree sign split from its number) is stepped over. Without it
    such a line still stops the walk, because there it was sometimes the only
    thing ending a caption before body text (Collagen structure Fig. 7).

    Args:
        label_line: the caption's opening line, from `find_label_lines`.
        lines: every text line on the page, as `build_text_lines` returns them.
        typography: a `text_style.PageTypography` for this page, or None to
            use the geometric stops alone.

    Returns:
        The caption as one space-joined string, beginning at its label. Never
        empty: at worst it is the label line alone, which is what the caller
        had before.
    """
    return join_caption_lines(harvest_caption_lines(label_line, lines, typography))


def harvest_caption_lines(
    label_line: LabelLine,
    lines: Sequence[Tuple[str, float, float, float, float]],
    typography=None,
) -> List[Tuple[str, float, float, float, float]]:
    """
    The lines `harvest_caption_block` joins, with their boxes: the label line
    first, in reading order. `utils/caption_continuation.py` needs the boxes
    to see whether a caption ran into the foot of its page.
    """
    lines = join_split_rows(lines)
    label_line = narrowed_to_column(label_line, lines)
    start = _line_holding(label_line, lines)
    caption_style = typography.style_in(label_line.rect) if typography else None
    below = _lines_below(label_line, lines)
    limit = MAX_CAPTION_LINES_WITH_TYPOGRAPHY if typography else MAX_CAPTION_LINES
    first_column = _walk_caption_column(start[1:], below, typography,
                                        caption_style, limit - 1, start[0])
    collected = [start] + first_column
    if typography is not None:
        collected += _rest_below_the_figure(start, first_column, lines, below,
                                            typography, caption_style)

    # A caption set in TWO columns (Nature Communications sets long legends
    # across the page foot): its second column starts level with the label.
    second = _second_caption_column(replace(label_line, rect=start[1:]), lines,
                                    first_column, typography)
    if second is not None:
        room = limit - len(collected) - 1
        collected.append(second)
        collected += _walk_caption_column(second[1:], below, typography,
                                          caption_style, room, second[0])
    return collected


def join_caption_lines(lines: Sequence[Tuple[str, float, float, float, float]]) -> str:
    """Caption lines as one space-joined string."""
    return " ".join(line[0].strip() for line in lines if line[0].strip())


def join_split_rows(lines: Sequence[Tuple[str, float, float, float, float]]
                    ) -> List[Tuple[str, float, float, float, float]]:
    """
    Put back together a printed line that `build_text_lines` left in pieces.

    For biology researchers: a superscript or a symbol ("(B) Ca2+ e-induced |
    NFAT luciferase ...", "*p < 0.01") is set a point or two off its line, and
    the line can come back as two or three pieces. The later piece starts far
    from the legend's left margin, which read as "a different element", and the
    legend stopped there. Pieces of one line share its height and are no more
    than a word space apart (`SPLIT_ROW_GAP`); columns are further apart.
    """
    joined: List[list] = []
    for line in sorted(lines, key=lambda l: l[1]):
        host = next((other for other in joined if _continues_row(other, line)), None)
        if host is None:
            joined.append(list(line[:5]))
            continue
        host[0] = f"{host[0].rstrip()} {line[0].lstrip()}"
        host[2], host[3], host[4] = min(host[2], line[2]), max(host[3], line[3]), max(host[4], line[4])
    return sorted((tuple(line) for line in joined), key=lambda l: (l[2], l[1]))


def _continues_row(left: Sequence, right: Sequence) -> bool:
    """Whether `right` is the next piece of the printed line `left` is part of."""
    shorter = min(left[4] - left[2], right[4] - right[2])
    shared = min(left[4], right[4]) - max(left[2], right[2])
    if shorter <= 0 or shared < SPLIT_ROW_OVERLAP * shorter:
        return False
    return -1.0 <= right[1] - left[3] <= SPLIT_ROW_GAP * shorter


def _line_holding(label_line: LabelLine, lines: Sequence[tuple]) -> tuple:
    """
    The (rejoined) line the label line is part of, else the label line itself.
    A bare label set apart from its legend ("Fig. 5.   Structure of ...", PNAS)
    takes the rest of its row.
    """
    x0, y0, x1, y1 = label_line.rect
    if _is_bare_tag(label_line):
        row = [line for line in lines if line[1] > x1 and line[1] - x1 <= BARE_TAG_GAP * (y1 - y0)
               and min(y1, line[4]) - max(y0, line[2]) >= SPLIT_ROW_OVERLAP * min(y1 - y0, line[4] - line[2])]
        if row:
            text, rx0, ry0, rx1, ry1 = min(row, key=lambda line: line[1])
            return (f"{label_line.text.strip()} {text}", x0, min(y0, ry0), rx1, max(y1, ry1))
    for line in lines:
        if line[0].startswith(label_line.text) and abs(line[1] - x0) < 0.5 and line[2] <= y0 and line[4] >= y1:
            return line
    return (label_line.text, x0, y0, x1, y1)


def _walk_caption_column(start_rect: Tuple[float, float, float, float],
                         below: Sequence[Tuple[str, float, float, float, float]],
                         typography, caption_style, max_lines: int,
                         start_text: str = "."
                         ) -> List[Tuple[str, float, float, float, float]]:
    """
    The caption lines in ONE column, walking down from `start_rect` (the
    label line, or a second column's first line) until a stop fires; see
    `harvest_caption_block` for the stops.
    """
    left = start_rect[0]
    previous = start_rect
    previous_text = start_text
    taken: List[Tuple[str, float, float, float, float]] = []
    for line in below:
        text, x0, y0, x1, y1 = line
        if y0 <= start_rect[1]:
            continue                                # at or above the start
        if _horizontal_overlap(start_rect, (x0, y0, x1, y1)) == 0.0:
            # Another column, beside the caption: not part of it, and not a
            # reason to stop either. Until v6.4.0 such a line ended the
            # caption; that went unnoticed only because the old line builder
            # fused the two columns into one line (eval/word_boxes/GATE.md,
            # Addendum 5a).
            continue
        if typography is not None:
            if len(text.replace(" ", "")) <= FRAGMENT_MAX_CHARS:
                continue                            # a stray symbol, not a line
            style = typography.style_in((x0, y0, x1, y1))
            if (typography.is_body_text(style, caption_style)
                    and not _unsized_legend_line(style, taken, typography)):
                break                               # the article resumes
            if (y0 - previous[3] > (y1 - y0) * FONT_CHANGE_GAP
                    and _returns_to_body_font(style, typography.style_in(previous), typography)):
                break                               # small-print article text
        if (y0 - previous[3] > (y1 - y0) * CAPTION_LINE_GAP
                or _ends_before_a_wider_space(line, taken)):
            break                                   # a new paragraph begins
        if y1 - y0 > TALL_LINE * (previous[3] - previous[1]) and _reads_like_a_heading(text):
            break                                   # a section heading
        if abs(x0 - left) > CAPTION_MARGIN_TOLERANCE:
            if _stands_inside_a_line(line, below, left):
                continue                            # a root sign, not a line
            break                                   # a different element in this column
        if _is_bare_url(text):
            break                                   # PLOS's figure DOI line
        if _opens_another_caption(text, previous_text):
            break                                   # the next figure's caption
        taken.append(line)
        previous_text = text
        previous = (x0, y0, x1, y1)
        if len(taken) >= max_lines:
            break
    return taken


def _rest_below_the_figure(start: tuple, column: Sequence[tuple], lines: Sequence[tuple],
                           below: Sequence[tuple], typography, caption_style) -> List[tuple]:
    """
    The full-width rest of a legend that began in a narrow column beside its figure.

    For biology researchers: Cell Press and PNAS start a long legend beside
    the figure and, once the column reaches the figure's foot, go on across
    the page, further left. Taken only when the line follows the column at the
    ordinary line spacing, starts to the column's left, is in the legend's own
    type, opens no label and has no such line directly above it.
    """
    if len(column) < MIN_SIDE_COLUMN_LINES:
        return []
    last = column[-1]
    legend = next((style for style in (typography.style_in(line[1:]) for line in reversed(column))
                   if style is not None and style.x_height), None)
    if legend is None:
        return []
    for line in below:
        text, x0, y0, x1, y1 = line
        height = y1 - y0
        if y0 <= last[2] + height / 2 or x0 >= start[1] - CAPTION_MARGIN_TOLERANCE:
            continue
        if y0 - last[4] > FONT_CHANGE_GAP * height:
            return []
        above_it = [other for other in lines if other is not line and other not in column
                    and other[2] < y0 - height / 2]
        if (not _in_style(typography, line[1:], legend)
                or parse_printed_label(ORNAMENT_PREFIX.sub("", text))[0]
                or _continues_a_line_above(line, above_it, typography, legend)):
            continue
        return [line] + _walk_caption_column(line[1:], below, typography, caption_style,
                                             MAX_CAPTION_LINES, text)
    return []


def _ends_before_a_wider_space(line: tuple, taken: Sequence[tuple]) -> bool:
    """
    The legend's last sentence is finished and `line` stands further off than its lines do.

    Science Advances prints its running foot in the legend's own type, 2 line
    pitches under the legend: too near for `CAPTION_LINE_GAP`.
    """
    if len(taken) < 3:
        return False
    pitch = statistics.median(b[2] - a[2] for a, b in zip(taken, taken[1:]))
    limit = WIDER_PITCH if SENTENCE_END.search(taken[-1][0]) else FOOT_PITCH
    return line[2] - taken[-1][2] > limit * pitch


def _reads_like_a_heading(text: str) -> bool:
    """A few words, all in capitals."""
    letters = [c for c in text if c.isalpha()]
    return len(letters) >= 5 and len(text.split()) <= 8 and all(c.isupper() for c in letters)


def _stands_inside_a_line(line: tuple, below: Sequence[tuple], left: float) -> bool:
    """A piece printed within the width and height of a line at the legend's margin."""
    _, x0, y0, x1, y1 = line
    return any(other is not line and abs(other[1] - left) <= CAPTION_MARGIN_TOLERANCE
               and other[1] < x0 and x1 < other[3] and other[2] < y1 and y0 < other[4]
               for other in below)


def _opens_another_caption(text: str, previous_text: str) -> bool:
    """
    The line opens a caption of its own, rather than carrying on a sentence
    whose next words happen to be "Figs. 1 and 2)" (PMC9849139 Fig. 2).
    """
    clean = ORNAMENT_PREFIX.sub("", text)
    if not parse_printed_label(clean)[0]:
        return False
    if SENTENCE_END.search(previous_text):
        return True
    number = re.search(r"\d+", clean)
    return number is None or not CITED_LABEL.match(clean[number.end():])


def _returns_to_body_font(style, before, typography) -> bool:
    """The line is in the article's font and the legend line above it is not."""
    body = typography.body.font
    return style is not None and before is not None and style.font == body != before.font


def _unsized_legend_line(style, taken: Sequence[tuple], typography) -> bool:
    """
    A line whose size cannot be measured, in the font the legend is set in.

    "CD19+ CD93+ IgMhi CD23-; T2, ..." has too few lower-case letters to give a
    height. Where the legend is the body's font in a smaller size, the font
    alone then said "body text" and the legend stopped mid-list.
    """
    if style is None or style.x_height:
        return False
    if not taken:
        return True                 # right under the title: nothing yet says "body"
    before = typography.style_in(taken[-1][1:])
    return (before is not None and before.font == style.font
            and bool(before.x_height or _unsized_legend_line(before, taken[:-1], typography)))


def _second_caption_column(label_line: LabelLine,
                           lines: Sequence[Tuple[str, float, float, float, float]],
                           first_column: Sequence[Tuple[str, float, float, float, float]],
                           typography) -> Optional[Tuple[str, float, float, float, float]]:
    """
    The first line of a caption's second column, or None.

    Only with typography, and only when the line (1) sits to the right of the
    label line, (2) starts level with it (within one line height), (3) does
    not open a caption of its own, (4) is set in the SAME font and size as
    the caption's own legend lines (the first column's last line), and (5)
    does not CONTINUE a legend-style line just above it. Body text beside a
    one-column caption fails (4). Another figure's caption running down the
    next column fails (5): its label sits higher up, so the line level with
    ours is a continuation (Collagen structure p19, Silberbush p5).
    """
    if typography is None or not first_column:
        return None
    # The LAST line of the first column: a title in bold can fill the first
    # two lines, and the second column is set in the legend's own type.
    legend = typography.style_in(first_column[-1][1:])
    if legend is None or not legend.x_height:
        return None
    lx0, ly0, lx1, ly1 = label_line.rect
    candidates = []
    for line in lines:
        text, x0, y0, x1, y1 = line
        if x0 <= lx1 or abs(y0 - ly0) > (ly1 - ly0):
            continue
        if parse_printed_label(ORNAMENT_PREFIX.sub("", text))[0]:
            continue
        if _in_style(typography, (x0, y0, x1, y1), legend) and                 not _continues_a_line_above(line, lines, typography, legend):
            candidates.append(line)
    return min(candidates, key=lambda line: line[1]) if candidates else None


def _in_style(typography, rect: Tuple[float, float, float, float], legend) -> bool:
    """Whether the text in `rect` is in the legend's font, at its size."""
    style = typography.style_in(rect)
    return (style is not None and style.font == legend.font and bool(style.x_height)
            and abs(style.x_height - legend.x_height)
            <= SECOND_COLUMN_SIZE_CHANGE * legend.x_height)


def _continues_a_line_above(line: Tuple[str, float, float, float, float],
                            lines: Sequence[Tuple[str, float, float, float, float]],
                            typography, legend) -> bool:
    """Whether a legend-style line, or another caption's LABEL line, sits just
    above `line` in its column: it is then the middle of something, not the
    top of a second column. (Collagen structure p19: Figure 13's label line,
    set a size larger than its legend, sits just above.)"""
    _, x0, y0, x1, y1 = line
    height = y1 - y0
    for above_text, ax0, ay0, ax1, ay1 in lines:
        # Tops, not a gap: line boxes overlap by a point or two (Silberbush
        # p5: the line above ends 2 pt below this one's top).
        if (ay0 < y0 - height / 2 and y0 - ay1 <= height * CAPTION_LINE_GAP
                and _horizontal_overlap((x0, y0, x1, y1), (ax0, ay0, ax1, ay1)) > 0
                and (_in_style(typography, (ax0, ay0, ax1, ay1), legend)
                     or parse_printed_label(ORNAMENT_PREFIX.sub("", above_text))[0])):
            return True
    return False


def _is_bare_url(text: str) -> bool:
    """A line that is nothing but a link ('https://doi.org/10.1371/...g001')."""
    return bool(re.fullmatch(r"\s*(?:https?://|doi:\s*|www\.)\S+\s*", text, re.I))


def _lines_below(label_line: LabelLine,
                 lines: Sequence[Tuple[str, float, float, float, float]]
                 ) -> List[Tuple[str, float, float, float, float]]:
    """The page's lines that sit below the label line, nearest first."""
    below = [line for line in lines if line[2] > label_line.rect[1]]
    return sorted(below, key=lambda line: (line[2], line[1]))



def assign_labels_on_page(
    figure_boxes: Sequence[Tuple[float, float, float, float]],
    label_lines: Sequence[LabelLine],
    page_height: float,
    logger: Optional[logging.Logger] = None,
    text_lines: Optional[Sequence[Tuple[str, float, float, float, float]]] = None,
    typography=None,
    read_bare_tags: bool = True,
    read_side_captions: bool = True,
) -> List[LabelAssignment]:
    """
    Attach each figure crop on a page to the caption it belongs to.

    For biology researchers: this is the step that rejoins panels. Each crop
    looks for the caption line directly beneath it — that is where a figure
    caption goes — and failing that, directly above (some journals caption
    above the figure). Several crops finding the SAME caption is not a
    conflict: it is the signal that they are panels of one printed figure, and
    they all get that figure's label.

    Args:
        figure_boxes: one `(x0, y0, x1, y1)` per crop, in page units.
        label_lines: caption-looking lines from `find_label_lines`.
        page_height: the page's height, for the adjacency limit.
        logger: optional logger.
        text_lines: every line on the page, from `build_text_lines`. When
            given, each assignment carries the WHOLE caption rather than only
            its first line — see `harvest_caption_block`. Omitting it keeps
            the first-line-only behaviour, which is all the geometry needs.
        typography: passed to `harvest_caption_block`, so a caption ends
            where the article's body type resumes.
        read_bare_tags: when a crop pairs with a bare tag ("Fig. 4" alone
            under the figure), read its caption from the legend line that
            opens with the same label further down, and mark the assignment
            `bare_tag` (ledger T27). False only in replays.
        read_side_captions: when a crop has no caption below or above it,
            look for one set beside it, level with its top (ledger T28,
            `_side_caption`). Needs `text_lines`. False only in replays.

    Returns:
        One `LabelAssignment` per crop, in the order the crops were given.
        Crops with nothing credible nearby come back with `printed=None` —
        the honest answer, and the one that cannot mislead a reader.
    """
    log = logger or logging.getLogger("FigureLabelPass")
    limit = page_height * MAX_GAP_FRACTION
    inside = page_height * CAPTION_OVERLAP_TOLERANCE
    label_lines = [line for line in label_lines if not _is_citation_inside_text(line)]

    picks: List[Optional[Tuple[LabelLine, float]]] = []
    beside_lines: List[LabelLine] = []
    for box in figure_boxes:
        pick = _nearest_caption(box, label_lines, limit, inside)
        if pick is None and read_side_captions and text_lines is not None:
            # Some journals set the legend in a column BESIDE the figure (T28).
            pick = _side_caption(box, label_lines, text_lines, inside)
            if pick is not None:
                beside_lines.append(pick[0])
        picks.append(pick)

    picks = _propagate_to_panels(figure_boxes, picks, label_lines)
    picks = _adopt_orphan_captions(figure_boxes, picks, label_lines)
    shared = _count_by_key(picks)

    assignments: List[LabelAssignment] = []
    for box, pick in zip(figure_boxes, picks):
        if pick is None:
            assignments.append(LabelAssignment(None, None, "", 0, float("inf")))
            continue
        line, gap = pick
        bare = read_bare_tags and _is_bare_tag(line)
        # A bare tag carries no legend of its own; the legend line with the
        # same label below it does. Without one, the tag itself is read.
        source = (_legend_for_tag(line, label_lines, 2 * limit) or line) if bare else line
        taken = ([] if text_lines is None
                 else harvest_caption_lines(source, text_lines, typography))
        caption = join_caption_lines(taken) if taken else source.text
        assignments.append(LabelAssignment(
            printed=line.printed, key=line.key, caption=caption,
            shared_with=shared[line.key], distance=gap,
            opening=narrowed_to_column(source, text_lines or ()).text,
            bare_tag=bare,
            beside=any(line is other for other in beside_lines),
            two_columns=reads_in_two_columns(taken),
        ))

    for key, count in shared.items():
        if count > 1:
            log.debug("%d crops share %s — panels of one printed figure",
                      count, key)
    return assignments


def resolve_across_document(
    per_page: Dict[int, List[LabelAssignment]],
    logger: Optional[logging.Logger] = None,
) -> Dict[int, List[LabelAssignment]]:
    """
    Drop labels that two pages both claim — a citation beat a caption.

    For biology researchers: a printed figure is captioned once but may be
    mentioned on many pages. If "Figure 3" is claimed on two different pages,
    at most one of those is the real caption, so the closer claim keeps it and
    the other is cleared. Clearing is deliberate: an unlabelled figure can be
    fixed later, a figure labelled with someone else's number cannot be
    noticed at all.

    Args:
        per_page: page number -> the assignments from `assign_labels_on_page`.
        logger: optional logger.

    Returns:
        The same structure with losing claims replaced by empty assignments.
    """
    log = logger or logging.getLogger("FigureLabelPass")

    best: Dict[str, Tuple[int, float]] = {}
    for page, assignments in per_page.items():
        for assignment in assignments:
            if not assignment.key:
                continue
            current = best.get(assignment.key)
            if current is None or assignment.distance < current[1]:
                best[assignment.key] = (page, assignment.distance)

    resolved: Dict[int, List[LabelAssignment]] = {}
    for page, assignments in per_page.items():
        kept: List[LabelAssignment] = []
        for assignment in assignments:
            if assignment.key and best[assignment.key][0] != page:
                log.info("p%d: dropping %s — page %d has a closer claim, so "
                         "this one is a citation, not a caption.",
                         page, assignment.printed, best[assignment.key][0])
                kept.append(LabelAssignment(None, None, "", 0, float("inf")))
            else:
                kept.append(assignment)
        resolved[page] = kept
    return resolved


# ---------------------------------------------------------------------------
# Geometry helpers (after the main functions, per CLAUDE.md)
# ---------------------------------------------------------------------------

def _is_citation_inside_text(line: LabelLine) -> bool:
    """
    A line in the middle of a text that opens with the end of a citation:
    "... (see Supplementary | Fig. 2). b Distance-time plots ..." (PMC11043347).
    """
    return not line.starts_a_block and bool(re.match(r"\D{0,12}\d+[a-z]?\s*[)\]]", line.text))


def _is_bare_tag(line: LabelLine) -> bool:
    """True when the line holds its figure label and nothing else ("Fig. 4", "Fig. 4.")."""
    return line.text.strip().rstrip(".:|").strip() == line.printed.rstrip(".:|").strip()


def _legend_for_tag(tag: LabelLine,
                    label_lines: Sequence[LabelLine],
                    reach: float) -> Optional[LabelLine]:
    """
    The legend line that opens with a bare tag's own label, nearest below it.

    For biology researchers: some journals print a short tag ("Fig. 4")
    under each figure and the full legends together further down ("Fig. 4. A
    Y-shaped cartilage ..."). This finds that legend so the crop carries the
    description, not just the tag. Only lines below the tag and within
    `reach` count; another bare tag never does.
    """
    below = [line for line in label_lines
             if line is not tag and line.key == tag.key and not _is_bare_tag(line)
             and 0 <= line.rect[1] - tag.rect[1] <= reach]
    if not below:
        return None
    return min(below, key=lambda line: line.rect[1] - tag.rect[1])


def _side_caption(box: Tuple[float, float, float, float],
                  label_lines: Sequence[LabelLine],
                  text_lines: Sequence[Tuple[str, float, float, float, float]],
                  level: float) -> Optional[Tuple[LabelLine, float]]:
    """
    The caption set in a column BESIDE a crop, top-aligned with it (ledger T28).

    For biology researchers: J Cell Biol (and others) print some legends to
    the left or right of the figure, their first line level with the
    figure's top. Such a line overlaps the crop not at all sideways, so the
    below/above search never sees it. A line counts here when:

    * it begins a block of text (`starts_a_block`), so a body sentence that
      happens to open "Figure 3 shows..." mid-paragraph is not taken;
    * its top lies within `level` of the crop's top;
    * it lies wholly to the crop's left or right;
    * no other text line on its height lies between it and the crop.

    The nearest such line sideways wins. Its distance is the sideways gap,
    for `resolve_across_document`.
    """
    candidates: List[Tuple[float, LabelLine]] = []
    for line in label_lines:
        if not line.starts_a_block or abs(line.rect[1] - box[1]) > level:
            continue
        if line.rect[2] <= box[0]:
            gap_span = (line.rect[2], box[0])
        elif line.rect[0] >= box[2]:
            gap_span = (box[2], line.rect[0])
        else:
            continue
        if _text_between(line.rect, gap_span, text_lines):
            continue
        candidates.append((gap_span[1] - gap_span[0], line))
    if not candidates:
        return None
    candidates.sort(key=lambda pair: pair[0])
    return candidates[0][1], candidates[0][0]


def _text_between(rect: Sequence[float], gap_span: Tuple[float, float],
                  text_lines: Sequence[Tuple[str, float, float, float, float]]) -> bool:
    """True when any text line on `rect`'s height lies inside the sideways gap."""
    for _, x0, y0, x1, y1 in (line[:5] for line in text_lines):
        same_height = y0 < rect[3] and y1 > rect[1]
        if same_height and x0 >= gap_span[0] - 1 and x1 <= gap_span[1] + 1 \
                and (x0, y0, x1, y1) != tuple(rect):
            return True
    return False


def _nearest_caption(box: Tuple[float, float, float, float],
                     label_lines: Sequence[LabelLine],
                     limit: float,
                     inside: float) -> Optional[Tuple[LabelLine, float]]:
    """
    The caption line belonging to one crop: nearest below, else nearest above.

    Below is preferred because that is where a figure caption is printed. The
    `limit` keeps a citation elsewhere on the page out of reach; `inside`
    allows the caption to begin slightly WITHIN the crop, which it usually
    does because the crop was snapped outwards to whitespace.
    """
    below: List[Tuple[float, LabelLine]] = []
    above: List[Tuple[float, LabelLine]] = []

    for line in label_lines:
        if _horizontal_overlap(box, line.rect) < MIN_HORIZONTAL_OVERLAP:
            continue
        gap_below = line.rect[1] - box[3]
        gap_above = box[1] - line.rect[3]
        if -inside <= gap_below <= limit:
            below.append((max(gap_below, 0.0), line))
        elif -inside <= gap_above <= limit:
            above.append((max(gap_above, 0.0), line))

    for bucket in (below, above):
        if bucket:
            bucket.sort(key=lambda pair: pair[0])
            return bucket[0][1], bucket[0][0]
    return None


def _propagate_to_panels(
    figure_boxes: Sequence[Tuple[float, float, float, float]],
    picks: Sequence[Optional[Tuple[LabelLine, float]]],
    label_lines: Sequence[LabelLine],
) -> List[Optional[Tuple[LabelLine, float]]]:
    """
    Give an unlabelled crop the label of the figure it is a panel of.

    For biology researchers: a figure printed as "Fig. 11" with three stacked
    panels arrives as three crops, and only the bottom one — the one touching
    the caption — found that caption. The other two are the *same figure*.
    They cannot find the caption themselves because the panel in between puts
    it beyond the adjacency limit, so instead each unlabelled crop adopts the
    label of the nearest labelled crop BELOW it.

    THE GUARD THAT MAKES THIS SAFE: nothing is adopted across a caption line.
    If another figure's caption sits between the two crops, then the crops are
    on opposite sides of a figure boundary and are different figures. Without
    that check, every figure on a page would collapse into the last one.

    Args:
        figure_boxes: crop boxes, page units, in the caller's order.
        picks: what each crop found for itself; None where it found nothing.
        label_lines: every caption line on the page — the boundaries.

    Returns:
        A new picks list; crops that adopted a neighbour's label now carry it.
    """
    resolved = list(picks)
    order = sorted(range(len(figure_boxes)), key=lambda i: figure_boxes[i][1])

    for position, index in enumerate(order):
        if resolved[index] is not None:
            continue
        box = figure_boxes[index]

        for lower in order[position + 1:]:
            if resolved[lower] is None:
                continue
            owner = figure_boxes[lower]
            if _horizontal_overlap(box, owner) < MIN_HORIZONTAL_OVERLAP:
                continue
            if _a_caption_lies_between(box, owner, label_lines):
                break               # a different figure starts here
            # Distance stays the owner's: this crop's claim is exactly as
            # strong as the crop it belongs to, no stronger.
            resolved[index] = resolved[lower]
            break

    return resolved


def _adopt_orphan_captions(
    figure_boxes: Sequence[Tuple[float, float, float, float]],
    picks: Sequence[Optional[Tuple[LabelLine, float]]],
    label_lines: Sequence[LabelLine],
) -> List[Optional[Tuple[LabelLine, float]]]:
    """
    Pair a caption nobody claimed with the lone crop sitting above it.

    For biology researchers: the two tests above are geometric — a caption has
    to be CLOSE to its figure and SIDE BY SIDE with it. Both fail on real
    pages, for reasons that have nothing to do with the caption being wrong:

    * **A panel the detector could not see.** The `Collagen structure` review's
      page 5 prints Figure 4 as panels A, B and C, where panel C is a block of
      amino-acid *text*. The layout detector correctly reads C as text rather
      than as a picture, so no crop is made for it — and the 344pt of panel C
      now sitting between panels A/B and the caption puts the caption far
      outside the adjacency limit.
    * **A caption whose first line is a short bold title.** The same review's
      page 7 sets "Figure 5 Water-mediated hydrogen bonding in collagen" as a
      narrow heading over a full-width, five-panel figure. Only one panel was
      cropped, and it happens to sit to the RIGHT of that short heading, so
      the two share no horizontal span at all.

    This last pass therefore stops measuring distance and uses ORDER instead,
    which is the model stated at the top of this module: captions divide a
    page into bands, and the crops in a band belong to the caption that closes
    it. It is deliberately the last resort, and it is safe because of two
    restrictions that make it unable to disturb any pairing already made:

    1. **Only captions nobody claimed** are offered. A caption that a crop
       already paired with geometrically is never taken away from it.
    2. **Only crops that found nothing** can adopt. A crop with a label keeps
       it.

    So this can add pairings; by construction it cannot change or remove one.

    THE AMBIGUITY GUARD. A band holding more than one unlabelled crop is left
    alone. Those crops are either panels of one figure or several figures the
    detector merged, and nothing here can tell which — so the module's
    standing rule applies: an unplaceable figure stays unlabelled rather than
    being guessed at.

    Args:
        figure_boxes: crop boxes, page units, in the caller's order.
        picks: what each crop has after the geometric passes; None = nothing.
        label_lines: every caption line found on the page.

    Returns:
        A new picks list, with orphan captions adopted where unambiguous.
    """
    resolved = list(picks)
    if not label_lines:
        return resolved

    claimed = {pick[0].key for pick in resolved if pick is not None}
    ordered_lines = sorted(label_lines, key=lambda line: line.rect[1])

    # The band above each caption starts at the caption before it IN ITS OWN
    # COLUMN. A caption in the other column says nothing about where this one's
    # figure begins: on `Collagen structure` p19, "Figure 13" (right column) sat
    # 11 pt above "Figure 12" (left), shrank Figure 12's band to 3 pt and left
    # its own crop unlabelled (eval/orphan_captions/GATE.md, R3b).
    for position, line in enumerate(ordered_lines):
        if line.key not in claimed and line.starts_a_block:
            _adopt_within_band(figure_boxes, resolved, line,
                               _band_top(line, ordered_lines[:position]),
                               line.rect[1])
    return resolved


def _band_top(line: LabelLine, earlier: Sequence[LabelLine]) -> float:
    """Bottom of the nearest earlier caption line in the same column, else 0."""
    tops = [other.rect[3] for other in earlier
            if _horizontal_overlap(line.rect, other.rect) >= MIN_HORIZONTAL_OVERLAP]
    return max(tops, default=0.0)


def _adopt_within_band(
    figure_boxes: Sequence[Tuple[float, float, float, float]],
    resolved: List[Optional[Tuple[LabelLine, float]]],
    line: LabelLine,
    band_top: float,
    band_bottom: float,
) -> None:
    """
    Give `line` to the single unlabelled crop lying in its band, if there is one.

    A crop counts as being in the band when its vertical MIDPOINT is, which
    tolerates a crop snapped outwards into the caption above or below it.
    Mutates `resolved` in place; does nothing when the band holds zero crops
    or more than one.
    """
    candidates = []
    for index, box in enumerate(figure_boxes):
        if resolved[index] is not None:
            continue
        midpoint = (box[1] + box[3]) / 2.0
        if band_top <= midpoint <= band_bottom:
            candidates.append(index)

    if len(candidates) != 1:
        return
    index = candidates[0]
    # The distance recorded is the real gap to the caption, so a document-level
    # pass comparing claims still sees an honest — and deliberately weak —
    # number for a pairing that geometry alone would not have made.
    gap = max(line.rect[1] - figure_boxes[index][3], 0.0)
    resolved[index] = (line, gap)


#: How close a line directly above must be, as a multiple of its own height,
#: to count as running INTO the line below it. Body text is set solid: one
#: line follows the next at roughly its own height. A caption is separated
#: from whatever precedes it by the figure or by a paragraph break.
BLOCK_CONTINUATION_LINES = 1.6

#: How far two lines' left edges may differ, in page units, and still count as
#: the same margin. A few points of kerning, not an indent.
SAME_MARGIN_TOLERANCE = 3.0


def _starts_a_block(rect: Tuple[float, float, float, float],
                    lines: Sequence[Tuple[str, float, float, float, float]]
                    ) -> bool:
    """
    True when no paragraph runs directly into this line from above.

    For biology researchers: this separates a real caption from a sentence
    that merely opens with a figure's name. The `JRuberti` article's page 9
    carries the line "Figure 6 and Video S5 show a clear example of flow
    aggregation" -- which begins with a figure label, sits at the start of its
    line, and is nonetheless body prose, not a caption. What gives it away is
    that the previous line of the same paragraph ends immediately above it at
    the same left margin. A caption has whitespace or a figure above it.
    """
    x0, y0, _, y1 = rect
    height = max(y1 - y0, 1.0)
    for _, other_x0, other_y0, _, other_y1 in lines:
        if other_y1 > y0 or other_y0 >= y0:
            continue                          # not above this line
        if y0 - other_y1 > height * BLOCK_CONTINUATION_LINES:
            continue                          # too far above to be the same block
        if abs(other_x0 - x0) <= SAME_MARGIN_TOLERANCE:
            return False
    return True


def _a_caption_lies_between(upper: Sequence[float], lower: Sequence[float],
                            label_lines: Sequence[LabelLine]) -> bool:
    """True when a caption line separates two crops — so they are two figures."""
    top, bottom = upper[3], lower[1]
    for line in label_lines:
        if top < line.rect[1] < bottom and (
                _horizontal_overlap(upper, line.rect) >= MIN_HORIZONTAL_OVERLAP):
            return True
    return False


def _group_rows(words: Sequence[Tuple[str, float, float, float, float]]
                ) -> List[List[Tuple[str, float, float, float, float]]]:
    """
    Words at the same height, as rows (columns are separated afterwards).

    A word joins the current row when its top is within `ROW_TOLERANCE_PT` of
    the row's FIRST word (in top order). Chaining from the previous word was
    tried (2026-11-13) and REJECTED: it completed three truncated captions
    but ran four others on into body prose (eval/pypdfium5/FINDINGS.md).
    """
    level, tolerance = _row_level(words)
    ordered = sorted(words, key=lambda w: (round(level(w), 1), w[1]))
    rows: List[List[Tuple[str, float, float, float, float]]] = [[ordered[0]]]
    anchor = level(ordered[0])
    for word in ordered[1:]:
        if level(word) - anchor <= tolerance:
            rows[-1].append(word)
        else:
            rows.append([word])
            anchor = level(word)
    return rows


def _row_level(words: Sequence[tuple]):
    """
    What "the same height" means: the BASELINE when every word carries one.

    Box tops depend on each font's ascent, so on one printed line a degree
    sign, a symbol-font minus or a bold label start up to ~2.6 pt higher than
    their neighbours (pypdfium2 5.x). Against a fixed 3 pt tolerance that made
    row membership a coin flip, and a line cut in two ends its caption early.
    Baselines are exact on a line, whatever the fonts (Collagen structure p4:
    tops 388.0-392.3, baseline 395.69 for every word), and identical under
    pypdfium2 4.30 and 5.x. Words without a baseline (PyMuPDF, hand-built
    tuples) keep the box-top rule.

    Returns:
        (a function giving a word's level, the tolerance for one row).
    """
    if words and all(len(w) > 5 and w[5] is not None for w in words):
        return (lambda w: w[5]), BASELINE_TOLERANCE_PT
    return (lambda w: w[2]), ROW_TOLERANCE_PT


def _uses_baselines(rows_of_runs: List[List[list]]) -> bool:
    """True when the words carry baselines (see `_row_level`)."""
    return all(len(w) > 5 and w[5] is not None
               for runs in rows_of_runs for run in runs for w in run)


def _starts_new_column(previous: Tuple[str, float, float, float, float],
                       word: Tuple[str, float, float, float, float]) -> bool:
    """
    Does `word` begin a different column from `previous` (its left neighbour)?

    Yes for a gutter-wide gap, or for a gap wider than a word space between
    two different line grids. A superscript touches its word, and a word in
    another font on the same line differs in top by well under a point, so
    neither is split.
    """
    taller = max(previous[4] - previous[2], word[4] - word[2])
    gap = word[1] - previous[3]
    if gap > COLUMN_GAP_HEIGHTS * taller:
        return True
    other_grid = abs(word[2] - previous[2]) > GRID_SHIFT_PT
    return gap > GRID_GAP_HEIGHTS * taller and other_grid


def _rejoin_straddling_lines(rows_of_runs: List[List[list]]) -> None:
    """
    Rejoin a printed line that the row tolerance cut in two (in place).

    Rows are cut at a fixed distance from their first word, so a line whose
    words sit near that edge can be split: on book p21 (pypdfium2 5.x) the
    caption's "Fig. 2.3" joined the body line's row, 2.6 pt above, while
    "FACIT collagens ..." (3.08 pt) started the next row. Once the grid-shift
    split has separated "Fig. 2.3" from the body text, the two halves are
    rejoined when the second starts right after the first (no wider than a
    word space) on the same grid (tops within `GRID_SHIFT_PT`).
    """
    for upper, lower in zip(rows_of_runs, rows_of_runs[1:]):
        for run in upper:
            last = run[-1]
            for index, candidate in enumerate(lower):
                if _continues_line(last, candidate[0]):
                    run.extend(lower.pop(index))
                    break


def _absorb_fragments(rows_of_runs: List[List[list]]) -> None:
    """Move every run that is a fragment of a line in another row into that line."""
    for row in rows_of_runs:
        for run in list(row):
            host = next((line for other in rows_of_runs if other is not row
                         for line in other if _is_fragment_of(run, line)), None)
            if host is not None:
                host.extend(run)
                host.sort(key=lambda w: w[1])
                row.remove(run)


def _is_fragment_of(run: list, line: list) -> bool:
    """
    True when `run` is printed INSIDE `line`: a superscript or subscript.

    Shorter than the line, within its horizontal span, and on a baseline
    less than `FRAGMENT_BASELINE_SHIFT` of the line's text height away from
    the line's own. Raised and lowered characters sit 2-3 pt off their line;
    the next line of text sits a whole line pitch away. **Box overlap was
    tried first and failed**: under pypdfium2 5.x a symbol such as "H···O"
    has a box tall enough to reach over the next line, which was then
    folded into it (Collagen structure Fig. 5).
    """
    if len(run) >= len(line):
        return False
    left, right = run[0][1], max(w[3] for w in run)
    if left < line[0][1] or right > max(w[3] for w in line):
        return False
    height = statistics.median(w[4] - w[2] for w in line)
    shift = abs(statistics.median(w[5] for w in run) - statistics.median(w[5] for w in line))
    return shift < FRAGMENT_BASELINE_SHIFT * height


def _continues_line(last: Tuple[str, float, float, float, float],
                    first: Tuple[str, float, float, float, float]) -> bool:
    """True when `first` is the next word after `last` on one printed line."""
    taller = max(last[4] - last[2], first[4] - first[2])
    gap = first[1] - last[3]
    same_grid = abs(first[2] - last[2]) <= GRID_SHIFT_PT
    return same_grid and -1.0 <= gap <= GRID_GAP_HEIGHTS * taller


def _as_line(run):
    """Collapse a run of words into one line tuple."""
    return (" ".join(w[0] for w in run),
            min(w[1] for w in run), min(w[2] for w in run),
            max(w[3] for w in run), max(w[4] for w in run))


def _horizontal_overlap(first: Sequence[float], second: Sequence[float]) -> float:
    """Shared horizontal span, as a fraction of the narrower box."""
    overlap = min(first[2], second[2]) - max(first[0], second[0])
    if overlap <= 0:
        return 0.0
    narrower = min(first[2] - first[0], second[2] - second[0])
    return overlap / narrower if narrower > 0 else 0.0


def _count_by_key(picks: Sequence[Optional[Tuple[LabelLine, float]]]
                  ) -> Dict[str, int]:
    """How many crops chose each label — >1 means panels of one figure."""
    counts: Dict[str, int] = {}
    for pick in picks:
        if pick is not None:
            counts[pick[0].key] = counts.get(pick[0].key, 0) + 1
    return counts


# At the end: `legend_columns` builds on this module (its line tuples and label scan).
from src.processing.utils.legend_columns import narrowed_to_column, reads_in_two_columns  # noqa: E402
