"""
Greek letters a Symbol font stores under private codes (v6.14.0, fix T-CM).

For biology researchers: some journals set Greek letters in a font named
"SymbolGreek" that gives no real character for them, only a private code:
the PDF says U+F06D where the page shows "μ". The code is the letter's place in
Adobe's Symbol font plus F000, so F06D is always μ and F061 always α: a fixed
table, not a guess (gate `eval/caption_maths/GATE.md`, step 1).

A code is changed only when EVERY use of it in the PDF is drawn by a font
whose name begins with "Symbol". Any other private code is listed and left as
it was: private codes mean whatever the font's maker wanted.

It runs at the same moment as the cut-code repair (`text_repair.py`), changes the
same places (text-layer pages, captions, headings, printed references; never
the model's own text) and is switched by the same setting, `text_repair.cut_codes`.
Recorded in `document_info.text_repairs.symbol_codes` (contract 1.13).
"""

from __future__ import annotations

import logging
from collections import defaultdict
from pathlib import Path
from typing import Any, Callable, Dict, List, Optional

from .text_repair import CutCodePlan, apply_to_pages, apply_to_references

LOG = logging.getLogger(__name__)

#: A private code is the letter's place in the Symbol font plus this.
SYMBOL_BASE = 0xF000
#: The start of the font names whose private codes follow Adobe's table.
SYMBOL_FONT = "symbol"
#: Adobe's Symbol font, places A-Z and a-z (Unicode's published symbol.txt).
_KEYS = "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz"
_GREEK = "ΑΒΧΔΕΦΓΗΙϑΚΛΜΝΟΠΘΡΣΤΥςΩΞΨΖαβχδεφγηιϕκλμνοπθρστυϖωξψζ"
SYMBOL_LETTERS: Dict[str, str] = {chr(SYMBOL_BASE + ord(key)): letter
                                  for key, letter in zip(_KEYS, _GREEK, strict=True)}


def repair_symbol_codes(profile, document_opener: Callable[[Path], Any], enabled: bool = True,
                        logger: Optional[logging.Logger] = None) -> Optional[Dict[str, Any]]:
    """
    Write the Greek letter for each Symbol-font code of one processed document.

    Args:
        profile: the processed `DocumentProfile`; changed in place.
        document_opener: opens the PDF (a `PdfBackend.open`).
        enabled: the config switch (shared with the cut-code repair).
        logger: optional logger.

    Returns:
        The `text_repairs.symbol_codes` record; None when there is no result.
        A failure is logged and recorded, and nothing is changed.
    """
    log = logger or LOG
    result = profile.processing_result
    if result is None:
        return None
    if not enabled:
        return {"enabled": False}
    try:
        plan = plan_symbol_codes(_scan(profile.pdf_path, document_opener))
        replaced = apply_to_pages(result.pages, plan.changes)
        replaced += apply_to_references(result.citation_references, plan.changes)
    except Exception as error:
        log.error("Symbol-font repair failed (%s); the text is left as read.", error)
        return {"enabled": True, "error": f"{type(error).__name__}: {error}"}
    if plan.changes:
        log.info("Symbol-font letters: %d replaced (%s)", replaced,
                 ", ".join(f"U+{ord(c):04X}->{letter}" for c, letter in plan.changes.items()))
    return {"enabled": True, "changes": plan.records, "flags": plan.flags, "replaced": replaced}


def plan_symbol_codes(uses: List[tuple]) -> CutCodePlan:
    """Decide each private code from the fonts that draw it: [(page number, FontedChar)]."""
    by_code: Dict[str, list] = defaultdict(list)
    for page, used in uses:
        by_code[used.character].append((page, used))
    plan = CutCodePlan()
    for code, found in sorted(by_code.items()):
        fonts = sorted({used.font for _, used in found})
        summary = {"from": f"U+{ord(code):04X}", "fonts": fonts, "count": len(found),
                   "pages": sorted({page for page, _ in found})}
        letter = SYMBOL_LETTERS.get(code)
        if not all(font.lower().startswith(SYMBOL_FONT) for font in fonts):
            plan.flags.append({**summary, "reason": "a font not named Symbol draws this private code"})
        elif letter is None:
            plan.flags.append({**summary, "reason": "not a letter of the Symbol font"})
        else:
            plan.changes[code] = letter
            plan.records.append({**summary, "to": letter,
                                 "evidence": f"place {ord(code) - SYMBOL_BASE:02X} of the Symbol font"})
    return plan


# --- helpers (after the main functions) ------------------------------------

def _scan(pdf_path: Path, document_opener: Callable[[Path], Any]) -> List[tuple]:
    """Every private-use character in the PDF: [(page number, FontedChar)]."""
    uses = []
    with document_opener(pdf_path) as document:
        for index in range(document.page_count):
            reader = getattr(document.page(index), "private_use_characters", None)
            if reader is not None:
                uses.extend((index + 1, used) for used in reader())
    return uses
