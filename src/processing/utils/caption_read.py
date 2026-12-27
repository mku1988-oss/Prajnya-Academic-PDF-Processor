"""
The reading model's own copy of a figure's or table's caption (contract 1.13).

For biology researchers: a record's `caption` comes from the PDF's text layer.
There a maths font can store "¼" for "=", lose a minus sign, or flatten T₁ to
"T1". The model that read the page often wrote the same legend cleanly
("$R^2 = 0.9916$"). That copy is put beside the caption as `caption_read`, with
the page it stands on. `caption` is never touched: the PDF's text cannot
misread a number and the model can (gate `eval/caption_maths/GATE.md`, step 2).

The model's legend is found through the `caption` spans the page-body code has
already tied to their records (`figure_ids` / `table_ids`). Prajnya's own
"[[FIGURE ...]]" lines repeat the stored caption and are other kinds of span, so
they never count. It is kept only when it says the same thing:
  - the same opening (the printed label included);
  - letters and digits at least 95% alike, LaTeX marks aside;
  - no digit the caption lacks: its digits stand in the caption in that order;
  - where the caption itself is undamaged, no Greek letter and no sign
    (< > = ± ≤ ≥ ~ %) it holds is missing, and the digits are the same up to where the model's legend stops (a caption
    may run on into a footer line). Greek the caption lacks is allowed: old
    PDFs store "m" for a printed "μ". This is what catches "$G_i$" for a printed "Gαi";
  - no damaged character of its own.
Derived on every write, so a file written again never keeps an old answer.
"""

from __future__ import annotations

import difflib
import html
import re
import unicodedata
from typing import Any, Dict, List, Mapping, Sequence, Tuple

from ..text_repair import _is_text_layer_page

FIELD, PAGE_FIELD = "caption_read", "caption_read_page"
#: Letters and digits of the two captions that must be alike.
MIN_ALIKE = 0.95
#: Letters and digits compared at the start ("fig3zonalana").
OPENING = 12
#: Maths-font letters, "no character", control codes and private codes.
_DAMAGED = re.compile("[\u00bc\u00bd\u00be\u00f0\u00de\u00fe\ufffd\x00-\x08\x0e-\x1f\ue000-\uf8ff]")
#: LaTeX and HTML around the words: commands that only set the type, others, marks.
_COMMAND = re.compile(r"\\[A-Za-z]+|</?[a-z]+>")
_TAG = re.compile(r"</?[a-z]+>")
#: The Greek letters and signs LaTeX names, and look-alikes counted as one.
_NAMED = dict(zip(
    "alpha beta gamma delta epsilon zeta eta theta iota kappa lambda mu nu xi pi rho sigma tau "
    "upsilon phi chi psi omega Gamma Delta Theta Lambda Xi Pi Sigma Upsilon Phi Psi Omega "
    "varepsilon vartheta varphi varrho varsigma varpi".split(),
    "αβγδεζηθικλμνξπρστυφχψωΓΔΘΛΞΠΣΥΦΨΩεθφρςπ", strict=True))
_NAMED.update({"pm": "±", "leq": "≤", "le": "≤", "geq": "≥", "ge": "≥", "sim": "~", "lt": "<", "gt": ">"})
_SIGNS = "<>=±≤≥~%"
_NAME = re.compile(r"\\(" + "|".join(sorted(_NAMED, key=len, reverse=True)) + r")(?![A-Za-z])")
_LOOK_ALIKES = str.maketrans({"\u2206": "Δ", "\u223c": "~"})   # increment, tilde operator
#: Prajnya's own marks, which must never be taken for the model's words.
_OWN_MARK = re.compile(r"\[\[(?:FIGURE|TABLE) |<!--")


def add_read_captions(pages: Sequence[Dict[str, Any]]) -> None:
    """
    Set `caption_read` / `caption_read_page` on the figure and table records.

    `pages` are the writer's own copies with `metadata.outside_body` filled in
    (`page_body.pages_with_body`); the records are copied before a change,
    because they are shared with the stored profile.
    """
    legends = _model_legends(pages)
    for page in pages:
        metadata = page.get("metadata")
        if not isinstance(metadata, dict):
            continue
        for key, id_name in (("figures", "figure_id"), ("tables", "table_id")):
            records = metadata.get(key)
            if isinstance(records, list):
                metadata[key] = [_with_read_caption(record, legends.get(record.get(id_name)))
                                 if isinstance(record, Mapping) else record
                                 for record in records]


def says_the_same(caption: str, read: str) -> bool:
    """Whether the model's legend is this caption, written its own way."""
    if _DAMAGED.search(read) or _OWN_MARK.search(read):
        return False
    printed, seen = _letters(caption), _letters(_COMMAND.sub("", read))
    if not seen or printed[:OPENING] != seen[:OPENING]:
        return False
    if not _in_order(_digits(seen), _digits(printed)):
        return False
    if not _DAMAGED.search(caption) and not (
            _digits(printed).startswith(_digits(seen))
            and _in_order(_symbols(caption), _symbols(read))):
        return False
    return printed == seen or difflib.SequenceMatcher(
        None, printed, seen, autojunk=False).ratio() >= MIN_ALIKE


# --- helpers (after the main functions) ------------------------------------

def _model_legends(pages: Sequence[Mapping[str, Any]]) -> Dict[str, Tuple[int, str]]:
    """{record id: (page number, legend)} from the pages a model read; the
    pieces of a legend that runs on to the next page are joined."""
    found: Dict[str, List[tuple]] = {}
    for page in pages:
        metadata = page.get("metadata") or {}
        if _is_text_layer_page(metadata):
            continue
        for span in metadata.get("outside_body") or []:
            text = " ".join(page["content"][span["start"]:span["end"]].split())
            # Only `caption` spans carry record ids; a "[[FIGURE ...]]" line has none.
            for record_id in (span.get("figure_ids") or []) + (span.get("table_ids") or []):
                found.setdefault(record_id, []).append((page["page_number"], text))
    return {record_id: (pieces[0][0], " ".join(text for _, text in pieces))
            for record_id, pieces in found.items()}


def _with_read_caption(record: Mapping[str, Any], legend) -> Dict[str, Any]:
    """A copy of the record with the model's caption, or without an old one."""
    copy = {key: value for key, value in record.items() if key not in (FIELD, PAGE_FIELD)}
    caption = copy.get("caption")
    if legend and isinstance(caption, str) and says_the_same(caption, legend[1]):
        copy[FIELD], copy[PAGE_FIELD] = legend[1], legend[0]
    return copy


def _letters(text: str) -> str:
    """Plain letters and digits, lower case: "$T_1$", "T₁" and "T1" are the same.
    A damaged "¼" goes first: normalised, it would count as the digits 1 and 4."""
    text = unicodedata.normalize("NFKC", _DAMAGED.sub("", text)).lower()
    return "".join(c for c in text if c.isascii() and c.isalnum())


def _symbols(text: str) -> str:
    """The Greek letters and signs of a caption in order, LaTeX names included."""
    text = _NAME.sub(lambda m: _NAMED[m[1]], _TAG.sub("", html.unescape(text)))
    text = unicodedata.normalize("NFKC", text.translate(_LOOK_ALIKES))
    return "".join(c for c in text if "\u0370" <= c <= "\u03ff" or c in _SIGNS)


def _digits(letters: str) -> str:
    return "".join(c for c in letters if c.isdigit())


def _in_order(wanted: str, text: str) -> bool:
    """Every character of `wanted` stands in `text`, in the same order."""
    rest = iter(text)
    return all(character in rest for character in wanted)
