#!/usr/bin/env python
"""
The type each line of pages 1 and 2 is set in, stored as a fact (fix T-P1).

For biology researchers: in many journals (Nature above all) the abstract runs
straight into the article's text with no heading between them; only the type
changes: bold to regular, one font to another, or a larger size to the body's
own. A reader sees it at a glance. The PDF's text layer records the same thing
for every character: its font and its size. This module looks up, for every
line of the stored page text on pages 1 and 2, which type that line is set in,
and stores the answer in the page's metadata as `line_types`, one entry per
non-blank line of `content`, in order:

- `"body"`: the document's running-text type (its commonest font, at that
  font's commonest size);
- another short key, `"t1"`, `"t2"`, ...: some other type; two lines with
  the same key are set alike (so the abstract's lines share one key);
- `""`: not known (the line was not found in the text layer, or is too short).

The rule that uses it (`front_matter.py`) runs on every write, from the
stored page text and this fact, without the PDF: "cache facts, derive on read".
Survey behind it: `eval/page_one/SURVEY.md` (all 32 development papers whose
abstract runs straight into the body set it in a type the body does not use).

Why font NAME and loose character height, not weight: these PDFs record no
weight (0.0 for every character), and publishers' coded font names
("AdvOTea1a7398") do not say bold. Name and size together separate the
abstract from the body in every surveyed paper.
"""
from __future__ import annotations

import unicodedata
from collections import Counter
from typing import Any, Dict, List, Optional, Sequence, Tuple

#: Pages whose lines are typed (the front matter never runs past page 2).
TYPED_PAGES = 2

#: Pages read to find the body type, spread through the document.
MAX_SAMPLE_PAGES = 12

#: A line is in the body's size when its height is within this share of it.
SIZE_TOLERANCE = 0.06

#: A content line shorter than this (letters and digits) gets no type: too
#: short to be found reliably in the text layer.
MIN_LINE_CHARACTERS = 4

#: Letters of a line's start used when the whole line is not found exactly.
ANCHOR_CHARACTERS = 40

#: Heights are compared after rounding to this many points.
HEIGHT_STEP = 0.1


def annotate_line_types(pages: List[Any], pdf_pages: Sequence[Any]) -> None:
    """
    Store `line_types` on the first `TYPED_PAGES` pages' metadata, in place.

    Args:
        pages: the document's pages in order (`ContentPage` objects or dicts
            with `page_number`, `content` and `metadata`).
        pdf_pages: the PDF's pages (`PdfPage`), index 0 = page 1.

    A document with no text layer gets nothing: no evidence, no fact.
    Never raises: the type is a hint, and must never cost a page its content.
    """
    try:
        body = document_body_type(pdf_pages)
        if body is None:
            return
        for page in pages[:TYPED_PAGES]:
            number = _get(page, "page_number")
            if not isinstance(number, int) or number > len(pdf_pages):
                continue
            types = page_line_types(_get(page, "content") or "", pdf_pages[number - 1], body)
            metadata = dict(_get(page, "metadata") or {})
            metadata["line_types"] = types
            _set_metadata(page, metadata)
    except Exception:                                       # pragma: no cover
        return


def document_body_type(pdf_pages: Sequence[Any]) -> Optional[Tuple[str, float]]:
    """(font, height) of the running text: the commonest font, at its commonest height."""
    counts: Counter = Counter()
    for page in _spread(pdf_pages, MAX_SAMPLE_PAGES):
        for ch in page.characters():
            if ch.text.isalpha():
                counts[(ch.font, _height(ch))] += 1
    if not counts:
        return None
    fonts: Counter = Counter()
    for (font, _h), n in counts.items():
        fonts[font] += n
    font = fonts.most_common(1)[0][0]
    height = max(((h, n) for (f, h), n in counts.items() if f == font), key=lambda x: x[1])[0]
    return font, height


def page_line_types(content: str, pdf_page: Any, body: Tuple[str, float]) -> List[str]:
    """One type per non-blank line of `content` ("body", "t1", ..., or "")."""
    characters = [ch for ch in pdf_page.characters() if _normal(ch.text)]
    letters, owners = _letter_string(characters)
    keys: Dict[Tuple[str, float], str] = {}
    types, pointer = [], 0
    for line in content.splitlines():
        if not line.strip():
            continue
        found, pointer = _find_line(_normal(line), letters, pointer)
        if found is None:
            types.append("")
            continue
        style = _line_style([characters[owners[i]] for i in range(*found)])
        types.append(_type_name(style, body, keys))
    return types


# --- helpers (after the main functions, per CLAUDE.md) ---------------------

def _get(page: Any, name: str) -> Any:
    return page.get(name) if isinstance(page, dict) else getattr(page, name, None)


def _set_metadata(page: Any, metadata: Dict[str, Any]) -> None:
    if isinstance(page, dict):
        page["metadata"] = metadata
    else:
        page.metadata = metadata


def _height(ch: Any) -> float:
    """A character's loose box height (ascent to descent): the same for every
    letter of one font at one size, so it stands for the size."""
    return round(round(ch.rect.height / HEIGHT_STEP) * HEIGHT_STEP, 1)


def _normal(text: str) -> str:
    """Letters and digits only, lower case, ligatures split ("ﬁ" -> "fi")."""
    return "".join(c for c in unicodedata.normalize("NFKC", text).lower() if c.isalnum())


def _letter_string(characters: Sequence[Any]) -> Tuple[str, List[int]]:
    """The page's letters and digits as one string, and each one's character."""
    letters, owners = [], []
    for index, ch in enumerate(characters):
        for letter in _normal(ch.text):
            letters.append(letter)
            owners.append(index)
    return "".join(letters), owners


def _find_line(line: str, letters: str, pointer: int):
    """((start, end) of the line in `letters`, next pointer), or (None, pointer).

    Searched from the previous line's end first (text order), then anywhere:
    a two-column page may give the lines in another order than the PDF. A
    `content` line is often a whole paragraph, and one misread character
    loses the exact match; the line's first `ANCHOR_CHARACTERS` letters are
    then enough to say which type it is set in.
    """
    if len(line) < MIN_LINE_CHARACTERS:
        return None, pointer
    for piece in (line, line[:ANCHOR_CHARACTERS]):
        if len(piece) < MIN_LINE_CHARACTERS:
            continue
        hit = letters.find(piece, pointer)
        if hit < 0:
            hit = letters.find(piece)
        if hit >= 0:
            return (hit, hit + len(piece)), hit + len(piece)
    return None, pointer


def _line_style(characters: Sequence[Any]) -> Optional[Tuple[str, float]]:
    """The commonest (font, height) among a line's letters."""
    counts = Counter((ch.font, _height(ch)) for ch in characters if ch.text.isalpha())
    return counts.most_common(1)[0][0] if counts else None


def _type_name(style: Optional[Tuple[str, float]], body: Tuple[str, float],
               keys: Dict[Tuple[str, float], str]) -> str:
    """"body", a short key shared by lines set alike, or "" when unknown."""
    if style is None:
        return ""
    font, height = style
    if font == body[0] and abs(height - body[1]) <= SIZE_TOLERANCE * body[1]:
        return "body"
    # One key per font and size; sizes within the tolerance are one size
    # (a line's loose height wobbles by a rounding step between lines).
    for (key_font, key_height), name in keys.items():
        if key_font == font and abs(key_height - height) <= SIZE_TOLERANCE * key_height:
            return name
    keys[style] = f"t{len(keys) + 1}"
    return keys[style]


def _spread(items: Sequence[Any], count: int) -> List[Any]:
    """Up to `count` items, evenly spaced through `items` (all of them if fewer)."""
    items = list(items)
    if len(items) <= count:
        return items
    step = len(items) / count
    return [items[int(i * step)] for i in range(count)]
