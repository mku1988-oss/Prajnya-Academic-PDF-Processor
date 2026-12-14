#!/usr/bin/env python3
"""
Layout detection on the CPU — the detector that makes the GPU optional.

For biology researchers: this runs PP-DocLayout, a small document-layout
model, through onnxruntime on the CPU. It answers "where are the tables,
figures, and captions on this page?" in a fraction of a second, where the VLM
grounding fallback needs ~17 s of GPU time for the same boxes. Because it is
cheap it runs on *every* page up front, which is what lets the pipeline decide
per page whether the GPU is needed at all (see plan.md, Stage 2).

Model file: named by the layout profile the `layout_detector` role points at
(`config/layout_profiles/*.yaml`) — Apache-2.0, fetched per `models/README.md`,
deliberately not tracked in git. The profile also carries this class's
settings: the score cut-off, panel grouping and table joining.

## V3 and V4 are both read here

Both releases predict the same 25 classes from the same three inputs, but the
boxes come out differently, and reading one as the other silently gives wrong
numbers. So the format is settled once at construction by looking at the model
itself (`OnnxLayoutDetector.model_format`):

- **V3** — one row per box with 7 numbers: `[class, score, x0, y0, x1, y1,
  reading order]`, an upright box.
- **V4** — one row per box with 10 numbers: `[class, score,` then the four
  `corners of a slightly rotated quadrilateral]`. The corner order is
  top-left, top-right, bottom-right, bottom-left; the box we hand on is the
  smallest upright box that contains all four.

The two also differ in how the image is fed in: V3 is normalized with the
ImageNet mean and spread it was trained with, V4 with nothing but a /255.

## Reading order, in each format

Consumers get detections in reading order, and each format carries it
differently:

- **V3** prints the order *inside* the box, as the last number of the row, so
  the detections are simply sorted by that number.
- **V4** puts no order in the box. Instead it reports, for every candidate
  region (a "query"), a table of scores saying "this region is read before that
  region". To rank a kept box we add up, over all the other kept boxes it
  refers to, a softened version of that "before" score — regions said to come
  before many others score highest and are listed first. Where two boxes score
  the same, the order the model listed them in is kept.

## What happens on the way out (both formats)

1. Native labels are mapped to the canonical vocabulary in `base.py`
   (`table` stays `table`, `doc_title` becomes `title`, `chart` counts as an
   `image`, ...). Unmapped native labels pass through unchanged.
2. The model has ONE generic caption class (`figure_title`) covering table,
   figure, and chart captions alike. Each caption is re-labelled
   `table_caption` or `image_caption` by whichever table/image body sits
   nearest — the same adjacency the human eye uses. Likewise
   `vision_footnote` becomes `table_footnote` when a table is its neighbour.
3. Detections are ordered by the model's reading order (as above), so
   downstream consumers receive them in reading order for free.
"""

from __future__ import annotations

from pathlib import Path
from typing import Dict, List, Optional, Sequence, Tuple

import numpy as np

try:
    from PIL import Image
except ImportError:  # pragma: no cover
    Image = None  # type: ignore[assignment]

from src.processing import operations
from src.processing.layout.base import (
    LABEL_IMAGE,
    LABEL_IMAGE_CAPTION,
    LABEL_TABLE,
    LABEL_TABLE_CAPTION,
    LABEL_TABLE_FOOTNOTE,
    LABEL_TEXT,
    LABEL_TITLE,
    Detection,
    group_figure_panels,
    merge_table_parts,
)
from src.processing.pdf.base import PdfPage

# The 25 native classes, index == position. Verbatim from the official
# PaddlePaddle/PP-DocLayoutV3 inference.yml label_list — do not reorder.
PP_DOCLAYOUTV3_LABELS = (
    "abstract", "algorithm", "aside_text", "chart", "content",
    "display_formula", "doc_title", "figure_title", "footer", "footer_image",
    "footnote", "formula_number", "header", "header_image", "image",
    "inline_formula", "number", "paragraph_title", "reference",
    "reference_content", "seal", "table", "text", "vertical_text",
    "vision_footnote",
)

# Native -> canonical, for the labels that map directly. `figure_title` and
# `vision_footnote` are handled by adjacency instead (see module docstring).
_DIRECT_LABEL_MAP: Dict[str, str] = {
    "table": LABEL_TABLE,
    "image": LABEL_IMAGE,
    "chart": LABEL_IMAGE,        # a chart is cropped and captioned like a figure
    "doc_title": LABEL_TITLE,
    "text": LABEL_TEXT,
}

_GENERIC_CAPTION = "figure_title"     # one native class for ALL caption kinds
_GENERIC_FOOTNOTE = "vision_footnote"  # footnote attached to a table or figure

#: Fixed network input resolution (the model resizes without preserving
#: aspect ratio; boxes come back already scaled to the original image).
_INPUT_SIZE = 800

#: Default confidence cutoff, from the model's own inference config.
DEFAULT_SCORE_THRESHOLD = 0.5

#: How far above a caption box to look for the line naming the figure, as a
#: fraction of page height. The detector's box often starts below that line.
#: 2% is roughly one to two text lines at any render size -- far enough to
#: catch the head, short enough not to reach the caption above it.
CAPTION_HEAD_LIFT = 0.02


class OnnxLayoutDetector:
    """
    `LayoutDetector` implementation backed by PP-DocLayout (V3 or V4) via
    onnxruntime.

    Construction loads the model once (~131 MB); keep one instance per run.
    Inference is CPU-only by design — the whole point is not touching the GPU.
    """

    def __init__(self, model_path: Path | str,
                 score_threshold: float = DEFAULT_SCORE_THRESHOLD,
                 group_panels: bool = True,
                 merge_tables: bool = True):
        import onnxruntime  # local: only this class needs it

        self._group_panels = group_panels
        self._merge_tables = merge_tables
        self._model_path = Path(model_path)
        if not self._model_path.is_file():
            raise FileNotFoundError(
                f"layout model not found at {self._model_path} — "
                "fetch it per models/README.md"
            )
        self._score_threshold = score_threshold
        self._session = onnxruntime.InferenceSession(
            str(self._model_path), providers=["CPUExecutionProvider"]
        )
        self._input_names = [i.name for i in self._session.get_inputs()]
        self._format = _detect_model_format(self._session.get_outputs())

    @property
    def name(self) -> str:
        return "onnx"

    @property
    def model_format(self) -> str:
        """Which release this file is: `"v3"` or `"v4"`.

        Read-only. It decides how the image is normalized and how the raw
        outputs are turned into boxes and reading order.
        """
        return self._format

    def at_threshold(self, score_threshold: float,
                     group_panels: bool = False) -> "OnnxLayoutDetector":
        """
        The same model with another cut-off, as a separate detector.

        Used by the orphan-figure rescue (`utils/orphan_figures.py`), which
        trusts weaker boxes ONLY inside a printed caption's band. A new
        instance, because the cut-off is applied when the output is parsed.
        """
        return OnnxLayoutDetector(self._model_path, score_threshold=score_threshold,
                                  group_panels=group_panels,
                                  merge_tables=self._merge_tables)

    @property
    def supports_figures(self) -> bool:
        return True

    @property
    def runs_on_cpu(self) -> bool:
        """True: an extra detection pass costs CPU time only, never a GPU call
        (the missing-text check may ask for one; see body_pipeline.py)."""
        return True

    @property
    def supports_formulas(self) -> bool:
        """It labels display equations (`display_formula`) and runs on the CPU,
        so a text-layer page can be checked for them cheaply (T35)."""
        return True

    def detect(self, page_image: "Image.Image",
               page: Optional[PdfPage] = None) -> List[Detection]:
        """
        Find every labelled region on the rendered page.

        Returns detections in the model's reading order, boxes in pixels of
        `page_image`. The text layer (`page`) is not needed by this detector.

        Multi-panel figures are merged into one box unless the detector was
        built with `group_panels=False` — see `group_figure_panels`. The
        pieces of one table become one box unless built with
        `merge_tables=False` — see `merge_table_parts` (on by default since
        v6.13.0: `eval/table_merge/GATE_R2.md`).
        """
        with operations.current().timed_call("layout_detection", self.name):
            raw = self._run_model(page_image)
        detections = self._parse_outputs(raw, page_image.size)
        detections = _assign_satellite_labels(detections)
        if self._group_panels:
            # The text layer, when there is one, lets grouping tell two
            # figures side by side from one figure whose caption is set
            # across two columns -- a distinction geometry cannot make,
            # because both look like two column-shaped caption blocks.
            detections = group_figure_panels(
                detections, page_image.size,
                caption_label=_make_caption_label_reader(page, page_image),
            )
        if self._merge_tables:
            detections = merge_table_parts(detections, page_image.size)
        return detections

    # --- model I/O (helpers after the main methods, per CLAUDE.md) ---------

    def _run_model(self, page_image: "Image.Image") -> List[np.ndarray]:
        """Preprocess, run the network, and return its outputs untouched.

        Every array the model produced, in the model's own order. Parsing is
        the caller's job and depends on the format (V3 sends one box array, V4
        sends six), so nothing is chosen or dropped here.
        """
        # V4 was trained on plain /255 pixels (mean 0, std 1); V3 wants the
        # ImageNet mean/std. Feeding V4 the wrong way shifts every score.
        blob, scale_h, scale_w = _preprocess(page_image,
                                             normalize=(self._format != "v4"))
        feed = self._build_feed(blob, scale_h, scale_w)
        return self._session.run(None, feed)

    def _parse_outputs(self, outputs: List[np.ndarray],
                       image_size: Tuple[int, int]) -> List[Detection]:
        """Raw outputs -> detections, parsed according to `model_format`.

        Choosing the parser by the format detected at construction is what
        stops a V4 file from being read as V3 (a corner coordinate would have
        been taken for the reading order).
        """
        if self._format == "v4":
            return parse_v4_outputs(outputs, image_size, self._score_threshold)
        return self._raw_to_detections(_detection_tensor(outputs), image_size)

    def _build_feed(self, blob: np.ndarray, scale_h: float,
                    scale_w: float) -> Dict[str, np.ndarray]:
        """
        Route the three inputs to the names this export uses.

        Paddle detection exports take the image plus two bookkeeping tensors
        (network input shape and the resize factors); names vary between
        exports, so match on the conventional names with a shape fallback.
        """
        im_shape = np.array([[_INPUT_SIZE, _INPUT_SIZE]], dtype=np.float32)
        scale_factor = np.array([[scale_h, scale_w]], dtype=np.float32)
        feed: Dict[str, np.ndarray] = {}
        for name in self._input_names:
            lowered = name.lower()
            if "image" in lowered or "x" == lowered:
                feed[name] = blob
            elif "shape" in lowered:
                feed[name] = im_shape
            elif "scale" in lowered:
                feed[name] = scale_factor
            else:
                raise RuntimeError(f"unrecognized model input {name!r}")
        return feed

    def _raw_to_detections(self, raw: np.ndarray,
                           image_size: Tuple[int, int]) -> List[Detection]:
        """
        Rows above the score threshold, as canonical-labelled `Detection`s.

        Row layout: [class_id, score, x0, y0, x1, y1, (read_order)]. Boxes
        arrive already in original-image pixels (the export applies
        scale_factor internally); clamp defensively and sort by read order.
        """
        width, height = image_size
        keep: List[Tuple[float, Detection]] = []
        for row in raw:
            class_id, score = int(row[0]), float(row[1])
            if score < self._score_threshold or class_id < 0:
                continue
            native = (PP_DOCLAYOUTV3_LABELS[class_id]
                      if class_id < len(PP_DOCLAYOUTV3_LABELS) else f"class_{class_id}")
            box = (
                max(0, min(width, round(float(row[2])))),
                max(0, min(height, round(float(row[3])))),
                max(0, min(width, round(float(row[4])))),
                max(0, min(height, round(float(row[5])))),
            )
            read_order = float(row[6]) if raw.shape[1] > 6 else float(len(keep))
            keep.append((read_order, Detection(
                label=_DIRECT_LABEL_MAP.get(native, native),
                box_px=box,
                score=score,
            )))
        keep.sort(key=lambda item: item[0])
        return [d for _, d in keep]


def _make_caption_label_reader(page, page_image):
    """A callable giving the printed figure label inside a caption box, or None.

    Returns None (the callable, not a label) when there is no text layer to
    read, so grouping falls back to its geometry-only rule rather than
    silently treating every caption as unlabelled.
    """
    if page is None:
        return None

    from src.processing.pdf import Rect, words_in_rect
    from src.processing.utils.figure_labels import parse_printed_label

    try:
        words = page.words()
        page_width, page_height = page.size
    except Exception:  # pragma: no cover - a backend without a text layer
        return None
    if not words:
        return None

    scale_x = page_width / page_image.size[0]
    scale_y = page_height / page_image.size[1]

    # The detector's caption box routinely starts BELOW the line naming the
    # figure, so reading it verbatim gives "( A ) Distribution of ..." and no
    # label at all. Looking a little above recovers the head. Measured on
    # Collagen structure p19, where the box reads headless and the same box
    # lifted by 2% of the page height reads "Figure 12 Interruptions in the
    # collagen triple helix". A fraction rather than a pixel count, so it
    # holds at any render size.
    lift = max(1, round(page_image.size[1] * CAPTION_HEAD_LIFT))

    def read(box_px):
        rect = Rect(box_px[0] * scale_x, box_px[1] * scale_y,
                    box_px[2] * scale_x, box_px[3] * scale_y)
        _, key = parse_printed_label(
            " ".join(w.text for w in words_in_rect(words, rect)))
        if key is not None:
            return key

        # Nothing at the front of the box itself. Try again a little higher,
        # in case the head line sits just above it.
        lifted = Rect(box_px[0] * scale_x, max(0, box_px[1] - lift) * scale_y,
                      box_px[2] * scale_x, box_px[3] * scale_y)
        _, key = parse_printed_label(
            " ".join(w.text for w in words_in_rect(words, lifted)))
        return key

    return read


# ---------------------------------------------------------------------------
# Module-level helpers
# ---------------------------------------------------------------------------

def _detect_model_format(outputs: Sequence) -> str:
    """
    Which release this model is, read from what it gives back.

    The first output is the box table, and its width says which release the
    file is: 7 numbers per row is PP-DocLayoutV3, 10 is PP-DocLayoutV4. Nothing
    else is a layout export we understand, so it is refused loudly here rather
    than half-read later.
    """
    if not len(outputs):
        raise RuntimeError("layout model returned no outputs at all")
    columns = tuple(outputs[0].shape)[-1]
    if columns == 7:
        return "v3"
    if columns == 10:
        return "v4"
    raise RuntimeError(
        f"unrecognized layout model: the first output has {columns} columns "
        f"(7 = PP-DocLayoutV3, 10 = PP-DocLayoutV4); "
        f"shapes: {[o.shape for o in outputs]}"
    )


def _detection_tensor(outputs: Sequence[np.ndarray]) -> np.ndarray:
    """
    Pick the V3 box table out of the model's outputs.

    V3 exports also carry auxiliary tensors, so the box table is found by shape:
    one row per box with at least 6 numbers. Kept exactly as it has always been
    found, so V3 results are unchanged.
    """
    for out in outputs:
        if out.ndim == 2 and out.shape[1] >= 6:
            return out
    raise RuntimeError(
        f"no detection tensor in model output "
        f"(shapes: {[o.shape for o in outputs]})"
    )


def _preprocess(page_image: "Image.Image",
                normalize: bool = True) -> Tuple[np.ndarray, float, float]:
    """
    Page image -> the (1, 3, 800, 800) float blob the network expects.

    Resize does NOT preserve aspect ratio (the model was trained that way);
    the returned scale factors let the network map boxes back to the original
    pixels.

    `normalize=True` (PP-DocLayoutV3) applies the ImageNet mean/std the model
    was converted with. `normalize=False` (PP-DocLayoutV4) stops at a /255,
    because V4's own inference config says mean 0 and std 1.
    """
    orig_w, orig_h = page_image.size
    resized = page_image.convert("RGB").resize(
        (_INPUT_SIZE, _INPUT_SIZE), Image.BILINEAR
    )
    blob = np.asarray(resized, dtype=np.float32) / 255.0
    if normalize:
        blob = (blob - np.array([0.485, 0.456, 0.406], dtype=np.float32)) \
            / np.array([0.229, 0.224, 0.225], dtype=np.float32)
    blob = blob.transpose(2, 0, 1)[np.newaxis, ...]
    return blob, _INPUT_SIZE / orig_h, _INPUT_SIZE / orig_w


def _assign_satellite_labels(detections: List[Detection]) -> List[Detection]:
    """
    Turn generic captions/footnotes into table- or figure-specific ones.

    PP-DocLayoutV3 emits one caption class for tables, figures, and charts
    alike. Each caption (and vision footnote) is claimed by the nearest table
    or image body — measured centre-to-centre, the way captions actually sit
    on a page. A caption with no body anywhere near it stays generic, which
    consumers ignore.
    """
    tables = [d for d in detections if d.label == LABEL_TABLE]
    images = [d for d in detections if d.label == LABEL_IMAGE]
    if not tables and not images:
        return detections

    relabelled: List[Detection] = []
    for det in detections:
        if det.label == _GENERIC_CAPTION:
            near_table = _nearest_distance(det, tables)
            near_image = _nearest_distance(det, images)
            new_label = (LABEL_TABLE_CAPTION if near_table <= near_image
                         else LABEL_IMAGE_CAPTION)
            relabelled.append(Detection(new_label, det.box_px, det.score))
        elif det.label == _GENERIC_FOOTNOTE and tables:
            near_table = _nearest_distance(det, tables)
            near_image = _nearest_distance(det, images)
            if near_table <= near_image:
                relabelled.append(
                    Detection(LABEL_TABLE_FOOTNOTE, det.box_px, det.score))
            else:
                relabelled.append(det)
        else:
            relabelled.append(det)
    return relabelled


def _nearest_distance(det: Detection, bodies: Sequence[Detection]) -> float:
    """Centre-to-centre distance to the closest body; inf when none exist."""
    if not bodies:
        return float("inf")
    cx = (det.box_px[0] + det.box_px[2]) / 2
    cy = (det.box_px[1] + det.box_px[3]) / 2
    best = float("inf")
    for body in bodies:
        bx = (body.box_px[0] + body.box_px[2]) / 2
        by = (body.box_px[1] + body.box_px[3]) / 2
        best = min(best, ((cx - bx) ** 2 + (cy - by) ** 2) ** 0.5)
    return best


def parse_v4_outputs(outputs: List[np.ndarray], image_size: Tuple[int, int],
                     score_threshold: float) -> List[Detection]:
    """
    PP-DocLayoutV4's outputs -> detections, in the model's reading order.

    For biology researchers: V4 describes each region as a four-cornered shape
    (a page that was scanned or photographed slightly crooked gives a
    slanted region) rather than a plain rectangle. We keep the shape's
    smallest upright rectangle, because that is what every consumer of
    `Detection.box_px` crops with, and nothing downstream needs the tilt.

    Reading order comes from the model's own comparison table rather than from
    a number in the row: see `_reading_order_votes`.

    `outputs` is the raw list from `session.run`:
    [0] (N, 10) boxes as `[class, score,` then four corner points `]`,
    [2] (1, N) which decoder query each row came from,
    [3] (1, N, N) "query i is read before query j" logits.
    The count, successor and page-deformation outputs are not used here.
    """
    width, height = image_size
    queries: List[int] = []   # the decoder query each kept row came from
    boxes: List[Tuple[int, Tuple[int, int, int, int]]] = []
    scores: List[float] = []

    for row_index, row in enumerate(outputs[0]):
        class_id, score = int(row[0]), float(row[1])
        if score < score_threshold or class_id < 0:
            continue
        corners_x = (float(row[2]), float(row[4]), float(row[6]), float(row[8]))
        corners_y = (float(row[3]), float(row[5]), float(row[7]), float(row[9]))
        # Corners come as TL, TR, BR, BL. A tilt can push any one of them past
        # the region's true edge, so the upright box is the min/max over ALL
        # four corners -- the smallest box that still holds the whole region.
        boxes.append((class_id, (
            max(0, min(width, round(min(corners_x)))),
            max(0, min(height, round(min(corners_y)))),
            max(0, min(width, round(max(corners_x)))),
            max(0, min(height, round(max(corners_y)))),
        )))
        scores.append(score)
        queries.append(int(outputs[2][0][row_index]))

    if not boxes:
        return []

    votes = _reading_order_votes(queries, outputs[3][0] if len(outputs) > 3 else None)
    # Highest "read before" score first. Python's sort is stable, so regions
    # that score the same keep the order the model listed them in.
    order = sorted(range(len(boxes)), key=lambda i: -votes[i])

    detections: List[Detection] = []
    for index in order:
        class_id, box = boxes[index]
        native = _native_label(class_id)
        detections.append(Detection(
            label=_DIRECT_LABEL_MAP.get(native, native),
            box_px=box,
            score=scores[index],
        ))
    return detections


def _native_label(class_id: int) -> str:
    """
    The model's own name for a class number.

    V4 uses the IDENTICAL 25-class list as V3 (see `PP_DOCLAYOUTV3_LABELS`), so
    one table serves both. A number past the end of the list means an export we
    do not recognise, and gets a visible placeholder rather than a crash.
    """
    if class_id < len(PP_DOCLAYOUTV3_LABELS):
        return PP_DOCLAYOUTV3_LABELS[class_id]
    return f"class_{class_id}"


def _reading_order_votes(queries: Sequence[int],
                         precedence: Optional[np.ndarray]) -> List[float]:
    """
    How strongly each kept region is said to come before the others.

    `precedence[q_a, q_b]` is the model's raw score for "region q_a is read
    before region q_b" — an unbounded number, so it is squashed into 0..1 by the
    sigmoid, the usual way of turning a score into a probability. (The clip
    only guards the exponential against overflow; it never changes a score this
    large in practice.) For each region we add its squashed scores up over the
    other kept regions: a region near the top of the page beats most others and
    scores high, one near the bottom beats almost nobody.

    Regions the model never compared against (no query ids, or no such table)
    all score 0.0, which leaves them in the order they came in.
    """
    if precedence is None or not len(queries):
        return [0.0] * len(queries)
    ids = np.asarray(queries, dtype=np.int64)
    compared = precedence[np.ix_(ids, ids)].astype(np.float32)
    squashed = 1.0 / (1.0 + np.exp(-np.clip(compared, -50.0, 50.0)))
    return [float(total) for total in squashed.sum(axis=1)]
