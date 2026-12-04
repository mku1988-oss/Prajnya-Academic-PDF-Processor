"""
The missing-text repair (v6.12.0, `src/processing/utils/missing_text.py`;
gate `eval/text_loss/GATE.md`).

For biology researchers: when the reading model skips a block of prose (a
boxed panel, a table caption), the PDF's own words are put back into the
page text. These tests pin when that happens, and that nothing happens
otherwise: no block on a complete page, none for scattered reading mistakes,
none on a scan (only a flag), and never twice.
"""
from __future__ import annotations

import itertools
import logging
from types import SimpleNamespace

import jsonschema
import pytest

from src.processing.document_json import build_document_json
from src.processing.models import (ContentPage, DocumentProfile, DocumentType, ExtractedMetadata,
                                   ProcessingResult)
from src.processing.text_repair import apply_to_pages, missing_text_record
from src.processing.utils.missing_text import (SCORE_LIMIT, TEXT_LABELS, find_lost_blocks,
                                              restore_blocks)
from tests.test_text_repair import SCHEMA

#: Distinct letter-only words, so every word triple is unique.
VOCABULARY = ["".join(p) for p in itertools.product("bcdfg", "aeiou", "lmnrs")]
BOX = SimpleNamespace(x0=0, y0=0, x1=600, y1=800)


def pdf_words(words):
    """PDF words laid out inside the text box, in order."""
    return [SimpleNamespace(text=w, rect=SimpleNamespace(x0=10, y0=10 + i, x1=20, y1=12 + i))
            for i, w in enumerate(words)]


def paragraph(start, count):
    return VOCABULARY[start:start + count]


class TestFind:
    def test_a_skipped_block_is_found_and_given_as_printed(self):
        before, lost, after = paragraph(0, 30), paragraph(30, 40), paragraph(70, 30)
        text = " ".join(before) + ".\n\n" + " ".join(after) + "."
        blocks = find_lost_blocks(pdf_words(before + lost + after), [BOX], text)
        assert len(blocks) == 1 and blocks[0].score >= SCORE_LIMIT
        assert blocks[0].text == " ".join(lost)

    def test_a_complete_page_has_no_block(self):
        words = paragraph(0, 100)
        assert find_lost_blocks(pdf_words(words), [BOX], " ".join(words)) == []

    def test_scattered_reading_mistakes_cancel_out(self):
        words = paragraph(0, 120)
        read = [w if i % 12 else "zzz" for i, w in enumerate(words)]
        assert find_lost_blocks(pdf_words(words), [BOX], " ".join(read)) == []

    def test_words_outside_the_text_boxes_do_not_count(self):
        words = paragraph(0, 30) + paragraph(30, 40)
        outside = SimpleNamespace(x0=0, y0=0, x1=600, y1=39)      # holds the first 30 only
        assert find_lost_blocks(pdf_words(words), [outside], " ".join(words[:30])) == []

    def test_latex_greek_and_cut_codes_compare_as_letters(self):
        words = paragraph(0, 60)
        pdf = words[:20] + ["G훽훾"] * 1 + words[20:]
        read = " ".join(words[:20]) + r" $G\beta\gamma$ " + " ".join(words[20:])
        assert find_lost_blocks(pdf_words(pdf), [BOX], read, {"훽": "β", "훾": "γ"}) == []

    def test_a_line_end_hyphen_joins_the_word(self):
        lost = paragraph(30, 40)
        lost[5:7] = ["signifi\x02", "cantly"]
        text = " ".join(paragraph(0, 30))
        block = find_lost_blocks(pdf_words(paragraph(0, 30) + lost), [BOX], text)[0]
        assert "significantly" in block.text and "\x02" not in block.text


class TestUnseenRoundFixes:
    """eval/unseen_fixes/GATE.md, F2: the two wrong insertions of the unseen round."""

    def test_a_legend_held_by_a_stored_caption_is_not_lost(self):
        # PMC11032476 p5: a legend strip in a "text" box, already in the caption field.
        before, legend = paragraph(0, 30), paragraph(30, 40)
        text = " ".join(before)
        caption = "Fig. 2. " + " ".join(paragraph(20, 50)) + "."
        assert find_lost_blocks(pdf_words(before + legend), [BOX], text) != []
        assert find_lost_blocks(pdf_words(before + legend), [BOX], text,
                                captions=[caption, ""]) == []

    def test_preceding_words_that_recur_are_widened_until_found_once(self):
        # PMC11032476 p5: "according to the" occurs twice; the block must go
        # after the paragraph whose words end where it starts (F2c), not at the end.
        early, late, lost = paragraph(0, 30), paragraph(40, 30), paragraph(80, 40)
        recurring = ["according", "to", "the"]
        first = " ".join(early + recurring) + " here."
        second = " ".join(late + recurring) + "."
        text = first + "\n\n" + second + "\n\n" + "closing words of the page."
        pdf = pdf_words(late + recurring + lost)
        restored, records = restore_blocks(text, find_lost_blocks(pdf, [BOX], text))
        assert records[0]["where"] == "after the paragraph holding its preceding words"
        assert restored == (first + "\n\n" + second + "\n\n" + " ".join(lost) + "\n\n"
                            + "closing words of the page.")

    def test_footnote_boxes_do_not_count(self):
        # U2-4 p2: the page footer is labelled "footnote" by the detector.
        assert "footnote" not in TEXT_LABELS
        assert {"text", "abstract", "reference", "reference_content", "content"} == TEXT_LABELS


class TestRestore:
    def test_put_back_once_after_the_paragraph_before_it(self):
        before, lost, after = paragraph(0, 30), paragraph(30, 40), paragraph(70, 30)
        text = " ".join(before) + ".\n\n" + " ".join(after) + "."
        words = pdf_words(before + lost + after)
        restored, records = restore_blocks(text, find_lost_blocks(words, [BOX], text))
        assert restored == (" ".join(before) + ".\n\n" + " ".join(lost) + "\n\n"
                            + " ".join(after) + ".")
        assert records[0]["where"] == "after the paragraph holding its preceding words"
        assert find_lost_blocks(words, [BOX], restored) == []     # never put back twice


class TestRecord:
    def test_cut_codes_in_restored_text_are_repaired(self):
        block = {"score": 30, "words": 3, "where": "x", "text": "TGF-훽 signalling"}
        page = ContentPage(page_number=4, content="model text\n\nTGF-훽 signalling", metadata={
            "processing_method": "glm_fullpage",
            "missing_text": {"action": "restored", "blocks": [block]}})
        assert apply_to_pages([page], {"훽": "β"}) == 2
        assert page.content == "model text\n\nTGF-β signalling"
        assert page.metadata["missing_text"]["blocks"][0]["text"] == "TGF-β signalling"

    def test_document_record_lists_restored_and_flagged_and_follows_the_contract(self, tmp_path):
        profile = _profile(tmp_path, [
            ContentPage(page_number=2, content="a", metadata={"missing_text": {
                "action": "restored", "blocks": [{"score": 40, "words": 50, "where": "w", "text": "t"}]}}),
            ContentPage(page_number=7, content="b", metadata={"missing_text": {
                "action": "flagged", "blocks": [{"score": 30, "words": 20, "text": "u"}]}}),
            ContentPage(page_number=8, content="c", metadata={})])
        record = missing_text_record(profile, True)
        assert [b["page"] for b in record["restored"]] == [2]
        assert [b["page"] for b in record["flagged"]] == [7]
        assert missing_text_record(profile, False) == {"enabled": False}
        profile.processing_result.text_repairs = {"cut_codes": {"enabled": True},
                                                  "missing_text": record}
        jsonschema.validate(build_document_json(profile, 1.0), SCHEMA)


class TestPipeline:
    """`BodyPipeline._restore_missing_text`, without a model or a PDF."""

    def call(self, monkeypatch, scanned=False, enabled=True, detector=None, words=None):
        from src.processing.strategies.research_article import body_pipeline as bp
        monkeypatch.setattr(bp, "is_scanned_page", lambda page: scanned)
        monkeypatch.setattr(bp, "boxes_in_points", lambda *args: [BOX])
        pipeline = bp.BodyPipeline.__new__(bp.BodyPipeline)
        pipeline.restore_missing_text = enabled
        pipeline.layout_detector = detector or SimpleNamespace(runs_on_cpu=True, detect=lambda *a, **k: [])
        pipeline.logger = logging.getLogger("test")
        pipeline._cut_codes_for, pipeline._cut_codes = "paper.pdf", {}
        cache = SimpleNamespace(pdf_path="paper.pdf")
        before, lost = paragraph(0, 30), paragraph(30, 40)
        page = SimpleNamespace(words=lambda: words if words is not None else pdf_words(before + lost))
        image = SimpleNamespace(width=1000)
        return pipeline._restore_missing_text(cache, page, 1, image, " ".join(before), None), lost

    def test_born_digital_is_restored(self, monkeypatch):
        (text, record), lost = self.call(monkeypatch)
        assert text.endswith(" ".join(lost)) and record["action"] == "restored"

    def test_a_scan_is_only_flagged(self, monkeypatch):
        (text, record), _ = self.call(monkeypatch, scanned=True)
        assert text == " ".join(paragraph(0, 30)) and record["action"] == "flagged"

    def test_switched_off_changes_nothing(self, monkeypatch):
        (text, record), _ = self.call(monkeypatch, enabled=False)
        assert record is None and text == " ".join(paragraph(0, 30))

    def test_no_extra_gpu_detection(self, monkeypatch):
        gpu = SimpleNamespace(detect=lambda *a, **k: pytest.fail("a GPU detector was called"))
        (text, record), _ = self.call(monkeypatch, detector=gpu)
        assert record is None

    def test_a_stored_caption_holding_the_block_stops_it(self, monkeypatch):
        from src.processing.strategies.research_article import body_pipeline as bp
        monkeypatch.setattr(bp, "is_scanned_page", lambda page: False)
        monkeypatch.setattr(bp, "boxes_in_points", lambda *args: [BOX])
        pipeline = bp.BodyPipeline.__new__(bp.BodyPipeline)
        pipeline.restore_missing_text = True
        pipeline.layout_detector = SimpleNamespace(runs_on_cpu=True, detect=lambda *a, **k: [])
        pipeline.logger = logging.getLogger("test")
        pipeline._cut_codes_for, pipeline._cut_codes = "paper.pdf", {}
        before, lost = paragraph(0, 30), paragraph(30, 40)
        page = SimpleNamespace(words=lambda: pdf_words(before + lost))
        text, record = pipeline._restore_missing_text(
            SimpleNamespace(pdf_path="paper.pdf"), page, 1, SimpleNamespace(width=1000),
            " ".join(before), None, ["Fig. 1. " + " ".join(lost)])
        assert record is None and text == " ".join(before)

    def test_a_failure_keeps_the_text(self, monkeypatch):
        (text, record), _ = self.call(monkeypatch, words=[object()])
        assert record is None and text == " ".join(paragraph(0, 30))


# --- helpers (after the tests) ---------------------------------------------

def _profile(tmp_path, pages):
    pdf = tmp_path / "paper.pdf"
    pdf.write_bytes(b"%PDF-1.4")
    profile = DocumentProfile(pdf_path=pdf, page_count=8, file_size=8,
                              document_type=DocumentType.RESEARCH_ARTICLE)
    profile.processing_result = ProcessingResult(metadata=ExtractedMetadata(), pages=pages)
    return profile
