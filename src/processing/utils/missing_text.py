"""
Missing text: a block of prose the model skipped, put back from the PDF (v6.12.0).

For biology researchers: on a page the extraction model reads, it sometimes
skips a whole block (a boxed panel, a table caption). The PDF's own text layer
still has it. This module finds such a block and, on born-digital pages, puts
the PDF's words back into the page text. Gate: `eval/text_loss/GATE.md`.

How a lost block is found (check "A5"):
1. Take the PDF's words inside the layout detector's TEXT boxes (body text,
   abstract, references, footnotes), in the PDF's own order.
2. Turn both sides into plain lower-case words (2+ letters; line-end hyphens
   rejoined; markup removed; LaTeX Greek such as `\\beta` turned into β; the
   PDF's cut maths codes turned into their letters).
3. Walk the PDF's word TRIPLES: +1 when the page text lacks the triple, -1
   when it has it. A scattered reading mistake cancels out; a lost block adds
   up. A stretch scoring 25 or more is a lost block.

A scan's text layer is an OCR layer (often garbled), so a scan is only
FLAGGED, never changed. Nothing here calls a model.
"""
from __future__ import annotations

import re
from bisect import bisect_right
from dataclasses import dataclass
from typing import Any, Dict, List, Optional, Sequence, Tuple

from .content_drop_check import HYPHEN_BREAK_PATTERN

#: A stretch of missing word triples this long is a lost block (A4's number, not tuned).
SCORE_LIMIT = 25
#: The detector labels whose words count (the gate's text-type boxes).
#: "footnote" is NOT one: the detector gives that label to a page's footer
#: (editors, copyright, "Cite this article as"), which the unseen round saw
#: put into the page text (eval/unseen_fixes/GATE.md, F2b).
TEXT_LABELS = frozenset({"text", "abstract", "reference", "reference_content", "content"})
PARAGRAPH_BREAK = "\n\n"
#: How far the words next to a block are widened until found exactly once
#: (three first; eval/unseen_fixes/GATE.md, Amendment 1, F2c).
ANCHOR_MIN, ANCHOR_MAX = 3, 8
#: How PDFium marks a hyphen at a line break (\x02), and the soft hyphen.
LINE_END_HYPHENS = ("\x02", "\xad")
WORD = re.compile(r"[^\W\d_]{2,}")
MARKUP = re.compile(r"<[^>]{1,40}>|\\[A-Za-z]+")
_GREEK_NAMES = ("alpha beta gamma delta epsilon zeta eta theta iota kappa lambda mu nu xi "
                "omicron pi rho varsigma sigma tau upsilon phi chi psi omega").split()
GREEK = {name: chr(0x3B1 + index) for index, name in enumerate(_GREEK_NAMES)}
GREEK.update({name.capitalize(): letter.upper() for name, letter in list(GREEK.items())})
GREEK.update({"varepsilon": "ε", "vartheta": "θ", "varphi": "φ", "varrho": "ρ", "varpi": "π"})
LATEX_GREEK = re.compile(r"\\(" + "|".join(sorted(GREEK, key=len, reverse=True))
                         + r")(?![A-Za-z])")


@dataclass
class LostBlock:
    """One stretch of PDF words the page text lacks."""
    score: int
    text: str            # the PDF's own words, as printed, to put back
    words: int           # how many PDF words that is
    after: Optional[Tuple[str, ...]]   # up to 8 held words just before it
    before: Optional[Tuple[str, ...]]  # up to 8 held words just after it


def find_lost_blocks(pdf_words: Sequence[Any], text_boxes: Sequence[Any], page_text: str,
                     cut_codes: Optional[Dict[str, str]] = None,
                     captions: Sequence[str] = ()) -> List[LostBlock]:
    """
    The page's worst lost block, if it scores SCORE_LIMIT or more (else []).

    Args:
        pdf_words: the page's words (`.text`, `.rect` with x0, y0, x1, y1 in
            points), in the PDF's order.
        text_boxes: the detector's text-type boxes, in points.
        page_text: the page text as it will be stored.
        cut_codes: the paper's cut-code changes ({"훽": "β"}), compared as letters.
        captions: the page's stored figure and table captions. Words they
            hold are not lost: a legend can sit in a "text" box, and putting
            it back would copy the caption into the page text (F2a).
    """
    raw = [w.text for w in pdf_words if _inside_any(w.rect, text_boxes)]
    seq, owner = _words_with_owner(raw, cut_codes or {})
    held = set(_triples(_plain_words(page_text)))
    for caption in captions:
        held.update(_triples(_plain_words(caption or "")))
    score, first, last = _worst_stretch(_triples(seq), held)
    if score < SCORE_LIMIT:
        return []
    return [_lost_block(raw, seq, owner, score, first, last)]


def restore_blocks(page_text: str, blocks: List[LostBlock]) -> Tuple[str, List[Dict[str, Any]]]:
    """
    The page text with each lost block put back as its own paragraph.

    It goes after the paragraph holding the words just before it (or before
    the paragraph holding the words just after it; at the end if neither is
    found once). Returns the new text and one record per block.
    """
    records = []
    for block in blocks:
        position, where, chunk = _insert_position(page_text, block)
        page_text = page_text[:position] + chunk + page_text[position:]
        records.append({"score": block.score, "words": block.words, "where": where,
                        "text": block.text})
    return page_text, records


def flag_record(blocks: List[LostBlock]) -> List[Dict[str, Any]]:
    """A scan's lost blocks, recorded and not put back."""
    return [{"score": b.score, "words": b.words, "text": b.text.strip()} for b in blocks]


# --- helpers (after the main functions) ------------------------------------

def _inside_any(rect, boxes) -> bool:
    x, y = (rect.x0 + rect.x1) / 2, (rect.y0 + rect.y1) / 2
    return any(b.x0 <= x <= b.x1 and b.y0 <= y <= b.y1 for b in boxes)


def _plain_words(text: str) -> List[str]:
    """Lower-case words of 2+ letters, LaTeX Greek as letters, markup removed."""
    text = LATEX_GREEK.sub(lambda m: GREEK[m.group(1)], text)
    return [w.lower() for w in WORD.findall(MARKUP.sub(" ", HYPHEN_BREAK_PATTERN.sub("", text)))]


def _words_with_owner(raw: List[str], cut_codes: Dict[str, str]) -> Tuple[List[str], List[int]]:
    """The plain words of the joined PDF words, each with the PDF word it starts in."""
    joined = " ".join(raw)
    starts, position = [], 0
    for word in raw:
        starts.append(position)
        position += len(word) + 1
    kept, origin = [], []          # the text after removals, and where each char came from
    removals = [m.span() for m in HYPHEN_BREAK_PATTERN.finditer(joined)]
    cursor = 0
    for begin, end in removals + [(len(joined), len(joined))]:
        kept.extend(joined[cursor:begin])
        origin.extend(range(cursor, begin))
        cursor = end
    text = "".join(cut_codes.get(c, c) for c in kept)
    text = MARKUP.sub(lambda m: " " * len(m.group(0)), text)
    seq, owner = [], []
    for match in WORD.finditer(text):
        seq.append(match.group(0).lower())
        owner.append(bisect_right(starts, origin[match.start()]) - 1)
    return seq, owner


def _triples(words: List[str]) -> List[Tuple[str, str, str]]:
    return list(zip(words, words[1:], words[2:]))


def _worst_stretch(triples, held) -> Tuple[int, int, int]:
    """Highest total over consecutive triples (+1 missing, -1 held), and its ends."""
    best, best_first, best_last, total, first = 0, 0, -1, 0, 0
    for index, triple in enumerate(triples):
        if total <= 0:
            total, first = 0, index
        total += -1 if triple in held else 1
        if total > best:
            best, best_first, best_last = total, first, index
    return best, best_first, best_last


def _lost_block(raw, seq, owner, score, first, last) -> LostBlock:
    """The PDF words to put back: from the first word the text lacks to the last.

    Triple `first` is the first one missing, so its first two words are still
    held (they end the held triple before it); the block starts at its third
    word. At the start of the page nothing is held before, so it starts there.
    """
    start = first + 2 if first > 0 else first
    # Triple `last + 1` is held, so its words are held and the block ends at
    # word `last`. At the end of the page nothing is held after it: the block
    # runs to the last word.
    end = last if last + 3 < len(seq) else len(seq) - 1
    start = min(start, end)
    words = raw[owner[start]:owner[end] + 1]
    text = _join_pdf_words(words)
    after = tuple(seq[max(0, first + 2 - ANCHOR_MAX):first + 2]) if first > 0 else None
    before = tuple(seq[last + 1:last + 1 + ANCHOR_MAX]) if last + 4 <= len(seq) else None
    return LostBlock(score=score, text=text, words=len(words), after=after, before=before)


def _join_pdf_words(words: List[str]) -> str:
    """The PDF's words as text; a line-end hyphen mark (PDFium's \\x02, or a soft
    hyphen) joins its word to the next, as printed across the line break."""
    parts = []
    for word in words:
        if word.endswith(LINE_END_HYPHENS):
            parts.append(word[:-1])
        else:
            parts.append(word + " ")
    return "".join(parts).strip()


def _insert_position(page_text: str, block: LostBlock) -> Tuple[int, str, str]:
    """Where the block goes, how that place was found, and the paragraph to insert."""
    paragraph = block.text.strip()
    if block.after and (match := _find_widened(page_text, block.after, from_end=True)):
        end = page_text.find(PARAGRAPH_BREAK, match.end())
        if end >= 0:
            return end, "after the paragraph holding its preceding words", PARAGRAPH_BREAK + paragraph
        return (len(page_text), "after its preceding words (end of the page text)",
                PARAGRAPH_BREAK + paragraph)
    if block.before and (match := _find_widened(page_text, block.before, from_end=False)):
        start = page_text.rfind(PARAGRAPH_BREAK, 0, match.start())
        if start >= 0:
            return (start, "before the paragraph holding its following words",
                    PARAGRAPH_BREAK + paragraph)
        return 0, "before the paragraph holding its following words", paragraph + PARAGRAPH_BREAK
    return (len(page_text), "end of the page text (its neighbours were not found once)",
            PARAGRAPH_BREAK + paragraph)


def _find_widened(text: str, words, from_end: bool) -> Optional[re.Match]:
    """
    The one place the words next to a block stand in the text, or None.

    Three words first. When they are not found exactly once (a phrase such
    as "according to the" can recur on a page), one more word at a time, up
    to ANCHOR_MAX (Amendment 1, F2c). Words before a block widen backwards,
    so they still end where the block starts; words after it widen forwards.
    """
    for size in range(ANCHOR_MIN, min(ANCHOR_MAX, len(words)) + 1):
        context = words[-size:] if from_end else words[:size]
        found = _find_all(text, context)
        if len(found) == 1:
            return found[0]
        if not found:
            return None          # more words cannot be found where fewer are not
    return None


def _find_all(text: str, words) -> List[re.Match]:
    """Every place the words stand together in the text.

    Between the words: anything but letters, or a LaTeX command (`$G\\beta$`).
    """
    joiner = r"(?:[\W\d_]|\\[A-Za-z]+)+"
    pattern = (r"(?<![^\W\d_])" + joiner.join(_word_pattern(w) for w in words)
               + r"(?![^\W\d_])")
    return list(re.finditer(pattern, text, re.IGNORECASE))


def _word_pattern(word: str) -> str:
    """A plain word as a pattern; a Greek letter may also be written as LaTeX (`\\beta`)."""
    names = {letter: name for name, letter in GREEK.items()}
    parts = []
    for character in word:
        if character in names:
            parts.append(r"(?:" + re.escape(character) + r"|\\" + names[character]
                         + r"(?![A-Za-z])\s*)")
        else:
            parts.append(re.escape(character))
    return "".join(parts)
