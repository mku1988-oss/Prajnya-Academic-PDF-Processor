"""
Repairs of the PDF text layer, made once a document is fully read (v6.12.0).

For biology researchers: some PDFs give a wrong character for a symbol, and
nothing on the page looks wrong until you read the text. The one repair made
here (gate `eval/wrong_chars/GATE.md`, rule 1) is for "cut codes": PDFium
returns U+D6FD, a Korean syllable, for a Greek beta set in a maths font,
because it drops the top digit of the maths letter's code U+1D6FD. The text
then reads "TGF-핽" instead of "TGF-β".

A cut code is changed ONLY when all of these hold:
  1. adding 0x10000 gives an assigned MATHEMATICAL letter;
  2. the font program embedded in the PDF contains that letter's glyph
     name (`u1D6FD`), so the PDF itself says what was drawn;
  3. that font program draws no Korean syllable (U+AC00-U+D3FF) anywhere in
     the paper, so real Korean text is never touched.
Then the plain letter is written (NFKC: "β"). Anything else is flagged and
left exactly as it was.

**When it runs.** After every page is read and before the file is written,
so page routing, classification, the coverage check and figure and table
detection all saw the text as it came from the PDF: no decision changes.
What it changes:
  - text-layer pages ("pymupdf" route): the page text and every string in
    the page's metadata (captions, headings);
  - other pages (a model read the page): figure and table captions and the
    headings, which come from the text layer, and those captions where they
    appear word for word inside the page text. The model's own text is not
    touched. A title page whose first shot is the text layer
    (`shot1_source: text_layer`, born-digital pages) counts as a text-layer
    page;
  - printed reference entries (`printed_text`, level `online`).
The title page's raw text (`profile.page_1_text`) is NOT changed: metadata
is derived from it again when references are re-checked (`--recite`), and
that must give the same answer as the run did. It is counted as left over.

Every change and flag is listed in `document_info.text_repairs` (contract
1.8). The switch is `text_repair.cut_codes` in the strategy config.
"""

from __future__ import annotations

import logging
import unicodedata
from collections import defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from .pdf.base import MATHS_FONT_LATIN1

LOG = logging.getLogger(__name__)

#: Where PDFium's cut maths codes land, and real Korean syllables below them.
CUT_CODE_FIRST, CUT_CODE_LAST = 0xD400, 0xD7FF
KOREAN_FIRST, KOREAN_LAST = 0xAC00, 0xD3FF
PLANE_1 = 0x10000

#: The text-layer route's `processing_method` (its historical name).
TEXT_LAYER_METHOD = "pymupdf"
#: A title page read from the text layer says so here (T37).
TEXT_LAYER_SHOT = ("shot1_source", "text_layer")
#: Page metadata built from the text layer on every page, whoever read the page.
TEXT_LAYER_FIELDS = ("headings",)
#: How many example contexts a wrong-character flag carries.
SUSPECT_CONTEXTS = 3


@dataclass
class CutCodePlan:
    """What the PDF's own fonts allow: {cut code: plain letter}, and the rest flagged."""

    changes: Dict[str, str] = field(default_factory=dict)
    records: List[Dict[str, Any]] = field(default_factory=list)
    flags: List[Dict[str, Any]] = field(default_factory=list)


def repair_cut_codes(profile, document_opener: Callable[[Path], Any], enabled: bool = True,
                     logger: Optional[logging.Logger] = None) -> Optional[Dict[str, Any]]:
    """
    Find the cut codes in one processed document and repair what the fonts prove.

    Args:
        profile: the processed `DocumentProfile`; its pages, captions and
            reference list are changed in place.
        document_opener: opens the PDF (a `PdfBackend.open`).
        enabled: the config switch. False records that the repair was off.
        logger: optional logger.

    Returns:
        The `text_repairs` record for the output file, or None when there is
        no result to repair (a failed document). A repair that fails is
        logged, nothing is changed, and the record says so.
    """
    log = logger or LOG
    result = profile.processing_result
    if result is None:
        return None
    if not enabled:
        return {"cut_codes": {"enabled": False}}
    try:                    # any failure, even a backend without `open`, is caught
        uses = scan_document(profile.pdf_path, document_opener)
        plan = plan_cut_codes(uses)
        replaced = apply_to_pages(result.pages, plan.changes)
        replaced += apply_to_references(result.citation_references, plan.changes)
    except Exception as error:
        log.error("Cut-code repair failed (%s); the text is left as read.", error)
        return {"cut_codes": {"enabled": True, "error": f"{type(error).__name__}: {error}"}}
    record = build_record(plan, replaced, profile)
    if plan.changes or plan.flags:
        log.info("Cut codes: %d replaced (%s), %d flagged, %d left in stored text",
                 replaced, ", ".join(f"U+{ord(c):04X}->{p}" for c, p in plan.changes.items()),
                 sum(f["count"] for f in plan.flags), record["cut_codes"]["left"]["count"])
    return record


def scan_document(pdf_path: Path, document_opener: Callable[[Path], Any]) -> List[tuple]:
    """Every character from U+AC00 to U+D7FF in the PDF: [(page number, FontedChar)]."""
    uses = []
    with document_opener(pdf_path) as document:
        for index in range(document.page_count):
            page = document.page(index)
            reader = getattr(page, "hangul_range_characters", None)
            if reader is not None:
                uses.extend((index + 1, used) for used in reader())
    return uses


def plan_cut_codes(uses: List[tuple]) -> CutCodePlan:
    """
    Decide each cut code from the fonts' evidence (the three conditions above).

    A code is changed only if EVERY use of it, in every font, passes; one
    failing use flags all of them, since the output can no longer say which
    use came from which font.
    """
    korean_fonts = {used.font_sha256 for _, used in uses
                    if KOREAN_FIRST <= ord(used.character) <= KOREAN_LAST}
    by_code: Dict[str, list] = defaultdict(list)
    for page, used in uses:
        if CUT_CODE_FIRST <= ord(used.character) <= CUT_CODE_LAST:
            by_code[used.character].append((page, used))

    plan = CutCodePlan()
    for code, found in sorted(by_code.items()):
        letter = maths_letter(code)
        reasons = sorted({reason for _, used in found
                          if (reason := failed_condition(used, letter, korean_fonts))})
        summary = _summary(code, found)
        if reasons:
            plan.flags.append({**summary, "reason": "; ".join(reasons)})
        else:
            plan.changes[code] = letter
            plan.records.append({**summary, "to": letter,
                                 "evidence": f"glyph u{ord(code) + PLANE_1:X} in the embedded font"})
    return plan


def apply_to_pages(pages: List[Any], changes: Dict[str, str]) -> int:
    """
    Replace the planned cut codes in the pages; returns how many were replaced.

    Text-layer pages: the page text and every string in the page metadata.
    Other pages: captions and headings, and those captions inside the page text.
    """
    if not changes:
        return 0
    replaced = 0
    for page in pages:
        metadata = page.metadata or {}
        if _is_text_layer_page(metadata):
            content, count = _replace(page.content, changes)
            new_metadata, more = _replace_strings(metadata, changes)
            replaced += count + more
        else:
            content, new_metadata, count = _repair_captions(page.content, metadata, changes)
            content, new_metadata, more = _repair_restored(content, new_metadata, changes)
            count += more
            for key in TEXT_LAYER_FIELDS:
                if key in new_metadata:
                    new_metadata[key], more = _replace_strings(new_metadata[key], changes)
                    count += more
            replaced += count
        if content != page.content:
            page.content = content
        if new_metadata != metadata:
            page.metadata = new_metadata
    return replaced


def apply_to_references(reference_data: Optional[Dict[str, Any]],
                        changes: Dict[str, str]) -> int:
    """Replace the planned cut codes in the printed reference entries (in place)."""
    if not changes or not isinstance(reference_data, dict):
        return 0
    replaced = 0
    for reference in reference_data.get("references") or []:
        text = reference.get("printed_text") if isinstance(reference, dict) else None
        if isinstance(text, str):
            reference["printed_text"], count = _replace(text, changes)
            replaced += count
    return replaced


def changes_from_record(record: Optional[Dict[str, Any]]) -> Dict[str, str]:
    """{code: letter} (cut codes and Symbol-font codes) from a written file's `text_repairs`, for `--recite`."""
    repairs = record or {}
    made = [change for kind in ("cut_codes", "symbol_codes")
            for change in (repairs.get(kind) or {}).get("changes") or []]
    return {chr(int(change["from"][2:], 16)): change["to"]
            for change in made
            if isinstance(change, dict) and str(change.get("from", "")).startswith("U+")}


# --- helpers (after the main functions) ------------------------------------

def maths_letter(code: str) -> Optional[str]:
    """The plain letter for a cut code, or None if 0x10000 up is not a maths letter."""
    full = chr(ord(code) + PLANE_1)
    if not unicodedata.name(full, "").startswith("MATHEMATICAL "):
        return None
    if not unicodedata.category(full).startswith("L"):
        return None
    plain = unicodedata.normalize("NFKC", full)
    return plain if len(plain) == 1 else None


def _is_text_layer_page(metadata: Dict[str, Any]) -> bool:
    """The page's text came from the PDF's text layer (the route, or a T37 title shot)."""
    key, value = TEXT_LAYER_SHOT
    return (metadata.get("processing_method") == TEXT_LAYER_METHOD
            or metadata.get(key) == value)


def failed_condition(used, letter: Optional[str], korean_fonts: set) -> Optional[str]:
    """The first condition this use fails, in words; None when it passes all three."""
    if letter is None:
        return "0x10000 up is not an assigned mathematical letter"
    if used.font_sha256 is None:
        return "the font is not embedded"
    if not used.glyph_named:
        return "the font program does not hold the glyph name"
    if used.font_sha256 in korean_fonts:
        return "the same font draws Korean syllables in this paper"
    return None


def build_record(plan: CutCodePlan, replaced: int, profile) -> Dict[str, Any]:
    """The `text_repairs` record, with whatever is still left in stored text."""
    left = _left_over(profile, set(plan.changes))
    return {"cut_codes": {"enabled": True, "changes": plan.records, "flags": plan.flags,
                          "replaced": replaced, "left": left}}


def _summary(code: str, found: list) -> Dict[str, Any]:
    return {"from": f"U+{ord(code):04X}", "fonts": sorted({used.font for _, used in found}),
            "count": len(found), "pages": sorted({page for page, _ in found})}


def _replace(text: str, changes: Dict[str, str]) -> tuple:
    count = sum(text.count(code) for code in changes)
    if count:
        for code, letter in changes.items():
            text = text.replace(code, letter)
    return text, count


def _replace_strings(value: Any, changes: Dict[str, str]) -> tuple:
    """A copy of `value` with every string repaired, and the count."""
    if isinstance(value, str):
        return _replace(value, changes)
    if isinstance(value, dict):
        total, copy = 0, {}
        for key, item in value.items():
            copy[key], count = _replace_strings(item, changes)
            total += count
        return copy, total
    if isinstance(value, list):
        total, copy = 0, []
        for item in value:
            new, count = _replace_strings(item, changes)
            copy.append(new)
            total += count
        return copy, total
    return value, 0


def _repair_captions(content: str, metadata: Dict[str, Any], changes: Dict[str, str]) -> tuple:
    """Captions on a model-read page, and the same captions inside its text."""
    new_metadata = dict(metadata)
    total = 0
    for key in ("figures", "tables"):
        items = metadata.get(key)
        if not isinstance(items, list):
            continue
        new_items = []
        for item in items:
            caption = item.get("caption") if isinstance(item, dict) else None
            if isinstance(caption, str):
                repaired, count = _replace(caption, changes)
                if count:
                    total += count * (1 + content.count(caption))
                    content = content.replace(caption, repaired)
                    item = {**item, "caption": repaired}
            new_items.append(item)
        new_metadata[key] = new_items
    return content, new_metadata, total


def _repair_restored(content: str, metadata: Dict[str, Any], changes: Dict[str, str]) -> tuple:
    """Text the missing-text repair put back on a model-read page: it is the
    PDF's own text, so it is repaired like any text-layer text, in the page
    text and in its record."""
    record = metadata.get("missing_text")
    if not isinstance(record, dict) or record.get("action") != "restored":
        return content, metadata, 0
    total, blocks = 0, []
    for block in record.get("blocks") or []:
        text = block.get("text") if isinstance(block, dict) else None
        if isinstance(text, str):
            repaired, count = _replace(text, changes)
            if count:
                total += count * (1 + content.count(text))
                content = content.replace(text, repaired)
                block = {**block, "text": repaired}
        blocks.append(block)
    if not total:
        return content, metadata, 0
    return content, {**metadata, "missing_text": {**record, "blocks": blocks}}, total


def missing_text_record(profile, enabled: bool) -> Dict[str, Any]:
    """
    The document's `text_repairs.missing_text` record, from its pages.

    For biology researchers: lists every block of prose put back from the
    PDF (born-digital pages) and every block only flagged (scans), with its
    page, size, score and text, so each one can be checked by eye.
    """
    if not enabled:
        return {"enabled": False}
    restored, flagged = [], []
    result = profile.processing_result
    for page in (result.pages if result is not None else []):
        record = (page.metadata or {}).get("missing_text")
        if not isinstance(record, dict):
            continue
        target = restored if record.get("action") == "restored" else flagged
        for block in record.get("blocks") or []:
            target.append({"page": page.page_number, **block})
    return {"enabled": True, "restored": restored, "flagged": flagged}


def suspect_character_record(profile, document_opener: Callable[[Path], Any],
                             logger: Optional[logging.Logger] = None) -> Dict[str, Any]:
    """
    The document's `text_repairs.suspect_characters` record (flags only).

    For biology researchers: lists characters of the PDF's text layer that are
    wrong and cannot be repaired from the PDF (gate
    `eval/wrong_char_flags/GATE.md`):
      - `lost_symbols`: a printed symbol the font gives no character for
        ("~4%" arrives with an invisible code; the stored text reads "4%"),
        per page whose text came from the text layer;
      - `maths_font_characters`: "¼ ½ ¾ ð Þ þ" drawn by a font other than
        the page's main text font, where they reach stored text taken from
        the PDF. In every development paper they stand for "=", "[", "(",
        ")" and "+"; the record says only what was found.
    Nothing is changed. A failure is logged and recorded as `error`.
    """
    log = logger or LOG
    result = profile.processing_result
    try:
        found = _scan_suspects(profile.pdf_path, document_opener)
        text_layer_pages = {page.page_number for page in result.pages
                            if _is_text_layer_page(page.metadata or {})}
        record = {"lost_symbols": _lost_symbols(found, text_layer_pages),
                  "maths_font_characters": _maths_font_characters(found, profile)}
    except Exception as error:
        log.error("Wrong-character flags failed (%s); none recorded.", error)
        return {"error": f"{type(error).__name__}: {error}"}
    if record["lost_symbols"] or record["maths_font_characters"]:
        log.info("Wrong-character flags: lost symbols on %d page(s), %d maths-font character(s)",
                 len(record["lost_symbols"]),
                 sum(item["in_stored_text"] for item in record["maths_font_characters"]))
    return record


def loop_record(profile) -> List[Dict[str, Any]]:
    """
    The document's `text_repairs.loops` list, from its pages.

    For biology researchers: every place where the reading model repeated a
    short piece of text over and over (a loop) and the repeat was cut back to
    one copy, with the page, the repeated text, how many copies there were
    and how many characters went. Empty when the model never looped.
    """
    result = profile.processing_result
    loops = []
    for page in (result.pages if result is not None else []):
        for loop in (page.metadata or {}).get("loop_removed") or []:
            if isinstance(loop, dict):
                loops.append({"page": page.page_number, **loop})
    return loops


def _scan_suspects(pdf_path: Path, document_opener: Callable[[Path], Any]) -> List[tuple]:
    """[(page number, SuspectChar)] for every page of the PDF."""
    found = []
    with document_opener(pdf_path) as document:
        for index in range(document.page_count):
            reader = getattr(document.page(index), "suspect_characters", None)
            if reader is not None:
                found.extend((index + 1, suspect) for suspect in reader())
    return found


def _lost_symbols(found: List[tuple], text_layer_pages: set) -> List[Dict[str, Any]]:
    """Per text-layer page: its lost symbols, by code, with example contexts."""
    by_page: Dict[int, list] = defaultdict(list)
    for page, suspect in found:
        if page in text_layer_pages and not _is_maths_font_character(suspect.character):
            by_page[page].append(suspect)
    records = []
    for page, suspects in sorted(by_page.items()):
        codes: Dict[str, int] = defaultdict(int)
        for suspect in suspects:
            codes[f"U+{ord(suspect.character):04X}"] += 1
        records.append({"page": page, "count": len(suspects), "codes": dict(sorted(codes.items())),
                        "fonts": sorted({suspect.font for suspect in suspects}),
                        "contexts": [s.context for s in suspects[:SUSPECT_CONTEXTS]]})
    return records


def _maths_font_characters(found: List[tuple], profile) -> List[Dict[str, Any]]:
    """Each (font, character) of the six, outside the main text font, found in stored text."""
    groups: Dict[tuple, list] = defaultdict(list)
    for page, suspect in found:
        if _is_maths_font_character(suspect.character) and not suspect.main_font:
            groups[(suspect.font, suspect.character)].append((page, suspect))
    stored = _stored_text_layer_strings(profile)
    records = []
    for (font, character), uses in sorted(groups.items()):
        in_stored = sum(text.count(character) for text in stored)
        if not in_stored:
            continue
        records.append({"character": character, "code": f"U+{ord(character):04X}", "font": font,
                        "in_pdf": len(uses), "in_stored_text": in_stored,
                        "pages": sorted({page for page, _ in uses}),
                        "contexts": [s.context for _, s in uses[:SUSPECT_CONTEXTS]]})
    return records


def _is_maths_font_character(character: str) -> bool:
    return character in MATHS_FONT_LATIN1



def _stored_text_layer_strings(profile) -> List[str]:
    """
    The stored strings taken from the PDF's text layer (the cut-code scope):
    text-layer pages whole; on model-read pages the captions, headings and
    restored missing text; printed reference entries.
    """
    strings: List[str] = []
    for page in profile.processing_result.pages:
        metadata = page.metadata or {}
        if _is_text_layer_page(metadata):
            strings += [page.content or ""] + _strings(metadata)
            continue
        for key in ("figures", "tables"):
            for item in metadata.get(key) or []:
                if isinstance(item, dict) and isinstance(item.get("caption"), str):
                    strings.append(item["caption"])
        for key in TEXT_LAYER_FIELDS:
            strings += _strings(metadata.get(key))
        restored = metadata.get("missing_text")
        if isinstance(restored, dict) and restored.get("action") == "restored":
            strings += [b.get("text") or "" for b in restored.get("blocks") or [] if isinstance(b, dict)]
    references = profile.processing_result.citation_references
    if isinstance(references, dict):
        strings += [r.get("printed_text") for r in references.get("references") or []
                    if isinstance(r, dict) and isinstance(r.get("printed_text"), str)]
    return strings


def _left_over(profile, codes: set) -> Dict[str, Any]:
    """Planned cut codes still in stored text, and where (expected: title-page text)."""
    places: Dict[str, int] = defaultdict(int)
    result = profile.processing_result
    for page in result.pages:
        for text in _strings(page.content) + _strings(page.metadata):
            places[f"page {page.page_number}"] += sum(text.count(c) for c in codes)
    places["profile.page_1_text"] += sum((profile.page_1_text or "").count(c) for c in codes)
    found = {place: count for place, count in places.items() if count}
    return {"count": sum(found.values()), "where": found}


def _strings(value: Any) -> List[str]:
    if isinstance(value, str):
        return [value]
    if isinstance(value, dict):
        return [text for item in value.values() for text in _strings(item)]
    if isinstance(value, list):
        return [text for item in value for text in _strings(item)]
    return []
