"""
The measures amendment A14 adds (round 3), for one tool on one paper.

For biology researchers: round 2 said "body text 0.74" but not WHY. These
split it by what goes wrong, and split citations by the stage where they
are lost:

  body_paragraphs_intact   key paragraphs one output paragraph holds whole
  body_furniture_per_10p   running heads/footers/page numbers in the body
  body_caption_leak        key captions that turn up inside the body text
  body_table_leak          key tables whose cell text turns up in the body
  citation_markers_found   citing key paragraphs where the tool linked anything
  citation_resolved_right  of those paragraphs' citations, the share linked right

Every measure is None ("not supported" or "not applicable") when the tool
has no field it needs, or the paper has nothing to measure. Lower is better
for the three "leak/furniture" measures; higher for the rest.
"""
from __future__ import annotations

import re
from collections import Counter
from html.parser import HTMLParser

from rapidfuzz import fuzz
from rapidfuzz.distance import Levenshtein

from .align import Span, Stream, normalise_paragraph
from .metrics import COVERAGE_THRESHOLD, key_link_targets, place

#: A14 3a: a furniture line sits in the top or bottom 8% of the page ...
BAND = 0.08
#: ... and repeats (digits removed) on at least 3 pages.
MIN_PAGES = 3
#: A14 3a: a caption "leaks" when its first 100 characters match at >= 0.8.
CAPTION_CHARS, CAPTION_SIMILARITY = 100, 80
#: A14 3a: table cells of 4+ characters; a table leaks when more than half are in the body.
MIN_CELL_CHARS, TABLE_LEAK_SHARE = 4, 0.5
INTACT_SHARE = 0.8


def score_a14(key: dict, tool: dict, spans: list[Span] | None, stream: Stream | None,
              id_map: dict[str, str] | None, furniture: list[str] | None,
              pages: int | None) -> dict:
    """Every A14 measure for one tool on one paper."""
    result = {"body_paragraphs_intact": paragraphs_intact(spans, stream),
              "body_furniture_per_10p": furniture_rate(stream, furniture, pages),
              "body_caption_leak": caption_leak(key, stream),
              "body_table_leak": table_leak(key, stream)}
    result.update(citation_stages(key, tool, spans, stream, id_map))
    return result


# --- 3a: body text, by what goes wrong -----------------------------------------

def paragraphs_intact(spans, stream) -> float | None:
    """Share of key paragraphs that ONE output paragraph holds (>= 80% of the
    aligned span inside it, and the span itself a match, §6.2)."""
    if spans is None or stream is None or not spans:
        return None
    intact = 0
    for span in spans:
        if span.start < 0 or span.score < COVERAGE_THRESHOLD:
            continue
        start, end = paragraph_range(stream, span.start)
        inside = max(0, min(end, span.end) - max(start, span.start))
        if span.end > span.start and inside / (span.end - span.start) >= INTACT_SHARE:
            intact += 1
    return intact / len(spans)


def furniture_rate(stream, furniture, pages) -> float | None:
    """Furniture lines found in the output body, per 10 pages of the paper."""
    if stream is None or furniture is None or not pages:
        return None
    body = without_digits(stream.text)
    found = sum(body.count(line) for line in furniture)
    return 10 * found / pages


def caption_leak(key, stream) -> float | None:
    """Share of key figure and table captions whose opening is inside the body."""
    if stream is None:
        return None
    captions = [normalise_paragraph(c.get("caption") or "")
                for c in (key.get("figures") or []) + (key.get("tables") or [])]
    openings = [c[:CAPTION_CHARS] for c in captions if len(c) >= 20]
    if not openings:
        return None
    leaked = sum(opening_similarity(opening, stream.text) >= CAPTION_SIMILARITY / 100
                 for opening in openings)
    return leaked / len(openings)


def opening_similarity(opening: str, text: str) -> float:
    """§6.2's similarity: the best-aligned span of the body, then 1 minus the
    normalised edit distance between it and the caption opening. (A plain
    partial_ratio was more lenient: it scored a body sentence ABOUT a figure
    0.81-0.86 against that figure's caption on the pilots.)"""
    alignment = fuzz.partial_ratio_alignment(opening, text)
    if alignment is None or alignment.dest_end <= alignment.dest_start:
        return 0.0
    return Levenshtein.normalized_similarity(opening, text[alignment.dest_start:alignment.dest_end])


def table_leak(key, stream) -> float | None:
    """Share of key tables (with cells) more than half of whose cells are in the body."""
    if stream is None:
        return None
    tables = [cells_of(t.get("html") or "") for t in key.get("tables") or []]
    tables = [cells for cells in tables if cells]
    if not tables:
        return None
    leaked = sum(sum(cell in stream.text for cell in cells) / len(cells) > TABLE_LEAK_SHARE
                 for cells in tables)
    return leaked / len(tables)


# --- 3b: citations, by stage ---------------------------------------------------

def citation_stages(key, tool, spans, stream, id_map) -> dict:
    """Markers found (any link in a citing key paragraph) and resolved right."""
    empty = {"citation_markers_found": None, "citation_resolved_right": None}
    if tool.get("citation_links") is None or spans is None or stream is None:
        return empty
    key_targets = key_link_targets(key, "reference_ids", "citations")
    if not key_targets:
        return empty
    placed: dict[int, list] = {}
    for link in tool["citation_links"]:
        k = place(stream.position_of(link["paragraph_index"], link["offset"]), spans)
        if k is not None:
            placed.setdefault(k, []).extend((id_map or {}).get(t) for t in link["reference_ids"])
    found = [k for k in key_targets if placed.get(k)]
    in_found = sum(len(key_targets[k]) for k in found)
    right = sum(sum((Counter(t for t in placed[k] if t) & Counter(key_targets[k])).values())
                for k in found)
    return {"citation_markers_found": len(found) / len(key_targets),
            "citation_resolved_right": right / in_found if in_found else None}


# --- helpers ---------------------------------------------------------------------

def paragraph_range(stream: Stream, position: int) -> tuple[int, int]:
    """The [start, end) of the output paragraph holding a stream position."""
    starts = stream.paragraph_starts
    index = max(i for i, s in enumerate(starts) if s <= position) if starts else 0
    end = starts[index + 1] if index + 1 < len(starts) else len(stream.text)
    return starts[index] if starts else 0, end


def without_digits(text: str) -> str:
    return re.sub(r" +", " ", re.sub(r"\d", " ", text)).strip()


class _Cells(HTMLParser):
    def __init__(self):
        super().__init__()
        self.cells, self._in, self._text = [], False, []

    def handle_starttag(self, tag, attrs):
        if tag in ("td", "th"):
            self._in, self._text = True, []

    def handle_endtag(self, tag):
        if tag in ("td", "th") and self._in:
            self.cells.append("".join(self._text))
            self._in = False

    def handle_data(self, data):
        if self._in:
            self._text.append(data)


def cells_of(html: str) -> list[str]:
    """A key table's cell texts, normalised as the body is, 4+ characters."""
    parser = _Cells()
    parser.feed(html)
    cells = [normalise_paragraph(c) for c in parser.cells]
    return [c for c in cells if len(c) >= MIN_CELL_CHARS]


def furniture_lines(pdf_path) -> tuple[list[str], int]:
    """
    A paper's running lines, and its page count (A14 3a).

    A furniture line is a text-layer line in the top or bottom 8% of the
    page that, normalised and with digits removed, appears on 3 or more
    pages (running heads, journal footers; page numbers become empty and
    are counted through the line they sit on).
    """
    import pypdfium2 as pdfium
    pdf = pdfium.PdfDocument(str(pdf_path))
    pages: dict[str, set[int]] = {}
    try:
        for number in range(len(pdf)):
            page = pdf[number]
            width, height = page.get_size()
            text_page = page.get_textpage()
            for top, bottom in ((height, height * (1 - BAND)), (height * BAND, 0)):
                band = text_page.get_text_bounded(left=0, bottom=bottom, right=width, top=top)
                for line in band.splitlines():
                    folded = without_digits(normalise_paragraph(line))
                    if len(folded) >= 8:
                        pages.setdefault(folded, set()).add(number)
        count = len(pdf)
    finally:
        pdf.close()
    return sorted(line for line, seen in pages.items() if len(seen) >= MIN_PAGES), count
