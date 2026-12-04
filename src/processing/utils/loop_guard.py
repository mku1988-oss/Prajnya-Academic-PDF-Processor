"""
The loop guard: a reading model that repeats itself is cut back to one copy.

For biology researchers: a page-reading model sometimes gets stuck and writes
the same few characters again and again until it runs out of room (on one
scanned page of the development set it wrote " ..." 4,072 times, 16,288
characters, after a dotted table line). Those characters are not on the page.
This module finds such a run and keeps ONE copy of the repeated unit, so the
page text says what the model saw, once, and the rest of the page is kept.

The rule (v6.12.0, gate `eval/loop_guard/GATE.md`; the same numbers as the
search over every archived run, `eval/ocr_decision/loop_history.py`, not
tuned):
- a unit of 1-40 characters,
- repeated 10 or more times in a row,
- covering 300 or more characters.
A unit made only of blank space or empty HTML table-cell markup is NOT a
loop: blank lines and empty table cells are real.

Nothing is re-read (that would be another GPU call); each cut is recorded
in the page's metadata (`loop_removed`) and listed for the document
(`document_info.text_repairs.loops`).
"""
from __future__ import annotations

import re
from typing import Any, Dict, List, Tuple

# A unit of 1-40 characters followed by 9 or more copies of itself (10+ in all).
# Lazy, so the SHORTEST repeating unit is taken (" ..." rather than " ... ...").
REPEAT = re.compile(r"(.{1,40}?)\1{9,}", re.DOTALL)

# A run shorter than this is left alone (dotted leaders, rules, short lists).
MIN_CHARACTERS = 300

# Units that are only blank space or empty table-cell markup are real content.
EMPTY_UNIT = re.compile(r"(?:\s|</?t[dhr][^>]*>|&nbsp;|[<>/tdhr])*")

# The longest unit, and the pre-check's block size. Any run of MIN_CHARACTERS
# or more holds at least one whole block of BLOCK characters starting at a
# multiple of BLOCK (because MIN_CHARACTERS >= 2 * BLOCK - 1), and that block
# repeats itself with the run's unit length. So a text with no such block has
# no loop, and the slower search is skipped. The answer never changes.
MAX_UNIT = 40
BLOCK = 150


def find_loops(text: str) -> List[Dict[str, Any]]:
    """
    Every loop in `text`, in text order.

    Returns:
        One dict per loop: `start` and `end` (character offsets of the whole
        run), `unit` (the repeated text), `repeats` (how many copies).
    """
    loops = []
    if not _may_hold_a_loop(text or ""):
        return loops
    for match in REPEAT.finditer(text or ""):
        if _is_loop(match):
            unit = match.group(1)
            loops.append({"start": match.start(), "end": match.end(), "unit": unit,
                          "repeats": len(match.group(0)) // len(unit)})
    return loops


def cut_loops(text: str) -> Tuple[str, List[Dict[str, Any]]]:
    """
    Cut each loop in `text` to one copy of its unit.

    Returns:
        (the text with every loop cut, one record per cut). A record says
        where the loop started in the ORIGINAL text, its unit, how many
        copies there were and how many characters were removed. The text is
        returned unchanged, and the list empty, when there is no loop.
    """
    loops = find_loops(text)
    if not loops:
        return text, []
    pieces, records, position = [], [], 0
    for loop in loops:
        pieces.append(text[position:loop["start"]])
        pieces.append(loop["unit"])                      # ONE copy is kept
        position = loop["end"]
        records.append(_record(loop))
    pieces.append(text[position:])
    return "".join(pieces), records


# --- helpers (after the main functions, per CLAUDE.md) ----------------------

def _may_hold_a_loop(text: str) -> bool:
    """
    The fast pre-check: does any block of BLOCK characters (starting at a
    multiple of BLOCK) repeat itself with a shift of 1 to MAX_UNIT characters?
    About 40 string comparisons per 150 characters, against the search's 40
    attempts per character.
    """
    for begin in range(0, len(text) - BLOCK + 1, BLOCK):
        block = text[begin:begin + BLOCK]
        if any(block[shift:] == block[:-shift] for shift in range(1, MAX_UNIT + 1)):
            return True
    return False


def _is_loop(match: "re.Match[str]") -> bool:
    """Long enough, and not a run of blank space or empty table cells."""
    return (len(match.group(0)) >= MIN_CHARACTERS
            and not EMPTY_UNIT.fullmatch(match.group(1)))


def _record(loop: Dict[str, Any]) -> Dict[str, Any]:
    """What was removed, for the page metadata and the document's list."""
    removed = loop["end"] - loop["start"] - len(loop["unit"])
    return {"unit": loop["unit"], "repeats": loop["repeats"],
            "start": loop["start"], "characters_removed": removed}
