#!/usr/bin/env python3
"""
The document JSON — the canonical interchange shape, and how it is written.

For biology researchers: this is the file a run produces for each paper. It is
also the file the parity harness reads to check that a speed change did not
quietly damage quality, which is why its *shape* is fixed and must not drift.

**Why this is its own module.** Writing a finished document is work the CLI and
the GUI both do, identically. It used to live in `run_prajnya.py`, which meant
anything under `src/` that wanted to write a document would have had to import
the entrypoint. Moved here, both front ends call the same three functions and
the envelope stays single-sourced.

Nothing about the payload changed in the move — the harness compares against an
archived V5 known-good run, and a byte that shifts here is a false alarm there.
"""

from __future__ import annotations

import logging
from pathlib import Path
from typing import Any, Dict, List, Optional

from .citations.block import build_citations_block
from .citations.object_mentions import build_mentions_block
from .document_status import document_status, failed_page_numbers
from .models import DocumentProfile
from .utils.atomic_write import write_json_atomically
from .utils.front_matter import abstract_text
from .utils.page_body import pages_with_body

LOG = logging.getLogger(__name__)

#: Stamped into every document's `document_info`, so an output file says which
#: pipeline produced it.
PIPELINE_VERSION = "v6.14.3"

#: The version of the output FORMAT, which moves independently of the release.
#: Stamped into `document_info.contract_version`, and pinned against
#: `contract/prajnya_document.schema.json` (`x-contract-version`) by
#: `tests/test_output_contract.py`: change one without the other and the
#: suite fails. Raise the MAJOR number when a consumer's code could break
#: (a key removed, renamed, retyped, or given a new meaning); raise the MINOR
#: number for anything purely additive. Rules in `contract/README.md`.
#:
#: 1.1 (citation levels, S0a): the top-level `citations` block.
#: 1.2 (item 000a, fix 6): the top-level `mentions` block.
#: 1.3 (item 000a, fix 1): `pages[].body`, `metadata.furniture`, `metadata.outside_body`.
#: 1.4 (post-release fix cycle): `metadata_final.author_names`.
#: 1.5 (v6.8, audit D1): `document_info.status` and `document_info.failed_pages`.
#: 1.6 (v6.9, audit D8 + L5): `document_info.provenance`, what produced the run.
#: 1.7 (v6.10, audit 2.4): `provenance.source` (git commit) and `provenance.config_sha256`.
#: 1.8 (v6.12): `document_info.text_repairs`, the text-layer repairs made after reading;
#:      `provenance.run_id`, per-role model settings, published model hashes, `not_recorded`.
#: 1.9 (v6.14): `outside_body` kind `back_matter` (acknowledgements, funding, ...).
#: 1.10 (v6.14): `outside_body` kinds `abstract` and `front_matter`; top-level `abstract`.
#: 1.11 (v6.14): `outside_body` kind `caption` also holds legends written differently,
#:      sitting on the page after their record, or continuing from the previous page;
#:      caption spans carry `figure_ids` / `table_ids`.
#: 1.12 (v6.14): `metadata.paragraph_starts` and `metadata.starts_mid_paragraph`; a blank
#:      line in `body` before each paragraph start on pages read from the text layer.
#: 1.13 (v6.14): `caption_read` and `caption_read_page` on figure and table records;
#:      `text_repairs.symbol_codes`.
CONTRACT_VERSION = "1.13"


def write_result(profile: DocumentProfile, out_path: Path, elapsed: float,
                 timings: Optional[Dict[str, float]] = None,
                 provenance: Optional[Dict[str, Any]] = None) -> None:
    """
    Write the run as a canonical document JSON (see `build_document_json`).

    An unserializable value must never destroy a finished document. Everything
    above this line has already been paid for in GPU minutes; if some corner of
    the payload holds a type neither pydantic nor `json` knows — a numpy scalar
    escaping from OpenCV was the real case — the value is recovered or written
    as text, and the loss is one field, loudly logged, instead of the whole
    document. The dump inside `build_document_json` carries the same fallback.

    Args:
        profile: the processed document.
        out_path: where to write. Its parent directory is created.
        elapsed: total wall time in seconds.
        timings: optional per-bucket wall time.
        provenance: what produced the run (`run_provenance`); None when unknown.
    """
    out_path.parent.mkdir(parents=True, exist_ok=True)
    payload = build_document_json(profile, elapsed, timings, provenance)

    # All or nothing (D4): a crash mid-write keeps the previous file whole.
    write_json_atomically(out_path, payload, default=last_resort_encoder)


def build_document_json(profile: DocumentProfile, elapsed: float,
                        timings: Optional[Dict[str, float]] = None,
                        provenance: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
    """
    Serialize a processed document into the canonical interchange shape.

    For biology researchers: this is the file the parity harness reads to check
    that a speed change did not quietly damage quality. It has to be the SAME
    shape as the archived V5 known-good run, or the comparison is meaningless.

    V6's internal `DocumentProfile` nests everything under `processing_result`,
    which is convenient in code but is not what the harness (or V5) speaks. The
    per-page and per-figure records already match exactly; only this outer
    envelope differs, so this function is a re-wrap, not a conversion:

        document_info   run-level facts — filename, wall time, success, timings
        metadata_final  the merged bibliographic record
        citations       how to cite it: level, source, label (contract 1.1)
        mentions        in-text "Fig. 3B" / "Table 2" linked to objects (1.2)
        pages          top-level, one entry per processed page; each carries
                        its running text `body` and what was left out (1.3)
        summary         errors and counts

    Args:
        profile: the processed document
        elapsed: total wall time in seconds
        timings: optional per-bucket wall time (title / reads / detection /
            repair / swap). Recorded under document_info['timings'], which the
            harness prefers over anything it can reconstruct.
        provenance: the model files, runtimes and GPU that produced the run
            (contract 1.6, `run_provenance.py`); written as null when None.

    Returns:
        A JSON-serializable dict in the canonical shape.
    """
    result = profile.processing_result
    dumped = profile.model_dump(mode="json", fallback=last_resort_encoder)
    dumped_result = dumped.get("processing_result") or {}

    errors = list(result.errors) if result and result.errors else []
    # Running headers, footers and page numbers labelled, the other parts
    # that are not running text marked, and each page's running text
    # (`body`). Derived from the page text on every write.
    pages = pages_with_body(dumped_result.get("pages") or [])
    info: Dict[str, Any] = {
        "filename": profile.pdf_path.name,
        "document_type": enum_value(profile.document_type),
        "processing_time": elapsed,
        "success": not errors,
        **status_fields(errors, pages),
        "pipeline_version": PIPELINE_VERSION,
        "contract_version": CONTRACT_VERSION,
        "provenance": provenance,
        # What was repaired in the text layer after reading (contract 1.8).
        "text_repairs": getattr(result, "text_repairs", None),
    }
    if timings:
        info["timings"] = dict(timings)

    metadata_final = with_author_names(dumped_result.get("metadata") or {})

    return {
        "document_info": info,
        "metadata_final": metadata_final,
        # The article's abstract (contract 1.10): the text of page 1's
        # `abstract` span, derived from the page text on every write; null
        # when none was found.
        "abstract": abstract_text(pages),
        # How to cite this document, and how that was established. Derived
        # from the metadata on every write, never stored as a fact.
        "citations": build_citations_block(
            metadata_final, profile.pdf_path.name,
            level=getattr(result, "citation_level", None),
            level_set_by=getattr(result, "citation_level_set_by", None),
            reference_data=getattr(result, "citation_references", None),
            page_contents=page_contents_of(pages)),
        # In-text figure and table mentions, linked to the objects found.
        # Derived from the page text on every write, like the markers' offsets.
        "mentions": build_mentions_block(pages),
        "pages": pages,
        "summary": {
            "errors": errors,
            "page_count": len(pages),
            "figure_count": sum(
                (page.get("metadata") or {}).get("figure_count") or 0 for page in pages
            ),
        },
        # The un-flattened profile, so nothing is lost by the re-wrap.
        "profile": dumped,
    }


# --- helpers (after the main functions, per CLAUDE.md) ----------------------

def status_fields(errors: List[str], pages: List[Dict[str, Any]]) -> Dict[str, Any]:
    """
    `status` and `failed_pages` (contract 1.5) for a document's pages.

    Pages whose reading failed (D1) make a document "partial"; `success`
    keeps its old meaning (no strategy error) and is not set here. Shared
    with `recite`, which re-stamps older files with the current version and
    so must fill in what that version requires (D6).
    """
    failed_pages = failed_page_numbers(pages)
    return {"status": document_status(errors, len(pages), failed_pages),
            "failed_pages": failed_pages}


def page_contents_of(pages: List[Dict[str, Any]]) -> Dict[int, str]:
    """`{page_number: content}` of the pages being written, for the markers' offsets."""
    return {page["page_number"]: page["content"] for page in pages
            if isinstance(page, dict) and isinstance(page.get("page_number"), int)
            and isinstance(page.get("content"), str)}


def last_resort_encoder(value: Any) -> Any:
    """
    Serialize what `json` cannot, rather than raising at the finish line.

    Numpy scalars have a real value worth keeping (`.item()` gives the Python
    one). Anything else becomes its `repr`, which is lossy but preserves the
    document — and the warning names the type so the leak can be fixed at its
    source, which is where it should be fixed.
    """
    item = getattr(value, "item", None)
    if callable(item):
        try:
            recovered = item()
            LOG.warning("Coerced a %s in the output JSON — fix this at its source.",
                        type(value).__name__)
            return recovered
        except Exception:                                     # pragma: no cover
            pass

    LOG.warning("Wrote a %s as text in the output JSON — fix this at its source.",
                type(value).__name__)
    return repr(value)


def enum_value(value: Any) -> Any:
    """DocumentType may arrive as an enum or an already-dumped string."""
    return getattr(value, "value", value)


def with_author_names(metadata: Dict[str, Any]) -> Dict[str, Any]:
    """
    The metadata with `author_names` kept only when it matches `authors`.

    For biology researchers: `author_names` (contract 1.4) gives each author's
    surname apart from the given names, so a reader never has to guess where
    "Diego García Martínez de Artola" splits. A reader may pair it with
    `authors` position by position, so it is written only when the two lists
    are the same length and each surname ends its author's name; otherwise it
    is [] (for example after the author list was corrected by hand).
    """
    authors = metadata.get("authors") or []
    parts = metadata.get("author_names") or []
    paired = (isinstance(parts, list) and len(parts) == len(authors) and all(
        isinstance(part, dict) and (part.get("family") or "").strip()
        and str(name).lower().endswith(part["family"].strip().lower())
        for part, name in zip(parts, authors)))
    return {**metadata, "author_names": [dict(part) for part in parts] if paired else []}
