#!/usr/bin/env python
"""Drop capitals rejoined at the article's start (fix T-P1, part B).

For biology researchers: many journals open an article with a large first
letter (a "drop capital"). The PDF's text layer then gives the rest of that
first word, and sometimes the whole first line, as superscript:

    T$^{he}$ germline is ...                       ->  The germline is ...
    M$^{odern}$ $^{synthetic}$ $^{chemistry}$ ...  ->  Modern synthetic chemistry ...
    ... $^{is}$ $^{in }$termittent, featuring ...  ->  ... is intermittent, featuring ...

Search and reading then see "T" and "he" instead of "The". This module
rewrites ONLY the body's first line, and only when it starts with a capital
letter directly followed by a superscript. Superscripts anywhere else (an
affiliation's "Smith$^{1}$", a citation) are never touched. When the text
layer lost the capital itself ("$^{n}$ $^{many}$ ..." for "In many"), the
line is left as it is: the missing letter cannot be known.

A lone "A" or "I" is ambiguous: "A$^{ll}$" is "All", but "A$^{long-standing}$"
is "A long-standing". The document's own words decide: the letters are
joined only if the joined word occurs elsewhere in the document.

Gate: `eval/page_one/GATE.md`, "Part B".
"""
from __future__ import annotations

import re
from typing import Iterable, List, Set, Tuple

from .front_matter import is_opening_heading

#: A drop-capital line: a capital letter directly followed by a superscript.
_DROP_START = re.compile(r"^(?P<lead>\s*)(?P<capital>[A-Z])(?=\$\^\{)")
#: One superscript and what directly follows it up to the next space.
_SUPERSCRIPT = re.compile(r"\$\^\{(?P<text>[^}]*)\}\$(?P<attached>[^\s$]*)")
#: Capitals that are words of their own.
_ONE_LETTER_WORDS = ("A", "I")
#: Words of the document, for the lone "A" / "I" decision.
_WORD = re.compile(r"[A-Za-z][A-Za-z'-]*")


def rejoin_first_line(body: str, document_text: str) -> str:
    """
    `body` with a drop capital at its first non-blank line rejoined, or
    `body` unchanged when that line does not start with one. An opening
    heading ("Introduction") before it is passed over: the drop capital is
    on the line after it.

    Args:
        body: one page's body text (the page where the article starts).
        document_text: all the document's text, whose words decide a lone
            "A" or "I".
    """
    lines = body.split("\n")
    filled = [i for i, line in enumerate(lines) if line.strip()]
    if not filled:
        return body
    index = filled[0]
    if is_opening_heading(lines[index]) and len(filled) > 1:
        index = filled[1]
    lines[index] = rejoin_line(lines[index], _vocabulary([document_text]))
    return "\n".join(lines)


def rejoin_line(line: str, vocabulary: Set[str]) -> str:
    """One line, its leading drop capital and superscript run made plain words."""
    match = _DROP_START.match(line)
    if not match:
        return line
    words, end = _superscript_words(line, match.end())
    if not words:
        return line
    words[0] = _with_capital(match.group("capital"), words[0], vocabulary)
    return match.group("lead") + " ".join(words) + line[end:]


# --- helpers (after the main functions, per CLAUDE.md) ---------------------

def _superscript_words(line: str, position: int) -> Tuple[List[str], int]:
    """
    The words of the superscript run starting at `position`, and where the
    run ends. Superscripts separated by spaces are separate words; text
    directly after a superscript joins its last word ("$^{in }$termittent").
    """
    words: List[str] = []
    end = position
    while True:
        match = _SUPERSCRIPT.match(line, position)
        if not match:
            break
        text = match.group("text").strip() + match.group("attached")
        words.extend(text.split() or [])
        end = match.end()
        # The next superscript, if any, must follow after spaces only.
        gap = re.match(r"\s*", line[end:]).end()
        if not line.startswith("$^{", end + gap):
            break
        position = end + gap
    return words, end


def _with_capital(capital: str, first_word: str, vocabulary: Set[str]) -> str:
    """The capital joined to the first word, or kept as a word of its own
    (a lone "A" / "I" whose joined word the document never uses)."""
    joined = capital + first_word
    if capital in _ONE_LETTER_WORDS and joined.lower() not in vocabulary:
        return capital + " " + first_word
    return joined


def _vocabulary(texts: Iterable[str]) -> Set[str]:
    """Every word of the texts, lowercased."""
    return {word.lower() for text in texts for word in _WORD.findall(text)}
