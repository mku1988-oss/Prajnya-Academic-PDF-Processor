"""
Prajnya contract JSON -> common format (protocol §3).

For biology researchers: Prajnya writes one JSON per document. Each page's
`content` is its text (line by line from the text layer, or Markdown from a
vision-model read). Figures and tables sit in each page's metadata; crops of
one printed figure share a `label_key`. At the `online` citation level the
`citations` block carries the reference list and the in-text markers, each
marker placed by page and `content_offset`.

Parts of the page text that Prajnya itself marks as headings, tables or
images are blanked with spaces (not deleted), so marker offsets stay valid.

Amendment A7: from contract 1.3, each page also marks what is not running
text (`metadata.furniture`: running heads, page numbers; `metadata.outside_body`:
figure and table placeholders, legends, the reference list). Those spans are
blanked the same way. From contract 1.2, the `mentions` block links in-text
"Fig. 3" / "Table 2" to the objects found; those become figure and table
links. Older outputs carry neither and convert as before.

Amendment A20: from contract 1.3 a page also carries `body`, which is `content`
with the same spans REMOVED (and, from contract 1.10, a drop capital on the
body's first line rejoined: "T$^{he}$" -> "The"). From A20 the adapter reads
that `body` for the text, and moves every marker offset from `content` into
`body` (`body_offset`), so a change Prajnya made in `body` alone is scored.
Pages without `body` (older outputs) convert exactly as before.
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from .common import (clean_doi, collapse_figures, crop, empty_document, figure_entry,
                     formulas_of_pieces, math_pieces, table_entry, year_of)


def convert(json_path: Path, paper_id: str, track: str = "offline") -> dict:
    """Read one Prajnya document JSON into the common format."""
    data = json.loads(json_path.read_text(encoding="utf-8"))
    tool = "prajnya_online" if track == "online" else "prajnya"
    version = (data.get("document_info") or {}).get("pipeline_version") or "v6.6.4"
    document = empty_document(paper_id, tool, version, track)
    document["metadata"] = metadata_of(data.get("metadata_final") or {})
    pages = data.get("pages") or []
    # Contract 1.10: the abstract, found on page 1 (null when none was found;
    # an older file has no field and stays "not returned").
    if data.get("abstract"):
        document["abstract"] = data["abstract"]
    document["body_paragraphs"] = [body_text(p) for p in pages]
    figures, unlabelled = figures_of(pages)
    document["figures"] = collapse_figures(figures)
    document["unlabelled_figure_objects"] = unlabelled
    # A11: formulas as written in the page text ($$..$$ display, $..$ inline).
    document["formulas"] = formulas_of_pieces(
        [piece for text in document["body_paragraphs"] for piece in math_pieces(text)])
    document["tables"] = [table_entry(t.get("table_id"), t.get("caption") or "",
                                      t.get("grid"))
                          for p in pages for t in (p.get("metadata") or {}).get("tables") or []]
    mentions = data.get("mentions")
    if mentions is not None:                             # contract 1.2 and later
        document["figure_links"] = mention_links(mentions.get("figures") or [], pages, "figure_ids")
        document["table_links"] = mention_links(mentions.get("tables") or [], pages, "table_ids")
    citations = data.get("citations") or {}
    if (citations.get("reference_list") or {}).get("status") not in (None, "not_requested"):
        document["references"] = references_of(citations.get("references") or [])
        document["citation_links"] = markers_of(citations.get("markers") or [], pages)
    return document


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

def metadata_of(meta: dict) -> dict:
    authors = registry_names(meta) or [split_name(name) for name in meta.get("authors") or []]
    return {"title": meta.get("title"), "authors": authors,
            "doi": clean_doi(meta.get("doi")), "year": year_of(meta.get("year")),
            "journal": meta.get("journal")}


def registry_names(meta: dict) -> list:
    """Contract 1.4 (amendment A10): the surnames Prajnya kept apart, when it
    wrote them, one per author ([] for an older file or an unknown list)."""
    parts = meta.get("author_names") or []
    if not parts or len(parts) != len(meta.get("authors") or []):
        return []
    return [{"surname": (p.get("family") or "").strip(), "given": (p.get("given") or "").strip()}
            for p in parts]


def split_name(name: str) -> dict:
    """One full name ("Dennis van der Meer") -> surname and given names.

    Prajnya writes each author as one string; the key (and GROBID) carry the
    surname as its own field. The surname is the last word that has letters
    (affiliation marks such as "{,}" or "✉" printed after a name are not
    part of it), together with any particles before it ("van der
    Meer", "de la Cruz", "dos Santos")."""
    words = [w for w in name.replace(",", " ").split() if any(c.isalpha() for c in w)]
    if not words:
        return {"surname": "", "given": ""}
    start = len(words) - 1
    while start > 1 and words[start - 1].lower() in SURNAME_PARTICLES:
        start -= 1
    return {"surname": " ".join(words[start:]), "given": " ".join(words[:start])}


# Lowercase words that belong to the surname that follows them.
SURNAME_PARTICLES = {"van", "von", "der", "den", "de", "del", "della", "di", "da",
                     "das", "do", "dos", "du", "la", "le", "ten", "ter", "bin", "al",
                     "el", "y"}


def body_text(page: dict) -> str:
    """The page's running text, with Prajnya's own headings, tables and images blanked.

    Amendment A20: when the page carries `body` (contract 1.3 and later) that
    text is taken as it was written, because Prajnya built it itself from the
    same spans and may have changed one line of it (a rejoined drop capital,
    contract 1.10) - reading `content` instead would hide that change from the
    benchmark. A page without `body` is converted the old way: its furniture
    and outside-body spans are blanked out of `content` with spaces.
    """
    written = page.get("body")
    if isinstance(written, str):
        content = written
    else:
        content = blank_spans(page.get("content") or "", page.get("metadata") or {})
    content = blank(content, r"<table.*?</table>", re.DOTALL | re.IGNORECASE)
    content = blank(content, r"!\[[^\]]*\]\([^)]*\)")
    content = blank(content, r"^\s{0,3}#{1,6} .*$", re.MULTILINE)
    for heading in (page.get("metadata") or {}).get("headings") or []:
        text = (heading.get("text") or "").strip()
        if len(text) >= 3:
            content = blank(content, r"^\s*" + re.escape(text) + r"\s*$",
                            re.MULTILINE, count=1)
    return content


def blank_spans(content: str, metadata: dict) -> str:
    """Blank every furniture and outside-body span (offsets index `content`)."""
    characters = list(content)
    for span in (metadata.get("furniture") or []) + (metadata.get("outside_body") or []):
        start, end = max(0, span.get("start") or 0), min(len(content), span.get("end") or 0)
        for i in range(start, end):
            if characters[i] not in "\r\n":
                characters[i] = " "
    return "".join(characters)


def mention_links(mentions: list[dict], pages: list[dict], field: str) -> list[dict]:
    """Mentions linked to an object found -> links naming its printed number.

    Each mention is placed by an offset into the page's `content`; the link
    carries the offset into the page's `body` (A20).
    """
    index_of_page = {p.get("page_number"): i for i, p in enumerate(pages)}
    return [{"paragraph_index": index_of_page[m["page_number"]],
             "offset": body_offset(pages[index_of_page[m["page_number"]]],
                                   m.get("content_offset") or 0),
             field: [str(m["number"])]}
            for m in mentions
            if m.get("targets") and m.get("page_number") in index_of_page]


def blank(text: str, pattern: str, flags: int = 0, count: int = 0) -> str:
    """Replace each match by the same number of spaces (offsets survive)."""
    return re.sub(pattern, lambda m: re.sub(r"[^\n]", " ", m.group(0)), text,
                  count=count, flags=flags)


def figures_of(pages: list[dict]) -> tuple[list[dict], int]:
    """One object per label group (crops sharing a label_key count once)."""
    figures, groups, unlabelled = [], {}, []
    for index, page in enumerate(pages):
        for figure in (page.get("metadata") or {}).get("figures") or []:
            key = figure.get("label_key")
            box = crop_of(index, figure.get("bbox"))
            if key and key in groups:                     # another panel of a figure seen
                groups[key]["crops"] = (groups[key]["crops"] or []) + box
                continue
            entry = figure_entry(figure.get("figure_id"), figure.get("caption") or "",
                                 label_source=figure.get("printed_label"), crops=box or None)
            if entry is None:
                unlabelled.append(figure.get("caption") or "")
                continue
            groups[key] = entry
            figures.append(entry)
    return figures, unlabelled


#: Contract rule 2: a figure `bbox` is in pixels of the rendered page image.
#: Prajnya renders that image at its extraction resolution (300 dpi, the
#: `target_dpi` of its extraction profile) with a 25 px white border
#: (RENDER_PADDING_PX); the contract does not record either, so they are
#: stated here and checked against the saved crops (A11).
RENDER_DPI = 300
RENDER_PADDING_PX = 25


def crop_of(page_index: int, bbox) -> list:
    """A Prajnya figure bbox (rendered-page pixels) -> one crop in PDF points."""
    if not bbox or len(bbox) != 4:
        return []
    points = [(v - RENDER_PADDING_PX) * 72.0 / RENDER_DPI for v in bbox]
    return [crop(page_index, points)]


def references_of(references: list[dict]) -> list[dict]:
    return [{"id": str(r.get("position")), "position": r.get("position"),
             "title": r.get("title"), "year": year_of(r.get("year")),
             "doi": clean_doi(r.get("doi")),
             "first_author_surname": r.get("first_author"),
             "raw": r.get("printed_text") or ""} for r in references]


def markers_of(markers: list[dict], pages: list[dict]) -> list[dict]:
    """Each marker -> (page index, offset, the reference positions it names).
    A marker with no offset is placed at the start of its page.

    Prajnya places a marker by an offset into `content`; the link carries the
    offset into the page's `body` (A20), whether the offset came from the
    marker itself or was found by searching the page text.
    """
    index_of_page = {p.get("page_number"): i for i, p in enumerate(pages)}
    links = []
    for marker in markers:
        index = index_of_page.get(marker.get("page_number"))
        if index is None or not marker.get("numbers"):
            continue
        page = pages[index]
        offset = marker.get("content_offset")
        if offset is None:
            offset = offset_from_context(page.get("content") or "",
                                         marker.get("context_before") or "")
        links.append({"paragraph_index": index,
                      "offset": body_offset(page, offset or 0),
                      "reference_ids": [str(n) for n in marker["numbers"]]})
    return links


def offset_from_context(content: str, context_before: str) -> int | None:
    """Where the marker stands, from the text just before it (whitespace-
    insensitive search of its last 30 characters)."""
    tail = re.sub(r"\s+", " ", context_before).strip()[-30:]
    if len(tail) < 8:
        return None
    pattern = r"\s+".join(re.escape(w) for w in tail.split(" "))
    found = re.search(pattern, content)
    return found.end() if found else None


def body_offset(page: dict, offset: int) -> int:
    """An offset into the page's `content` -> the matching offset into its `body`.

    `body` is `content` with the furniture and outside-body spans left out, so
    every offset after a left-out span has to move back by the characters
    `body` leaves out before it. An offset inside a left-out span goes to the
    place where that span was. When `body` also differs from that rebuild
    (contract 1.10: a drop capital rejoined on the body's first line), offsets
    after the changed stretch move by the change in length. From contract 1.12
    `body` also holds one more line break before each paragraph start
    (`metadata.paragraph_starts`, amendment A21): an offset moves on by the
    breaks that stand before it. A page with no `body` keeps its offsets.

    The removal rules are copied from `src/processing/utils/page_body.py`
    rather than imported: the benchmark must stay independent of `src/`.
    """
    body = page.get("body")
    if not isinstance(body, str):
        return offset
    content = page.get("content") or ""
    metadata = page.get("metadata") or {}
    stretches = _removed_stretches(content, (metadata.get("furniture") or [])
                                   + (metadata.get("outside_body") or []))
    rebuild = _text_without(content, stretches)
    moved = _offset_in_rebuild(offset, stretches)
    starts = [place for place in (_offset_in_rebuild(start, stretches) for start in
                                  sorted(metadata.get("paragraph_starts") or []))
              if rebuild[:place].strip()]          # the first text gets no break
    unbroken = _without_breaks(body, len(rebuild), starts)
    breaks_before = sum(place <= moved for place in starts)
    if rebuild != unbroken:
        moved = _offset_past_the_change(moved, rebuild, unbroken)
    return max(0, min(moved + breaks_before, len(body)))


def _without_breaks(body: str, rebuild_length: int, starts: list[int]) -> str:
    """`body` without the line breaks Prajnya added before its paragraph starts
    (`starts`: their places in the rebuild, in order). Counted from the end of
    the text, because a rejoined drop capital changes the first line's length."""
    length = len(body) - len(starts)
    for index in range(len(starts) - 1, -1, -1):
        place = length - (rebuild_length - starts[index]) + index
        body = body[:place] + body[place + 1:]
    return body


def _offset_in_rebuild(offset: int, stretches: list[tuple[int, int]]) -> int:
    """Where `offset` (an index into `content`) stands in the text with the
    left-out stretches removed: the characters removed before it are
    subtracted, and an offset inside a removed stretch goes to the place
    where that stretch was. It walks the very stretches `_text_without`
    removes, so text and offsets can never disagree."""
    removed_before = 0
    for start, end in stretches:
        if offset <= start:                      # at or before this stretch
            return offset - removed_before
        if offset <= end:                        # inside it: it was placed here
            return start - removed_before
        removed_before += end - start
    return offset - removed_before


def _offset_past_the_change(offset: int, rebuild: str, body: str) -> int:
    """Move an offset found in the rebuild into `body`, where the two differ by
    one changed stretch (Prajnya's rejoined drop capital): the stretch is the
    part of each string that is not a common prefix and a common suffix."""
    start, end = _changed_stretch(rebuild, body)
    if offset >= end:
        return offset + (len(body) - len(rebuild))
    if offset > start:
        return start                            # inside the changed stretch
    return offset


def _changed_stretch(rebuild: str, body: str) -> tuple[int, int]:
    """(start, end) of the changed stretch in both strings, from the common
    prefix and the common suffix (end is the end in `rebuild`)."""
    shared = 0
    while shared < min(len(rebuild), len(body)) and rebuild[shared] == body[shared]:
        shared += 1
    tail = 0
    while (tail < min(len(rebuild), len(body)) - shared
           and rebuild[len(rebuild) - 1 - tail] == body[len(body) - 1 - tail]):
        tail += 1
    return shared, len(rebuild) - tail


def _removed_stretches(content: str, spans: list[dict]) -> list[tuple[int, int]]:
    """The (start, end) stretches `text_without` leaves out of `content`.

    One walk in Prajnya's own order, so the rebuild and the offset mapping
    can never disagree: the raw spans are merged first (`_merged`: sorted,
    overlaps grown into one span, nothing clamped), then walked as
    `text_without` walks them - a start that stands before the walk's
    position is moved to that position, and only then is the end moved past
    the line break when the span is whole lines (`_through_line_break`).
    The order matters: a whole-line test must see the clamped start, and an
    end that stands before the walk's position must still have its break
    tested. Copied from `src/processing/utils/page_body.py`; the benchmark
    stays independent of `src/`."""
    stretches, position = [], 0
    for start, end in _merged(spans):
        if start < position:
            start = position
        position = _through_line_break(content, start, end)
        stretches.append((start, position))
    return stretches


def _text_without(content: str, stretches: list[tuple[int, int]]) -> str:
    """`content` with each (start, end) stretch left out - the text half of
    `text_without` in `src/processing/utils/page_body.py`, run on the
    stretches `_removed_stretches` found."""
    pieces, position = [], 0
    for start, end in stretches:
        if start < position:
            start = position
        pieces.append(content[position:start])
        position = end
    pieces.append(content[position:])
    return "".join(pieces)


def _merged(spans: list[dict]) -> list[tuple[int, int]]:
    """The raw spans as sorted, non-overlapping (start, end) pairs -
    `_merged` in `page_body.py`, copied exactly: overlapping and nested
    spans grow into one span, and nothing is clamped to the text's length."""
    merged: list[list[int]] = []
    for span in sorted(spans, key=lambda s: s["start"]):
        if merged and span["start"] <= merged[-1][1]:
            merged[-1][1] = max(merged[-1][1], span["end"])
        else:
            merged.append([span["start"], span["end"]])
    return [(start, end) for start, end in merged]


def _through_line_break(content: str, start: int, end: int) -> int:
    """`end` moved past the line break, when nothing but whitespace stands
    before the span on its line and after it on the last one: such a span is
    removed with its line break, so no empty line is left in its place -
    `_through_line_break` in `page_body.py`, copied exactly."""
    line_start = content.rfind("\n", 0, start) + 1
    line_end = content.find("\n", end)
    rest_of_line = content[end:] if line_end < 0 else content[end:line_end]
    if content[line_start:start].strip() or rest_of_line.strip():
        return end
    for newline in ("\r\n", "\n", "\r"):
        if content.startswith(newline, end):
            return end + len(newline)
    return end
