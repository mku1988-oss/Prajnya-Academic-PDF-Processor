"""
Captions garbled by maths fonts (fix T-CM, contract 1.13, gate
`eval/caption_maths/GATE.md`): Symbol-font letters and `caption_read`.

For biology researchers: a wrong letter or number in a caption is worse than a
missing one, so most of these tests are about when NOT to act.
"""
from __future__ import annotations

import copy
import json
from contextlib import contextmanager
from pathlib import Path

import jsonschema
import pytest

from src.processing.document_json import build_document_json
from src.processing.models import (ContentPage, DocumentProfile, DocumentType, ExtractedMetadata,
                                   ProcessingResult)
from src.processing.pdf.base import FontedChar
from src.processing.symbol_codes import SYMBOL_LETTERS, plan_symbol_codes, repair_symbol_codes
from src.processing.text_repair import changes_from_record
from src.processing.utils.caption_read import says_the_same
from src.processing.utils.page_body import pages_with_body

REPO = Path(__file__).resolve().parent.parent
SCHEMA = json.loads((REPO / "contract" / "prajnya_document.schema.json").read_text(encoding="utf-8"))
MU, TAU, SIGN = "\uf06d", "\uf074", "\uf0b1"           # private codes: μ, τ, ±
LONG = (" of the bovine tendon at its native hydration level, measured in one session. Solid circles stand for the "
        "data points and the line is a fit; error bars show the spread between animals, and the inset shows the same "
        "data on a logarithmic scale for the whole range of hydration that was covered in the experiment.")


def drawn(character=MU, font="SymbolGreek"):
    return FontedChar(character=character, font=font, font_sha256=None, glyph_named=None)


class TestSymbolCodes:
    def test_the_table_is_adobes(self):
        assert len(SYMBOL_LETTERS) == 52
        expected = {"\uf061": "α", "\uf062": "β", "\uf063": "χ", "\uf064": "δ", "\uf067": "γ", "\uf06c": "λ",
                    MU: "μ", TAU: "τ", "\uf077": "ω", "\uf079": "ψ", "\uf044": "Δ", "\uf047": "Γ", "\uf057": "Ω"}
        assert {code: SYMBOL_LETTERS[code] for code in expected} == expected

    def test_a_symbol_font_letter_is_changed(self):
        plan = plan_symbol_codes([(3, drawn()), (6, drawn(font="SymbolGreek-Italic"))])
        assert plan.changes == {MU: "μ"} and not plan.flags
        assert plan.records[0]["pages"] == [3, 6] and plan.records[0]["to"] == "μ"

    def test_one_use_in_another_font_leaves_every_use(self):
        plan = plan_symbol_codes([(3, drawn()), (4, drawn(font="Wingdings"))])
        assert plan.changes == {} and "not named Symbol" in plan.flags[0]["reason"]

    def test_a_code_that_is_no_letter_is_only_listed(self):
        plan = plan_symbol_codes([(1, drawn(SIGN))])
        assert plan.changes == {} and "not a letter" in plan.flags[0]["reason"]

    def test_captions_change_and_the_models_words_do_not(self, tmp_path):
        profile = _profile(tmp_path, f"Seen at 5 {MU}m.", _figure(f"Fig. 1. Bar, 10 {MU}m."))
        record = repair_symbol_codes(profile, _opener([[drawn()]]))
        page = profile.processing_result.pages[0]
        assert page.metadata["figures"][0]["caption"] == "Fig. 1. Bar, 10 μm."
        assert page.content == f"Seen at 5 {MU}m." and record["replaced"] == 1

    def test_a_failure_changes_nothing_and_is_recorded(self, tmp_path):
        profile = _profile(tmp_path, "text", _figure(f"Fig. 1. Bar, 10 {MU}m."))
        record = repair_symbol_codes(profile, None)
        assert "error" in record
        assert MU in profile.processing_result.pages[0].metadata["figures"][0]["caption"]

    def test_switched_off(self, tmp_path):
        assert repair_symbol_codes(_profile(tmp_path, "", _figure("")), None, enabled=False) == {"enabled": False}

    def test_a_re_read_reference_list_gets_both_repairs(self):
        record = {"cut_codes": {"changes": [{"from": "U+D6FD", "to": "β"}]},
                  "symbol_codes": {"changes": [{"from": "U+F06D", "to": "μ"}]}}
        assert changes_from_record(record) == {"\ud6fd": "β", MU: "μ"}

    def test_the_runner_records_it_and_the_file_follows_the_contract(self, tmp_path):
        import logging
        from src.processing import runner
        from src.processing.run_request import RunRequest

        class Backend:
            open = staticmethod(_opener([[drawn()]]))
        profile = _profile(tmp_path, "text", _figure(f"Fig. 1. Bar, 10 {MU}m."))
        runner._repair_text_layer(profile, RunRequest(out_root=tmp_path), Backend, logging.getLogger("t"))
        payload = build_document_json(profile, 1.0)
        assert payload["document_info"]["text_repairs"]["symbol_codes"]["replaced"] == 1
        jsonschema.validate(payload, SCHEMA)


class TestSaysTheSame:
    @pytest.mark.parametrize("caption, read", [
        ("Fig. 3. A fit (R2 ¼ 0.9916) for n ¼ 74" + LONG, "Fig. 3. A fit ($R^2 = 0.9916$) for $n = 74$" + LONG),
        ("Figure 2. Uptake of O2" + LONG, "**Figure 2.** Uptake of O₂" + LONG),
        ("Fig. 4. Scale bars, 20 mm" + LONG, "Fig. 4. Scale bars, 20 $\\mu$m" + LONG),          # PDF stores m for μ
        ("Fig. 1. The σ of 5 ± 2" + LONG, "Fig. 1. The $\\sigma$ of $5 \\pm 2$" + LONG),
        ("Fig. 1. Widths" + LONG + " Lee, Sci. 8, 2022", "Fig. 1. Widths" + LONG),   # a footer
    ])
    def test_the_same_caption(self, caption, read):
        assert says_the_same(caption, read)

    @pytest.mark.parametrize("why, caption, read", [
        ("another figure", "Fig. 3. The rate" + LONG, "Fig. 4. The rate" + LONG),
        ("a table, not a figure", "Table 3. The rate" + LONG, "Fig. 3. The rate" + LONG),
        ("an extra digit", "Fig. 3. The rate of 5" + LONG, "Fig. 3. The rate of 57" + LONG),
        ("an extra small digit", "Fig. 3. Uptake of O" + LONG, "Fig. 3. Uptake of O₂" + LONG),
        ("a lost digit", "Fig. 3. The rate of 57" + LONG + " n 3", "Fig. 3. The rate of 5" + LONG + " n 3"),
        ("a lost Greek letter", "Fig. 3. The Gαi pose" + LONG, "Fig. 3. The $G_i$ pose" + LONG),
        ("a lost sign", "Fig. 3. With n > 3" + LONG, "Fig. 3. With n 3" + LONG),
        ("other words", "Fig. 3. The rate" + LONG, "Fig. 3. The rate of growth in young rats fed on maize and kept in the dark for some weeks."),
        ("a damaged reading", "Fig. 3. The rate" + LONG, "Fig. 3. The rate \ufffd" + LONG),
        ("Prajnya's own line", "Fig. 3. The rate" + LONG, "Fig. 3. The rate" + LONG + " <!-- figure crop -->"),
    ])
    def test_not_the_same(self, why, caption, read):
        assert not says_the_same(caption, read), why


    def test_a_garbled_quarter_adds_no_digits(self):
        """Normalised, "¼" becomes "1/4": a model's false 14 must not hide behind it."""
        assert not says_the_same("Fig. 3. The rate n ¼ x" + LONG, "Fig. 3. The rate $n = 14x$" + LONG)


class TestOnThePages:
    CAPTION = "Fig. 1. A fit (R2 ¼ 0.99)" + LONG
    READ = "Fig. 1. A fit ($R^2 = 0.99$)" + LONG

    def _pages(self, content, method="glm_fullpage", caption=None):
        return [{"page_number": 2, "content": content, "metadata": {
            "processing_method": method, **_figure(caption or self.CAPTION)}}]

    def test_the_record_gets_the_models_caption_and_its_page(self):
        pages = self._pages("Running text.\n\n" + self.READ + "\n\nMore text.")
        kept = copy.deepcopy(pages)
        figure = pages_with_body(pages)[0]["metadata"]["figures"][0]
        assert (figure["caption_read"], figure["caption_read_page"]) == (self.READ, 2)
        assert figure["caption"] == self.CAPTION
        assert pages == kept                            # the stored profile is not touched

    def test_prajnyas_own_line_never_counts(self):
        line = f"[[FIGURE p2_fig1 | {self.CAPTION} | figures/x.png]]"
        figure = pages_with_body(self._pages("Running text.\n\n" + line))[0]["metadata"]["figures"][0]
        assert "caption_read" not in figure

    def test_a_text_layer_page_gives_no_second_caption(self):
        text = "Fig. 1. A fit" + LONG
        figure = pages_with_body(self._pages("Text.\n" + text, "pymupdf", text))[0]["metadata"]["figures"][0]
        assert "caption_read" not in figure

    def test_an_old_answer_is_removed_when_written_again(self):
        pages = self._pages("Running text only.")
        pages[0]["metadata"]["figures"][0].update(caption_read="Fig. 9. Old", caption_read_page=7)
        figure = pages_with_body(pages)[0]["metadata"]["figures"][0]
        assert "caption_read" not in figure and "caption_read_page" not in figure


# --- helpers (after the tests) ---------------------------------------------

def _figure(caption):
    return {"figures": [{"figure_id": "p2_fig1", "page": 2, "bbox": [0, 0, 10, 10], "caption": caption,
                         "image_path": "figures/x.png", "printed_label": "Fig. 1", "label_key": "figure 1",
                         "panel_group_size": 1}], "figure_count": 1}


def _profile(tmp_path, content, figure):
    pdf = tmp_path / "paper.pdf"
    pdf.write_bytes(b"%PDF-1.4")
    profile = DocumentProfile(pdf_path=pdf, page_count=1, file_size=8, page_1_text="title",
                              document_type=DocumentType.RESEARCH_ARTICLE)
    profile.processing_result = ProcessingResult(metadata=ExtractedMetadata(), pages=[
        ContentPage(page_number=2, content=content, metadata={"processing_method": "glm_fullpage", **figure})])
    return profile


def _opener(pages):
    class Page:
        def __init__(self, used):
            self.used = used

        def private_use_characters(self):
            return self.used

    class Document:
        page_count = len(pages)

        def page(self, index):
            return Page(pages[index])

    @contextmanager
    def opener(_path):
        yield Document()
    return opener
