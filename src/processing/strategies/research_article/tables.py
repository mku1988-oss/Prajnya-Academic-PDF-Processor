#!/usr/bin/env python3
"""
Table tagging — from layout detections to saved crops + manifest.

For biology researchers: a figure in this pipeline is a retrievable *object* —
it has an id, a saved PNG, a caption, and a page, so a multimodal search can
return "Figure 3 from the NMR paper" and show it. Before this module, a table
was none of those things. Its text was spliced into the page's prose blob and
the only trace it left was a count (`tables_recovered: 2`). You could not
retrieve a table, cite one, or display it.

This gives tables the same treatment as figures: crop, save, caption, id,
manifest. Two things differ from `figures.py`, both inherited from how tables
actually sit on a page:

  1. **The caption is inside the crop.** `locate_table_regions` deliberately
     folds a table's caption and footnote into its box, because a table read
     without its header row or units footnote is worse than useless. So the
     PNG contains the caption, and we ALSO read the caption text separately
     (from the text layer) for the manifest — the same string, two uses.
     The MODEL, though, reads only the table body, turned upright when it is
     printed sideways (`region.reading_box`, `utils/table_orientation.py`):
     that input is measured to read better, and GLM's table reader never
     wrote caption or footnote text into a grid anyway.

  2. **Every table leaves with a grid.** When the repair path ran, it already
     re-read the crop, and that transcription is carried through at zero extra
     cost. When repair did NOT run, the crop is read here, with the same
     reader. An earlier version skipped that read, reasoning that the table's
     text was already in the page content. Measured downstream on 2026-09-11,
     that reasoning failed: the retrieval layer drops table markup from page
     text BECAUSE the table object is meant to carry it, so 14 of 31 corpus
     tables reached no index at all. See `_grid_for`.

VLM-AGNOSTIC: no model name and no prompt appears here. A transcription
arrives already made, via `recovered`, or through the `read_table_crop`
callable the caller binds to its extraction model.
"""

from __future__ import annotations

import json
import logging
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Callable, Dict, List, Optional, Sequence, Tuple

from PIL import Image

from ...events import emit
from ...layout.base import LABEL_TABLE_CAPTION, Detection
from ...layout.regions import TableRegion, locate_table_regions
from ...utils.text_normalization import scrub_surrogates
from ...pdf.base import PdfPage, Word, words_in_rect
from ...utils.figure_extractor import safe_doc_id
from ...utils.figure_label_pass import build_text_lines, label_words
from ...utils.table_labels import find_table_title, table_label_of
from ...utils.text_normalization import normalize_harvested_text
from ...utils.table_continuation import ContinuationTracker
from ...utils.table_formulas import MIN_FLAT_CELLS, flat_equation_cells, with_formula_cells
from ...utils.table_orientation import table_read_image
from ...utils.table_in_text import TableForText
from ...utils.table_repair import CropReader, RecoveredTable
from ...utils.table_sections import read_table_with_sections
from ...utils.table_latex import plain_cell_latex
from ...utils.table_spaces import respace_grid
from .figures import image_box_to_pdf_rect
from .rendering import RENDER_PADDING_PX

#: Overlap needed before a caption detection counts as belonging to a table
#: region. The caption is folded INTO the region box, so a real caption sits
#: almost entirely inside it; anything less is a neighbouring block.
CAPTION_CONTAINMENT = 0.6

#: Audit marker for the anchor block, mirroring the figure one.
TABLE_ANCHOR_MARKER = "<!-- table crop (layout detection) -->"


@dataclass
class TableAsset:
    """
    One tagged table, the table-side twin of `FigureAsset`.

    Attributes:
        table_id: stable per-document id, e.g. "p4_tab1".
        image_path: saved crop, relative to `path_root` when one was given.
        caption: the caption text, or "" when the page has none.
        page: 1-indexed page number.
        bbox: the crop box in pixels of the rendered page image.
        grid: the crop read's transcription (HTML), or None when it failed.
        box_text: NOT written out. The text the PDF prints inside the
            table's reading box (the body, without caption and footnote);
            "" on a scan. Lets `utils/table_in_text.py` find the full-page
            read's copy of this table and replace it with the grid.
        grid_in_text: NOT written out. True when the repair path read this
            table and already put its grid into the page text.
    """

    table_id: str
    image_path: str
    caption: str
    page: int
    bbox: Tuple[int, int, int, int]
    grid: Optional[str] = None
    box_text: str = field(default="", repr=False)
    grid_in_text: bool = False

    #: Fields that steer this run only and are never part of the output.
    _INTERNAL = ("box_text", "grid_in_text")

    def to_dict(self) -> Dict:
        record = asdict(self)
        for name in self._INTERNAL:
            record.pop(name, None)
        return record

    def for_text(self) -> Optional[TableForText]:
        """This table for `place_table_grids`, or None when it must not be placed."""
        if not self.grid or self.grid_in_text:
            return None
        return TableForText(table_id=self.table_id, grid=self.grid,
                            box_text=self.box_text)

    def anchor(self) -> str:
        """The inline anchor linking this table into the page's reading flow."""
        caption = " ".join(self.caption.split()) if self.caption else ""
        return f"[[TABLE {self.table_id} | {caption} | {self.image_path}]]"


def append_table_anchors(page_text: str, assets: Sequence[TableAsset]) -> str:
    """
    Append an inline anchor per table to the page text, behind an audit marker.

    Same contract as `append_figure_anchors`: the anchor is what lets a RAG
    hit on the page's prose find the table's crop and caption. Appended rather
    than re-inserted, so prose the reader already got right is undisturbed.
    """
    if not assets:
        return page_text
    blocks = [page_text.rstrip(), TABLE_ANCHOR_MARKER]
    blocks.extend(asset.anchor() for asset in assets)
    return "\n".join(blocks)


def extract_page_tables(
    page: PdfPage,
    page_image: "Image.Image",
    detections: Optional[Sequence[Detection]],
    pdf_path: Path | str,
    tables_base_dir: Path,
    page_idx: int,
    recovered: Optional[Sequence[RecoveredTable]] = None,
    path_root: Optional[Path] = None,
    logger: Optional[logging.Logger] = None,
    read_table_crop: Optional[CropReader] = None,
    continuation: Optional[ContinuationTracker] = None,
    read_formula_crop: Optional[CropReader] = None,
) -> List[TableAsset]:
    """
    Crop and save every table on this page, tagging each with its caption.

    Uses the page's already-computed layout detections — no new model call,
    and no new detection pass.

    Args:
        page: the PDF page (for its text layer, which supplies the caption).
        page_image: the render the detections were made against.
        detections: this page's layout detections, or None when layout never
            ran (returns []).
        pdf_path: the source PDF, used to derive the document id.
        tables_base_dir: root output directory; tables land in
            `<tables_base_dir>/<doc_id>/`.
        page_idx: 0-indexed page number.
        recovered: tables the repair path already re-read, so their
            transcriptions can be attached for free.
        path_root: manifest paths are made relative to this when given.
        logger: optional logger.
        read_table_crop: reads one cropped table (the extraction model with
            its table prompt). A table the repair path did NOT transcribe is
            read with it, so every table leaves with a grid. None keeps the
            old behaviour: such a table's grid stays None.
        continuation: the document's header carry (`utils/table_continuation.py`).
            Gives a header-less continuation table the previous page's column
            headers. None reads every table on its own, as before.
        read_formula_crop: reads one cropped table with the model's formula
            prompt. Used only for a table whose grid has equations written
            as plain text (`utils/table_formulas.py`). None: no second read.

    Returns:
        One `TableAsset` per saved table, in page order; [] when none.
    """
    log = logger or logging.getLogger("Tables")
    if not detections:
        return []

    regions = locate_table_regions(detections, page_image, logger=log)
    if not regions:
        return []

    out_dir = Path(tables_base_dir) / safe_doc_id(Path(pdf_path).stem)
    out_dir.mkdir(parents=True, exist_ok=True)
    grid_lookup = _grids_by_box(recovered)
    if continuation is not None:
        continuation.begin_page(page_idx + 1)

    assets: List[TableAsset] = []
    for index, region in enumerate(regions, start=1):
        try:
            assets.append(_save_one_table(
                page=page, page_image=page_image, box=region.box,
                detections=detections, out_dir=out_dir,
                page_number=page_idx + 1, index=index,
                grid=_with_formulas(
                    _grid_for(region, grid_lookup, page_image,
                              read_table_crop, page_idx + 1, log, page,
                              continuation=continuation),
                    region, page_image, page, read_formula_crop, page_idx + 1, log),
                path_root=path_root, logger=log,
                reading_box=region.reading_box,
                grid_in_text=tuple(region.box) in grid_lookup,
            ))
        except Exception as error:
            # A table crop that fails to save must not lose the page.
            log.warning("Could not save table %d on page %d: %s",
                        index, page_idx + 1, error)

    if assets:
        emit(log, "stage", stage="tables",
             message=f"Page {page_idx + 1}: saved {len(assets)} table(s)",
             page=page_idx + 1, count=len(assets))
    return assets


def write_table_manifest(
    pdf_path: Path | str,
    tables_base_dir: Path,
    tables: Sequence[dict],
    logger: Optional[logging.Logger] = None,
) -> Optional[Path]:
    """
    Write the document-level table manifest (JSON) the RAG consumes.

    Deliberately the same shape as the figure manifest, so a downstream
    indexer can walk both with one code path.

    Args:
        pdf_path: the source PDF, used to derive the document id.
        tables_base_dir: root table directory (same as extraction used).
        tables: every page's table dicts, already flattened, in page order.
        logger: optional logger.

    Returns:
        The manifest path, or None when there was nothing to write or the
        write failed (a missing manifest must not fail the document).
    """
    log = logger or logging.getLogger("Tables")
    if not tables:
        return None
    doc_id = safe_doc_id(Path(pdf_path).stem)
    manifest_dir = Path(tables_base_dir) / doc_id
    manifest_dir.mkdir(parents=True, exist_ok=True)
    manifest_path = manifest_dir / "manifest.json"
    try:
        with open(manifest_path, "w", encoding="utf-8") as handle:
            json.dump(
                scrub_surrogates({"document": doc_id, "table_count": len(tables),
                                  "tables": list(tables)}),
                handle, indent=2, ensure_ascii=False,
            )
        emit(log, "stage", stage="tables",
             message=f"Table manifest: {len(tables)} table(s) -> {manifest_path}",
             count=len(tables), manifest=str(manifest_path))
        return manifest_path
    except Exception as error:
        log.warning("Could not write table manifest: %s", error)
        return None


# --- helpers (after the main functions, per CLAUDE.md) ---------------------

def _save_one_table(
    page: PdfPage,
    page_image: "Image.Image",
    box: Tuple[int, int, int, int],
    detections: Sequence[Detection],
    out_dir: Path,
    page_number: int,
    index: int,
    grid: Optional[str],
    path_root: Optional[Path],
    logger: logging.Logger,
    reading_box: Optional[Tuple[int, int, int, int]] = None,
    grid_in_text: bool = False,
) -> TableAsset:
    """Crop, save, and tag one table."""
    table_id = f"p{page_number}_tab{index}"
    image_path = out_dir / f"{table_id}.png"
    page_image.crop(box).save(image_path)
    box_text = table_box_text(page, page_image, reading_box or box)

    return TableAsset(
        table_id=table_id,
        image_path=_portable_path(image_path, path_root),
        caption=_caption_for(page, page_image, box, detections),
        page=page_number,
        bbox=tuple(box),
        # The reader drops spaces inside cells ("2(9.5%)"); the PDF's own
        # words in the box put them back (T-D1, utils/table_spaces.py). Then
        # simple LaTeX in cells ("$\alpha1$") becomes characters (T-L,
        # utils/table_latex.py), after T-D1 so its inputs stay as gated.
        grid=plain_cell_latex(respace_grid(grid, table_box_lines(page, page_image,
                                                                 reading_box or box))),
        box_text=box_text,
        grid_in_text=grid_in_text,
    )


def table_box_lines(page: PdfPage, page_image: "Image.Image",
                    box: Tuple[int, int, int, int]) -> str:
    """
    The PDF words inside a table's reading box, one printed line per text line.

    For biology researchers: the space fix (`utils/table_spaces.py`) must
    tell a gap on one line from a line break: a cell that wraps inside a
    name ("pCAGGS:ATOH1_" / "ires_GFP") has no space in print. The words
    keep the PDF's stored order; a word starts a new line when it begins
    left of the previous word's end and lower on the page. A superscript
    or subscript does not: it continues to the right. "" on a scan or
    failure, like `table_box_text`.
    """
    try:
        words = words_in_rect(page.words(), image_box_to_pdf_rect(tuple(box), page, page_image))
    except Exception:                                       # pragma: no cover
        return ""
    lines: List[List[str]] = []
    previous: Optional[Word] = None
    for word in words:
        if previous is None or _starts_new_line(previous, word):
            lines.append([])
        lines[-1].append(word.text)
        previous = word
    return "\n".join(" ".join(line) for line in lines)


def _starts_new_line(previous: Word, word: Word) -> bool:
    """True when `word` begins left of `previous`'s end and below it."""
    return word.rect.x0 < previous.rect.x1 and word.rect.y0 > previous.rect.y0


def table_box_text(page: PdfPage, page_image: "Image.Image",
                   box: Tuple[int, int, int, int]) -> str:
    """What the PDF prints inside a table's reading box; "" on a scan or failure.

    Used by T-A's placement (`utils/table_in_text.py`); the space fix reads
    the same words line by line (`table_box_lines`).
    """
    try:
        return page.text_in(image_box_to_pdf_rect(tuple(box), page, page_image)) or ""
    except Exception:                                       # pragma: no cover
        return ""


def _caption_for(
    page: PdfPage,
    page_image: "Image.Image",
    box: Tuple[int, int, int, int],
    detections: Sequence[Detection],
) -> str:
    """
    The caption text for a table region, read from the text layer.

    The caption box was folded into the region, so we find the caption
    detection sitting inside this region and read just that rectangle —
    giving the manifest the caption as text even though the PNG already
    shows it.

    When that text carries no "Table N" label (the detector boxed the
    footnote, or found nothing), the printed title is read from the text
    layer (`utils/table_labels.py`) and put in front of it, so the footnote
    is kept and the table can be found by its label.
    """
    detected = _detected_caption(page, page_image, box, detections)
    if table_label_of(detected):
        return detected
    title = _printed_title(page, page_image, box)
    if not title:
        return detected
    if detected and detected not in title:
        return f"{title} {detected}"
    return title


def _printed_title(page: PdfPage, page_image: "Image.Image",
                   box: Tuple[int, int, int, int]) -> str:
    """The table's printed "Table N ..." title from the text layer, or ""."""
    try:
        width, _ = page.size
        lines = build_text_lines(label_words(page), width)
    except Exception:                                       # pragma: no cover
        return ""                                           # a scan: no text layer
    # Today's conversion first (its thresholds were set on it); the padding-
    # correct box only when that finds nothing, so an existing caption never
    # changes (eval/table_caption/GATE.md, Amendment 1).
    scale = width / page_image.width if page_image.width else 1.0
    title = find_table_title(lines, tuple(value * scale for value in box))
    if not title:
        title = find_table_title(lines, _box_in_points(box, width, page_image.width))
    return normalize_harvested_text(title).strip() if title else ""


def _box_in_points(box: Tuple[int, int, int, int], page_width: float,
                   image_width: int) -> Tuple[float, ...]:
    """
    A box in rendered-image pixels, in PDF points (no slop).

    The render is the page at a uniform scale with RENDER_PADDING_PX of white
    around it, so the padding comes off before scaling. Dividing by the whole
    image width instead (the code until v6.12.0) put a box ~3.5 pt too low and
    missed a title just inside TITLE_ABOVE_MAX_GAP (PMC8244857 Table 5;
    eval/table_caption/GATE.md).
    """
    content = image_width - 2 * RENDER_PADDING_PX
    if content <= 0:
        return tuple(float(value) for value in box)
    scale = page_width / content
    return tuple((value - RENDER_PADDING_PX) * scale for value in box)


def _detected_caption(page: PdfPage, page_image: "Image.Image",
                      box: Tuple[int, int, int, int],
                      detections: Sequence[Detection]) -> str:
    """The text of the detector's caption box inside this table region."""
    for detection in detections:
        if detection.label != LABEL_TABLE_CAPTION:
            continue
        if _containment(detection.box_px, box) < CAPTION_CONTAINMENT:
            continue
        rect = image_box_to_pdf_rect(tuple(detection.box_px), page, page_image)
        # Same repair as a figure caption: this is stored text, and it is often
        # the only prose a table object carries into the index.
        text = normalize_harvested_text(page.text_in(rect)).strip()
        if text:
            return text
    return ""


def _containment(inner: Sequence[int], outer: Sequence[int]) -> float:
    """Fraction of `inner`'s area that lies inside `outer` (0.0–1.0)."""
    ix0, iy0, ix1, iy1 = inner
    ox0, oy0, ox1, oy1 = outer
    inner_area = max(0, ix1 - ix0) * max(0, iy1 - iy0)
    if inner_area <= 0:
        return 0.0
    overlap_w = max(0, min(ix1, ox1) - max(ix0, ox0))
    overlap_h = max(0, min(iy1, oy1) - max(iy0, oy0))
    return (overlap_w * overlap_h) / inner_area


def _grids_by_box(
    recovered: Optional[Sequence[RecoveredTable]],
) -> Dict[Tuple[int, int, int, int], str]:
    """Index already-read transcriptions by the box they came from."""
    return {tuple(table.box): table.grid for table in (recovered or [])}


def _grid_for(
    region: TableRegion,
    grid_lookup: Dict[Tuple[int, int, int, int], str],
    page_image: "Image.Image",
    read_table_crop: Optional[CropReader],
    page_number: int,
    logger: logging.Logger,
    page: Optional[PdfPage] = None,
    continuation: Optional[ContinuationTracker] = None,
) -> Optional[str]:
    """
    A table's transcription, with the previous page's header when it lacks one.

    For biology researchers: a table continued from the previous page often
    prints no column headers, and the model then loses track of which column is
    which (ledger T22). When `continuation` says this is such a table, it is
    read with the header pasted above; in every other case, and whenever that
    read fails or does not return the header, it is read exactly as before
    (`_plain_grid`). Either way the table is recorded, so the NEXT page can
    borrow this one's header.
    """
    if continuation is None or read_table_crop is None:
        return _plain_grid(region, grid_lookup, page_image, read_table_crop,
                           page_number, logger, page)

    crop = table_read_image(page_image, region.reading_box, page)
    headed = None
    try:
        headed = continuation.headed_read(
            crop, read_table_crop,
            finish=lambda image, text: _with_sections(image, text, read_table_crop,
                                                      page_number, region.box, logger))
    except Exception as error:  # the header is a bonus, never a risk
        logger.warning("Headed read failed on page %d at %s: %s; reading plain",
                       page_number, tuple(region.box), error)
    grid = headed if headed is not None else _plain_grid(
        region, grid_lookup, page_image, read_table_crop, page_number, logger, page)
    continuation.remember(crop, grid, was_headed=headed is not None)
    return grid


def _plain_grid(
    region: TableRegion,
    grid_lookup: Dict[Tuple[int, int, int, int], str],
    page_image: "Image.Image",
    read_table_crop: Optional[CropReader],
    page_number: int,
    logger: logging.Logger,
    page: Optional[PdfPage] = None,
) -> Optional[str]:
    """A table's transcription: the repair path's if it ran, else a crop read.

    Why every table is read, measured downstream on 2026-09-11 (Shastrasaara,
    docs/upstream_tables_headings_gate.md): only the repair path ever
    transcribed a table, so 14 of the corpus's 31 tables left with no grid.
    The retrieval layer drops table markup from page text because the table
    object is supposed to carry it -- so those 14 tables' contents reached no
    index at all, including a Table 9.1 row two evaluation questions need.
    Reading the crop costs ~3.5 s per table with GLM-OCR's `Table
    Recognition:`, which returns HTML.

    A failed or empty read leaves the grid None: losing a transcription must
    never lose the table itself.

    The model reads the table's tight, upright body, not the saved crop
    (`utils/table_orientation.py`: 4 of the 7 seriously wrong corpus tables
    read right that way). The section check below works on the same image,
    so its horizontal bands run across the table's real rows.
    """
    box = region.box
    existing = grid_lookup.get(tuple(box))
    if read_table_crop is None:
        return existing

    crop = table_read_image(page_image, region.reading_box, page)
    text = existing
    if text is None:
        try:
            text = (read_table_crop(crop) or "").strip()
        except Exception as error:  # a failed read must not lose the table
            logger.warning("Table crop read failed on page %d at %s: %s",
                           page_number, tuple(box), error)
            return None
        if not text:
            logger.warning("Table crop on page %d at %s read back empty",
                           page_number, tuple(box))
            return None

    # One detected box can hold two printed sub-tables, and the reader stops
    # after the first (t12 lost 64 of 82 values). Runs on the repair path's
    # grid too: that is where t12's came from.
    return _with_sections(crop, text, read_table_crop, page_number, box, logger)


def _with_formulas(
    grid: Optional[str],
    region: TableRegion,
    page_image: "Image.Image",
    page: Optional[PdfPage],
    read_formula_crop: Optional[CropReader],
    page_number: int,
    logger: logging.Logger,
) -> Optional[str]:
    """
    The grid with its flat equation cells in LaTeX, when it has enough of them.

    For biology researchers: the table reader writes some equation tables as
    plain text ("1/T1=Rc+hb/h(Rbp-Rc)", every subscript lost). Such a table
    (at least MIN_FLAT_CELLS equation cells) is read once more with the
    formula prompt, and the equation cells are swapped for that read's LaTeX
    (`utils/table_formulas.py`). Every other table, and any table whose
    second read fails, keeps its grid exactly as read.
    """
    if not grid or read_formula_crop is None or flat_equation_cells(grid) < MIN_FLAT_CELLS:
        return grid
    try:
        latex_read = read_formula_crop(table_read_image(page_image, region.reading_box, page))
        merged = with_formula_cells(grid, latex_read or "")
    except Exception as error:  # the LaTeX is a bonus, never a risk
        logger.warning("Formula read failed on page %d at %s: %s",
                       page_number, tuple(region.box), error)
        return grid
    logger.info("Page %d table at %s: %d of %d equation cells now LaTeX",
                page_number, tuple(region.box),
                flat_equation_cells(grid) - flat_equation_cells(merged),
                flat_equation_cells(grid))
    return merged


def _with_sections(
    image: "Image.Image",
    text: str,
    read_table_crop: CropReader,
    page_number: int,
    box: Sequence[int],
    logger: logging.Logger,
) -> str:
    """The read plus any second printed sub-table; the read alone if the check fails."""
    if not text:
        return text
    try:
        return read_table_with_sections(image, text, read_table_crop, logger=logger)
    except Exception as error:  # the extra sections are a bonus, never a risk
        logger.warning("Table section check failed on page %d at %s: %s",
                       page_number, tuple(box), error)
        return text


def _portable_path(image_path: Path, path_root: Optional[Path]) -> str:
    """Relative to `path_root` when possible, so manifests are movable."""
    if path_root is not None:
        try:
            return image_path.resolve().relative_to(path_root.resolve()).as_posix()
        except ValueError:
            pass  # not under path_root -> fall back to absolute
    return image_path.as_posix()
