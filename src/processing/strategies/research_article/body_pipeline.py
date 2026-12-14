#!/usr/bin/env python3
"""
Body-page pipeline — the GLM two-phase offline path, on the V6 seams.

For biology researchers: body pages carry the science — methods, results,
tables, figures. This pipeline reads each page as cheaply as correctness
allows: a pure-text page is read straight from the PDF's text layer (free);
any other page is read by the extraction model, then *verified* against the
text layer — if the model silently dropped a table (a known failure mode),
the layout detector finds it, the table is cropped, and the model re-reads
the crop, where it is accurate. Figures are cropped and caption-tagged from
the same detection pass.

Ported from V5's `_init_glm_twophase` (L1444), `_process_body_pages_glm`
(L1527), `_read_body_page_glm` (L1570), `_ground_page_if_needed` /
`_repair_page` (L1629-1680) and `_process_with_pymupdf` (L1820), with the
seams V6 introduced:

- Layout detection goes through `LayoutDetector` -> `List[Detection]`. The
  registry's `layout_detector` role selects the implementation: a name that
  has a file in `config/layout_profiles/` is the CPU detector (Stage 2, no
  GPU); any other profile name selects the VLM grounding fallback. Consumers
  (`table_repair`, `figure_extractor`) never see a raw grounding string.
- Page access goes through `PdfPage`/`DocumentCache`, never fitz.
- Model residency: only the models that are actually VLMs are loaded. With
  the ONNX detector, Phase A needs *one* resident model (the extraction
  reader) — V5 co-resided two.

Concurrency was investigated in V5 (asyncio + threads, and a read/ground
two-stage split) and gave no wall-time win on a single GPU — do not re-chase
it (see plan.md).
"""

from __future__ import annotations

import logging
import time
from contextlib import nullcontext
from pathlib import Path
from typing import Any, Dict, List, Optional, Sequence, Tuple

from PIL import Image

from ...config.loader import ConfigLoader, resolve_reference
from ...layout.base import LABEL_TABLE, Detection, LayoutDetector
from ...layout.vlm_detector import GroundingSpec, VlmGroundingDetector
from ...models import ContentPage
from ...events import emit
from ...paths import REPO_ROOT, anchor_output_path
from ...pdf.base import PdfPage
from ...utils.caption_continuation import extend_captions_over_page_breaks, read_legend
from ...utils.caption_overleaf import (
    NEIGHBOUR_OFFSETS,
    recover_overleaf_captions,
)
from ...utils.figure_label_pass import build_text_lines, find_label_lines, label_words
from ...utils.reference_pass import reference_signals
from ...utils.heading_pass import heading_candidates_for_page
from ...utils.display_formulas import (
    formula_boxes, formula_replacements, small_render_detections, splice,
)
from ...utils.script_marking import (LetterScripts, letter_script_groups,
                                     splice_with_scripts, without_letter_marks)
from ...utils.content_drop_check import (
    CoverageResult,
    check_page_for_content_drop,
    is_scanned_page,
)
from ...utils.figure_extractor import append_figure_anchors
from ...utils.model_swap import RouterClient
from ...utils.page_classifier import PageClassifier, PageType, extract_text_stats
from ...utils.table_repair import repair_page_tables
from ...utils.text_normalization import normalize_harvested_text
from ...utils.page_pieces import OUT_OF_ROOM, read_in_pieces
from ...utils.missing_text import TEXT_LABELS as MISSING_TEXT_LABELS
from ...utils.missing_text import find_lost_blocks, flag_record, restore_blocks
from ...utils.loop_guard import cut_loops
from ...text_repair import plan_cut_codes, scan_document
from ...utils.text_first_page import (BODY_READ_MODES, DROPPED_LABELS, TEXT_LAYER_ROUTE,
                                      boxes_in_points, filtered_text, route_verdict,
                                      without_legend_fragments, without_legends)
from .figure_escalation import (
    FIGURE_LABELS,
    collect_suspect_pages,
    describe_escalation,
    page_needs_second_opinion,
)
from .figures import extract_page_figures, page_text_reader, write_figure_manifest
from ...utils.orphan_figures import RESCUE_THRESHOLD, rescue_orphan_figures
from ...utils.table_continuation import ContinuationTracker
from .tables import (append_table_anchors, extract_page_tables, table_box_lines,
                     write_table_manifest)
from ...utils.table_in_text import place_table_grids
from .provider_factory import ProviderFactory
from .rendering import RENDER_PADDING_PX, DocumentCache
from ... import operations

#: What every layout profile must carry (`config/layout_profiles/<name>.yaml`):
#: which runtime runs it, where its weights are, and the three settings that
#: decide which boxes reach the pipeline.
LAYOUT_PROFILE_KEYS = ("runtime", "model_file", "score_threshold",
                       "group_panels", "merge_tables")


class BodyPipeline:
    """
    The wired-up offline body path. Build with `from_config`, which returns
    None when the config does not enable it (no local server, or no
    `extraction` role) — that mirrors V5's strictly-opt-in behaviour.
    """

    def __init__(
        self,
        extraction_provider,             # VlmProvider: reads the pixels
        extraction_model: str,           # its model id (for the router)
        layout_detector: LayoutDetector,
        resident_models: List[str],      # what Phase A must keep on the GPU
        page_classifier: Optional[PageClassifier],
        router: Optional[RouterClient],
        extraction_dpi: int,
        coverage_threshold: float,
        table_crop_prompt: Optional[str],
        caption_read_prompt: Optional[str],
        figures_base_dir: Path,
        figures_path_root: Path,
        tables_base_dir: Optional[Path] = None,
        figure_escalation_detector: Optional[LayoutDetector] = None,
        figure_escalation_models: Optional[List[str]] = None,
        logger: Optional[logging.Logger] = None,
        table_crop_max_tokens: Optional[int] = None,
        rescue_orphan_figures: bool = True,
        table_formula_prompt: Optional[str] = None,
        body_read_mode: str = "vlm_full",
        restore_missing_text: bool = False,
    ) -> None:
        self.extraction_provider = extraction_provider
        # Put back a block of prose the model skipped (utils/missing_text.py;
        # gate eval/text_loss/GATE.md). Off unless the config switches it on.
        self.restore_missing_text = restore_missing_text
        self._cut_codes_for: Optional[str] = None
        self._cut_codes: Dict[str, str] = {}
        # Output cap for table-crop reads; None keeps the model's own limit.
        # A dense table needs more than a page read does (see glm-ocr.yaml).
        self.table_crop_max_tokens = table_crop_max_tokens
        self.extraction_model = extraction_model
        self.layout_detector = layout_detector
        self.resident_models = resident_models
        self.page_classifier = page_classifier
        self.router = router
        self.extraction_dpi = extraction_dpi
        self.coverage_threshold = coverage_threshold
        self.table_crop_prompt = table_crop_prompt
        # The second read for a table whose cells are equations
        # (utils/table_formulas.py); None turns it off.
        self.table_formula_prompt = table_formula_prompt
        self.caption_read_prompt = caption_read_prompt
        self.figures_base_dir = figures_base_dir
        self.figures_path_root = figures_path_root
        # Tables sit beside figures under the same path_root, so both
        # manifests carry portable paths a RAG indexer can resolve alike.
        self.tables_base_dir = tables_base_dir or (figures_path_root / "tables")
        # The second opinion on figures: None disables it entirely, which is
        # the default until a profile names a grounding model for the role.
        self.figure_escalation_detector = figure_escalation_detector
        self.figure_escalation_models = figure_escalation_models or []
        self.logger = logger or logging.getLogger("BodyPipeline")
        # The header carry for continued tables: one per document's body pass
        # (`process_body_pages`), None outside it. See utils/table_continuation.py.
        self._table_continuation: Optional[ContinuationTracker] = None
        # The layout model at the rescue cut-off, built on first use only
        # (see `_rescue_orphan_figures`).
        self._rescue_detector = None
        # Whether a printed caption with no crop may add a figure the layout
        # model missed (see `_rescue_orphan_figures`). ON for articles and
        # single chapters; a whole-book read switches it OFF.
        self.rescue_orphan_figures = rescue_orphan_figures
        # How a figure/table page is read: "vlm_full" (the vision model, every
        # release to v6.9) or "text_first" (T38b: the text layer when the page
        # passes utils/text_first_page.py's guards).
        if body_read_mode not in BODY_READ_MODES:
            raise ValueError(f"body_read_mode must be one of {BODY_READ_MODES}, "
                             f"not {body_read_mode!r}")
        self.body_read_mode = body_read_mode

    # ------------------------------------------------------------------ #
    # construction from config
    # ------------------------------------------------------------------ #

    @classmethod
    def from_config(
        cls,
        strategy_config: Dict[str, Any],
        factory: ProviderFactory,
        page_classifier: Optional[PageClassifier] = None,
        logger: Optional[logging.Logger] = None,
        output_root: Optional[Path] = None,
        rescue_orphan_figures: bool = True,
    ) -> Optional["BodyPipeline"]:
        """
        Wire the pipeline from the strategy config, or return None when the
        config does not opt in (needs local_server.enabled=true AND a
        profile_registry.extraction role).

        Args:
            output_root: where this run's figures and tables are written.
                None means `paths.DEFAULT_OUTPUT_ROOT` — the same absolute
                place a run from the repo root has always produced, so nothing
                moves unless `--out` says so.
            rescue_orphan_figures: False switches the orphan-caption figure
                rescue off for this pipeline (the whole-book reader does).
        """
        log = logger or logging.getLogger("BodyPipeline")
        local_cfg = strategy_config.get("vlm_provider", {}).get("local_server", {})
        registry = strategy_config.get("profile_registry", {})
        if not local_cfg.get("enabled", False) or "extraction" not in registry:
            log.info("GLM two-phase offline path DISABLED "
                     "(needs local_server.enabled=true + profile_registry.extraction)")
            return None

        extraction_model = resolve_reference("@profile_registry.extraction", strategy_config)
        raw_ocr_task = resolve_reference("@task_registry.raw_ocr", strategy_config)

        built = factory.build(extraction_model, raw_ocr_task)
        profile_data = built.profile_data
        fixed_prompts = profile_data.get("fixed_prompts", {})
        extraction_dpi = profile_data.get("app_config", {}).get("target_dpi", 300)
        table_crop_max_tokens = profile_data.get("app_config", {}).get("table_crop_max_tokens")
        coverage_threshold = profile_data.get(
            "content_drop_check", {}).get("min_word_coverage", 0.90)

        # Table-crop re-read prompt: the model's table prompt, falling back to
        # its page-read prompt. Caption reads (scanned pages only) use the
        # page-read prompt.
        table_task = resolve_reference("@task_registry.table_desc", strategy_config)
        table_crop_prompt = fixed_prompts.get(table_task) or fixed_prompts.get(raw_ocr_task)
        caption_read_prompt = fixed_prompts.get(raw_ocr_task)
        # Equation tables: the model's formula prompt, if the strategy names
        # the task and the model has a prompt for it. Otherwise no second read.
        formula_task = strategy_config.get("task_registry", {}).get("formula")
        table_formula_prompt = fixed_prompts.get(formula_task) if formula_task else None

        detector, extra_resident = cls._build_layout_detector(
            strategy_config, factory, raw_ocr_task, log)
        if detector is None:
            return None

        base_url = (f"http://{local_cfg.get('host', 'localhost')}:"
                    f"{local_cfg.get('port', 9931)}")
        router = RouterClient(base_url, logger=log)

        escalation_detector, escalation_models = cls._build_escalation_detector(
            strategy_config, factory, raw_ocr_task, log)

        # Anchored to the run's root, never to the working directory. These
        # three used to default to CWD-relative "run_outputs/..." paths, so a
        # run started from another folder wrote its figures somewhere the
        # documents were not. See `paths.anchor_output_path`.
        figures_cfg = strategy_config.get("vlm_provider", {}).get("figures", {})
        figures_base_dir = anchor_output_path(figures_cfg.get("output_dir"),
                                              output_root, "figures")
        figures_path_root = anchor_output_path(figures_cfg.get("path_root"),
                                               output_root)

        tables_cfg = strategy_config.get("vlm_provider", {}).get("tables", {})
        body_read_mode = strategy_config.get("vlm_provider", {}).get(
            "body_pages", {}).get("read_mode") or "vlm_full"
        tables_base_dir = anchor_output_path(tables_cfg.get("output_dir"),
                                             output_root, "tables")

        pipeline = cls(
            extraction_provider=built.provider,
            extraction_model=extraction_model,
            layout_detector=detector,
            resident_models=[extraction_model] + extra_resident,
            page_classifier=page_classifier,
            router=router,
            extraction_dpi=extraction_dpi,
            coverage_threshold=coverage_threshold,
            table_crop_prompt=table_crop_prompt,
            caption_read_prompt=caption_read_prompt,
            figures_base_dir=figures_base_dir,
            figures_path_root=figures_path_root,
            tables_base_dir=tables_base_dir,
            figure_escalation_detector=escalation_detector,
            figure_escalation_models=escalation_models,
            logger=log,
            table_crop_max_tokens=table_crop_max_tokens,
            rescue_orphan_figures=rescue_orphan_figures,
            table_formula_prompt=table_formula_prompt,
            body_read_mode=body_read_mode,
            restore_missing_text=bool(
                (strategy_config.get("text_repair") or {}).get("missing_text", False)),
        )
        log.info(
            "GLM two-phase offline path ENABLED: extraction=%s, layout=%s, "
            "coverage_threshold=%s, extraction_dpi=%s, body_read_mode=%s",
            extraction_model, detector.name, coverage_threshold, extraction_dpi,
            body_read_mode)
        return pipeline

    # ------------------------------------------------------------------ #
    # the body loop
    # ------------------------------------------------------------------ #

    def process_body_pages(self, cache: DocumentCache,
                           page_indices: Sequence[int]) -> List[ContentPage]:
        """
        Run the offline body pipeline over the given pages, sequentially.

        The needed models stay resident for the whole body. Each page is
        read, verified, repaired if a table was dropped, and its figures
        cropped from the same detection pass. A document-level figure
        manifest is written at the end for the multimodal RAG.
        """
        if self.router:
            emit(self.logger, "stage", stage="gpu_swap", message=
                 f"Reserving the GPU for {self.resident_models}",
                 models=list(self.resident_models))
            self.router.set_resident(self.resident_models)

        results: Dict[int, ContentPage] = {}
        page_total = len(page_indices)
        # A table continued onto the next page may print no column headers;
        # this carries the previous page's header to it (ledger T22).
        self._table_continuation = ContinuationTracker(logger=self.logger)
        for position, page_idx in enumerate(page_indices, start=1):
            # The only NEW log line on the GPU-hot path. It changes no
            # extracted byte, but it is why a progress bar can exist at all.
            emit(self.logger, "page", stage="body",
                 message=f"Page {page_idx + 1} ({position}/{page_total})",
                 page=page_idx + 1, position=position, page_total=page_total)
            page_started = time.perf_counter()
            try:
                results[page_idx] = self.read_body_page(cache, page_idx)
            except Exception as error:
                self.logger.error("Body page %d failed: %s", page_idx + 1,
                                  _describe(error), exc_info=True)
                results[page_idx] = self._failed_page(cache, page_idx, error)
            _record_page_time(results[page_idx], time.perf_counter() - page_started)
        self._table_continuation = None

        with operations.current().stage("figure_second_opinion"):
            self._second_opinion_on_figures(cache, results)
        self._recover_overleaf_captions(cache, results)
        self._extend_captions_over_page_breaks(cache, results)

        all_tables = [tab for idx in sorted(results)
                      for tab in (results[idx].metadata.get("tables") or [])]
        write_table_manifest(cache.pdf_path, self.tables_base_dir, all_tables,
                             logger=self.logger)

        all_figures = [fig for idx in sorted(results)
                       for fig in (results[idx].metadata.get("figures") or [])]
        write_figure_manifest(cache.pdf_path, self.figures_base_dir, all_figures,
                              logger=self.logger)

        return [results[idx] for idx in sorted(results)]

    def read_body_page(self, cache: DocumentCache, page_idx: int) -> ContentPage:
        """
        Read one body page: classify -> text-layer fast path OR extraction
        read + verify/repair + figure extraction.
        """
        page = cache.page(page_idx)

        analysis: Dict[str, Any] = {}
        page_type = None
        if self.page_classifier is not None:
            stats = extract_text_stats(page)
            page_type, analysis = self.page_classifier.classify(
                page, page_idx, text_stats=stats)

        # A page the text-density filter emptied out has not earned the free
        # path yet — the filter may have thrown away a real figure. Checking
        # costs ~600ms of CPU; being wrong costs the figure, silently, because
        # the free path never reaches the second-opinion check either.
        # None means "the free path is honest"; a list (even an empty one)
        # means it is not.
        hidden = self._detections_the_filter_hid(cache, page_idx, analysis)

        if page_type is not None and page_type == PageType.TEXT_ONLY and hidden is None:
            self.logger.info("Page %d: pure text -> text layer (T1)", page_idx + 1)
            return self._process_with_text_layer(page, page_idx, analysis,
                                                 page_type, cache=cache)

        # T38b: a figure/table page that passes the text-first guards is read
        # from the text layer; the rest keep the extraction model's read.
        # Under the default "vlm_full" nothing here runs.
        text_first = None
        if self.body_read_mode == "text_first" and page_type == PageType.SIMPLE_VISUAL:
            text_first = route_verdict(page)
            if text_first["route"] == TEXT_LAYER_ROUTE:
                self.logger.info("Page %d: figure/table page -> text layer (T38b)",
                                 page_idx + 1)
                return self._process_visual_page_with_text_layer(
                    cache, page, page_idx, page_type, analysis, hidden, text_first)

        if hidden is not None:
            self.logger.info(
                "Page %d: the text-density filter hid %d real region(s) — "
                "reading it properly instead of letting it go free.",
                page_idx + 1, len(hidden))

        self.logger.info("Page %d: extraction model full-page read", page_idx + 1)
        page_image = cache.extraction_image(page_idx, self.extraction_dpi)
        read = operations.model_call("full_page_read", self.extraction_provider,
                                     lambda: self.extraction_provider.process_page(page_image))
        # A read that ran out of room lost the rest of the page: try again in pieces.
        read, in_pieces = self._reread_in_pieces(page, page_idx, page_image, read)
        glm_text = read.get("content", "") if read.get("success") else ""
        base_quality = read.get("quality_score", 0.0) or 0.0
        # A read that repeated itself until it ran out of room is cut back to
        # one copy of the repeated unit FIRST, so the coverage check, the
        # table repair and the stored text all see what the model saw once.
        glm_text, loops = self._cut_loops(page_idx, glm_text)

        # ONE detection pass per page, shared by table repair AND figure
        # extraction — and only when something will actually use it.
        gate = check_page_for_content_drop(
            page, glm_text, min_coverage=self.coverage_threshold, logger=self.logger)
        has_visuals = bool(analysis.get("visual_regions"))
        # `hidden` was detected on this same memoized image, so it IS the
        # detection pass for this page — running it again would buy nothing.
        detections = (hidden if hidden
                      else self._detect_if_needed(page, page_image, gate,
                                                  has_visuals))

        final_text, repair_meta = self._repair_page(page, glm_text, page_image,
                                                    gate, detections)

        figures = extract_page_figures(
            page, page_image, detections, cache.pdf_path, self.figures_base_dir,
            page_idx, read_crop=self._read_caption_crop,
            path_root=self.figures_path_root, logger=self.logger,
            body_style=cache.body_style())
        figures = self._rescue_orphan_figures(cache, page, page_idx, page_image,
                                              detections, figures)
        if figures:
            final_text = append_figure_anchors(final_text, figures)

        # Tables get the same treatment as figures — crop, caption, id — so a
        # table is a retrievable object rather than prose inside a page blob.
        # Any transcription the repair path already read is carried through
        # free of charge; every OTHER table is read from its crop, so no table
        # leaves without a grid. See `_grid_for` in tables.py for why.
        # T-C: a page with no layout pass so far gets one look from the CPU
        # detector, for its TABLES only; nothing else sees these boxes.
        table_detections = (detections if detections is not None
                            else self._table_boxes_without_layout_pass(page, page_image,
                                                                       page_idx))
        tables = extract_page_tables(
            page, page_image, table_detections, cache.pdf_path, self.tables_base_dir,
            page_idx, recovered=repair_meta.get("recovered_tables"),
            path_root=self.figures_path_root, logger=self.logger,
            read_table_crop=self._read_table_crop,
            read_formula_crop=self._read_formula_crop if self.table_formula_prompt else None,
            continuation=self._table_continuation)
        if tables and detections is None:
            # Same cleaning of the box words as T-B (see _tables_on_text_page).
            for table in tables:
                table.box_text = normalize_harvested_text(table.box_text)
        if tables:
            final_text = append_table_anchors(final_text, tables)

        # Repair control-character damage LAST, on the text that is about to be
        # stored. Deliberately not on `glm_text` above: that feeds
        # `check_page_for_content_drop`, and changing it would change the
        # coverage number and so the repair DECISION. Normalising only what is
        # stored keeps this a text-quality fix rather than a routing change.
        # The appended figure/table anchors are generated strings and contain
        # no control characters, so passing them through is a no-op.
        final_text = normalize_harvested_text(final_text)

        # A block of prose the model skipped is put back from the PDF (born-
        # digital pages) or flagged (scans). Checked on the text as stored,
        # captions and anchors included, so nothing they hold is added twice.
        final_text, missing_text = self._restore_missing_text(
            cache, page, page_idx, page_image, final_text, detections,
            [f.caption for f in figures] + [t.caption for t in tables])

        # Each crop-read grid replaces the full-page read's own copy of its
        # table (a Markdown table or plain lines), or is appended on a scan.
        # Last, on the text as stored (eval/table_in_text/GATE.md). On a T-C
        # page (no layout pass of its own) the copy may also be an HTML table
        # or a LaTeX array (eval/table_on_full_reads/GATE.md, amendment 2).
        final_text, placements = _place_grids(final_text, tables,
                                              full_read_forms=detections is None)

        quality = max(base_quality, 0.85) if repair_meta.get("tables_recovered") \
            else base_quality
        metadata = {
            "processing_method": repair_meta["processing_method"],
            "page_type": page_type.value if page_type is not None else None,
            # Typography for the heading-shaped lines, read from the PDF's own
            # text layer. Recorded on BOTH routes because a model-read page's
            # prose comes from the model but its fonts still come from the
            # file, and the depth of an unnumbered heading is not recoverable
            # from text alone -- see heading_pass.py.
            "headings": heading_candidates_for_page(page, logger=self.logger),
            # How bibliographic this page reads. A reference list is a
            # term-density trap for retrieval -- see reference_pass.py.
            **reference_signals(final_text),
            "coverage": repair_meta.get("coverage"),
            "tables_recovered": repair_meta.get("tables_recovered", 0),
            "visual_element_count": len(analysis.get("visual_regions", [])),
            "figures": [f.to_dict() for f in figures],
            "figure_count": len(figures),
            # Recorded now, acted on after the document — see
            # `figure_escalation.py`. The verdict must be taken while the
            # classifier's analysis is in hand; reconstructing it later would
            # mean re-running the classifier.
            "needs_figure_second_opinion": (
                not figures and page_needs_second_opinion(analysis, detections,
                                                          page.size)),
            "tables": [t.to_dict() for t in tables],
            "table_count": len(tables),
        }
        if text_first is not None:
            metadata["text_first"] = text_first
        if placements:
            metadata["table_placement"] = placements
        if missing_text:
            metadata["missing_text"] = missing_text
        if read.get("finish_reason"):
            metadata["finish_reason"] = read["finish_reason"]
        if in_pieces:
            metadata["read_in_pieces"] = in_pieces
        if loops:
            metadata["loop_removed"] = loops
        return ContentPage(page_number=page_idx + 1, content=final_text,
                           quality_score=quality, metadata=metadata)

    # --- helpers (after the main methods, per CLAUDE.md) ------------------

    @staticmethod
    def _build_layout_detector(
        strategy_config: Dict[str, Any], factory: ProviderFactory,
        raw_ocr_task: str, log: logging.Logger,
    ) -> Tuple[Optional[LayoutDetector], List[str]]:
        """
        Build the detector the registry names.

        A layout profile name (a file in `config/layout_profiles/`) -> the CPU
        detector, configured by that profile (no extra resident model). Anything
        else is a VLM profile name -> the grounding fallback, which must also be
        resident on the GPU during Phase A.

        Raises:
            ValueError: for the retired literal `onnx`, or a layout profile
                whose `runtime` is not one this module can run.
        """
        layout_name = resolve_reference("@profile_registry.layout_detector",
                                        strategy_config)
        if layout_name == "onnx":
            available = factory.loader.layout_profile_names()
            example = available[0] if available else "a profile in config/layout_profiles/"
            raise ValueError(
                "layout_detector: 'onnx' was replaced by a layout profile name "
                f"(a file in config/layout_profiles/), e.g. {example}. "
                "Available: " + (", ".join(available) or "none") + ".")
        if layout_name in factory.loader.layout_profile_names():
            from ...layout.onnx_detector import OnnxLayoutDetector  # lazy: onnxruntime
            settings = _layout_profile_settings(factory.loader, layout_name)
            model_path = settings.pop("model_path")
            return OnnxLayoutDetector(model_path, **settings), []

        built = factory.build(layout_name, raw_ocr_task)
        grounding_format = built.profile_data.get("grounding_format")
        if not grounding_format:
            log.error("Layout model '%s' declares no grounding_format; "
                      "GLM two-phase path stays DISABLED", layout_name)
            return None, []
        spec = GroundingSpec.from_config(grounding_format)
        prompt = grounding_format["prompt"]
        provider = built.provider
        detector = VlmGroundingDetector(
            spec, lambda image: operations.model_call(
                "crop_read", provider,
                lambda: provider.read_crop(image, prompt, image_first=True)))
        return detector, [layout_name]

    @staticmethod
    def _build_escalation_detector(
        strategy_config: Dict[str, Any], factory: ProviderFactory,
        raw_ocr_task: str, log: logging.Logger,
    ) -> Tuple[Optional[LayoutDetector], List[str]]:
        """
        Build the grounding detector used for second opinions, if configured.

        Named by the `figure_escalation` role in the profile registry, so the
        model stays in YAML and never in `src/` — the VLM-agnostic rule. Absent
        role means the feature is simply off, which is the default: it costs
        GPU time, so it must be asked for.

        Returns:
            (detector, models to make resident), or (None, []) when the role is
            unset or the named profile cannot ground. A misconfiguration here
            disables the second opinion; it never fails the run, because the
            fast path alone is exactly what V6 shipped before this existed.
        """
        registry = strategy_config.get("profile_registry", {})
        if "figure_escalation" not in registry:
            return None, []

        model_name = resolve_reference("@profile_registry.figure_escalation",
                                       strategy_config)
        if model_name in factory.loader.layout_profile_names():
            log.warning("figure_escalation is set to the layout profile '%s', the "
                        "same detector that already ran — a second opinion from "
                        "the same model is not one. Disabled.", model_name)
            return None, []

        try:
            built = factory.build(model_name, raw_ocr_task)
            grounding_format = built.profile_data.get("grounding_format")
            if not grounding_format:
                log.warning("figure_escalation model '%s' declares no "
                            "grounding_format; second opinions disabled.", model_name)
                return None, []

            spec = GroundingSpec.from_config(grounding_format)
            prompt = grounding_format["prompt"]
            provider = built.provider
            detector = VlmGroundingDetector(
                spec, lambda image: operations.model_call(
                    "crop_read", provider,
                    lambda: provider.read_crop(image, prompt, image_first=True)))
        except Exception as error:
            log.warning("Could not build the figure_escalation model '%s' (%s); "
                        "second opinions disabled.", model_name, error)
            return None, []

        log.info("Figure second opinion ENABLED via '%s' — used only on pages "
                 "where the fast detector and the classifier disagree.", model_name)
        return detector, [model_name]

    def _failed_page(self, cache: DocumentCache, page_idx: int,
                     error: BaseException) -> ContentPage:
        """
        A page whose reading raised: its text layer, still marked as failed.

        It used to be written EMPTY (PMC10904388 p4 lost both text columns in
        every benchmark run, D9). The text layer is free and usually intact,
        so the words survive; the figures and tables of that page do not.
        `processing_method` stays "glm_failed", so the document's status is
        "partial" and it is not recorded as processed (D1).
        """
        text = ""
        try:
            text = normalize_harvested_text(cache.page(page_idx).text())
        except Exception as text_error:                    # pragma: no cover
            self.logger.warning("Page %d: its text layer could not be read "
                                "either (%s); the page is written empty.",
                                page_idx + 1, _describe(text_error))
        if text:
            self.logger.warning("Page %d: kept its text layer (%d characters); its "
                                "figures and tables are lost.", page_idx + 1, len(text))
        return ContentPage(
            page_number=page_idx + 1, content=text, quality_score=0.0,
            metadata={"error": _describe(error), "processing_method": "glm_failed",
                      "fallback": "text_layer" if text else None},
        )

    def _process_with_text_layer(self, page: PdfPage, page_idx: int,
                                 analysis: Dict[str, Any],
                                 page_type: Optional[PageType] = None,
                                 cache: Optional[DocumentCache] = None) -> ContentPage:
        """
        Pure-text page: the text layer is authoritative and free (T1).

        Two things happen here that do not happen on the model path, because
        this is where raw harvested text becomes stored content:

        1. The text is normalised. Some PDFs encode the hyphen that splits a
           word across a line break as a control character, so the word arrives
           as "measure<02>ments" and can never be found by any search. See
           `text_normalization` for the measurements behind the rule.
        2. `page_type` is recorded. It was computed to make the routing
           decision and then discarded on this path only, so 60% of pages could
           not say how they were produced. Retrieval quality differs by route,
           so anything reading this output needs to be able to tell.
        3. (T35) Display equations the layout model finds are read from their
           crop and put in as `$$LaTeX$$`; see `utils/display_formulas.py`.
        4. (v6.12.0, part C item 3) Sub/superscripts made of letters are
           marked, "tRNA$^{Trp}$" instead of "tRNATrp"; numbers stay plain
           (they may be citations). See `utils/script_marking.py`.
        5. (v6.13.0, table fix T-B) A table the layout model finds here is
           cut and read from its crop, as on the full-page route, and its
           grid replaces the text layer's lines of it. The layout model's
           ONE look at the page serves both the equations (3) and this
           check. See `eval/table_on_text_pages/GATE.md`.
        """
        found = self._small_render_detections(cache, page, page_idx)
        text, formulas, scripts = self._text_with_letter_scripts(cache, page, page_idx, found)
        content = normalize_harvested_text(text)
        content, tables, placements = self._tables_on_text_page(cache, page, page_idx,
                                                               content, found)
        metadata = {
            "processing_method": "pymupdf",
            "page_type": page_type.value if page_type is not None else None,
            "analysis": analysis,
            "headings": heading_candidates_for_page(page, logger=self.logger),
            # Measured on the printed text: a mark must not move it (Amendment 3).
            **reference_signals(without_letter_marks(content)),
        }
        if formulas:
            metadata["display_formulas"] = formulas
        if scripts:
            metadata["scripts"] = scripts
        # Only a page that HAS a table gets the table keys, so every other
        # text-layer page keeps exactly the record it had before T-B.
        if tables:
            metadata["tables"] = [t.to_dict() for t in tables]
            metadata["table_count"] = len(tables)
        if placements:
            metadata["table_placement"] = placements
        return ContentPage(
            page_number=page_idx + 1,
            content=content,
            quality_score=0.95,
            metadata=metadata,
        )

    def _small_render_detections(self, cache: Optional[DocumentCache], page: PdfPage,
                                 page_idx: int) -> Optional[Tuple[list, float]]:
        """
        The CPU layout model's one look at a text-layer page (T35 and T-B).

        Returns `display_formulas.small_render_detections`'s (detections,
        scale), or None when there is no document cache, no CPU layout model
        that labels equations and tables, or the detector failed (the page
        then keeps its plain text layer, as before).
        """
        detector = self.layout_detector
        if cache is None or detector is None or not getattr(detector, "supports_formulas", False):
            return None
        try:
            return small_render_detections(page, detector)
        except Exception as error:                          # pragma: no cover
            self.logger.warning("p%d: layout check of a text-layer page failed (%s); "
                                "text layer kept.", page_idx + 1, _describe(error))
            return None

    def _tables_on_text_page(
        self, cache: Optional[DocumentCache], page: PdfPage, page_idx: int,
        text: str, found: Optional[Tuple[list, float]],
    ) -> Tuple[str, List[Any], List[Dict[str, Any]]]:
        """
        Table fix T-B: a table on a text-layer page, read from its crop.

        For biology researchers: a table set as plain text (no drawn lines)
        does not look like a picture to the page classifier, so its page is
        read from the PDF's text layer, where the table is only loose lines
        of words. When the layout model saw a table on the page, the table
        is now treated exactly as on a model-read page: cut out, read from
        its crop into a grid, saved with its caption, and the grid put in
        place of the loose lines (T-A's placement, `_place_grids`).

        Returns:
            (page text, the page's tables, the placement record). A page with
            no table box, or whose detection or table step fails, comes back
            unchanged with no tables.
        """
        if not found or not any(d.label == LABEL_TABLE for d in found[0]):
            return text, [], []
        page_image = cache.extraction_image(page_idx, self.extraction_dpi)
        try:
            detections = self.layout_detector.detect(page_image, page=page)
        except Exception as error:                          # pragma: no cover
            self.logger.warning("p%d: table detection on a text-layer page failed (%s); "
                                "text layer kept.", page_idx + 1, _describe(error))
            return text, [], []
        tables = extract_page_tables(
            page, page_image, detections, cache.pdf_path, self.tables_base_dir,
            page_idx, recovered=None, path_root=self.figures_path_root, logger=self.logger,
            read_table_crop=self._read_table_crop,
            read_formula_crop=self._read_formula_crop if self.table_formula_prompt else None,
            continuation=self._table_continuation)
        if not tables:
            return text, [], []
        self.logger.info("Page %d: %d table(s) on a text-layer page, read from their crop (T-B)",
                         page_idx + 1, len(tables))
        # The page text was cleaned of PDF control characters (some PDFs store
        # "<" or a minus as \x01 / \x07); the box words the matcher compares it
        # with come raw from the PDF. Clean them alike, or "\x010.0001" never
        # matches "0.0001" and the table's lines stay beside its grid.
        for table in tables:
            table.box_text = normalize_harvested_text(table.box_text)
        text, placements = _place_grids(append_table_anchors(text, tables), tables)
        return text, tables, placements

    def _process_visual_page_with_text_layer(
        self, cache: DocumentCache, page: PdfPage, page_idx: int,
        page_type: PageType, analysis: Dict[str, Any],
        hidden: Optional[List[Detection]], verdict: Dict[str, Any],
    ) -> ContentPage:
        """
        A figure/table page read from its text layer (T38b, `text_first`).

        The text comes from the PDF's text layer, without what is printed in
        figure, table and caption boxes or outside every layout box; figures
        and tables are cut and read from their crops by the SAME calls as the
        model path. `processing_method` is "pymupdf", the text-layer route's
        historical name (contract rule 4; researcher, 2026-11-24): the page
        text came from the text layer. `metadata.text_first` says why.
        """
        page_image = cache.extraction_image(page_idx, self.extraction_dpi)
        detections = hidden if hidden else self.layout_detector.detect(page_image, page=page)
        text, formulas = self._text_first_page_text(cache, page, page_idx, page_image,
                                                    detections, verdict)
        figures, tables = self._text_first_objects(cache, page, page_idx, page_image,
                                                   detections)
        objects = [f.to_dict() for f in figures] + [t.to_dict() for t in tables]
        text, verdict["legends_removed"] = without_legends(
            normalize_harvested_text(text), objects)
        text, verdict["legend_fragments_removed"] = without_legend_fragments(text, objects)
        if figures:
            text = append_figure_anchors(text, figures)
        if tables:
            text = append_table_anchors(text, tables)
        text = normalize_harvested_text(text)
        text, placements = _place_grids(text, tables)
        metadata = self._text_first_metadata(page, page_type, analysis, detections,
                                             figures, tables, text, formulas, verdict)
        if placements:
            metadata["table_placement"] = placements
        return ContentPage(page_number=page_idx + 1, content=text, quality_score=0.95,
                           metadata=metadata)

    def _text_first_page_text(self, cache: DocumentCache, page: PdfPage, page_idx: int,
                              page_image: Image.Image, detections, verdict: Dict[str, Any]):
        """The filtered text layer, then T35's display formulas on it."""
        padding = RENDER_PADDING_PX
        dropped = boxes_in_points(detections, page, page_image.width, padding, DROPPED_LABELS)
        covered = boxes_in_points(detections, page, page_image.width, padding)
        text, verdict["dropped_characters"] = filtered_text(page, dropped, covered)
        verdict["dropped_boxes"] = len(dropped)
        return self._text_with_display_formulas(cache, page, page_idx, text=text)

    def _text_first_objects(self, cache: DocumentCache, page: PdfPage, page_idx: int,
                            page_image: Image.Image, detections):
        """Figures and tables, by the model path's own calls (no repair read)."""
        figures = extract_page_figures(
            page, page_image, detections, cache.pdf_path, self.figures_base_dir,
            page_idx, read_crop=self._read_caption_crop,
            path_root=self.figures_path_root, logger=self.logger,
            body_style=cache.body_style())
        figures = self._rescue_orphan_figures(cache, page, page_idx, page_image,
                                              detections, figures)
        tables = extract_page_tables(
            page, page_image, detections, cache.pdf_path, self.tables_base_dir,
            page_idx, recovered=None, path_root=self.figures_path_root,
            logger=self.logger, read_table_crop=self._read_table_crop,
            read_formula_crop=self._read_formula_crop if self.table_formula_prompt else None,
            continuation=self._table_continuation)
        return figures, tables

    def _text_first_metadata(self, page: PdfPage, page_type: PageType,
                             analysis: Dict[str, Any], detections, figures, tables,
                             text: str, formulas: List[dict],
                             verdict: Dict[str, Any]) -> Dict[str, Any]:
        """The model path's metadata keys, with the text-layer method and verdict."""
        metadata = {
            "processing_method": "pymupdf",
            "page_type": page_type.value,
            "headings": heading_candidates_for_page(page, logger=self.logger),
            **reference_signals(text),
            "coverage": None,
            "tables_recovered": 0,
            "visual_element_count": len(analysis.get("visual_regions", [])),
            "figures": [f.to_dict() for f in figures],
            "figure_count": len(figures),
            "needs_figure_second_opinion": (
                not figures and page_needs_second_opinion(analysis, detections, page.size)),
            "tables": [t.to_dict() for t in tables],
            "table_count": len(tables),
            "text_first": verdict,
        }
        if formulas:
            metadata["display_formulas"] = formulas
        return metadata

    def _text_with_display_formulas(self, cache: Optional[DocumentCache], page: PdfPage,
                                    page_idx: int,
                                    text: Optional[str] = None) -> Tuple[str, List[dict]]:
        """
        The text layer, with each display equation the layout model finds
        replaced by its formula read (T35). Off, giving the plain text layer,
        when there is no document cache, no formula prompt, or a detector
        that does not label equations on the CPU. `text` replaces the page's
        whole text layer (the text-first route passes its filtered text).
        """
        text = page.text() if text is None else text
        replacements, records = self._formula_replacements(cache, page, page_idx, text)
        return splice(text, replacements), records

    def _text_with_letter_scripts(self, cache: Optional[DocumentCache], page: PdfPage,
                                  page_idx: int,
                                  found: Optional[Tuple[list, float]] = None,
                                  ) -> Tuple[str, List[dict], Dict[str, Any]]:
        """
        A text-only page's text layer: T35's display formulas plus its letter
        scripts marked `$^{..}$` / `$_{..}$` (part C item 3,
        `eval/glued_scripts/GATE.md`).

        Both edits are places in the same raw text, applied in one pass, so
        T35 finds exactly the runs it finds without the marks. A script inside
        a replaced formula is left to the formula's LaTeX.

        `found` is the layout model's look at the page when the caller
        already made it (`_small_render_detections`); None looks here.

        Returns:
            (text, display-formula records, script record). The script record
            is {"marked": n} when n > 0, {"not_aligned": True} when the text
            and characters do not line up (the page keeps its plain text),
            and {} otherwise.
        """
        raw = page.text()
        replacements, records = self._formula_replacements(cache, page, page_idx, raw, found)
        try:
            scripts = letter_script_groups(page, raw)
        except Exception as error:                          # pragma: no cover
            self.logger.warning("p%d: script marking failed (%s); plain text kept.",
                                page_idx + 1, _describe(error))
            scripts = LetterScripts(groups=[], aligned=False)
        text, marked = splice_with_scripts(raw, replacements, scripts.groups)
        if not scripts.aligned:
            return text, records, {"not_aligned": True}
        return text, records, ({"marked": marked} if marked else {})

    def _formula_replacements(self, cache: Optional[DocumentCache], page: PdfPage,
                              page_idx: int, text: str,
                              found: Optional[Tuple[list, float]] = None,
                              ) -> Tuple[List[tuple], List[dict]]:
        """T35's (start, end, "$$LaTeX$$") runs for `text`, and one record per box."""
        detector = self.layout_detector
        if (cache is None or not self.table_formula_prompt or detector is None
                or not getattr(detector, "supports_formulas", False)):
            return [], []
        try:
            boxes = formula_boxes(page, detector, found)
        except Exception as error:                          # pragma: no cover
            self.logger.warning("p%d: display-formula check failed (%s); text layer kept.",
                                page_idx + 1, _describe(error))
            return [], []
        if not boxes:
            return [], []
        page_image = cache.extraction_image(page_idx, self.extraction_dpi)
        replacements, records = formula_replacements(
            text, page, boxes,
            lambda box: self._read_display_formula(page, page_image, box, page_idx))
        self.logger.info("Page %d: %d display formula(s) found, %d read from their crop (T35)",
                         page_idx + 1, len(boxes),
                         sum(r["status"] == "read" for r in records))
        return replacements, records

    def _read_display_formula(self, page: PdfPage, page_image: Image.Image,
                              box, page_idx: int) -> Optional[str]:
        """Read one display equation (box in PDF points) from the extraction render,
        which is drawn at `extraction_dpi` with RENDER_PADDING_PX of white around it."""
        width_pt, _ = page.size
        scale = (page_image.width - 2 * RENDER_PADDING_PX) / width_pt
        crop_box = tuple(int(round(v * scale + RENDER_PADDING_PX))
                         for v in (box.x0, box.y0, box.x1, box.y1))
        try:
            return self._read_formula_crop(page_image.crop(crop_box))
        except Exception as error:
            self.logger.warning("p%d: a display-formula read failed (%s); its text kept.",
                                page_idx + 1, _describe(error))
            return None

    def _detections_the_filter_hid(
        self, cache: DocumentCache, page_idx: int, analysis: Dict[str, Any],
    ) -> Optional[List[Detection]]:
        """
        Check the text-density filter's judgement before a page goes free.

        For biology researchers: the classifier throws away regions that are
        mostly covered by words, because a reference list draws a rectangle
        around every "CrossRef" link and a cluster of those looks exactly like
        a figure. That test works — but it is a test of *typesetting*, not of
        content, and two things measure like decoration without being it:

        - **a table**, which is dense text in ruled cells by construction;
        - a figure whose text the publisher set as selectable text rather
          than outlined vector glyphs (e.g. a sequence alignment).

        With nothing visual left, such a page can fall to TEXT_ONLY — and that
        path is never read, never detected, and never escalated, since the
        second-opinion check only looks at pages the VLM read. The content
        would be lost with nothing anywhere saying so. This is not
        hypothetical: on the sample corpus the filter discarded exactly the
        box the detector calls `table` on Silberbush p4, turning a page that
        used to yield "Table 1" into a free page that yielded nothing.

        So: when the filter discarded regions and left NONE standing, the CPU
        detector gets one look at the page (~600ms, no GPU). Measured over 476
        body pages, that is 10 pages — 9 confirmed free, 1 overturned — for
        5.3s of CPU across the whole corpus.

        Args:
            cache: the document cache, for the page and its rendered image.
            page_idx: 0-based page index.
            analysis: the classifier's analysis for this page.

        Returns:
            **None** when the free path is honest: nothing was filtered away,
            there is nothing to check with, or the detector agrees the page is
            just text.

            **A list** when it is not — the page must be read properly, and
            these are the boxes to crop from. The list is empty only when the
            detector itself failed, which still answers "not free": a wasted
            read costs seconds, a lost figure is permanent and invisible.
        """
        if analysis.get("visual_regions") or not analysis.get("text_dense_regions"):
            return None                     # nothing was filtered away

        if self.layout_detector is None or not self.layout_detector.supports_figures:
            # Without a figure-capable detector the expensive path could not
            # produce a figure either, so paying for it would buy nothing.
            return None

        try:
            page_image = cache.extraction_image(page_idx, self.extraction_dpi)
            detections = self.layout_detector.detect(page_image,
                                                     page=cache.page(page_idx))
        except Exception as error:                          # pragma: no cover
            self.logger.warning(
                "p%d: could not check the text-density filter (%s); reading the "
                "page rather than assuming it is empty.", page_idx + 1, error)
            return []                       # no boxes, but not "free" either

        wanted = set(FIGURE_LABELS) | {LABEL_TABLE}
        if not any(getattr(d, "label", None) in wanted for d in detections):
            self.logger.debug("p%d: the detector agrees, %d filtered region(s) "
                              "really were text decoration.", page_idx + 1,
                              len(analysis["text_dense_regions"]))
            return None

        return detections

    def _recover_overleaf_captions(self, cache: DocumentCache,
                                   results: Dict[int, ContentPage]) -> None:
        """
        Give a full-page figure the caption printed on the following page.

        For biology researchers: a journal running a full-page figure often
        prints its caption on the next page. The per-page labelling pass reads
        only the page a figure sits on, so those figures arrive with no
        caption at all — even though the caption is in the document, one page
        away. See `utils/caption_overleaf.py` for the safety conditions.

        This runs here and nowhere else because it is the first point at which
        one page's figures and another page's text are both in hand.

        Failure is never fatal: the figures keep whatever captions they
        already had, which is exactly what they would have had without this
        step.
        """
        try:
            figures_by_page: Dict[int, List[dict]] = {}
            label_lines_by_page: Dict[int, List] = {}

            for page_idx, content_page in results.items():
                figures = content_page.metadata.get("figures") or []
                if figures:
                    figures_by_page[page_idx + 1] = figures

            if not figures_by_page:
                return

            # Only the pages that could actually supply a caption are read,
            # rather than the whole document: the neighbours of a page whose
            # figures might need one.
            wanted = {
                page + offset
                for page in figures_by_page
                for offset in NEIGHBOUR_OFFSETS
            }
            for page_number in sorted(wanted):
                page_idx = page_number - 1
                if page_idx < 0:
                    continue
                try:
                    page = cache.page(page_idx)
                except Exception:
                    continue                    # past the end of the document
                width, _ = page.size
                label_lines_by_page[page_number] = find_label_lines(
                    build_text_lines(label_words(page), width))

            read_page = page_text_reader(cache)
            recovered = recover_overleaf_captions(
                figures_by_page, label_lines_by_page, logger=self.logger,
                read_caption=lambda number, line: normalize_harvested_text(
                    " ".join(read_legend(line, number, read_page)).strip()))
            if recovered:
                self.logger.info(
                    "Overleaf caption pass: %d figure(s) recovered a caption "
                    "from an adjacent page.", recovered)
        except Exception as error:                          # pragma: no cover
            self.logger.warning(
                "Overleaf caption pass failed (%s); figures keep the captions "
                "they already had.", error)

    def _extend_captions_over_page_breaks(self, cache: DocumentCache,
                                          results: Dict[int, ContentPage]) -> None:
        """
        Finish a legend that goes on at the next page (`utils/caption_continuation.py`).

        Runs after the overleaf pass because it needs every page's figures and
        the page that follows each. A failure keeps the captions as they were.
        """
        try:
            figures_by_page = {page_idx + 1: content_page.metadata.get("figures")
                               for page_idx, content_page in results.items()
                               if content_page.metadata.get("figures")}
            extended = extend_captions_over_page_breaks(figures_by_page, page_text_reader(cache))
            if extended:
                self.logger.info("%d figure caption(s) completed from the next page.", extended)
        except Exception as error:                          # pragma: no cover
            self.logger.warning("Reading captions over page breaks failed (%s); figures keep "
                                "the captions they had.", error)

    def _second_opinion_on_figures(self, cache: DocumentCache,
                                   results: Dict[int, ContentPage]) -> None:
        """
        Re-examine the pages where the CPU pass contradicted itself.

        For biology researchers: a handful of pages end up with the classifier
        saying "there is something visual here" and the fast detector saying
        "no figure". Those are the only pages a slower, stronger model is asked
        about — measured at ~2% of pages on the sample corpus. Everything else
        is untouched, so the cost of being thorough stays proportional to how
        often we are actually unsure.

        Done ONCE for the whole document, after every page has been read. The
        grounding model is ~4.9GB on an 8GB card, so swapping it in per page
        would evict the reading model and make every remaining page decode ~3x
        slower — see CLAUDE.md, "VRAM residency".

        Failure here is never fatal: the pages keep the figures they already
        had, which is exactly what they would have had without this step.
        """
        if self.figure_escalation_detector is None:
            return

        suspects = collect_suspect_pages(results)
        if not suspects:
            return
        self.logger.info(describe_escalation(suspects))

        try:
            if self.router:
                emit(self.logger, "stage", stage="gpu_swap", message=
                     f"Swapping to {self.figure_escalation_models} for a second "
                     f"opinion on {len(suspects)} page(s)",
                     models=list(self.figure_escalation_models))
                self.router.set_resident(self.figure_escalation_models)

            for page_idx in suspects:
                self._re_detect_figures(cache, results, page_idx)
        except Exception as error:
            self.logger.warning("Figure second opinion abandoned (%s); pages keep "
                                "what the fast detector found.", error)
        finally:
            if self.router:
                emit(self.logger, "stage", stage="gpu_swap", message=
                     f"Swapping back to {self.resident_models}",
                     models=list(self.resident_models))
                self.router.set_resident(self.resident_models)

    def _re_detect_figures(self, cache: DocumentCache, results: Dict[int, ContentPage],
                           page_idx: int) -> None:
        """Re-detect one page with the grounding model and keep anything found."""
        page = cache.page(page_idx)
        page_image = cache.extraction_image(page_idx, self.extraction_dpi)

        detections = self.figure_escalation_detector.detect(page_image, page=page)
        figures = extract_page_figures(
            page, page_image, detections, cache.pdf_path, self.figures_base_dir,
            page_idx, read_crop=self._read_caption_crop,
            path_root=self.figures_path_root, logger=self.logger,
            body_style=cache.body_style())

        content_page = results[page_idx]
        content_page.metadata["figure_second_opinion"] = "found" if figures else "none"
        if not figures:
            self.logger.info("  p%d: the grounding model agrees, no figure here.",
                             page_idx + 1)
            return

        self.logger.info("  p%d: RECOVERED %d figure(s) the fast detector missed.",
                         page_idx + 1, len(figures))
        content_page.content = append_figure_anchors(content_page.content, figures)
        content_page.metadata["figures"] = [f.to_dict() for f in figures]
        content_page.metadata["figure_count"] = len(figures)

    def _detect_if_needed(self, page: PdfPage, page_image: Image.Image,
                          gate: CoverageResult,
                          has_visuals: bool) -> Optional[List[Detection]]:
        """
        Run layout detection at most ONCE per page, only when something needs
        it: a born-digital content drop, a scanned page (no text layer to
        verify against), or classifier-flagged visuals to crop.

        Returns None when nothing needs it, so we never pay for a detection
        pass we will not use.
        """
        born_digital_drop = gate.checked and gate.content_dropped
        scanned = (not gate.checked) and is_scanned_page(page)
        want_figures = has_visuals and self.layout_detector.supports_figures
        if not (born_digital_drop or scanned or want_figures):
            return None
        return self.layout_detector.detect(page_image, page=page)

    def _table_boxes_without_layout_pass(self, page: PdfPage, page_image: Image.Image,
                                         page_idx: int) -> Optional[List[Detection]]:
        """
        Table fix T-C: look for a table on a model-read page that had no layout pass.

        For biology researchers: a page the extraction model reads whole is
        shown to the layout model only when words go missing, when it is a
        scan, or when the classifier saw a picture on it. A table set as plain
        text is none of these, so its page never reached the table step: no
        crop, no grid, only the model's own lines. The CPU layout model now
        takes one look (~0.6 s); when it sees a table, the page's detections
        go to the table step (and only there), exactly as on any other page.

        Returns:
            The page's detections when they include a table; otherwise None,
            which leaves the page exactly as before. A GPU detector is never
            called here (no extra GPU call), and a failed detection is None.
        """
        if not getattr(self.layout_detector, "runs_on_cpu", False):
            return None
        try:
            found = self.layout_detector.detect(page_image, page=page)
        except Exception as error:                          # pragma: no cover
            self.logger.warning("p%d: table detection on a model-read page failed (%s); "
                                "page kept as read.", page_idx + 1, _describe(error))
            return None
        if not any(d.label == LABEL_TABLE for d in found):
            return None
        self.logger.info("Page %d: a table the full-page read gave no layout pass; "
                         "read from its crop (T-C)", page_idx + 1)
        return list(found)

    def _restore_missing_text(self, cache: DocumentCache, page: PdfPage, page_idx: int,
                              page_image: Image.Image, text: str,
                              detections: Optional[List[Detection]],
                              captions: Sequence[str] = ()
                              ) -> Tuple[str, Optional[Dict[str, Any]]]:
        """
        Put back a block of prose the model skipped (born-digital), or flag it (scan).

        For biology researchers: see `utils/missing_text.py`. The page's
        existing detection pass is reused; when the page had none, one is run
        only if the detector is a CPU model (never an extra GPU call). The
        page's stored figure and table captions count as text the output
        already holds, so a legend is never copied into the page text. Any
        failure leaves the text exactly as it was.

        Returns:
            (page text, record): the record is None when nothing was found.
        """
        if not self.restore_missing_text:
            return text, None
        try:
            if detections is None:
                if not getattr(self.layout_detector, "runs_on_cpu", False):
                    return text, None
                detections = self.layout_detector.detect(page_image, page=page)
            boxes = boxes_in_points(detections, page, page_image.width, RENDER_PADDING_PX,
                                    MISSING_TEXT_LABELS)
            blocks = find_lost_blocks(page.words(), boxes, text, self._cut_code_changes(cache),
                                      captions)
            if not blocks:
                return text, None
            if is_scanned_page(page):
                return text, {"action": "flagged", "blocks": flag_record(blocks)}
            for block in blocks:
                block.text = normalize_harvested_text(block.text)
            restored, records = restore_blocks(text, blocks)
            self.logger.info("p%d: put back %d word(s) of text the model skipped",
                             page_idx + 1, sum(r["words"] for r in records))
            return restored, {"action": "restored", "blocks": records}
        except Exception as error:
            self.logger.warning("Missing-text check failed (%s); the text is kept as read.",
                                _describe(error))
            return text, None

    def _reread_in_pieces(self, page: PdfPage, page_idx: int, page_image: Image.Image,
                          read: Dict[str, Any]
                          ) -> Tuple[Dict[str, Any], Optional[Dict[str, Any]]]:
        """
        A second read, piece by piece, of a page whose read hit the output limit.

        See `utils/page_pieces.py` and eval/looped_reads/GATE.md. Any other
        read comes back as it is. The layout pass made here is used for the
        cuts only. It must be a CPU model: never an extra GPU model load.

        Returns:
            (the read to use, record): the record is None when nothing was
            tried, else {"pieces", "used"}.
        """
        if (read.get("finish_reason") != OUT_OF_ROOM
                or not getattr(self.layout_detector, "runs_on_cpu", False)):
            return read, None
        try:
            detections = self.layout_detector.detect(page_image, page=page)
            second, pieces = read_in_pieces(page_image, detections, self._read_piece)
        except Exception as error:
            self.logger.warning("Page %d: the read in pieces failed (%s); the first read is kept.",
                                page_idx + 1, _describe(error))
            return read, None
        self.logger.warning(
            "Page %d: the read ran out of room; read again in %d pieces: %s", page_idx + 1,
            pieces, "used" if second else "a piece ran out too, the first read is kept")
        return second or read, {"pieces": pieces, "used": second is not None}

    def _read_piece(self, piece: Image.Image) -> Dict[str, Any]:
        """One piece of a page, read exactly as a whole page is."""
        return operations.model_call("page_piece_read", self.extraction_provider,
                                     lambda: self.extraction_provider.process_page(piece))

    def _cut_loops(self, page_idx: int, glm_text: str) -> Tuple[str, List[Dict[str, Any]]]:
        """The loop guard (`loop_guard.py`): each long repeat kept once, and logged."""
        text, loops = cut_loops(glm_text)
        for loop in loops:
            self.logger.warning(
                "Page %d: the model repeated %r %d times; kept once (%d characters removed)",
                page_idx + 1, loop["unit"], loop["repeats"], loop["characters_removed"])
        return text, loops

    def _cut_code_changes(self, cache: DocumentCache) -> Dict[str, str]:
        """This paper's cut-code letters (text_repair.py), read once per document,
        so the PDF's words compare as the letters the repair will write."""
        key = str(cache.pdf_path)
        if self._cut_codes_for != key:
            uses = scan_document(cache.pdf_path, lambda _path: nullcontext(cache))
            self._cut_codes = plan_cut_codes(uses).changes
            self._cut_codes_for = key
        return self._cut_codes

    def _repair_page(self, page: PdfPage, glm_text: str, page_image: Image.Image,
                     gate: CoverageResult,
                     detections: Optional[List[Detection]]) -> Tuple[str, Dict]:
        """
        Repair a dropped table using the already-computed gate + detections.

        Born-digital pages use the word-coverage gate. Scanned pages have no
        trustworthy text layer, so the drop signal is "the detector sees a
        table the read did not produce".
        """
        coverage = round(gate.coverage, 3) if gate.checked else None
        born_digital_drop = gate.checked and gate.content_dropped
        scanned_has_table = (
            (not gate.checked) and is_scanned_page(page)
            and detections is not None
            and any(d.label == LABEL_TABLE for d in detections)
        )
        if not (born_digital_drop or scanned_has_table) or detections is None:
            return glm_text, {"processing_method": "glm_fullpage",
                              "coverage": coverage, "tables_recovered": 0}

        result = repair_page_tables(
            page_image=page_image, full_page_text=glm_text,
            detections=detections, read_table_crop=self._read_table_crop,
            logger=self.logger, page=page,
            box_text_of=lambda box: table_box_lines(page, page_image, box))
        return result.text, {
            "processing_method": "glm_repair" if result.repaired else "glm_fullpage",
            "coverage": coverage,
            "tables_recovered": result.tables_recovered,
            # Carried so table tagging can reuse the transcription the crop
            # read already produced, instead of paying for it twice.
            "recovered_tables": result.tables,
        }

    def _rescue_orphan_figures(self, cache: DocumentCache, page: PdfPage, page_idx: int,
                               page_image: Image.Image,
                               detections: Optional[List[Detection]],
                               figures: List) -> List:
        """
        Add a figure the detector missed when its printed caption has no crop.

        For biology researchers: some real figures score below the detector's
        cut-off (ledger T24). A caption on the page that no crop claims is the
        evidence; only in the space above that caption are weaker boxes
        trusted (`utils/orphan_figures.py`). When something is found, figure
        extraction is re-run with it, so the rescued figure is cropped,
        labelled and captioned by the normal path. Any failure keeps the
        figures as they were.

        Switched OFF (`self.rescue_orphan_figures = False`) when a whole book's
        chapters are read. Two-column books print side captions, which the
        text layer returns interleaved with the neighbouring column, and the
        rescued figure would carry that garbled caption. In the measured book
        the rescue found nothing the GPU second opinion did not already give.
        """
        if not self.rescue_orphan_figures:
            return figures
        if detections is None or not hasattr(self.layout_detector, "at_threshold"):
            return figures
        try:
            if self._rescue_detector is None:
                self._rescue_detector = self.layout_detector.at_threshold(RESCUE_THRESHOLD)
            rescued = rescue_orphan_figures(page, page_image, figures, detections,
                                            self._rescue_detector, logger=self.logger)
            if not rescued:
                return figures
            return extract_page_figures(
                page, page_image, list(detections) + rescued, cache.pdf_path,
                self.figures_base_dir, page_idx, read_crop=self._read_caption_crop,
                path_root=self.figures_path_root, logger=self.logger,
                body_style=cache.body_style())
        except Exception as error:  # a rescue must never cost the page its figures
            self.logger.warning("Orphan-figure rescue failed on page %d: %s",
                                page_idx + 1, error)
            return figures

    def _read_table_crop(self, crop_image: Image.Image) -> str:
        """Re-read one cropped table with the extraction model."""
        return self._crop_call("table", lambda: self.extraction_provider.read_crop(
            crop_image, self.table_crop_prompt, max_tokens=self.table_crop_max_tokens))

    def _read_formula_crop(self, crop_image: Image.Image) -> str:
        """Read one cropped equation table with the model's formula prompt."""
        return self._crop_call("formula", lambda: self.extraction_provider.read_crop(
            crop_image, self.table_formula_prompt, max_tokens=self.table_crop_max_tokens))

    def _read_caption_crop(self, crop_image: Image.Image) -> str:
        """Read a caption crop (scanned pages only) with the extraction model."""
        if not self.caption_read_prompt:
            return ""
        return self._crop_call("caption", lambda: self.extraction_provider.read_crop(
            crop_image, self.caption_read_prompt))

    def _crop_call(self, kind: str, read) -> str:
        """One crop read, recorded by model and by kind (operations report)."""
        with operations.current().timed_call("crop_read_kind", kind):
            return operations.model_call("crop_read", self.extraction_provider, read)


def _layout_profile_settings(loader: ConfigLoader, profile_name: str) -> Dict[str, Any]:
    """
    Read one layout profile and turn it into `OnnxLayoutDetector` arguments.

    Which layout model runs, and at what cut-off, is a YAML file rather than a
    constant here (CLAUDE.md's rule: no model name in `src/`), so switching
    between two releases is an edit of one line in the strategy config.

    `model_file` is written relative to the repository root in the shipped
    profiles: a run launched from another folder still finds its own model
    instead of dying with "layout model not found". An absolute path is used
    as given.

    Args:
        loader: the config loader rooted at the config tree.
        profile_name: the profile the `layout_detector` role names.

    Returns:
        `{"model_path", "score_threshold", "group_panels", "merge_tables"}`.

    Raises:
        ValueError: if the profile names a `runtime` this module cannot run, or
            is missing one of the four keys.
    """
    profile = loader.layout_profile(profile_name)
    runtime = profile.get("runtime")
    if runtime != "onnx_cpu":
        raise ValueError(
            f"Layout profile '{profile_name}' declares runtime '{runtime}'; "
            "only 'onnx_cpu' is implemented.")
    missing = [key for key in LAYOUT_PROFILE_KEYS if key not in profile]
    if missing:
        raise ValueError(
            f"Layout profile '{profile_name}' is missing {', '.join(missing)}. "
            "Expected keys: " + ", ".join(LAYOUT_PROFILE_KEYS) + ".")
    model_path = Path(profile["model_file"])
    return {
        "model_path": model_path if model_path.is_absolute() else REPO_ROOT / model_path,
        "score_threshold": profile["score_threshold"],
        "group_panels": profile["group_panels"],
        "merge_tables": profile["merge_tables"],
    }


def _record_page_time(page: ContentPage, seconds: float) -> None:
    """
    Store how long one body page took to read, in seconds, as `page_time`.

    This is what lets the README report cost per KIND of page (text-layer
    page, full-page model read, table page) instead of per document, where a
    short paper's fixed start-up cost made it look slow. It covers everything
    done for that page inside the body loop: classification, the model read,
    repair, and figure and table crops. Work done once per document (loading
    models, the title page, the end-of-document figure passes) is NOT in it:
    the title page records its own `total_time`, and the rest is the document
    total minus the per-page times.
    """
    page.metadata["page_time"] = round(seconds, 2)


def _describe(error: BaseException) -> str:
    """An error as "Type: message". A MemoryError has no message at all, and
    the log once read "Body page 4 failed: " with nothing after it (D9)."""
    message = str(error)
    return f"{type(error).__name__}: {message}" if message else type(error).__name__


def _place_grids(text: str, tables,
                 full_read_forms: bool = False) -> Tuple[str, List[Dict[str, Any]]]:
    """
    The page text with every crop-read table grid in it, and what was done.

    Tables the repair path read are already in the text and are skipped
    (`TableAsset.for_text`). See `utils/table_in_text.py`.

    `full_read_forms` (T-C pages only, eval/table_on_full_reads/GATE.md
    amendment 2): the full-page read's copy may also be an HTML table
    (replaced by the grid) or a LaTeX array (kept; the grid stays in
    metadata only).
    """
    placeable = [table.for_text() for table in tables or []]
    return place_table_grids(text, [table for table in placeable if table is not None],
                             full_read_forms=full_read_forms)
