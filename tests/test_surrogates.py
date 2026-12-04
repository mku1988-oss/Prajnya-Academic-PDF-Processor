"""
Stray UTF-16 surrogates (eval/surrogates/GATE.md, mark S1).

For biology researchers: a maths letter above U+FFFF (such as the italic
alpha U+1D6FC) is stored in UTF-16 as two halves. If the two halves reach
Prajnya as separate characters, the text cannot be saved as UTF-8 and the
whole paper failed to save (benchmark round 3, PMC12407556). These tests pin
that the halves are joined, a lone half is marked, ordinary text is not
touched, and a document holding them now saves.
"""
import json

from src.processing.utils.atomic_write import write_json_atomically
from src.processing.utils.text_normalization import (join_surrogates, normalize_harvested_text,
                                                     scrub_surrogates)

ALPHA = "\U0001d6fc"            # MATHEMATICAL ITALIC SMALL ALPHA
HIGH, LOW = "\ud835", "\udefc"  # its two UTF-16 halves


def test_a_pair_becomes_its_character():
    assert join_surrogates(f"angle {HIGH}{LOW} = 30") == f"angle {ALPHA} = 30"


def test_a_lone_half_becomes_the_unknown_sign():
    assert join_surrogates(f"x{HIGH}y") == "x�y"
    assert join_surrogates(f"x{LOW}y") == "x�y"
    assert join_surrogates(f"{LOW}{HIGH}") == "��"     # wrong order: not a pair


def test_ordinary_text_is_the_same_object():
    for text in ("plain words", f"a real {ALPHA} stays", "", "β-sheet 2 µm"):
        assert join_surrogates(text) is text


def test_the_harvested_text_normaliser_joins_them_first():
    assert normalize_harvested_text(f"the {HIGH}{LOW} phase cross\x02linking") == \
        f"the {ALPHA} phase crosslinking"


def test_scrub_reaches_keys_lists_and_nested_values():
    value = {f"k{HIGH}{LOW}": [f"{HIGH}", 1, None, {"caption": f"Fig. 1 {HIGH}{LOW}"}]}
    assert scrub_surrogates(value) == {f"k{ALPHA}": ["�", 1, None, {"caption": f"Fig. 1 {ALPHA}"}]}


def test_a_document_holding_halves_now_saves(tmp_path):
    path = tmp_path / "paper.v6.json"
    write_json_atomically(path, {"pages": [{"content": f"the {HIGH}{LOW} and {LOW} phases"}]})
    saved = json.loads(path.read_text(encoding="utf-8"))
    assert saved["pages"][0]["content"] == f"the {ALPHA} and � phases"
