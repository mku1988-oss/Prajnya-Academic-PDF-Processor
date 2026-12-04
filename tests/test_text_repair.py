"""
The cut-code repair (v6.12.0, `src/processing/text_repair.py`; gate
`eval/wrong_chars/GATE.md`, rule 1).

For biology researchers: PDFium returns U+D6FD (a Korean syllable) for a beta
set in a maths font. These tests pin the three conditions under which it is
changed back, and that nothing else is ever changed: not real Korean, not
text a model wrote, not a reference entry's registry fields.
"""
from __future__ import annotations

import json
import logging
from contextlib import contextmanager
from pathlib import Path

import jsonschema
import pytest

from src.processing.document_json import build_document_json
from src.processing.models import (ContentPage, DocumentProfile, DocumentType, ExtractedMetadata,
                                   ProcessingResult)
from src.processing.pdf import get_backend
from src.processing.pdf.base import FontedChar
from src.processing.text_repair import (
    apply_to_pages, apply_to_references, changes_from_record, maths_letter,
    plan_cut_codes, repair_cut_codes)

REPO = Path(__file__).resolve().parent.parent
SCHEMA = json.loads((REPO / "contract" / "prajnya_document.schema.json").read_text(encoding="utf-8"))
BETA, GAMMA = "훽", "훾"         # cut codes of U+1D6FD and U+1D6FE
HANGUL = "가"                         # a real Korean syllable: 가
#: The one development paper with real cut codes (local only, not shipped).
CUT_CODE_PDF = REPO / "benchmark" / "corpus" / "cache" / "PMC10194004.1.pdf"


def maths(character=BETA, font="STIXMath-Italic", sha="f" * 64, named=True):
    return FontedChar(character=character, font=font, font_sha256=sha, glyph_named=named)


class TestPlan:
    def test_a_named_glyph_in_an_embedded_font_is_changed(self):
        plan = plan_cut_codes([(3, maths()), (6, maths())])
        assert plan.changes == {BETA: "β"}
        assert plan.records[0]["count"] == 2 and plan.records[0]["pages"] == [3, 6]
        assert plan.records[0]["evidence"] == "glyph u1D6FD in the embedded font"
        assert not plan.flags

    @pytest.mark.parametrize("use, reason", [
        (maths(named=False), "does not hold the glyph name"),
        (maths(sha=None, named=None), "not embedded"),
    ])
    def test_missing_evidence_flags_and_changes_nothing(self, use, reason):
        plan = plan_cut_codes([(1, use)])
        assert plan.changes == {}
        assert reason in plan.flags[0]["reason"]

    def test_a_font_that_draws_korean_is_never_changed(self):
        plan = plan_cut_codes([(1, maths()), (2, maths(character=HANGUL, named=None))])
        assert plan.changes == {}
        assert "Korean" in plan.flags[0]["reason"]

    def test_korean_in_another_font_does_not_block(self):
        plan = plan_cut_codes([(1, maths()), (2, maths(HANGUL, "Batang", "a" * 64, None))])
        assert plan.changes == {BETA: "β"}

    def test_one_failing_use_flags_every_use_of_that_code(self):
        plan = plan_cut_codes([(1, maths()), (2, maths(font="Other", sha="b" * 64, named=False))])
        assert plan.changes == {}
        assert plan.flags[0]["count"] == 2 and plan.flags[0]["fonts"] == ["Other", "STIXMath-Italic"]

    def test_codes_are_decided_one_by_one(self):
        plan = plan_cut_codes([(1, maths()), (1, maths(GAMMA, named=False))])
        assert plan.changes == {BETA: "β"} and plan.flags[0]["from"] == "U+D6FE"

    def test_only_assigned_mathematical_letters(self):
        assert maths_letter(BETA) == "β"
        assert maths_letter("푕") is None        # U+1D455 is unassigned (italic h is U+210E)
        assert maths_letter("ퟎ") is None        # U+1D7CE is a maths DIGIT, not a letter
        plan = plan_cut_codes([(1, maths("푕"))])
        assert plan.changes == {} and "not an assigned mathematical letter" in plan.flags[0]["reason"]


class TestApply:
    def test_text_layer_page_text_and_metadata(self):
        page = ContentPage(page_number=3, content=f"TGF-{BETA} and {HANGUL}", metadata={
            "processing_method": "pymupdf", "headings": [{"text": f"{BETA} cells"}]})
        assert apply_to_pages([page], {BETA: "β"}) == 2
        assert page.content == f"TGF-β and {HANGUL}"
        assert page.metadata["headings"][0]["text"] == "β cells"

    def test_model_page_only_captions_and_the_same_captions_in_its_text(self):
        caption = f"Figure 2. TGF-{BETA} signalling"
        page = ContentPage(page_number=2, content=f"model text {BETA}\n\n{caption}", metadata={
            "processing_method": "glm_fullpage", "figures": [{"caption": caption}]})
        assert apply_to_pages([page], {BETA: "β"}) == 2
        assert page.content == f"model text {BETA}\n\nFigure 2. TGF-β signalling"
        assert page.metadata["figures"][0]["caption"] == "Figure 2. TGF-β signalling"

    def test_headings_are_text_layer_on_every_page(self):
        page = ContentPage(page_number=9, content=f"model text {BETA}", metadata={
            "processing_method": "glm_fullpage", "headings": [{"text": f"G{BETA}{GAMMA}", "is_bold": False}]})
        assert apply_to_pages([page], {BETA: "β", GAMMA: "γ"}) == 2
        assert page.metadata["headings"] == [{"text": "Gβγ", "is_bold": False}]
        assert page.content == f"model text {BETA}"

    def test_a_title_page_read_from_the_text_layer_is_a_text_layer_page(self):
        page = ContentPage(page_number=1, content=f"G{BETA}$_{{q}}$", metadata={
            "processing_method": "two_shot_title_page", "shot1_source": "text_layer"})
        assert apply_to_pages([page], {BETA: "β"}) == 1 and page.content == "Gβ$_{q}$"
        image = ContentPage(page_number=1, content=f"G{BETA}", metadata={
            "processing_method": "two_shot_title_page", "shot1_source": "image"})
        assert apply_to_pages([image], {BETA: "β"}) == 0 and image.content == f"G{BETA}"

    def test_reference_entries_printed_text_only(self):
        data = {"references": [{"printed_text": f"1. TGF-{BETA}.", "title": f"Crossref {BETA}"}]}
        assert apply_to_references(data, {BETA: "β"}) == 1
        assert data["references"][0] == {"printed_text": "1. TGF-β.", "title": f"Crossref {BETA}"}

    def test_no_plan_changes_nothing(self):
        page = ContentPage(page_number=1, content=BETA, metadata={"processing_method": "pymupdf"})
        assert apply_to_pages([page], {}) == 0 and page.content == BETA


class TestDocument:
    def test_repair_record_and_left_over_title_text(self, tmp_path):
        profile = _profile(tmp_path)
        record = repair_cut_codes(profile, _opener([[maths()], [maths(), maths()]]))
        cut = record["cut_codes"]
        assert cut["enabled"] and cut["replaced"] == 1 and cut["flags"] == []
        assert cut["changes"][0]["from"] == "U+D6FD" and cut["changes"][0]["to"] == "β"
        assert cut["left"] == {"count": 1, "where": {"profile.page_1_text": 1}}
        assert profile.processing_result.pages[0].content == "TGF-β"
        assert profile.page_1_text == f"title {BETA}"

    def test_switched_off_changes_nothing(self, tmp_path):
        profile = _profile(tmp_path)
        assert repair_cut_codes(profile, _opener([[maths()]]), enabled=False) == {
            "cut_codes": {"enabled": False}}
        assert profile.processing_result.pages[0].content == f"TGF-{BETA}"

    def test_a_failed_scan_changes_nothing_and_says_so(self, tmp_path):
        def broken(_path):
            raise OSError("unreadable")
        profile = _profile(tmp_path)
        record = repair_cut_codes(profile, broken)
        assert record["cut_codes"]["error"] == "OSError: unreadable"
        assert profile.processing_result.pages[0].content == f"TGF-{BETA}"

    def test_the_runner_writes_the_document_when_the_backend_cannot_open(self, tmp_path):
        from src.processing import runner
        from src.processing.run_request import RunRequest
        profile = _profile(tmp_path)
        request = RunRequest(out_root=tmp_path / "out")
        runner._repair_text_layer(profile, request, object(), logging.getLogger("test"))
        assert "error" in profile.processing_result.text_repairs["cut_codes"]

    def test_recite_reads_the_changes_back(self, tmp_path):
        record = repair_cut_codes(_profile(tmp_path), _opener([[maths()]]))
        assert changes_from_record(record) == {BETA: "β"}
        assert changes_from_record(None) == {} and changes_from_record({"cut_codes": {"enabled": False}}) == {}

    def test_written_file_carries_the_record_and_follows_the_contract(self, tmp_path):
        profile = _profile(tmp_path)
        profile.processing_result.text_repairs = repair_cut_codes(profile, _opener([[maths()]]))
        payload = build_document_json(profile, 1.0)
        assert payload["document_info"]["text_repairs"]["cut_codes"]["replaced"] == 1
        assert "text_repairs" not in payload["profile"]["processing_result"]
        jsonschema.validate(payload, SCHEMA)

    def test_a_1_8_file_without_the_key_is_refused(self, tmp_path):
        payload = build_document_json(_profile(tmp_path), 1.0)
        jsonschema.validate(payload, SCHEMA)               # valid with the key (null here)
        del payload["document_info"]["text_repairs"]
        with pytest.raises(jsonschema.ValidationError):
            jsonschema.validate(payload, SCHEMA)


@pytest.mark.skipif(not CUT_CODE_PDF.is_file(), reason="PMC10194004 not in the local benchmark cache")
def test_the_real_paper_names_every_cut_code():
    """All 470 cut codes of PMC10194004 (438 on body pages, 32 on the title page)."""
    with get_backend().open(CUT_CODE_PDF) as document:
        uses = [(i + 1, used) for i in range(document.page_count)
                for used in document.page(i).hangul_range_characters()]
    plan = plan_cut_codes(uses)
    assert len(uses) == 470 and not plan.flags
    assert plan.changes == {"훼": "α", BETA: "β", GAMMA: "γ", "휇": "μ"}
    assert sum(1 for page, _ in uses if page > 1) == 438


# --- helpers (after the tests) ---------------------------------------------

def _profile(tmp_path):
    pdf = tmp_path / "paper.pdf"
    pdf.write_bytes(b"%PDF-1.4")
    profile = DocumentProfile(pdf_path=pdf, page_count=2, file_size=8, page_1_text=f"title {BETA}",
                              document_type=DocumentType.RESEARCH_ARTICLE)
    profile.processing_result = ProcessingResult(
        metadata=ExtractedMetadata(),
        pages=[ContentPage(page_number=2, content=f"TGF-{BETA}",
                           metadata={"processing_method": "pymupdf"})])
    return profile


def _opener(pages):
    """A `PdfBackend.open` stand-in: one list of FontedChar per page."""
    class Page:
        def __init__(self, used):
            self.used = used

        def hangul_range_characters(self):
            return self.used

    class Document:
        page_count = len(pages)

        def page(self, index):
            return Page(pages[index])

    @contextmanager
    def opener(_path):
        yield Document()
    return opener
