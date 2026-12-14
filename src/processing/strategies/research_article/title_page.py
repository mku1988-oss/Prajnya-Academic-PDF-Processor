#!/usr/bin/env python3
"""
Title-page processing — the two-shot metadata read.

For biology researchers: the title page is where a paper declares its
identity (title, authors, journal, DOI), so it gets the most careful — and
most expensive — treatment. The model reads it twice:

    Shot 1 (temp≈0.05): a faithful, verbatim transcription of the page.
    Deduplication:      OCR models sometimes repeat a paragraph; drop repeats.
    Shot 2 (temp≈0.0):  structured extraction — the model is shown the page
                        *and* the cleaned transcription and asked to fill in
                        the metadata fields.

Ported from V5's `_process_title_page` (L445) and `_deduplicate_paragraphs`
(L2150).

**Stage 0 fix, session 8: shot 2 now actually receives shot 1's text.** V5's
YAML asked for `{raw_text}`, a name nothing ever substitutes, so shot 2 was
handed the literal string `{raw_text}` under a heading promising the
transcription — and re-read the metadata from pixels while the transcription
it had just paid for went unused. The fix was not the one line plan.md
expected: correcting the placeholder alone made the call *crash*, because the
prompt shows the model an example JSON structure and `str.format` treats every
literal brace as a field. Both halves are needed — see the substitution note in
`llm/providers/prompts.py`.
"""

from __future__ import annotations

import logging
import re
import time
from typing import Any, Dict, List, Optional, Tuple

from ...models import ContentPage
from ...events import emit
from ...pdf.base import PdfPage
from ...utils.anchor_extractor import extract_document_anchoring
from ...utils.content_drop_check import is_scanned_page
from ...utils.script_marking import (
    recase_capitals_journal, text_with_scripts, unicode_scripts, without_script_marks,
)
from ...utils.text_normalization import normalize_harvested_text
from .provider_factory import ProviderFactory
from .rendering import DocumentCache
from ... import operations

#: Shot 1's text comes from the PDF's text layer on a born-digital title page
#: (T37, eval/title_text_layer/GATE.md), or from the vision model ("vlm").
SHOT1_TEXT_LAYER = "text_layer"
SHOT1_VLM = "vlm"

#: Below this many words, a text layer is too thin to stand in for shot 1
#: (a cover page with one image, a broken text layer): the model reads it.
MIN_TEXT_LAYER_WORDS = 50

#: The two shots' sampling settings: the profile's `two_shot_parameters`
#: blocks, each key falling back to these when the profile leaves it out.
#: `shot_parameters` is the one place they are resolved, for the request and
#: for `provenance` (contract 1.8) alike.
SHOT1 = "shot1_ocr"
SHOT2 = "shot2_analysis"
SHOT_DEFAULTS = {
    SHOT1: {"temperature": 0.05, "max_tokens": 8192, "repeat_penalty": 1.15,
            "frequency_penalty": 0.1},
    SHOT2: {"temperature": 0.0, "max_tokens": 8192, "repeat_penalty": 1.15,
            "frequency_penalty": 0.1},
}


def process_title_page(
    cache: DocumentCache,
    title_page_index: int,
    factory: ProviderFactory,
    title_profile_data: Dict[str, Any],
    shot1_task: str,
    shot2_task: str,
    resolution: int,
    logger: Optional[logging.Logger] = None,
    shot1_source: str = SHOT1_VLM,
) -> ContentPage:
    """
    Run the two-shot title-page read and return the page with its metadata.

    Args:
        cache: the open document cache (render + text access).
        title_page_index: 0-indexed page number of the detected title page.
        factory: builds the per-shot providers.
        title_profile_data: raw profile dict of the title-page model — its
            `two_shot_parameters` supply each shot's sampling settings.
        shot1_task: task name for the verbatim OCR shot (registry-resolved).
        shot2_task: task name for the structured-metadata shot.
        resolution: render size for the title page (1288px in config — chosen
            so the footer DOI survives).
        logger: optional logger.
        shot1_source: "vlm" (the model transcribes the page) or "text_layer"
            (T37: on a born-digital page, the PDF's own text stands in for
            shot 1; a scanned or near-empty page still goes to the model).

    Returns:
        A `ContentPage` whose content is the deduplicated shot-1 text and
        whose metadata is shot 2's extraction (plus timing bookkeeping). On
        failure, an empty page with the error recorded — the caller decides
        whether a failed title page ends the document.
    """
    log = logger or logging.getLogger("TitlePage")
    emit(log, "stage", stage="title",
         message=f"Title page (page {title_page_index + 1}): two-shot extraction",
         page=title_page_index + 1)

    try:
        start_time = time.time()
        page = cache.page(title_page_index)
        image = cache.page_image(title_page_index, target_size=resolution)
        anchor_text = extract_document_anchoring(page)

        two_shot_params = title_profile_data.get("two_shot_parameters", {})

        # --- Shot 1: the page's full text -----------------------------------
        shot1_start = time.time()
        raw_text, used_source = _shot1_text(
            page, image, anchor_text, factory, title_profile_data, shot1_task,
            shot_parameters(two_shot_params, SHOT1), shot1_source, log)
        shot1_time = time.time() - shot1_start
        log.info("Title Page Shot 1 complete (%s): %d characters in %.2fs",
                 used_source, len(raw_text), shot1_time)

        if not raw_text:
            log.error("Title Page Shot 1 returned empty text - CRITICAL FAILURE")
            return ContentPage(
                page_number=title_page_index + 1, content="", quality_score=0.0,
                metadata={"error": "shot1_empty_title_page",
                          "processing_method": "two_shot_title_failed"},
            )

        # --- Deduplication --------------------------------------------------
        dedup_start = time.time()
        cleaned_text = deduplicate_paragraphs(raw_text)
        dedup_time = time.time() - dedup_start
        log.info("Title Page deduplication: %d -> %d chars (%.1f%% retained) in %.2fs",
                 len(raw_text), len(cleaned_text),
                 len(cleaned_text) / len(raw_text) * 100, dedup_time)

        # --- Shot 2: structured metadata extraction -------------------------
        log.info("Title Page Shot 2: Structured metadata extraction...")
        shot2_start = time.time()
        shot2_provider = factory.build_shot(
            title_profile_data, shot2_task,
            **shot_parameters(two_shot_params, SHOT2))
        shot2_result = operations.model_call(
            "full_page_read", shot2_provider,
            lambda: shot2_provider.process_page(image, base_text=cleaned_text))
        shot2_time = time.time() - shot2_start
        log.info("Title Page Shot 2 complete in %.2fs", shot2_time)

        # Shot 2's task returns ONLY metadata — the page content is always
        # the cleaned shot-1 transcription.
        final_metadata = dict(shot2_result.get("metadata", {}))
        final_content = cleaned_text
        if used_source == SHOT1_TEXT_LAYER:
            _tidy_text_layer_metadata(final_metadata)
            # A born-digital PDF stores a long title one printed line at a
            # time, while shot 2 read the title whole from the page picture:
            # stitch the title's lines back together in the content.
            final_content = rejoin_title_lines(cleaned_text,
                                               final_metadata.get("title"))
        elif "title" in final_metadata:
            # T37e: the vision model's own titles carry bare LaTeX too
            # ("Ca^{2+}", "P2RY_{12}"); written in Unicode on both paths.
            final_metadata["title"] = unicode_scripts(final_metadata["title"])

        # Quality is scored on the content we keep, not on shot 2's
        # metadata-only task (whose score would be misleading).
        quality_score = 0.85 if len(final_content) > 100 else 0.75

        final_metadata.update({
            "processing_method": "two_shot_title_page",
            "shot1_source": used_source,
            "shot1_time": round(shot1_time, 2),
            "shot2_time": round(shot2_time, 2),
            "dedup_time": round(dedup_time, 2),
            "total_time": round(time.time() - start_time, 2),
            "raw_text_length": len(raw_text),
            "cleaned_text_length": len(cleaned_text),
            "dedup_ratio": round(len(cleaned_text) / len(raw_text), 3) if raw_text else 0.0,
        })
        emit(log, "stage", stage="title",
             message=(f"Title page two-shot complete: "
                      f"{final_metadata['total_time']}s total, "
                      f"quality={quality_score:.2f}"),
             page=title_page_index + 1,
             elapsed=final_metadata["total_time"], quality=quality_score)

        return ContentPage(page_number=title_page_index + 1, content=final_content,
                           quality_score=quality_score, metadata=final_metadata)

    except Exception as error:
        log.error("Title page two-shot processing failed: %s", error, exc_info=True)
        return ContentPage(
            page_number=title_page_index + 1, content="", quality_score=0.0,
            metadata={"error": str(error),
                      "processing_method": "two_shot_title_failed"},
        )


def _shot1_text(page: PdfPage, image, anchor_text: str, factory: ProviderFactory,
                title_profile_data: Dict[str, Any], shot1_task: str,
                shot1_params: Dict[str, Any], shot1_source: str,
                log: logging.Logger) -> Tuple[str, str]:
    """
    Shot 1's transcription of the title page, and where it came from.

    For biology researchers: on a born-digital PDF the publisher's own text is
    stored in the file, so reading it back costs nothing, while the vision
    model needs 10-41 s to transcribe the same page from its picture (T37).
    The model is still used when the page is a scan or its stored text is
    too thin to trust.

    Returns:
        (text, "text_layer") or (text, "vlm").
    """
    if shot1_source == SHOT1_TEXT_LAYER:
        text = _usable_text_layer(page, log)
        if text:
            log.info("Title Page Shot 1: text layer (born-digital page)")
            return text, SHOT1_TEXT_LAYER

    log.info("Title Page Shot 1: Raw OCR extraction...")
    shot1_provider = factory.build_shot(title_profile_data, shot1_task, **shot1_params)
    # The anchor text gives structural guidance about the whole page
    # without biasing the model toward specific regions.
    shot1_result = operations.model_call(
        "full_page_read", shot1_provider,
        lambda: shot1_provider.process_page(image, base_text=anchor_text))
    return shot1_result.get("content", ""), SHOT1_VLM


def shot_parameters(two_shot_params: Dict[str, Any], shot: str) -> Dict[str, Any]:
    """
    The sampling settings one title-page shot sends (SHOT1 or SHOT2).

    Exactly the four keys `ProviderFactory.build_shot` takes; any other key
    in the profile's block is not sent, so it is not returned either.
    """
    given = (two_shot_params or {}).get(shot) or {}
    return {key: given.get(key, default) for key, default in SHOT_DEFAULTS[shot].items()}


def _tidy_text_layer_metadata(metadata: Dict[str, Any]) -> None:
    """
    Undo what the text layer leads shot 2 to copy (T37b, T37c), in place.

    - authors: script marks, ORCID "ID"s and symbols copied into the names
      ("Mattia Serra$^{1}$*", "MiuraID1,2☯"), see `without_script_marks`;
    - journal: a running header copied whole ("Science Advances | Research
      Article"): a journal name with " | " keeps its first part (T37c fix 2);
      one in capitals is re-cased ("SCIENCE ADVANCES"; T37d fix 2);
    - title: script marks written in Unicode ("CO$_{2}$" -> "CO₂"; T37d fix 1).
    """
    if "authors" in metadata:
        metadata["authors"] = without_script_marks(metadata["authors"])
    if "title" in metadata:
        metadata["title"] = unicode_scripts(metadata["title"])
    journal = metadata.get("journal_name")
    if isinstance(journal, str) and " | " in journal:
        journal = journal.split(" | ")[0].strip()
    if isinstance(journal, str):
        metadata["journal_name"] = recase_capitals_journal(journal)


def _usable_text_layer(page: PdfPage, log: logging.Logger) -> str:
    """
    The page's text layer, normalised as the body's text-layer route does,
    or "" when it cannot stand in for shot 1 (a scan, or < 50 words).

    T37b: superscripts and subscripts are written as `$^{..}$` / `$_{..}$`
    (`utils/script_marking.py`), so an affiliation letter is never glued to
    a surname ("Harvey-Samuela" -> "Harvey-Samuel$^{a}$").
    """
    if is_scanned_page(page):
        log.info("Title page is a scan: shot 1 is read by the model")
        return ""
    marked = text_with_scripts(page)
    if marked.aligned:
        log.info("Title page text layer: %d sub/superscript group(s) marked", marked.runs)
    else:
        log.warning("Title page text and characters do not align: its "
                    "sub/superscripts are not marked")
    text = normalize_harvested_text(marked.text)
    if len(text.split()) < MIN_TEXT_LAYER_WORDS:
        log.info("Title page text layer has %d words (< %d): shot 1 is read by "
                 "the model", len(text.split()), MIN_TEXT_LAYER_WORDS)
        return ""
    return text


#: The dashes a printed title line can end with: hyphen-minus plus the
#: typographic hyphen, non-breaking hyphen, en-dash and em-dash publishers
#: substitute for them. In the comparison they are erased (so a title whose
#: hyphen the text layer lost still matches); in the join they say whether
#: the two halves meet with a space — a line ending in a dash means the word
#: simply continued across the break, so no space goes in.
_TITLE_DASH_CHARS = "-\u2010\u2011\u2013\u2014"

#: Curly quotes folded to their straight counterparts before comparing: a
#: title stored with typographic quotes must still recognise a content line
#: printed with straight ones, and vice versa.
_QUOTE_FOLDINGS = {"\u2019": "'", "\u2018": "'", "\u201c": '"', "\u201d": '"'}

#: A printed title never wraps across more lines than this.
_MAX_TITLE_LINES = 8

#: The line ending at the very end of a kept line (CRLF, LF or CR).
_LINE_ENDING = re.compile(r"(?:\r\n|\n|\r)$")


def rejoin_title_lines(text: str, title: Optional[str]) -> str:
    """
    Put the title back on one line when the PDF's text layer broke it.

    Why the PDF breaks a title: a born-digital PDF stores its text exactly
    as the typesetter placed it on the page, and a long title is printed over
    several lines ("...pink noise\r\nfrom amplitude modulations"), so the
    page's content reads one printed line at a time. Shot 2 reads the title
    from the page picture and returns it whole, so the broken lines can be
    recognised against that title and merged back into a single line.

    The joined line keeps the content's own characters (never the title's
    spelling — a line may legitimately differ, e.g. a lost hyphen); every
    other line (authors, affiliations, ...) passes through byte-for-byte.

    Args:
        text: the page's content lines, with their line endings.
        title: shot 2's extracted title, or None / "" when it found none.

    Returns:
        `text` with the title's lines joined into one, unchanged otherwise.
    """
    if not isinstance(title, str) or not title:
        return text
    lines = text.splitlines(keepends=True)
    target = _squashed(title)
    if not target:
        return text
    run = _find_title_run([_squashed_line(line) for line in lines], target)
    if run is None:
        return text
    start, end = run
    if end - start == 1:
        return text  # the title is already on one line
    return "".join(lines[:start]) + _join_title_run(lines[start:end]) + "".join(lines[end:])


def _squashed_line(line: str) -> str:
    """
    A content line in the "does it read the same" comparison form.

    Script marks are written in Unicode first (the content line carries
    "CO$_{2}$" while the metadata title carries "CO₂"), then everything the
    printed lines and the metadata title are allowed to differ in is erased:
    all whitespace, the dashes in `_TITLE_DASH_CHARS`, and curly quotes
    folded to straight ones.
    """
    return _squashed(unicode_scripts(line))


def _squashed(text: str) -> str:
    """
    Erase what may differ between printed title lines and a metadata title:
    all whitespace, the `_TITLE_DASH_CHARS` dashes, and curly quotes folded
    to straight ones (`_QUOTE_FOLDINGS`).
    """
    text = re.sub(r"\s+", "", text)
    text = re.sub("[" + _TITLE_DASH_CHARS + "]", "", text)
    for curly, straight in _QUOTE_FOLDINGS.items():
        text = text.replace(curly, straight)
    return text


def _find_title_run(squashed_lines: List[str], target: str) -> Optional[Tuple[int, int]]:
    """
    The indexes of the FIRST run of consecutive lines that reads as the whole
    title, as (start, end) with end exclusive, or None when there is none.

    A run grows line by line and stops as soon as the concatenation is no
    longer a prefix of the squashed title (or 8 lines are reached, or the
    whole title is matched). Blank lines are never a run's start point.
    """
    for start in range(len(squashed_lines)):
        if not squashed_lines[start]:
            continue
        joined = ""
        end = start
        while end < len(squashed_lines) and end - start < _MAX_TITLE_LINES:
            joined += squashed_lines[end]
            end += 1
            if joined == target:
                return start, end
            if not target.startswith(joined):
                break
    return None


def _join_title_run(run_lines: List[str]) -> str:
    """
    Merge the run's title lines into one, keeping the run's last line ending.

    Each line loses its trailing whitespace and line ending, the next line
    loses its leading whitespace; the halves meet with no space when the
    previous line ended in a dash (`_TITLE_DASH_CHARS` — the word continued
    across the break) and with a single space otherwise.
    """
    parts = []
    for index, line in enumerate(run_lines):
        body = line.rstrip()
        if index:
            body = body.lstrip()
        parts.append(body)
    merged = ""
    for index, body in enumerate(parts):
        merged += body
        if index < len(parts) - 1:
            merged += "" if body and body[-1] in _TITLE_DASH_CHARS else " "
    match = _LINE_ENDING.search(run_lines[-1])
    return merged + (match.group(0) if match else "")


def deduplicate_paragraphs(text: str) -> str:
    """
    Remove repeated paragraphs while preserving first-appearance order.

    OCR models can emit the same paragraph twice during a long transcription.
    Paragraphs are compared with normalized whitespace so a re-wrapped repeat
    still counts as a duplicate.

    Example:
        "Para A\\n\\nPara B\\n\\nPara A" -> "Para A\\n\\nPara B"
    """
    if not text:
        return text

    seen = set()
    unique = []
    for paragraph in text.split("\n\n"):
        normalized = " ".join(paragraph.split())
        if normalized and normalized not in seen:
            seen.add(normalized)
            unique.append(paragraph)
    return "\n\n".join(unique)
