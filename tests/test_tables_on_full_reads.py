"""
Table fix T-C: a table on a model-read page that had no layout pass
(eval/table_on_full_reads/GATE.md).

For biology researchers: a page the extraction model reads whole is shown
to the layout model only when words go missing, when it is a scan, or when
the classifier saw a picture on it. A table set as plain text is none of
these, so it never reached the table step. Now the CPU layout model takes
one look; when it sees a table, the table is cut out, read from its crop,
and its grid replaces the model's own copy of the table. These tests pin
that, and that every other page comes out exactly as before.

The full-page read, the coverage check, the figure step and the table step
are fakes; the routing, the metadata and the grid placement are real code.
"""
from __future__ import annotations

import logging

from src.processing.layout.base import Detection
from src.processing.strategies.research_article import body_pipeline as bp_module
from src.processing.strategies.research_article.tables import TableAsset
from src.processing.utils.content_drop_check import CoverageResult
from tests.fakes import FakePage

LOG = logging.getLogger("test_tables_on_full_reads")

PROSE = "Cells were grown at 37 degrees in complete medium."
TABLE_LINES = "Strain Growth rate\nWT 0.42\ndelta-abc 0.17"
READ_TEXT = f"{PROSE}\n{TABLE_LINES}\nThe mutant grew more slowly."
GRID = ("<table><tr><td>Strain</td><td>Growth rate</td></tr>"
        "<tr><td>WT</td><td>0.42</td></tr><tr><td>delta-abc</td><td>0.17</td></tr></table>")


class _Detector:
    """A layout model that reports fixed labels; counts its looks."""

    supports_formulas = False
    supports_figures = True
    name = "fake-onnx"

    def __init__(self, labels, on_cpu=True):
        self.labels = labels
        self.calls = 0
        self.runs_on_cpu = on_cpu

    def detect(self, image, page=None):
        self.calls += 1
        return [Detection(label, (10, 10, 200, 100), 0.9) for label in self.labels]


class _Provider:
    """The extraction model: returns the same full-page read every time."""

    def process_page(self, image):
        return {"success": True, "content": READ_TEXT, "quality_score": 0.9}


class _Cache:
    pdf_path = "paper.pdf"

    def __init__(self, page):
        self._page = page

    def page(self, idx):
        return self._page

    def extraction_image(self, idx, dpi):
        return object()

    def body_style(self):
        return None


def _gate(dropped=False):
    return CoverageResult(coverage=0.5 if dropped else 0.98, ground_truth_words=20,
                          missing_words=10 if dropped else 0, checked=True, reason="test")


def _table(grid=GRID):
    return TableAsset(table_id="p3_tab1", image_path="tables/p3_tab1.png",
                      caption="Table 1 Growth", page=3, bbox=(10, 10, 200, 100),
                      grid=grid, box_text=TABLE_LINES.replace("\n", " "))


def _read(tmp_path, monkeypatch, labels, tables=None, on_cpu=True, dropped=False):
    """Read one model-read page; return (page record, detector, table-step and figure-step calls)."""
    detector = _Detector(labels, on_cpu=on_cpu)
    table_calls, figure_calls = [], []

    def fake_tables(page, image, detections, *args, **kwargs):
        table_calls.append(detections)
        return list(tables or []) if detections else []

    def fake_figures(page, image, detections, *args, **kwargs):
        figure_calls.append(detections)
        return []
    monkeypatch.setattr(bp_module, "extract_page_tables", fake_tables)
    monkeypatch.setattr(bp_module, "extract_page_figures", fake_figures)
    monkeypatch.setattr(bp_module, "check_page_for_content_drop",
                        lambda *a, **k: _gate(dropped))
    monkeypatch.setattr(bp_module.BodyPipeline, "_rescue_orphan_figures",
                        lambda self, cache, page, idx, image, det, figures: figures)
    monkeypatch.setattr(bp_module.BodyPipeline, "_repair_page",
                        lambda self, page, text, image, gate, det: (
                            text, {"processing_method": "glm_fullpage", "coverage": 0.98,
                                   "tables_recovered": 0}))
    pipeline = bp_module.BodyPipeline(
        extraction_provider=_Provider(), extraction_model="m", layout_detector=detector,
        resident_models=["m"], page_classifier=None, router=None,
        extraction_dpi=150, coverage_threshold=0.9, table_crop_prompt="read",
        caption_read_prompt=None, figures_base_dir=tmp_path, figures_path_root=tmp_path,
        logger=LOG)
    cache = _Cache(FakePage(text=READ_TEXT))
    record = pipeline.read_body_page(cache, 2)
    return record, detector, table_calls, figure_calls


class TestTableOnFullRead:
    def test_the_grid_replaces_the_reads_copy(self, tmp_path, monkeypatch):
        record, detector, table_calls, _ = _read(tmp_path, monkeypatch,
                                                 ["text", "table"], [_table()])
        assert detector.calls == 1
        assert GRID in record.content
        assert "WT 0.42" not in record.content              # the read's lines are gone
        assert PROSE in record.content and "The mutant grew more slowly." in record.content
        assert record.metadata["processing_method"] == "glm_fullpage"
        assert record.metadata["table_count"] == 1
        assert record.metadata["table_placement"]
        assert [d.label for d in table_calls[0]] == ["text", "table"]   # the whole list

    def test_figures_get_no_new_detections(self, tmp_path, monkeypatch):
        _, _, _, figure_calls = _read(tmp_path, monkeypatch, ["table", "figure"], [_table()])
        assert figure_calls == [None]

    def test_a_page_without_a_table_box_is_unchanged(self, tmp_path, monkeypatch):
        record, detector, table_calls, figure_calls = _read(tmp_path, monkeypatch, ["text"])
        baseline, _, _, _ = _read(tmp_path, monkeypatch, [], on_cpu=False)
        assert record.content == baseline.content == READ_TEXT
        assert record.metadata == baseline.metadata
        assert record.metadata["table_count"] == 0
        assert table_calls == [None] and figure_calls == [None]
        assert detector.calls == 1

    def test_a_gpu_detector_is_never_asked(self, tmp_path, monkeypatch):
        record, detector, table_calls, _ = _read(tmp_path, monkeypatch, ["table"],
                                                 [_table()], on_cpu=False)
        assert detector.calls == 0 and table_calls == [None]
        assert record.content == READ_TEXT

    def test_a_page_with_a_layout_pass_is_unchanged(self, tmp_path, monkeypatch):
        # A content drop already brings the layout pass: T-C adds no second look.
        record, detector, table_calls, figure_calls = _read(
            tmp_path, monkeypatch, ["table"], [_table()], dropped=True)
        assert detector.calls == 1
        assert table_calls[0] is figure_calls[0]            # the one shared pass, as before

    def test_a_failed_crop_read_keeps_the_lines(self, tmp_path, monkeypatch):
        record, _, _, _ = _read(tmp_path, monkeypatch, ["table"], [_table(grid=None)])
        assert TABLE_LINES in record.content
        assert "[[TABLE p3_tab1" in record.content
        assert "table_placement" not in record.metadata

    def test_control_characters_in_the_box_words_do_not_hide_the_copy(self, tmp_path,
                                                                      monkeypatch):
        raw = _table()
        raw.box_text = "Strain Growth rate WT \x010.42 delta-abc \x070.17"
        record, _, _, _ = _read(tmp_path, monkeypatch, ["table"], [raw])
        assert "WT 0.42" not in record.content and GRID in record.content
