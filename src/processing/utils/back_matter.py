#!/usr/bin/env python
"""Back matter: the sections printed after an article's running text.

For biology researchers: after the last paragraph of the article come the
acknowledgements, funding, author contributions, competing interests, data
and code availability, publisher's notes and similar statements. The
published body text stops before them, and a program that splits the text
into passages for search should not mix them into the science. This module
finds them so `page_body.py` can mark them as `outside_body` spans of kind
`back_matter` (contract 1.9). The page text (`content`) keeps them.

A section starts at a line that BEGINS with a back-matter heading, either
alone on its line ("Acknowledgements") or run into its paragraph
("ACKNOWLEDGMENTS. We thank ...", "Funding: This work ...", "Competing
interests The authors declare ..."). It runs, over following pages if
needed, to the first line where body text clearly starts again: a body
heading alone on its line ("Methods", "STAR Methods", "Appendix 1"), a
Markdown heading that is not a back-matter heading, or the start of a
reference list. Ending early only leaves some back matter in the body;
running on would cut body text, so the rule ends at the first sign.

Page 1 starts nothing: eLife prints "Competing interest: See page 21" and
"Funding: See page 21" in a box on page 1, and PNAS prints "Author
contributions:" as a page-1 footnote. Gate: `eval/back_matter/GATE.md`.
"""
from __future__ import annotations

import re
from typing import Any, Dict, List, Mapping, Sequence, Tuple

#: The back-matter headings, as printed (case ignored). Not here on purpose:
#: "Ethics statement" and "Reporting summary" (a Nature Methods subsection,
#: body text in the published article), "Abbreviations" (often before the body).
_BACK_MATTER_NAMES = (
    r"acknowledge?ments?|funding(?: information| statement| sources)?|financial support"
    r"|author(?:s'?|s’)? contributions?(?: statement)?|contributors"
    r"|competing (?:financial )?interests?(?: statement)?"
    r"|conflicts? of interests?(?: statement)?|declaration of (?:competing )?interests?"
    r"|declarations?|disclosures?"
    r"|data,? (?:materials,? )?and (?:software|code|materials) availability"
    r"|data (?:and code )?availability(?: statement)?|code availability|materials availability"
    r"|data access(?:ibility)?(?: statement)?"
    r"|additional information|author information|online content"
    r"|supplementary (?:information|materials?|data|files|text)|supplemental (?:information|materials?)"
    r"|supporting information|publisher[’']?s note|peer review(?: information| history| material)?"
    r"|inclusion and diversity")

#: A back-matter heading alone on its line ("5. Acknowledgements", "FUNDING:").
_OWN_LINE = re.compile(r"^(?:\d+\.?\s*)?(?i:" + _BACK_MATTER_NAMES + r")\s*[.:]?$")

#: A back-matter heading run into its paragraph: then ".", ":" or a space and
#: a capital ("Funding acquisition: ..." in a contributions list starts nothing).
_RUN_IN = re.compile(r"^(?:\d+\.?\s*)?(?i:" + _BACK_MATTER_NAMES + r")"
                     r"(?:\s*[.:]\s*\S|\s+[A-Z0-9“\"(])")

#: Body headings that end back matter, alone on a line: Nature prints its
#: Methods after the references, Cell Press its STAR Methods, eLife its appendices.
_BODY_HEADING = re.compile(
    r"^(?:\d+\.?\s*)?(?i:methods|online methods|materials and methods|star\W{0,3}methods"
    r"|experimental (?:section|procedures)|introduction|results|discussion|conclusions?"
    r"|appendix(?:\s+\d+|\s+[A-Z])?)\s*[.:]?$")

#: The headings of the article's own sections, which back matter never precedes.
_OPENING_HEADING = re.compile(
    r"^(?:\d+\.?\s*)?(?i:introduction|results(?: and discussion)?|discussion|conclusions?)\s*[.:]?$")

#: A Markdown heading line ("## Funding").
_MARKDOWN_HEADING = re.compile(r"^\s{0,3}#{1,6}\s")

#: Markdown marks around a heading ("**Data availability**").
_MARKUP = re.compile(r"[#*_]+")

#: A body heading is a short line.
MAX_HEADING_CHARACTERS = 60


def back_matter_spans(pages: Sequence[Mapping[str, Any]],
                      taken: Mapping[int, Sequence[Mapping[str, Any]]]) -> Dict[int, List[Dict[str, Any]]]:
    """
    {page_number: [{"kind": "back_matter", "start", "end"}, ...]}: each
    page's back matter, cut around the spans already left out on that page
    (`taken`: reference lists, tables, legends, placeholders).

    `pages` are the readable pages in order (`page_number`, `content`).
    """
    found: Dict[int, List[Dict[str, Any]]] = {}
    last_opening = _last_opening_heading(pages)
    still_open = False                  # a section runs on from the previous page
    chapter = None
    for index, page in enumerate(pages):
        page_chapter = (page.get("metadata") or {}).get("chapter")
        if page_chapter != chapter:
            still_open = False          # a new book chapter starts nothing open
        chapter = page_chapter
        if index == 0:
            continue                    # page 1 starts nothing (module docstring)
        sections, still_open = _sections_on_page(page["content"],
                                                 taken.get(page["page_number"], []),
                                                 still_open)
        # A "section" before the last Introduction/Results/Discussion heading
        # is a box beside the article's start (PLOS prints "Funding:" on page 2).
        sections = [(s, e) for s, e in sections if (index, s) > last_opening]
        spans = [piece for start, end in sections
                 for piece in _cut_around(start, end, taken.get(page["page_number"], []))]
        if spans:
            found[page["page_number"]] = spans
    return found


# --- helpers (after the main function, per CLAUDE.md) ----------------------

def _last_opening_heading(pages: Sequence[Mapping[str, Any]]) -> Tuple[int, int]:
    """(page index, offset) of the document's last Introduction, Results,
    Discussion or Conclusions heading; (-1, -1) when it has none. Back matter
    never comes before one of them (Methods and appendices may follow it)."""
    last = (-1, -1)
    for index, page in enumerate(pages):
        for line_start, _line_end, text in _lines(page["content"]):
            plain = _MARKUP.sub("", text).strip()
            if len(plain) <= MAX_HEADING_CHARACTERS and _OPENING_HEADING.match(plain):
                last = (index, line_start)
    return last

def _sections_on_page(content: str, taken: Sequence[Mapping[str, Any]],
                      continuing: bool) -> Tuple[List[Tuple[int, int]], bool]:
    """The (start, end) back-matter sections of one page, and whether one is
    still open at the page's end."""
    lists = [span for span in taken if span.get("kind") == "reference_list"]
    sections: List[Tuple[int, int]] = []
    start = 0 if continuing else None
    for line_start, line_end, text in _lines(content):
        # A reference list ends the section where the list begins.
        in_list = any(s["start"] < line_end and line_start < s["end"] for s in lists)
        if start is not None and (_starts_body(text) or in_list):
            sections.append((start, line_start))
            start = None
        if start is None and _starts_back_matter(text) and not _inside(line_start, taken):
            start = line_start
    if start is not None:
        sections.append((start, len(content)))
    return [(s, e) for s, e in sections if e > s], start is not None


def _starts_back_matter(line: str) -> bool:
    """Whether a line begins with a back-matter heading, alone or run in."""
    plain = _MARKUP.sub("", line).strip()
    return bool(_OWN_LINE.match(plain) or _RUN_IN.match(plain))


def _starts_body(line: str) -> bool:
    """Whether a line is a heading that is not back matter: body text again."""
    plain = _MARKUP.sub("", line).strip()
    if _starts_back_matter(line):
        return False
    if len(plain) <= MAX_HEADING_CHARACTERS and _BODY_HEADING.match(plain):
        return True
    return bool(_MARKDOWN_HEADING.match(line))


def _inside(position: int, spans: Sequence[Mapping[str, Any]]) -> bool:
    return any(span["start"] <= position < span["end"] for span in spans)


def _cut_around(start: int, end: int,
                taken: Sequence[Mapping[str, Any]]) -> List[Dict[str, Any]]:
    """The parts of [start, end) that no taken span covers, as back_matter spans."""
    pieces, position = [], start
    for span in sorted(taken, key=lambda s: s["start"]):
        if span["end"] <= position or span["start"] >= end:
            continue
        if span["start"] > position:
            pieces.append((position, span["start"]))
        position = max(position, span["end"])
    if position < end:
        pieces.append((position, end))
    return [{"kind": "back_matter", "start": s, "end": e} for s, e in pieces if e > s]


def _lines(content: str) -> List[Tuple[int, int, str]]:
    """(start, end, text) of every non-blank line (as `page_body._lines`)."""
    lines, position = [], 0
    for raw in content.splitlines(keepends=True):
        text = raw.rstrip("\r\n")
        if text.strip():
            lines.append((position, position + len(text), text))
        position += len(raw)
    return lines
