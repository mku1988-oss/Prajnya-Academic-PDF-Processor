#!/usr/bin/env python
"""Front matter and abstract: what an article prints before its own text (fix T-P1).

For biology researchers: the published body of an article starts at its
first paragraph. Before it, page 1 (and sometimes page 2) prints the journal
banner, title, authors, affiliations, editor and review notes, dates, the
abstract, keywords and boxed summaries (PLOS "Author summary", eLife
"Editor's evaluation"). A program that splits the body into passages for
search should get the abstract once, as the abstract, and not mixed with an
affiliation list. This module finds:

- where the article's own text STARTS, on page 1 or 2, by the first of:
  a. an own-line opening heading ("Introduction", "Background", "Main",
     optionally "■" or a section number before it); the heading stays body;
  b. a PNAS keyword line ("origin of life | chemomics | peptides"); the
     body starts at the next line;
  c. type: the first stretch of running text set in the BODY's type
     (`line_types.py`), after an abstract set in another type;
  d. none of these: nothing is marked (the safe failure);
- the ABSTRACT: after an "Abstract" heading, or (without one) the stretch
  of one type just before where it ends; it ends at keywords, "Author
  summary", "Editor's evaluation", "Significance", "Graphical abstract", a
  copyright or DOI line, a type change, or the article's start;
- a publisher's side box printed AFTER the article's start in reading
  order (Frontiers: "OPEN ACCESS / EDITED BY / ... / COPYRIGHT"):
  `front_matter`, from its first marker line through the lines not in the
  body's type (round 2, R2b);
- everything else before the article's start: `front_matter`. Body-type
  text the text layer placed BEFORE the abstract (two columns read in
  another order, PNAS) is left in the body.

`page_body.py` marks them as `outside_body` spans of kinds `abstract` and
`front_matter` (contract 1.10); `content` keeps them. Gate:
`eval/page_one/GATE.md`; survey: `eval/page_one/SURVEY.md`.
"""
from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

#: Pages that may hold front matter.
FRONT_PAGES = 2

#: An opening heading alone on its line: "Introduction", "■ INTRODUCTION",
#: "1. Introduction", "I. INTRODUCTION", "Background", "Main".
_OPENING = re.compile(r"^(?:■\s*)?(?:(?:\d{1,2}|[IVX]{1,4})\.?\s+)?"
                      r"(?i:introduction|background|main)\s*[.:]?$")

#: An "Abstract" heading: alone, run in ("ABSTRACT: Organic ..."), or at the
#: end of a line the text layer joined it to (eLife: "... United States Abstract").
_ABSTRACT_ALONE = re.compile(r"^(?i:abstract|summary)\s*[.:]?$")
_ABSTRACT_RUN_IN = re.compile(r"^(?i:abstract)\s*[.:]\s*\S|^(?:ABSTRACT|Abstract)\s+[A-Z]")
_ABSTRACT_AT_END = re.compile(r"\s(?:Abstract|ABSTRACT)\s*[.:]?$")
#: "Graphical Abstract" (Cell Press's summary page) is not the abstract's
#: heading (round 2, R2a): taking it for one made the Highlights the abstract.
_GRAPHICAL = re.compile(r"(?i:graphical)\s+(?i:abstract)\s*[.:]?$")

#: Lines that end an abstract (at their start, markup removed, case ignored).
_ABSTRACT_ENDS = re.compile(
    r"^(?:■\s*)?(?i:key\s*words?|author summary|editor[’']?s evaluation|significance(?:\s+statement)?\s*[.:]?$"
    r"|graphical abstract|e(?:life)? digest|copyright|©|doi\s*:|https?://doi|abbreviations"
    r"|open access|citation\s*:|received\s*:|edited by|reviewed by|specialty section|published\s*:"
    r"|this article is a pnas|this open access article)")

#: The first line of a publisher's side box (round 2, R2b).
_SIDE_BOX = re.compile(
    r"^\*?\s*(?i:open access|edited by|reviewed by|correspondence|received|accepted|published"
    r"|citation|copyright|specialty section)\b")

#: Page-1 footnotes, never part of an abstract (PNAS sets them in a block
#: of their own type that can be longer than the abstract).
_FOOTNOTE = re.compile(
    r"^\d?\s*(?i:author affiliations|author contributions|the authors declare|competing interest"
    r"|this article|published|to whom correspondence|present address|these authors contributed"
    r"|reviewers\s*:|contributed by)")

#: A PNAS keyword line: 3+ short terms separated by " | " (or the " j " the
#: text layer gives for PNAS's bar), letters only (no year, no URL).
_KEYWORD_SEPARATOR = re.compile(r"\s(?:\||j)\s")
MAX_KEYWORD_WORDS = 6

#: Markdown marks around a heading ("**Introduction**", "## Abstract").
_MARKUP = re.compile(r"[#*_]+")
#: LaTeX-style superscripts in the page text ("Smith$^{1,2}$").
_SCRIPT = re.compile(r"\$\^\{[^}]*\}\$|\$_\{[^}]*\}\$")

#: The abstract and the body's first stretch are at least this long (letters).
MIN_ABSTRACT_CHARACTERS = 300
MIN_BODY_CHARACTERS = 200


@dataclass
class _Line:
    """One non-blank line of pages 1-2."""
    page: int            # index into the pages given (0 = page 1)
    start: int           # offsets in that page's content
    end: int
    text: str
    type: str            # line_types: "body", "t1", ..., or ""


def front_matter_spans(pages: Sequence[Mapping[str, Any]],
                       taken: Mapping[int, Sequence[Mapping[str, Any]]]) -> Dict[int, List[Dict[str, Any]]]:
    """
    {page_number: [{"kind": "abstract" | "front_matter", "start", "end"}, ...]}
    for pages 1 and 2, cut around the spans already left out (`taken`).

    `pages` are the readable pages in order. Nothing is returned when the
    article's start is not found, or for a book chapter's pages.
    """
    front = [p for p in pages[:FRONT_PAGES] if not (p.get("metadata") or {}).get("chapter")]
    lines = _front_lines(front, taken)
    start = _article_start(lines)
    if start is None:
        return {}
    abstract = _abstract_range(lines, start)
    kinds = _line_kinds(lines, start, abstract)
    _mark_side_boxes(lines, start, kinds)
    return _spans(front, lines, kinds, taken)


def abstract_text(pages: Sequence[Mapping[str, Any]]) -> Optional[str]:
    """
    The document's abstract: the text of its `abstract` spans (pages must
    carry `metadata.outside_body`), heading word removed, lines joined by
    spaces; None when there is none.
    """
    parts: List[str] = []
    for page in pages[:FRONT_PAGES]:
        content = page.get("content") or ""
        for span in (page.get("metadata") or {}).get("outside_body") or []:
            if span.get("kind") == "abstract":
                parts.extend(content[span["start"]:span["end"]].splitlines())
    lines = [line.strip() for line in parts if line.strip()]
    if not lines:
        return None
    lines[0] = _without_heading(lines[0])
    text = " ".join(line for line in lines if line)
    return text or None


# --- helpers (after the main functions, per CLAUDE.md) ---------------------

def _front_lines(pages: Sequence[Mapping[str, Any]],
                 taken: Mapping[int, Sequence[Mapping[str, Any]]]) -> List[_Line]:
    """Non-blank lines of pages 1-2 not inside a taken span, with their types."""
    lines: List[_Line] = []
    for index, page in enumerate(pages):
        content = page["content"]
        types = (page.get("metadata") or {}).get("line_types") or []
        spans = taken.get(page["page_number"], [])
        position, line_number = 0, 0
        for raw in content.splitlines(keepends=True):
            text = raw.rstrip("\r\n")
            if text.strip():
                kind = types[line_number] if line_number < len(types) else ""
                line_number += 1
                if not any(s["start"] <= position < s["end"] for s in spans):
                    lines.append(_Line(index, position, position + len(text), text, kind))
            position += len(raw)
    return lines


def _article_start(lines: List[_Line]) -> Optional[int]:
    """Index of the article's first line (rules a, b, c), or None (rule d)."""
    for i, line in enumerate(lines):
        if _OPENING.match(_plain(line.text)):
            return i                    # the heading itself stays in the body
    for i, line in enumerate(lines):
        if _is_keyword_line(line.text):
            j = i + 1
            while j < len(lines) and _keyword_continuation(lines[j].text):
                j += 1
            return j if j < len(lines) else None
    return _start_by_type(lines)


def _start_by_type(lines: List[_Line]) -> Optional[int]:
    """Rule c: the first body-type stretch after a long stretch of one other type."""
    for i, line in enumerate(lines):
        if line.type != "body" or _letters(_stretch(lines, i, "body")) < MIN_BODY_CHARACTERS:
            continue
        before = lines[:i]
        if any(_letters(_stretch(before, k, before[k].type)) >= MIN_ABSTRACT_CHARACTERS
               for k in range(len(before)) if before[k].type not in ("", "body")):
            return i
        return None             # body type before any abstract: no evidence
    return None


def _abstract_range(lines: List[_Line], start: int) -> Optional[Tuple[int, int]]:
    """(first, last + 1) line indices of the abstract, before `start`."""
    for i in range(start):
        text = _plain(lines[i].text)
        if _ABSTRACT_RUN_IN.match(text):
            return i, _abstract_end(lines, i, start)        # heading word removed later
        if _ABSTRACT_ALONE.match(text) or (_ABSTRACT_AT_END.search(text) and not _GRAPHICAL.search(text)):
            # The heading's line (alone, or the end of an affiliation line) is front matter.
            return i + 1, _abstract_end(lines, i + 1, start)
    # No heading: the longest stretch of one type (not the body's) before the
    # article's start. Nearest-to-an-ender picks PNAS's affiliation list,
    # which comes before "Edited by" and is set in a type of its own.
    return _longest_stretch(lines, start)


def _abstract_end(lines: List[_Line], first: int, start: int) -> int:
    """After a heading: the first ender, or the article's start. (A type
    change is not an end: a species name in italics can change a line's
    commonest type.)"""
    return _first_ender(lines, first, start)


def _first_ender(lines: List[_Line], first: int, start: int) -> int:
    for k in range(first, start):
        if _is_ender(lines[k].text):
            return k
    return start


def _is_ender(text: str) -> bool:
    """A line that ends an abstract: keywords, a boxed summary's heading, a
    copyright, DOI or editor line, or a PNAS keyword line."""
    return bool(_ABSTRACT_ENDS.match(_plain(text))) or _is_keyword_line(text)


def _longest_stretch(lines: List[_Line], start: int) -> Optional[Tuple[int, int]]:
    """The longest run of lines of one non-body type before `start` (lines of
    unknown type inside it pass), if long enough to be an abstract."""
    best, best_letters, k = None, 0, 0
    while k < start:
        kind = lines[k].type
        if kind in ("", "body"):
            k += 1
            continue
        stretch = _stretch(lines[:start], k, kind)
        # A footnote or an ender line ends the stretch and is not part of it.
        cut = next((j for j, line in enumerate(stretch)
                    if _is_ender(line.text) or _FOOTNOTE.match(_plain(line.text))), len(stretch))
        stretch = stretch[:cut]
        letters = _letters(stretch)
        if letters > best_letters:
            best, best_letters = (k, k + len(stretch)), letters
        k += max(len(stretch), 1)
    return best if best_letters >= MIN_ABSTRACT_CHARACTERS else None


def _line_kinds(lines: List[_Line], start: int,
                abstract: Optional[Tuple[int, int]]) -> List[Optional[str]]:
    """Each line's kind: "abstract", "front_matter" or None (body)."""
    kinds: List[Optional[str]] = [None] * len(lines)
    first_abstract = abstract[0] if abstract else start
    for k in range(start):
        if abstract and abstract[0] <= k < abstract[1]:
            kinds[k] = "abstract"
        else:
            kinds[k] = "front_matter"
    # Body-type text placed before the abstract (reading order) stays body.
    k = 0
    while k < first_abstract:
        if lines[k].type == "body":
            stretch = _stretch(lines[:first_abstract], k, "body")
            if _letters(stretch) >= MIN_BODY_CHARACTERS:
                for j in range(k, k + len(stretch)):
                    kinds[j] = None
            k += len(stretch)
        else:
            k += 1
    return kinds


def _mark_side_boxes(lines: List[_Line], start: int, kinds: List[Optional[str]]) -> None:
    """R2b: after the article's start, a side box (a marker line not in the
    body's type) and the non-body-type lines after it are front matter. The
    box ends at a body-type line, at a line in the type of the article's
    opening heading, or at the end of its page."""
    heading_type = None
    if start < len(lines) and _OPENING.match(_plain(lines[start].text)) and lines[start].type not in ("", "body"):
        heading_type = lines[start].type
    k = start + 1
    while k < len(lines):
        line = lines[k]
        if line.type in ("", "body") or not _SIDE_BOX.match(_plain(line.text)):
            k += 1
            continue
        j = k
        while (j < len(lines) and lines[j].page == line.page and lines[j].type != "body"
               and (heading_type is None or lines[j].type != heading_type)):
            kinds[j] = "front_matter"
            j += 1
        k = j


def _spans(pages: Sequence[Mapping[str, Any]], lines: List[_Line], kinds: List[Optional[str]],
           taken: Mapping[int, Sequence[Mapping[str, Any]]]) -> Dict[int, List[Dict[str, Any]]]:
    """Consecutive lines of one kind on one page joined into spans, cut around taken spans."""
    found: Dict[int, List[Dict[str, Any]]] = {}
    k = 0
    while k < len(lines):
        if kinds[k] is None:
            k += 1
            continue
        j = k
        while j + 1 < len(lines) and kinds[j + 1] == kinds[k] and lines[j + 1].page == lines[k].page:
            j += 1
        number = pages[lines[k].page]["page_number"]
        pieces = _cut_around(lines[k].start, lines[j].end, taken.get(number, []), kinds[k])
        found.setdefault(number, []).extend(pieces)
        k = j + 1
    return found


def _cut_around(start: int, end: int, taken: Sequence[Mapping[str, Any]], kind: str) -> List[Dict[str, Any]]:
    """The parts of [start, end) no taken span covers."""
    pieces, position = [], start
    for span in sorted(taken, key=lambda s: s["start"]):
        if span["end"] <= position or span["start"] >= end:
            continue
        if span["start"] > position:
            pieces.append((position, span["start"]))
        position = max(position, span["end"])
    if position < end:
        pieces.append((position, end))
    return [{"kind": kind, "start": s, "end": e} for s, e in pieces if e > s]


def _stretch(lines: Sequence[_Line], first: int, kind: str) -> List[_Line]:
    """Lines from `first` while they are of `kind` (unknown-type lines pass)."""
    out = []
    for line in lines[first:]:
        if line.type not in (kind, ""):
            break
        out.append(line)
    while out and out[-1].type == "":
        out.pop()
    return out


def _is_keyword_line(text: str) -> bool:
    """A PNAS keyword line: 3+ short letter-only terms separated by bars."""
    terms = [t.strip() for t in _KEYWORD_SEPARATOR.split(_plain(text))]
    if len(terms) < 3:
        return False
    return all(t and len(t.split()) <= MAX_KEYWORD_WORDS and not re.search(r"\d{4}|https?:|[().;]", t)
               for t in terms)


def _keyword_continuation(text: str) -> bool:
    """A keyword line wrapped onto the next line ("| replication", "modeling").
    Never a drop-capital line ("M$^{odern}$ $^{synthetic}$ ..."): that is
    the body's first line, and its superscripts hide its words."""
    if _SCRIPT.search(text):
        return False
    plain = _plain(text)
    return plain.startswith("|") or _is_keyword_line(text) or (len(plain.split()) <= 3 and not plain.endswith("."))


def is_opening_heading(line: str) -> bool:
    """An opening heading alone on its line ("Introduction", "1. Introduction")."""
    return bool(_OPENING.match(_plain(line)))


def _without_heading(first_line: str) -> str:
    """The abstract's first line without its "Abstract" / "ABSTRACT:" word."""
    plain = _MARKUP.sub("", first_line).strip()
    if _ABSTRACT_ALONE.match(plain):
        return ""
    return re.sub(r"^(?i:abstract)\s*[.:]?\s*", "", plain)


def _plain(text: str) -> str:
    return _SCRIPT.sub("", _MARKUP.sub("", text)).strip()


def _letters(lines: Sequence[_Line]) -> int:
    return sum(sum(c.isalnum() for c in line.text) for line in lines)
