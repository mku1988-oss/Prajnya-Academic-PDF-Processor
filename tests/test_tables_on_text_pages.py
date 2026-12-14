"""
Table fix T-B: a table on a page read from the text layer (eval/table_on_text_pages/GATE.md).

For biology researchers: a page the classifier calls "pure text" is read
from the PDF's own text. If the layout model sees a table there, the table
is now cut out and read from its crop, as on a model-read page, and its
grid replaces the table's loose text-layer lines. These tests pin that,
and that a page WITHOUT a table comes out exactly as before.

The layout model, the table step and the crop read are replaced by fakes;
the routing, the metadata and the grid placement are the real code.
"""
from __future__ import annotations

import logging

from src.processing.layout.base import Detection
from src.processing.strategies.research_article import body_pipeline as bp_module
from src.processing.strategies.research_article.tables import TableAsset
from tests.fakes import FakePage

LOG = logging.getLogger("test_tables_on_text_pages")

PROSE = "Cells were grown at 37 degrees in complete medium."
TABLE_LINES = "Strain Growth rate\nWT 0.42\ndelta-abc 0.17"
PAGE_TEXT = f"{PROSE}\n{TABLE_LINES}\nThe mutant grew more slowly."
GRID = ("<table><tr><td>Strain</td><td>Growth rate</td></tr>"
        "<tr><td>WT</td><td>0.42</td></tr><tr><td>delta-abc</td><td>0.17</td></tr></table>")


class _Detector:
    """A CPU layout model that labels equations; counts its looks."""

    supports_formulas = True
    supports_figures = True
    name = "fake-onnx"

    def __init__(self, labels):
        self.labels = labels
        self.calls = 0

    def detect(self, image, page=None):
        self.calls += 1
        return [Detection(label, (10, 10, 200, 100), 0.9) for label in self.labels]


class _Cache:
    pdf_path = "paper.pdf"

    def __init__(self, page):
        self._page = page
        self.images = 0

    def page(self, idx):
        return self._page

    def extraction_image(self, idx, dpi):
        self.images += 1
        return object()


def _pipeline(tmp_path, detector):
    return bp_module.BodyPipeline(
        extraction_provider=None, extraction_model="m", layout_detector=detector,
        resident_models=["m"], page_classifier=None, router=None,
        extraction_dpi=150, coverage_threshold=0.9, table_crop_prompt="read",
        caption_read_prompt=None, figures_base_dir=tmp_path, figures_path_root=tmp_path,
        logger=LOG, table_formula_prompt="latex")


def _table(grid=GRID):
    return TableAsset(table_id="p3_tab1", image_path="tables/p3_tab1.png",
                      caption="Table 1 Growth", page=3, bbox=(10, 10, 200, 100),
                      grid=grid, box_text=TABLE_LINES.replace("\n", " "))


def _fake_small_render(detector):
    """`small_render_detections` with the fake detector, scale 1."""
    return lambda page, det: (det.detect(None, page=page), 1.0)


def _read(tmp_path, monkeypatch, labels, tables=None):
    """Read one text-layer page; return (page record, detector, cache, table-step calls)."""
    detector = _Detector(labels)
    monkeypatch.setattr(bp_module, "small_render_detections", _fake_small_render(detector))
    calls = []

    def fake_tables(*args, **kwargs):
        calls.append(kwargs)
        return list(tables or [])
    monkeypatch.setattr(bp_module, "extract_page_tables", fake_tables)
    cache = _Cache(FakePage(text=PAGE_TEXT))
    pipeline = _pipeline(tmp_path, detector)
    record = pipeline._process_with_text_layer(cache.page(2), 2, {}, None, cache=cache)
    return record, detector, cache, calls


class TestTableOnTextPage:
    def test_the_grid_replaces_the_text_layer_lines(self, tmp_path, monkeypatch):
        record, _, _, calls = _read(tmp_path, monkeypatch, ["text", "table"], [_table()])
        assert GRID in record.content
        assert "WT 0.42" not in record.content              # the loose lines are gone
        assert PROSE in record.content and "The mutant grew more slowly." in record.content
        assert record.content.index(PROSE) < record.content.index(GRID)
        assert record.metadata["processing_method"] == "pymupdf"
        assert record.metadata["table_count"] == 1
        assert record.metadata["tables"][0]["grid"] == GRID
        assert record.metadata["table_placement"]
        assert calls[0]["recovered"] is None                # no repair path here

    def test_a_page_without_a_table_box_is_unchanged(self, tmp_path, monkeypatch):
        record, detector, cache, calls = _read(tmp_path, monkeypatch, ["text"])
        baseline, _, _, _ = _read(tmp_path, monkeypatch, [])
        assert record.content == baseline.content == PAGE_TEXT
        assert record.metadata == baseline.metadata
        assert not {"tables", "table_count", "table_placement"} & set(record.metadata)
        assert calls == [] and cache.images == 0            # no crop work at all
        assert detector.calls == 1

    def test_a_failed_crop_read_keeps_the_lines(self, tmp_path, monkeypatch):
        record, _, _, _ = _read(tmp_path, monkeypatch, ["table"], [_table(grid=None)])
        assert TABLE_LINES in record.content                # nothing replaced
        assert "[[TABLE p3_tab1" in record.content          # the table object is still linked
        assert record.metadata["tables"][0]["grid"] is None
        assert "table_placement" not in record.metadata

    def test_the_layout_model_looks_once_for_equations_and_tables(self, tmp_path, monkeypatch):
        seen = []
        real = bp_module.formula_boxes
        monkeypatch.setattr(bp_module, "formula_boxes",
                            lambda page, det, found=None: seen.append(found) or real(page, det, found))
        _, detector, _, _ = _read(tmp_path, monkeypatch, ["table"], [])
        assert len(seen) == 1 and seen[0] is not None       # the formula pass got the look
        assert detector.calls == 2                          # small render + extraction image

    def test_control_characters_in_the_box_words_do_not_hide_the_copy(self, tmp_path, monkeypatch):
        # Some PDFs store "<" or a minus as \x01 / \x07; the page text is
        # cleaned of them, so the box words must be too (development, 0e5f p4).
        raw = _table()
        raw.box_text = "Strain Growth rate WT \x010.42 delta-abc \x070.17"
        record, _, _, _ = _read(tmp_path, monkeypatch, ["table"], [raw])
        assert "WT 0.42" not in record.content and GRID in record.content
        assert record.metadata["table_placement"][0]["placed"] == "lines"

    def test_no_layout_model_means_no_table_step(self, tmp_path, monkeypatch):
        monkeypatch.setattr(bp_module, "extract_page_tables",
                            lambda *a, **k: (_ for _ in ()).throw(AssertionError("ran")))
        cache = _Cache(FakePage(text=PAGE_TEXT))
        record = _pipeline(tmp_path, None)._process_with_text_layer(
            cache.page(2), 2, {}, None, cache=cache)
        assert record.content == PAGE_TEXT
