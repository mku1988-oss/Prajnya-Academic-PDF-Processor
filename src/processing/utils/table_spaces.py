#!/usr/bin/env python3
"""
Put back the spaces the table reader drops inside cells (table fix T-D1).

For biology researchers: the model that reads a table from its crop often
writes a cell without some of its spaces: "2 (9.5%)" comes back as
"2(9.5%)", "Mean ± SD" as "Mean±SD", "Wnt 1" as "Wnt1", "CRC, HCC" as
"CRC,HCC". The characters are right; only spaces are lost. It is the
model's habit (its raw reads of 20 random library tables lose spaces in 45
of 338 cells that hold one; `eval/table_cells/SCOPE.md`). It matters: a
keyword search for "Wnt 1" does not find "Wnt1".

A born-digital PDF knows where the spaces are: its text layer stores the
words inside the table's box. This module puts a space into a cell only
where that text layer has a word boundary, and only when the match is
certain (`eval/table_cells/GATE.md`, researcher's decision 2026-12-12):

  * the cell's characters, spaces removed, are found among the box words
    joined without spaces, starting at the start of a word and ending at
    the end of a word;
  * every place they are found calls for the same spaces;
  * the cell has at least MIN_CELL_CHARACTERS characters and no tags.

A cell of several lines may stand apart in the text layer, because many PDFs
store a table row by row, with the next column's words between the cell's
lines. A cell found nowhere as a whole is therefore also tried as pieces on
successive lines (`_stacked_boundaries`, `eval/stacked_cells/GATE.md`).

Nothing else ever changes: no character is added, removed or replaced, and
no space is removed. A scanned page has no text layer, so its grid is
returned exactly as read.
"""

from __future__ import annotations

import html
import re
import unicodedata
from dataclasses import dataclass
from typing import FrozenSet, List, Optional, Sequence, Set, Tuple

#: One word boundary inside a match: its offset, and whether a PDF line ends there.
Boundary = Tuple[int, bool]

from .text_normalization import normalize_harvested_text

#: Shorter cells are left alone: "12" could be two neighbouring cells "1"
#: and "2" in the text layer, and a short cell has no space to lose anyway.
MIN_CELL_CHARACTERS = 3

#: One table cell: opening tag, content, closing tag.
_CELL = re.compile(r"(<t[dh]\b[^>]*>)(.*?)(</t[dh]\s*>)", re.DOTALL | re.IGNORECASE)

#: An HTML character reference ("&amp;", "&#x27;"), kept as written.
_ENTITY = re.compile(r"&(?:#[0-9]+|#[xX][0-9a-fA-F]+|[A-Za-z][A-Za-z0-9]*);")

#: Marks set as superscripts after a value ("4S+", "0.02**"): the PDF often
#: stores one as a word of its own, but it is not spaced in print.
_TRAILING_MARKS = frozenset("+*\u2020\u2021\u00a7\u00b6#\u2032\u2033'")

#: Characters a number is made of: a boundary between two of them, next to a
#: digit, splits one number ("98." + "0" in the PDF is 98.0 in print).
_NUMBER_PARTS = frozenset("0123456789.")

#: No space is put in front of these (round 2: a superscript before ")",
#: "kg/m2 )"); closing marks attach to what they close.
_CLOSING = frozenset(")]},;")

#: A cell that wraps right after one of these, or right before "_", is one
#: name broken across lines ("pCAGGS:ATOH1_" / "ires_GFP"), not two words.
_WRAPS_INSIDE_A_NAME = frozenset("_:/-")

#: A DNA/RNA sequence that wraps is one sequence, not two words (round 2,
#: amendment 2: "#FW:CAggTgg" / "CAggCAgg"). Letters on both sides of a
#: line break must all be nucleotide letters, at least this many each side.
_NUCLEOTIDES = frozenset("ACGTUNacgtun")
MIN_SEQUENCE_RUN = 4

#: A cell built from pieces on successive lines (eval/stacked_cells/GATE.md):
#: the most pieces, how many lines further down the next piece may stand, and
#: the fewest characters in a piece (a footnote mark stored apart has one).
MAX_PIECES = 6
MAX_LINES_DOWN = 3
MIN_PIECE_CHARACTERS = 2

#: Dash variants a reader and a PDF may write differently; one for matching.
_DASHES = dict.fromkeys(map(ord, "‐‑‒–—−﹣－"), "-")


def respace_grid(grid: Optional[str], box_text: Optional[str]) -> Optional[str]:
    """
    The grid with each cell's lost spaces put back from the PDF's own words.

    Args:
        grid: the table reader's HTML transcription (may be None or "").
        box_text: what the PDF prints inside the table's reading box
            ("" on a scan), one PDF line per text line (`"\n"` between
            lines) so line breaks can be told from gaps on one line.
            Cleaned here, so raw PDF text is fine.

    Returns:
        The grid, changed only by spaces inserted inside cells; the grid
        exactly as given when there is nothing to match against.
    """
    if not grid or not box_text or not box_text.strip():
        return grid
    words = _BoxWords.from_text(box_text)
    if not words.joined:
        return grid
    return _CELL.sub(lambda cell: cell.group(1) + _respace_cell(cell.group(2), words)
                     + cell.group(3), grid)


# --- helpers (after the main function, per CLAUDE.md) ----------------------

@dataclass(frozen=True)
class _BoxWords:
    """
    The box's words joined without spaces, where each word starts and ends,
    and which words begin a new PDF line.
    """

    joined: str
    starts: FrozenSet[int]
    ends: FrozenSet[int]
    line_starts: FrozenSet[int] = frozenset()
    lines: Tuple[Tuple[str, ...], ...] = ()          # each PDF line's folded words

    @classmethod
    def from_text(cls, box_text: str) -> "_BoxWords":
        """Clean the PDF text, split it into lines and words, fold each for matching."""
        # A line-end hyphen stored as a control character joins its word only
        # when a space follows it (as in `page.text_in`), not a line break.
        cleaned = normalize_harvested_text(box_text.replace("\x02\n", "\x02 "))
        parts: List[str] = []
        starts: Set[int] = set()
        ends: Set[int] = set()
        line_starts: Set[int] = set()
        lines: List[Tuple[str, ...]] = []
        position = 0
        for line in cleaned.split("\n"):
            first_on_line = True
            words_before = len(parts)
            for word in line.split():
                folded = "".join(_fold(character) for character in word)
                if not folded:
                    continue
                if first_on_line and parts:
                    line_starts.add(position)
                first_on_line = False
                starts.add(position)
                position += len(folded)
                ends.add(position)
                parts.append(folded)
            if len(parts) > words_before:
                lines.append(tuple(parts[words_before:]))
        return cls("".join(parts), frozenset(starts), frozenset(ends), frozenset(line_starts),
                   tuple(lines))


def _respace_cell(content: str, words: _BoxWords) -> str:
    """One cell's content with its lost spaces inserted, or unchanged."""
    if "<" in content:
        return content                       # tagged content (<br>, <sup>): left
    tokens = _cell_tokens(content)
    letters = [index for index, token in enumerate(tokens) if not _is_space(token)]
    key, offsets = _matching_key(tokens, letters)
    if len(letters) < MIN_CELL_CHARACTERS or not key:
        return content
    found = (_agreed_boundaries(key, words) if key in words.joined
             else _stacked_boundaries(key, words.lines))
    if not found:
        return content
    offsets_found = frozenset(offset for offset, _ in found)
    boundaries = frozenset(offset for offset, line_break in found
                           if _is_real_space(key, offset, offsets_found, line_break))
    if not boundaries:
        return content
    return _insert_spaces(tokens, letters, offsets, boundaries)


def _cell_tokens(content: str) -> List[str]:
    """The cell split into characters, an HTML entity counting as one."""
    tokens: List[str] = []
    position = 0
    for entity in _ENTITY.finditer(content):
        tokens.extend(content[position:entity.start()])
        tokens.append(entity.group(0))
        position = entity.end()
    tokens.extend(content[position:])
    return tokens


def _matching_key(tokens: Sequence[str], letters: Sequence[int]) -> Tuple[str, List[int]]:
    """
    The cell's non-space characters, folded, and where each token starts in it.

    `offsets[k]` is the position in the key where the k-th non-space token
    begins (a ligature folds to two characters, so positions can drift).
    """
    key_parts: List[str] = []
    offsets: List[int] = []
    position = 0
    for index in letters:
        folded = "".join(_fold(character) for character in html.unescape(tokens[index]))
        offsets.append(position)
        key_parts.append(folded)
        position += len(folded)
    return "".join(key_parts), offsets


def _agreed_boundaries(key: str, words: _BoxWords) -> Optional[FrozenSet[Boundary]]:
    """
    Word boundaries inside the key (offset, line break?), if every
    word-aligned match agrees on where they fall.

    Returns None when the key is not found on word boundaries, when two
    matches call for spaces in different places, or when no space is called
    for. The same text printed in several rows may wrap differently; a
    boundary counts as a line break when it is one in ANY match, which only
    ever withholds a space.
    """
    matches: List[FrozenSet[Boundary]] = []
    start = words.joined.find(key)
    while start != -1:
        end = start + len(key)
        if start in words.starts and end in words.ends:
            matches.append(frozenset((position - start, position in words.line_starts)
                                     for position in words.starts if start < position < end))
        start = words.joined.find(key, start + 1)
    if not matches or len({frozenset(o for o, _ in m) for m in matches}) != 1:
        return None
    line_breaks = {offset for match in matches for offset, at_break in match if at_break}
    found = frozenset((offset, offset in line_breaks) for offset, _ in matches[0])
    return found or None


def _stacked_boundaries(key: str, lines: Sequence[Tuple[str, ...]]
                        ) -> Optional[FrozenSet[Boundary]]:
    """
    Word boundaries of a cell whose lines stand apart in the text layer.

    The key is split into 2 to MAX_PIECES pieces, each a run of whole words
    on one PDF line, each piece on a later line than the one before it (at
    most MAX_LINES_DOWN further). Returns None when that cannot be done, or
    when two ways of doing it call for spaces in different places. A joint
    between pieces counts as a line break.
    """
    ways: Set[FrozenSet[Boundary]] = set()
    _collect_stacks(key, lines, 0, None, (), ways)
    if not ways or len({frozenset(offset for offset, _ in way) for way in ways}) != 1:
        return None
    breaks = {offset for way in ways for offset, at_break in way if at_break}
    return frozenset((offset, offset in breaks) for offset, _ in next(iter(ways)))


def _collect_stacks(key: str, lines: Sequence[Tuple[str, ...]], position: int,
                    last_line: Optional[int], pieces: Tuple[FrozenSet[Boundary], ...],
                    ways: Set[FrozenSet[Boundary]]) -> None:
    """
    Add to `ways` every split of key[position:] into pieces below `last_line`
    (stops at the second way that differs: the cell is then left alone).
    """
    if position == len(key):
        if len(pieces) > 1:
            ways.add(frozenset().union(*pieces))
        return
    if len(pieces) == MAX_PIECES or len(ways) > 1:
        return
    candidates = (range(len(lines)) if last_line is None else
                  range(last_line + 1, min(len(lines), last_line + 1 + MAX_LINES_DOWN)))
    for number in candidates:
        for end, boundaries in _pieces_on_line(key, position, lines[number]):
            _collect_stacks(key, lines, end, number, pieces + (boundaries,), ways)


def _pieces_on_line(key: str, position: int, line: Tuple[str, ...]):
    """
    Every run of whole words on the line that continues the key at
    `position`, as (where it ends, its boundaries). The piece's own start is a
    line-break boundary, except at the start of the cell.
    """
    for first in range(len(line)):
        end = position
        boundaries = {(position, True)} if position else set()
        for word in line[first:]:
            if not key.startswith(word, end):
                break
            if end > position:
                boundaries.add((end, False))
            end += len(word)
            if end - position >= MIN_PIECE_CHARACTERS:
                yield end, frozenset(boundaries)


def _is_real_space(key: str, offset: int, boundaries: FrozenSet[int],
                   line_break: bool = False) -> bool:
    """
    False for a PDF word boundary that is not a space in print.

    Round 1 (eval/table_cells/GATE.md, amendment 1, answer-key tables):
    between the dots of an ellipsis; inside a number ("98." + "0"); after a
    slash or hyphen the cell wrapped at ("hands/" + "feet"), unless that
    slash or hyphen stands alone ("66 - 80"); before a superscript mark that
    ends the cell ("4S" + "+"). Round 2 (round 1's unseen papers): before a
    closing mark ("kg/m2" + ")"); at a line break right after "_ : / -" or
    right before "_" ("pCAGGS:ATOH1_" / "ires_GFP"); at a line break inside
    a nucleotide sequence ("CAggTgg" / "CAggCAgg", amendment 2).
    """
    left, right = key[offset - 1], key[offset]
    if right in _CLOSING:
        return False
    if line_break and (left in _WRAPS_INSIDE_A_NAME or right == "_"):
        return False
    if line_break and _wraps_inside_a_sequence(key, offset):
        return False
    if left == right == ".":
        return False                         # the dots of an ellipsis ("...")
    if left in _NUMBER_PARTS and right in _NUMBER_PARTS and (left.isdigit() or right.isdigit()):
        return False
    if left in "/-" and (offset - 1) not in boundaries:
        return False
    if all(character in _TRAILING_MARKS for character in key[offset:]):
        return False
    return True


def _wraps_inside_a_sequence(key: str, offset: int) -> bool:
    """True when the letter runs on both sides of `offset` are nucleotide sequences."""
    before = len(key[:offset]) - len(key[:offset].rstrip("".join(_NUCLEOTIDES)))
    after = len(key[offset:]) - len(key[offset:].lstrip("".join(_NUCLEOTIDES)))
    left_run, right_run = key[offset - before:offset], key[offset:offset + after]
    left_whole = offset - before == 0 or not key[offset - before - 1].isalpha()
    right_whole = offset + after == len(key) or not key[offset + after].isalpha()
    return (before >= MIN_SEQUENCE_RUN and after >= MIN_SEQUENCE_RUN
            and left_whole and right_whole and bool(left_run) and bool(right_run))


def _insert_spaces(tokens: List[str], letters: Sequence[int], offsets: Sequence[int],
                   boundaries: FrozenSet[int]) -> str:
    """Insert one space before each token a boundary falls on, unless one is there."""
    before: Set[int] = set()
    for rank, offset in enumerate(offsets):
        if rank == 0 or offset not in boundaries:
            continue
        index = letters[rank]
        if not _is_space(tokens[index - 1]):
            before.add(index)
    return "".join((" " + token) if index in before else token
                   for index, token in enumerate(tokens))


def _is_space(token: str) -> bool:
    """A space, a line break or a space written as an entity ("&nbsp;")."""
    return html.unescape(token).isspace()


def _fold(character: str) -> str:
    """One character as compared: NFKC form, dashes as "-", no whitespace."""
    folded = unicodedata.normalize("NFKC", character).translate(_DASHES)
    return "".join(folded.split())
