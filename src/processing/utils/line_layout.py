#!/usr/bin/env python
"""
Where each line of the page text is printed, and where paragraphs start (fix T-PB).

For biology researchers: a printed page shows a new paragraph by its layout:
the first line is set in, or there is extra space above it, or the line above
stops short, or a heading in another type stands there. The text taken from a
PDF keeps the words and loses all of that. This module works in two steps
("cache facts, derive on read"):

1. `annotate_line_layout`, once, while the PDF is open: for every non-blank
   line of a page's `content` it stores WHERE that line is printed, as
   `metadata.line_layout` (one entry per line; see `FIELDS`).
2. `paragraph_starts` and `page_openings`, every time the document is written:
   they read those facts and say which lines start a paragraph, and whether a
   page opens in the middle of one. No PDF is needed, and no punctuation is
   read: a full stop at the end of a line says nothing about a paragraph. One
   thing is read from the text itself: a page that opens with a small letter
   goes on from the page before.

All lengths are in character heights, so one rule fits every type size.
Gates and measurements: `eval/paragraph_boundaries/` (GATE.md, GATE_2.md).
"""
from __future__ import annotations

import re
import statistics
from collections import Counter, defaultdict
from dataclasses import dataclass, replace
from typing import Any, Dict, List, Mapping, Optional, Sequence, Set, Tuple

from .layout_lines import LayoutLine, page_layout_lines
from .line_types import (ANCHOR_CHARACTERS, MIN_LINE_CHARACTERS, SIZE_TOLERANCE, _find_line,
                         _get, _height, _letter_string, _normal, _set_metadata,
                         document_body_type)

#: What one `line_layout` entry holds, in order, as one short text with "|"
#: between ("1|1.08|1.08|1.0|9.07|0.0|body|1|1.0|1.08|0"; nothing between two marks =
#: not known). An entry is "" when the line was not found in the PDF.
FIELDS = ("begins",      # 1 when it begins at its printed line's start (a superscript
                         # can cut a printed line into several content lines)
          "indent",      # its printed line's first letter, from the column's left edge
          "rise",        # first letter, from the first letter of the line above
          "gap",         # distance to the line above / the usual distance between lines
                         # of this type in this column (null: no line above)
          "short",       # how far the line above stops before the right edge (null: none)
          "end_short",   # how far this line's own last printed line stops before it
          "type",        # the type its first letters are set in: "body", or "name/size"
          "whole",       # 1 when (nearly) all its letters are set in that type, the
                         # last ones too ("... ubiquitylation. As" is a heading
                         # and its paragraph's first word, not a heading)
          "size",        # its letters' height / the document's running text's
          "hang",        # first letter, from the first letter of the line BELOW (null:
                         # none close below): an indent that needs no column edge
          "top")         # 1 when it is the first line of a column of running text

#: A column's left edge: the leftmost place where this share of its lines start.
EDGE_SHARE, EDGE_LINES = 0.15, 3
#: Distances needed to say what is usual for one type in one column.
MIN_STEPS = 3
#: Letters at a line's start that say which type it opens in.
OPENING_LETTERS = 6
#: ... and letters at its end that say whether it closes in the same one.
CLOSING_LETTERS = 2
#: A line is wholly in one type when this share of its letters is.
WHOLE_SHARE = 0.9

#: A paragraph's first line is set in by this much ...
MIN_INDENT, MAX_INDENT = 0.5, 4.0
#: ... and, when the line above is full, by the document's own usual indent.
SAME_INDENT = 0.15
#: A document indents its paragraphs when at least this many lines show it.
MIN_INDENTED_LINES = 3
#: Extra space above a line, over the usual distance.
MIN_GAP = 1.2
#: The line above stops short of the right edge by this much.
MIN_SHORT = 1.0
#: In a document that never indents, a short line alone must be this short
#: (ragged right margins stop up to two or three heights early).
CLEARLY_SHORT = 4.0
#: A line this far OUT of its column is a page's own print (a web address, a
#: stamp), never a paragraph.
OUTSIDE = -2.0
#: Any type that sets this share of a page's letters is running text there (a
#: Methods section in small print; a font embedded twice). A heading never does.
PAGE_TYPE_SHARE = 0.2
#: A heading at the very end of a page, or at the top of a column, is at least
#: this large (capitals are often set at 0.93); smaller print there is a
#: footnote, an affiliation, a licence or a legend.
MIN_HEADING_SIZE = 0.9
#: Letters this close to the first one are the same start (points are exact).
TOUCHING = 0.05
#: A displayed equation stands at least this far in.
DISPLAYED = 2.0
#: Lines whose heights differ by this share are set in one type: a condensed
#: font measures 7.2 in one line and 7.4 in the next. More is another heading:
#: a section's title and its first subtitle (11.2 and 11.8).
SAME_LINE_TYPE = 0.04
#: A heading holds at least this many letters or digits.
MIN_HEADING_CHARACTERS = 3
#: ... and at most this many. On a model-read page one line is a whole
#: paragraph, and one that opens in bold (a legend) is no heading.
MAX_HEADING_CHARACTERS = 150
#: A line whose first letters are not in the PDF as written ("β2" is stored
#: there as "b2") is looked up by fewer of them, if they stand there only once.
SHORT_ANCHORS = (20, 12)

#: A list item's mark: a bullet, "1.", "(2)", "a)".
_LIST_MARK = re.compile(r"^\s*(?:[•●▪■◦‣–]\s*\S|\(?(?:\d{1,2}|[a-z]|[ivx]{1,4})[.)]\s+\S)")
#: A page can open with a citation that looks like one: "(21) compared with".
_CITATION = re.compile(r"^\s*\(\d{1,2}\)\s*[a-z,]")
#: A model-read page writes a heading with "#".
_MARKDOWN_HEADING = re.compile(r"^\s*#{1,6}\s")
#: A publisher's stamp, never running text ("Vol.:(0123456789)", "1234567890():,;").
_STAMP = re.compile(r"^\s*(?:Vol[.:]*\s*\(\d|\(?0?123456789)")

#: A line above a page's text that is not part of it: a figure's web address, a
#: roman page number, "(legend continued on next page)".
_OWN_PRINT = re.compile(r"^\s*(?:https?://\S+|[ivxlc]+|\(legend continued[^)]*\))\s*$")

#: What may stand before a page's first letter (brackets, a model's markdown).
_OPENING_MARKS = "*$_ (["

#: Pages read from the text layer: their lines are printed lines.
_TEXT_LAYER_METHODS = ("pymupdf", "two_shot_title_page")


def annotate_line_layout(pages: List[Any], pdf_pages: Sequence[Any]) -> None:
    """
    Store `line_layout` in the metadata of every page that has text, in place.

    Args:
        pages: the document's pages (`ContentPage` objects or dicts with
            `page_number`, `content` and `metadata`).
        pdf_pages: the PDF's pages (`PdfPage`), index 0 = page 1.

    A page with no text layer (a scan) gets nothing: no evidence, no fact.
    """
    body = document_body_type(pdf_pages)
    if body is None:
        return
    for page in pages:
        number, content = _get(page, "page_number"), _get(page, "content")
        if not isinstance(number, int) or not 1 <= number <= len(pdf_pages) or not content:
            continue
        facts = page_line_layout(content, pdf_pages[number - 1], body,
                                 written_by_model=not _from_text_layer(
                                     {"metadata": _get(page, "metadata")}))
        if any(facts):
            metadata = dict(_get(page, "metadata") or {})
            metadata["line_layout"] = facts
            _set_metadata(page, metadata)


def record_line_layout(cache: Any, pages: List[Any], logger: Any) -> None:
    """`annotate_line_layout` from an open document (`DocumentCache`), as the
    article and the book strategies call it. A hint only: a failure costs
    paragraph marks, never text."""
    try:
        annotate_line_layout(pages, [cache.page(i) for i in range(cache.page_count)])
    except Exception as error:
        logger.warning("Line layout not recorded: %s", error)


def page_line_layout(content: str, pdf_page: Any, body: Tuple[str, float],
                     written_by_model: bool = False) -> List[str]:
    """One entry (`FIELDS`) per non-blank line of `content`; "" = not found.
    `written_by_model`: its letters may differ from the PDF's (`SHORT_ANCHORS`)."""
    everything = pdf_page.characters()
    running = _running_types(everything, body)
    printed = _printed_lines(page_layout_lines(everything, 1, pdf_page.size[1]), running)
    home = {id(ch): line for line in printed for ch in line.characters}
    characters = [ch for ch in everything if _normal(ch.text)]
    letters, owners = _letter_string(characters)
    facts: List[str] = []
    pointer, previous = 0, None
    for text in content.splitlines():
        if not text.strip():
            continue
        wanted = _normal(text)
        found, pointer = _find_line(wanted, letters, pointer)
        if found is None and written_by_model:
            found = _find_beginning(wanted, letters)
        if found is None:
            facts.append("")
            previous = None
            continue
        first = characters[owners[found[0]]]
        last = characters[owners[_line_end(wanted, letters, found) - 1]]
        line, end = home.get(id(first)), home.get(id(last))
        set_in = [characters[owners[i]] for i in range(*found)]
        facts.append(_packed(_entry(first, line, end, previous, set_in, running, body[1])))
        previous = end
    return facts


def paragraph_starts(pages: Sequence[Mapping[str, Any]],
                     spans: Mapping[int, Sequence[Mapping[str, Any]]]) -> Dict[int, List[int]]:
    """
    {page_number: offsets in `content` where a paragraph, a heading or a list
    item starts}, for the pages read from the text layer.

    `spans`: each page's furniture and outside-body spans; a line inside one
    starts nothing, and is no evidence for the line below it.
    """
    lines = {page["page_number"]: body_lines(page, spans.get(page["page_number"], ()))
             for page in pages}
    usual = usual_indent([line for page in pages if _from_text_layer(page)
                          for line in lines[page["page_number"]]])
    return {page["page_number"]: [line.start for line, starts in
                                  zip(lines[page["page_number"]],
                                      _starts_of_page(lines[page["page_number"]], usual))
                                  if starts]
            for page in pages
            if _from_text_layer(page) and (page.get("metadata") or {}).get("line_layout")}


def page_openings(pages: Sequence[Mapping[str, Any]],
                  spans: Mapping[int, Sequence[Mapping[str, Any]]]) -> Dict[int, Optional[bool]]:
    """
    {page_number: whether the page's running text opens in the middle of a
    paragraph}: True, False, or None when the layout does not say.
    """
    lines = {page["page_number"]: [line for line in
                                   body_lines(page, spans.get(page["page_number"], ()))
                                   if not _STAMP.match(line.text) and not _OWN_PRINT.match(line.text)
                                   and not (line.fact and line.fact["indent"] <= OUTSIDE)]
             for page in pages}
    # From every page with facts: in some papers few pages are text-layer.
    # (`paragraph_starts` only marks text-layer pages and keeps to those.)
    usual = usual_indent([line for page in pages for line in lines[page["page_number"]]])
    openings: Dict[int, Optional[bool]] = {}
    last: Optional[BodyLine] = None       # the last line of running text (or heading) so far
    for page in pages:
        here = lines[page["page_number"]]
        openings[page["page_number"]] = _opens_mid_paragraph(here[0], last, usual) if here else None
        last = _last_running_line(here) or last
    return openings


# --- step 2, the rule: helpers -----------------------------------------------

@dataclass
class BodyLine:
    """One line of `content` that reaches `body`, with its layout facts."""

    text: str
    start: int                    # offset in `content` where it starts (its blanks included)
    fact: Optional[Dict[str, Any]]
    follows: bool                 # the content line just above it reaches `body` too


def body_lines(page: Mapping[str, Any],
               spans: Sequence[Mapping[str, Any]]) -> List[BodyLine]:
    """The lines of a page's `content` that reach `body`, in order.

    A line whose beginning is cut off by a span keeps its place but loses its
    facts: they describe a line start that is no longer there.
    """
    content = page.get("content") or ""
    facts = (page.get("metadata") or {}).get("line_layout") or []
    hidden = bytearray(len(content))
    for span in spans:
        hidden[span["start"]:span["end"]] = b"\1" * (min(span["end"], len(content)) - span["start"])
    result: List[BodyLine] = []
    offset, index, above_in_body = 0, 0, False
    for raw in content.splitlines(keepends=True):
        if raw.strip():
            entry = facts[index] if index < len(facts) else None
            index += 1
            first = offset + len(raw) - len(raw.lstrip())
            shown = next((i for i in range(first, offset + len(raw))
                          if not hidden[i] and not content[i].isspace()), None)
            if shown is not None:
                fact = _unpacked(entry) if entry and shown == first else None
                # From the line's own beginning when only blanks stand before it,
                # so that a break put there leaves a truly empty line above it.
                start = offset if shown == first else shown
                result.append(BodyLine(content[shown:offset + len(raw)].strip(), start, fact,
                                       above_in_body))
            above_in_body = shown is not None
        offset += len(raw)
    return result


def usual_indent(lines: Sequence[BodyLine]) -> Optional[float]:
    """The document's paragraph indent: the commonest one among lines of
    running text set in below a short line. None when it does not indent."""
    seen = Counter(round(line.fact["indent"], 1) for line in lines
                   if line.fact and line.fact["type"] == "body" and _set_in(line.fact)
                   and (line.fact["short"] or 0) >= MIN_SHORT)
    if not seen:
        return None
    best = max(seen, key=lambda value: (_near(seen, value), seen[value], -value))
    return best if _near(seen, best) >= MIN_INDENTED_LINES else None


def _near(seen: Counter, value: float) -> int:
    return sum(n for other, n in seen.items() if abs(other - value) <= SAME_INDENT)


def _starts_of_page(lines: Sequence[BodyLine], usual: Optional[float]) -> List[bool]:
    """Whether each body line of one page starts a paragraph, heading or item."""
    starts: List[bool] = []
    above, in_heading = None, False           # in_heading: the line above is a heading's
    for line in lines:
        same_type = bool(above and line.follows and line.fact and above.fact
                         and _is_one_type(line.fact["type"], above.fact["type"], SAME_LINE_TYPE))
        heading = _is_heading(line) or (in_heading and same_type and bool(line.fact["whole"]))
        starts.append(_starts(line, above, usual, heading, in_heading, same_type))
        above, in_heading = line, heading
    return starts


def _starts(line: BodyLine, above: Optional[BodyLine], usual: Optional[float],
            heading: bool, in_heading: bool, same_type: bool) -> bool:
    """The rule, strongest evidence first. `heading`: this line is (part of) a
    heading; `in_heading`: the line above is; `same_type`: both are set alike."""
    fact = line.fact
    if (fact is None or not fact["begins"] or fact["indent"] <= OUTSIDE
            or (_is_display(line, usual) and not heading)):
        return False
    near = above if line.follows and above is not None and (
        in_heading or _is_evidence(above, usual)) else None
    if (near and in_heading and near.fact["size"] < MIN_HEADING_SIZE
            and fact["gap"] is None and fact["type"] == "body"):
        near = None         # a note's last line; the text goes on in another column
    gap = (fact["gap"] or 0.0) if near else 0.0
    short = (fact["short"] or 0.0) if near else 0.0
    if near and in_heading:
        return gap >= MIN_GAP if same_type else True    # its next line, or what it heads
    if _LIST_MARK.match(line.text) and (short >= MIN_SHORT or gap >= MIN_GAP
                                        or (fact["rise"] or 0) <= -MIN_INDENT):
        return True
    under_run_in = near is not None and near.fact["type"] != "body" and not near.fact["whole"]
    if fact["type"] != "body" and not same_type and not under_run_in:
        # A heading, or a paragraph that opens with its heading on the same
        # line. A line of prose can open with an italic word by chance, so
        # there the line above must be clearly short.
        return (gap >= MIN_GAP or short >= (MIN_SHORT if heading else CLEARLY_SHORT)
                or (heading and (near is None or _tops_its_column(fact))))
    if _set_in(fact):
        if near is not None and _LIST_MARK.match(near.text):     # an item's hanging line?
            return short >= CLEARLY_SHORT or gap >= MIN_GAP
        return short >= MIN_SHORT or gap >= MIN_GAP or _is_usual(fact, usual)
    if short >= MIN_SHORT and (gap >= MIN_GAP or _is_usual(fact, usual)):
        return True
    return usual is None and short >= CLEARLY_SHORT


def _tops_its_column(fact: Mapping[str, Any]) -> bool:
    """The line before it in the text is another column's last one and says
    nothing about it. Not smaller print: the end of a legend, or a note in
    the margin."""
    return bool(fact["top"]) and fact["size"] >= MIN_HEADING_SIZE


def _is_evidence(above: BodyLine, usual: Optional[float]) -> bool:
    """Whether the line above can say anything about the line below it: not a
    displayed equation, not a page's own print, and found in the PDF."""
    return (above.fact is not None and above.fact["indent"] > OUTSIDE
            and not _is_display(above, usual))


def _opens_mid_paragraph(first: BodyLine, last: Optional[BodyLine],
                         usual: Optional[float]) -> Optional[bool]:
    """Whether a page's first body line continues the paragraph of the last
    body line before it (`last`, on an earlier page)."""
    if last is None or _MARKDOWN_HEADING.match(first.text):
        return False
    if _begins_small(first.text):
        return True
    if _is_heading(last) or _MARKDOWN_HEADING.match(last.text):
        return False
    if first.fact is None:
        return None
    first = _with_sure_indent(first)
    if _is_heading(first) or _opens_with_title(first) or _is_list_item(first.text):
        return False
    if usual is not None:
        return not (_set_in(first.fact) and _is_usual(first.fact, usual))
    if last.fact is None or last.fact["end_short"] is None:
        return None
    return last.fact["end_short"] < CLEARLY_SHORT


def _begins_small(text: str) -> bool:
    """Whether a page's first line opens with a small letter: no paragraph
    does, but for a few names ("p53"). A list item ("a) ...") is not meant."""
    return text.lstrip(_OPENING_MARKS)[:1].islower() and not _is_list_item(text)


def _is_list_item(text: str) -> bool:
    """Whether a page's first line is a list item, not a citation in brackets."""
    return bool(_LIST_MARK.match(text)) and not _CITATION.match(text)


def _opens_with_title(line: BodyLine) -> bool:
    """A run-in heading ("Cell culture. Cells were ..."): a capital letter set
    in another type, the rest of the line not (a table's note is all in it)."""
    return (line.fact["type"] != "body" and not line.fact["whole"]
            and line.text[:1].isupper())


def _with_sure_indent(line: BodyLine) -> BodyLine:
    """The line with its indent read from the line below it, when it seems to
    stand further in than any paragraph does: there the column's edge is wrong
    (a page with a wide margin that holds a logo or notes). No line close
    below it: nothing shows an indent, so none is claimed."""
    if line.fact["indent"] <= MAX_INDENT:
        return line
    return replace(line, fact={**line.fact, "indent": line.fact["hang"] or 0.0})


def _last_running_line(lines: Sequence[BodyLine]) -> Optional[BodyLine]:
    """A page's last line of running text, or the heading that ends the page.
    Smaller print below it (footnotes, affiliations) is passed over."""
    for line in reversed(lines):
        if line.fact is None or line.fact["type"] == "body" or _MARKDOWN_HEADING.match(line.text):
            return line
        if line is lines[-1] and _is_heading(line) and line.fact["size"] >= MIN_HEADING_SIZE:
            return line
    return None


def _set_in(fact: Mapping[str, Any]) -> bool:
    """Set in from the column's edge and, where known, from the line above."""
    return (MIN_INDENT <= fact["indent"] <= MAX_INDENT
            and (fact["rise"] is None or fact["rise"] >= MIN_INDENT))


def _is_usual(fact: Mapping[str, Any], usual: Optional[float]) -> bool:
    return usual is not None and abs(fact["indent"] - usual) <= SAME_INDENT


def _is_heading(line: BodyLine) -> bool:
    """A line wholly in another type than the running text."""
    return bool(line.fact and line.fact["type"] != "body" and line.fact["whole"]
                and line.fact["indent"] < DISPLAYED
                and MIN_HEADING_CHARACTERS <= len(_normal(line.text)) <= MAX_HEADING_CHARACTERS
                and any(ch.isalpha() for ch in line.text))


def _is_display(line: BodyLine, usual: Optional[float]) -> bool:
    """A displayed equation or a piece of one: standing far in (further than
    a paragraph's first line does)."""
    return line.fact is not None and line.fact["indent"] >= max(DISPLAYED, (usual or 0) + 2 * SAME_INDENT)


def _from_text_layer(page: Mapping[str, Any]) -> bool:
    return (page.get("metadata") or {}).get("processing_method") in _TEXT_LAYER_METHODS


# --- step 1, the facts: helpers ----------------------------------------------

@dataclass
class _Printed:
    """One whole printed line of one column, with its column's measures."""

    x0: float
    x1: float
    baseline: float
    height: float
    characters: List[Any]
    left: float = 0.0             # the column's edges
    right: float = 0.0
    leading: float = 1.0          # the column's usual distance between lines
    above: Optional["_Printed"] = None
    below: Optional["_Printed"] = None
    tops_text: bool = False       # first line of a column that holds running text


def _printed_lines(lines: Sequence[LayoutLine], running: Set[Tuple[str, float]]) -> List[_Printed]:
    """The page's printed lines; pieces of one justified line (cut at wide
    word gaps) joined again; each knows its column's edges and leading."""
    columns: Dict[Tuple[int, int], Dict[int, List[LayoutLine]]] = defaultdict(
        lambda: defaultdict(list))
    for line in lines:
        columns[(line.band, line.column)][round(line.baseline)].append(line)
    result: List[_Printed] = []
    for rows in columns.values():
        column = [_Printed(min(p.x0 for p in parts), max(p.x1 for p in parts),
                           parts[0].baseline, max(p.height for p in parts),
                           [ch for p in parts for ch in p.chars])
                  for _, parts in sorted(rows.items())]
        _measure_column(column, running)
        result.extend(column)
    return result


def _measure_column(column: List[_Printed], types: Set[Tuple[str, float]]) -> None:
    """Set the edges, the leading and the line above on every line of a column."""
    in_body_type = [line for line in column if _type_of(line.characters, types) == "body"]
    running = in_body_type or column
    column[0].tops_text = bool(in_body_type)
    left = _left_edge([line.x0 for line in running])
    ends = sorted(line.x1 for line in running)
    right = ends[int(0.9 * (len(ends) - 1))]
    leadings = _leadings(column)
    for index, line in enumerate(column):
        line.left, line.right = left, right
        line.leading = leadings.get(_main_style(line), leadings[None])
        line.above = column[index - 1] if index else None
        line.below = column[index + 1] if index + 1 < len(column) else None


def _leadings(column: Sequence[_Printed]) -> Dict[Optional[Tuple[str, float]], float]:
    """{type: the usual distance between two lines of that type}, and the
    column's own under None. One column can hold an abstract set close and
    running text set wide: each is measured by itself."""
    steps: Dict[Optional[Tuple[str, float]], List[float]] = defaultdict(list)
    for above, line in zip(column, column[1:]):
        steps[None].append(line.baseline - above.baseline)
        if _main_style(above) == _main_style(line):
            steps[_main_style(line)].append(line.baseline - above.baseline)
    usual = {style: max(statistics.median(values), 0.1) for style, values in steps.items()
             if style is None or len(values) >= MIN_STEPS}
    usual.setdefault(None, 1.0)
    return usual


def _main_style(line: _Printed) -> Optional[Tuple[str, float]]:
    """The type most of a printed line's letters are set in."""
    counts = Counter(_style(ch) for ch in line.characters if ch.text.isalpha())
    return counts.most_common(1)[0][0] if counts else None


def _left_edge(starts: Sequence[float]) -> float:
    """The leftmost place where enough lines begin (a list's hanging lines can
    outnumber the running text's lines, so the commonest place will not do)."""
    places = Counter(round(x) for x in starts)
    enough = max(min(EDGE_LINES, len(starts)), EDGE_SHARE * len(starts))
    for place in sorted(places):
        if places[place] + places.get(place + 1, 0) >= enough:
            return float(min(x for x in starts if round(x) in (place, place + 1)))
    return min(starts)


def _entry(first: Any, line: Optional[_Printed], end: Optional[_Printed],
           previous: Optional[_Printed], set_in: Sequence[Any],
           running: Set[Tuple[str, float]], size: float) -> Optional[List[Any]]:
    """The facts (`FIELDS`) of one content line whose first letter is `first`."""
    if line is None:
        return None
    # A bullet or another mark may stand before its first letter; a letter may not.
    begins = int(not any(ch.text.isalnum() and ch.rect.x0 < first.rect.x0 - TOUCHING * line.height
                         for ch in line.characters))
    height = line.height or 1.0
    # Only the line just before it in the text is "the line above": a figure,
    # a table or another column's line between the two says nothing.
    above = line.above if line.above is not None and line.above is previous else None
    opening = _type_of(set_in[:OPENING_LETTERS], running)
    whole = (sum(_is_set_in(ch, opening, running) for ch in set_in) >= WHOLE_SHARE * len(set_in)
             and any(_is_set_in(ch, opening, running) for ch in set_in[-CLOSING_LETTERS:]))
    return [begins, round((line.x0 - line.left) / height, 2),
            round((line.x0 - above.x0) / height, 2) if above else None,
            round((line.baseline - above.baseline) / line.leading, 2) if above else None,
            round((line.right - above.x1) / height, 2) if above else None,
            round((end.right - end.x1) / height, 2) if end else None,
            opening, int(whole), round(_height(set_in[0]) / size, 2), _hang(line),
            int(line.tops_text)]


def _hang(line: _Printed) -> Optional[float]:
    """How far a printed line is set in from the one close below it."""
    if line.below is None or (line.below.baseline - line.baseline) / line.leading >= MIN_GAP:
        return None
    return round((line.x0 - line.below.x0) / (line.height or 1.0), 2)


def _packed(entry: Optional[Sequence[Any]]) -> str:
    """An entry as one short text (a list would take a line of the file per
    number). A font's name never holds the mark between the values."""
    if entry is None:
        return ""
    return "|".join("" if value is None else str(value).replace("|", "") for value in entry)


def _unpacked(text: Any) -> Optional[Dict[str, Any]]:
    """The entry as {field: value}; None when it does not hold every field."""
    if not isinstance(text, str):
        return None
    values = text.split("|")
    if len(values) != len(FIELDS):
        return None
    try:
        return {field: value if field == "type" else (float(value) if value else None)
                for field, value in zip(FIELDS, values)}
    except ValueError:
        return None


def _find_beginning(wanted: str, letters: str) -> Optional[Tuple[int, int]]:
    """Where a line begins whose first 40 letters are not in the PDF as written
    (`SHORT_ANCHORS`); None when its beginning stands there twice or never."""
    for length in SHORT_ANCHORS:
        if len(wanted) >= length and letters.count(wanted[:length]) == 1:
            start = letters.find(wanted[:length])
            return start, start + length
    return None


def _line_end(wanted: str, letters: str, found: Tuple[int, int]) -> int:
    """Where a content line ends in the page's letters. A long line found by
    its first letters only (`_find_line`) is followed to its last ones."""
    if found[1] - found[0] == len(wanted):
        return found[1]
    tail = wanted[-ANCHOR_CHARACTERS:]
    hit = letters.find(tail, found[0])
    return hit + len(tail) if hit >= 0 else found[1]


def _style(ch: Any) -> Tuple[str, float]:
    """A letter's font and size. Numbers at the end of a font's name are left
    out: one book embeds the same font as "Roman3" and as "Roman10"."""
    return ch.font.rstrip("0123456789"), _height(ch)


def _running_types(characters: Sequence[Any], body: Tuple[str, float]) -> Set[Tuple[str, float]]:
    """The types that are running text on this page: the document's, and the
    page's own commonest one when it sets at least half of the page."""
    types = {(body[0].rstrip("0123456789"), body[1])}
    counts = Counter(_style(ch) for ch in characters if ch.text.isalpha())
    if counts:
        style, letters = counts.most_common(1)[0]
        if letters >= PAGE_TYPE_SHARE * sum(counts.values()):
            types.add(style)
    return types


def _type_of(characters: Sequence[Any], running: Set[Tuple[str, float]]) -> str:
    """"body", or "font/size" for the commonest other type of these letters."""
    counts = Counter(_style(ch) for ch in characters if ch.text.isalnum())
    if not counts:
        return "body"
    font, height = counts.most_common(1)[0][0]
    if any(font == name and abs(height - size) <= SIZE_TOLERANCE * size
           for name, size in running):
        return "body"
    return f"{font}/{height}"


def _is_set_in(ch: Any, opening: str, running: Set[Tuple[str, float]]) -> bool:
    """Whether one letter is set in the type `opening` (`_type_of`)."""
    return _is_one_type(_type_of([ch], running), opening, SIZE_TOLERANCE)


def _is_one_type(one: str, other: str, tolerance: float) -> bool:
    """Whether two types ("body" or "font/height") are one font at heights
    that differ by no more than the share `tolerance`."""
    if one == other or "body" in (one, other):
        return one == other
    (font, height), (name, size) = one.rsplit("/", 1), other.rsplit("/", 1)
    return font == name and abs(float(height) - float(size)) <= tolerance * float(size)
