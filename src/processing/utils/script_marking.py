#!/usr/bin/env python3
"""
Superscripts and subscripts in a page's text layer, written as LaTeX (T37b).

For biology researchers: on a title page, each author's affiliation letter is
printed small and raised after the name ("Harvey-Samuel" + raised "a"). In
the PDF's stored text the letter is just another character with no space
before it, so the plain text reads "Harvey-Samuela" and a reader (human or
model) cannot tell the letter from the name. This module finds such
characters from their size and position and writes them the way the rest of
Prajnya's output already writes scripts: "Harvey-Samuel$^{a}$", "CO$_{2}$".

A character is a script when, compared with the last normal-sized character
before it ON THE SAME LINE, it is:
    - smaller: under 0.8 of that letter's height (T38b's G4 threshold), and
    - off its baseline by more than 0.15 of that height (G4 again), but by
      less than 0.7 of it: a bigger jump is the next line, not a script.
Raised = superscript `$^{...}$`, lowered = subscript `$_{...}$`.

The stored text and the character list come from the same PDF text order
but the list skips whitespace; they are walked together. If they do not line
up character for character, the plain text is returned unchanged and the
caller is told: a mis-aligned marking would put a script on the wrong letter.

Gate: eval/title_text_layer/GATE_T37b.md.
"""

from __future__ import annotations

import re
import unicodedata
from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence, Tuple

from .text_first_page import BASELINE_SHIFT, SCRIPT_HEIGHT

#: A baseline shift at least this share of the letter's height is a new line.
NEXT_LINE_SHIFT = 0.7

#: How far left of the previous letter's right edge a script may start (in
#: that letter's heights): kerning can tuck a superscript slightly back.
TUCK_BACK = 0.3

#: An ORCID icon letter is shorter than this share of the preceding surname
#: letter's height. At normal body height a real word such as "pathogenID"
#: keeps its "ID"; only the small printed icon is dropped.
ORCID_ICON_MAX_HEIGHT = 0.9

SUPERSCRIPT = "^"
SUBSCRIPT = "_"
#: A prime drawn with the code of "0" by a maths font (T37c fix 3).
PRIME = "prime"


@dataclass
class MarkedText:
    """
    A page's text with its scripts marked.

    Attributes:
        text: the text; equal to the plain text layer when not `aligned`.
        aligned: the text and the characters lined up, so marking was done.
        runs: how many script groups were written.
    """
    text: str
    aligned: bool
    runs: int


def text_with_scripts(page) -> MarkedText:
    """
    The page's text layer with sub/superscripts written as `$^{..}$` / `$_{..}$`.

    Args:
        page: a `PdfPage` (its `text()` and `characters()`).

    Returns:
        A `MarkedText`. When the text and characters do not align, `text` is
        the plain text layer and `aligned` is False.
    """
    raw = page.text() or ""
    characters = page.characters()
    mapping, aligned = align(raw, characters)
    if not aligned:
        return MarkedText(text=raw, aligned=False, runs=0)
    # A green ORCID icon printed after a surname is stored as the letters
    # "I" + "D" glued to the name ("Kai BuddeID1*"). Drop them from both
    # sides BEFORE `script_kinds`, so the affiliation digits that follow are
    # measured against the surname's last letter, not against "D".
    raw, characters = drop_orcid_icons(raw, characters, mapping)
    mapping, aligned = align(raw, characters)
    if not aligned:
        return MarkedText(text=raw, aligned=False, runs=0)
    kinds = script_kinds(characters)
    text, runs = write_marked(raw, mapping, kinds)
    return MarkedText(text=text, aligned=True, runs=runs)


def drop_orcid_icons(raw: str, characters: Sequence,
                     mapping: Dict[int, int]) -> Tuple[str, List]:
    """
    The page text and character list with the ORCID icon letters removed.

    For biology researchers: many journals print a small green ORCID icon
    right after an author's surname, and the PDF stores that icon as the two
    characters "I" and "D" glued to the name, so "Kai Budde" + icon + "1"
    reads "Kai BuddeID1". The icon letters are not part of the name, and they
    also spoil the superscript test for the affiliation number: the number
    would be measured against "D" instead of against the surname's last
    letter.

    Both sides must lose the letters together (and keep their order) so the
    raw text and the characters stay aligned character for character.

    Args:
        raw: the page's text layer (`page.text()`).
        characters: the page's printed characters (`page.characters()`).
        mapping: the current raw-index -> character-index pairing from
            `align`, used to find where each icon letter sits in the text.

    Returns:
        (the raw text and the character list, both without the icon letters).
    """
    icons = _orcid_icon_indexes(characters)
    if not icons:
        return raw, list(characters)
    # Where each icon character sits in the raw text (from the existing
    # alignment), so the same letters can be cut from both sides.
    text_of = {char_index: position for position, char_index in mapping.items()}
    dropped_text = {text_of[i] for i in icons if i in text_of}
    new_raw = "".join(letter for position, letter in enumerate(raw)
                      if position not in dropped_text)
    new_characters = [character for index, character in enumerate(characters)
                      if index not in icons]
    return new_raw, new_characters


def _orcid_icon_indexes(characters: Sequence) -> set:
    """
    The character-list indexes of the "I" and "D" forming one ORCID icon.

    The icon is the pair "I" followed by "D" where:
      - the character before "I" is a lower-case letter (the surname's last
        letter, e.g. "é") and "I" has no space before it (glued to the name);
      - the character after "D" is not a lower-case letter (an affiliation
        number or a comma follows, not more of a word);
      - both "I" and "D" are shorter than that preceding letter (under
        ORCID_ICON_MAX_HEIGHT of its height): the icon is printed small, so
        a real word such as "pathogenID" set in normal type is untouched.
    """
    icons = set()
    for index in range(1, len(characters) - 1):
        first, second, before = characters[index], characters[index + 1], characters[index - 1]
        after = characters[index + 2] if index + 2 < len(characters) else None
        if first.text != "I" or second.text != "D":
            continue
        if first.space_before or not before.text.islower():
            continue
        if after is not None and after.text.islower():
            continue
        before_height = before.rect.y1 - before.rect.y0
        if before_height <= 0:
            continue
        if all(character.rect.y1 - character.rect.y0 < ORCID_ICON_MAX_HEIGHT * before_height
               for character in (first, second)):
            icons.update((index, index + 1))
    return icons


@dataclass
class ScriptGroup:
    """
    One run of script characters on a body page, by its place in the raw text.

    Attributes:
        start: index in the raw text layer of its first character.
        end: index one past its last character.
        kind: "^" (superscript) or "_" (subscript).
    """
    start: int
    end: int
    kind: str


@dataclass
class LetterScripts:
    """
    A body page's letter scripts (part C item 3, `eval/glued_scripts/GATE.md`).

    Attributes:
        groups: the groups to mark, in text order.
        aligned: the text and the characters lined up; when False there are
            no groups and the page keeps its plain text.
    """
    groups: List[ScriptGroup]
    aligned: bool


def letter_script_groups(page, raw: str) -> LetterScripts:
    """
    The sub/superscript groups of a body page that hold letters (no digits).

    For biology researchers: on a text-only page "tRNA" + raised "Trp" is
    stored as "tRNATrp". This finds such groups with the title page's own test
    (`script_kinds`) and keeps only groups with a letter and no digit, as the
    researcher chose (2026-12-02): a raised NUMBER is often a citation
    ("stability245"), which the citation linker reads from the plain text, so
    numbers, charges and exponents are left exactly as they are today.

    A prime coded as a raised "0" (T37c fix 3) is not touched here: this pass
    only adds marks, it never changes a character.

    Args:
        page: a `PdfPage` (its `characters()`).
        raw: the page's text layer, exactly `page.text()`.

    Returns:
        A `LetterScripts`; no groups when the text and characters do not align.
    """
    characters = page.characters()
    mapping, aligned = align(raw, characters)
    if not aligned:
        return LetterScripts(groups=[], aligned=False)
    kinds = [None if kind == PRIME else kind for kind in script_kinds(characters)]
    groups = [group for group in _script_runs(raw, mapping, kinds)
              if _is_letter_group(raw[group.start:group.end])
              and not _touches_a_control_code(raw, group)
              and _is_glued_to_a_letter(group, mapping, characters, kinds)]
    return LetterScripts(groups=groups, aligned=True)


def splice_with_scripts(text: str, replacements: Sequence[tuple],
                        groups: Sequence[ScriptGroup]) -> Tuple[str, int]:
    """
    Apply display-formula replacements and script marks to the raw text at once.

    Both are given as places in the SAME raw text, so neither moves the
    other. A group that overlaps a replaced run, or touches it with no
    whitespace between, is dropped: the formula's LaTeX already writes its
    scripts, and "$_{a}$$$y$$" would be misread by a Markdown reader.

    Args:
        text: the raw text layer.
        replacements: (start, end, new text) runs, as T35 makes them.
        groups: the script groups to mark.

    Returns:
        (the new text, how many groups were marked).
    """
    kept = [g for g in groups
            if not any(g.start <= end and start <= g.end for start, end, _ in replacements)]
    # (place, order, end, new text). At one place a group's closing mark
    # comes first, then a replacement, then the next group's opening mark.
    edits = [(g.end, 0, g.end, "}$") for g in kept]
    edits += [(start, 1, end, new) for start, end, new in replacements]
    edits += [(g.start, 2, g.start, f"${g.kind}{{") for g in kept]
    out: List[str] = []
    cursor = 0
    for place, _, end, new in sorted(edits, key=lambda edit: (edit[0], edit[1])):
        out.append(text[cursor:place])
        out.append(new)
        cursor = max(cursor, end)
    out.append(text[cursor:])
    return "".join(out), len(kept)


def without_letter_marks(text: str) -> str:
    """
    A body page's text with each `$^{X}$` / `$_{X}$` written back as plain X.

    For biology researchers: signals that measure the PRINTED text (such as
    how many lines look like references) must not change because a script
    is now written as LaTeX: "L$_{n}$" is longer than "Ln" and can push a
    short line over a length threshold (eval/glued_scripts/GATE.md,
    Amendment 3). Display formulas `$$..$$` are left as they are.
    """
    return _BODY_MARK.sub(r"\1", text)


#: One body mark as `letter_script_groups` writes it: `$^{..}$` or `$_{..}$`.
_BODY_MARK = re.compile(r"\$[\^_]\{([^{}$]*)\}\$")


def without_script_marks(value):
    """
    An author name (or list of names) with every `$^{..}$` / `$_{..}$` removed.

    For biology researchers: shot 2 reads the marked title-page text and
    copies the marks into the names it returns ("Mattia Serra$^{1}$*"). An
    affiliation mark is never part of a name, so the marks go; the name's
    letters stay. Lists keep their order; anything else is returned as is.
    """
    if isinstance(value, list):
        return [without_script_marks(item) for item in value]
    if not isinstance(value, str):
        return value
    text = _SCRIPT_GROUP.sub(" ", value)
    text = _BARE_SCRIPT.sub(" ", text)
    text = text.replace("$", " ")                      # a lone leftover sign
    # T37c fix 4: an ORCID icon stored as "ID" right after the surname
    # ("MiuraID"), and symbol characters ("☯", Unicode category So).
    text = _GLUED_ORCID.sub("", text)
    text = "".join(" " if unicodedata.category(c) == "So" else c for c in text)
    text = re.sub(r"\s+([,;])", r"\1", text)
    return " ".join(text.split())


def unicode_scripts(title):
    """
    A title with its `$_{..}$` / `$^{..}$` groups written in Unicode (T37d fix 1).

    For biology researchers: shot 2 copies the text's script marks into the
    title ("CO$_{2}$"). A bibliographic title must not carry LaTeX, so each
    group becomes Unicode subscripts or superscripts when every character in
    it has one ("CO₂", "Ca²⁺", "m⁶A"), and its plain characters otherwise
    ("T$_{reg}$" -> "Treg"). Anything that is not a string is returned as is.

    T37e: the models do not always write `$^{..}$`, so every notation seen in
    a title is read the same way: `$^{2+}$`, bare `^{2+}` / `_{12}` (the
    vision model's own titles: "Ca^{2+}", "P2RY_{12}"), `$^a$`, and the
    `^+^` form shot 2 once wrote ("CD8^+^HLA-DR^+^").
    """
    if not isinstance(title, str):
        return title

    def replace(match: "re.Match") -> str:
        table = _SUBSCRIPTS if match.group(1) == "_" else _SUPERSCRIPTS
        inner = match.group(2)
        if inner and all(c in table for c in inner):
            return "".join(table[c] for c in inner)
        return inner

    text = title
    for notation in _TITLE_NOTATIONS:
        text = notation.sub(replace, text)
    return " ".join(text.replace("$", "").split())


def recase_capitals_journal(journal):
    """
    A journal name copied from an all-capitals running header, re-cased (T37d fix 2).

    Only a name entirely in capitals with a word of five or more letters is
    touched: those words go to title case, "of / and / the / in / for / on" to
    lower case, and words of two to four letters stay in capitals (they are
    usually initialisms): "SCIENCE ADVANCES" -> "Science Advances", while
    "PNAS" and "PLOS ONE" are unchanged.
    """
    if not isinstance(journal, str) or journal != journal.upper():
        return journal
    words = journal.split()
    if not any(len(word) >= 5 and word.isalpha() for word in words):
        return journal
    recased = []
    for position, word in enumerate(words):
        if position > 0 and word.lower() in _SMALL_WORDS:
            recased.append(word.lower())
        elif len(word) >= 5:
            recased.append(word[0] + word[1:].lower())
        else:
            recased.append(word)
    return " ".join(recased)


#: The script notations read in a title, in this order, each capturing its
#: kind ("_"/"^") and contents (T37d fix 1, T37e):
#:   `$^{2+}$`, or bare `^{2+}` / `_{12}`: either `$` may be missing;
#:   `$^a$` / `$_2$`: a group without braces, between dollar signs;
#:   `^+^`: the superscript form shot 2 wrote once (no space inside).
_TITLE_NOTATIONS = (
    re.compile(r"\$?([\^_])\{([^{}]*)\}\$?"),
    re.compile(r"\$([\^_])([^$\s{}]{1,12})\$"),
    re.compile(r"(\^)([^\^\s{}$]{1,12})\^"),
)
_SUBSCRIPTS = dict(zip("0123456789+-−=()aehijklmnoprstuvx",
                       "₀₁₂₃₄₅₆₇₈₉₊₋₋₌₍₎ₐₑₕᵢⱼₖₗₘₙₒₚᵣₛₜᵤᵥₓ"))
_SUPERSCRIPTS = dict(zip("0123456789+-−=()in",
                         "⁰¹²³⁴⁵⁶⁷⁸⁹⁺⁻⁻⁼⁽⁾ⁱⁿ"))
_SMALL_WORDS = {"of", "and", "the", "in", "for", "on"}


#: `$^{a,b}$`, `$_{2}$`, `$^{\text{}}$`: one script group, braces balanced
#: one level deep (LaTeX commands inside included). T37c fix 1: the closing
#: `$` may be missing ("Pal$^{4}*"), and one letter glued straight after
#: the group belongs to it ("Vignolini $^{13}C"): a name never continues
#: with a letter right after an affiliation mark.
_SCRIPT_GROUP = re.compile(r"\$[\^_]\{(?:[^{}]|\{[^{}]*\})*\}\$?(?:[A-Za-z](?![A-Za-z]))?")
#: `$^a$`, `$^*$`: a group written without braces.
_BARE_SCRIPT = re.compile(r"\$[\^_][^$\s]{0,12}\$")
#: An ORCID icon read as the letters "ID" glued to a surname ("MiuraID1,2").
_GLUED_ORCID = re.compile(r"(?<=[a-zà-ÿ])ID(?![a-z])")


# --- helpers (after the main function, per CLAUDE.md) -----------------------

def align(raw: str, characters: Sequence) -> Tuple[Dict[int, int], bool]:
    """
    Pair each printed character of the text with its entry in `characters`.

    Whitespace is skipped on the text side (the list has none). The PDF's
    line-end hyphen code `\\x02` is a "-" in the list. A non-printing
    character the list skipped is fine; a printing one it lacks is not.

    Returns:
        ({text index: character index}, True only if every printed character
        on both sides was paired).
    """
    mapping: Dict[int, int] = {}
    index = 0
    unpaired = 0
    for position, letter in enumerate(raw):
        if letter.isspace():
            continue
        if index < len(characters) and (
                characters[index].text == letter
                or (letter == "\x02" and characters[index].text == "-")):
            mapping[position] = index
            index += 1
        elif letter.isprintable():
            unpaired += 1
    return mapping, unpaired == 0 and index == len(characters)


def script_kinds(characters: Sequence) -> List[Optional[str]]:
    """
    For each character: "^" (superscript), "_" (subscript) or None.

    Each character is compared with the last NON-script character before it
    (the letter the script hangs on), so a run "a,b,1" is judged letter by
    letter against the name it follows.
    """
    kinds: List[Optional[str]] = []
    anchor = None
    for character in characters:
        kind = _kind_against(character, anchor) if anchor is not None else None
        kinds.append(kind)
        if kind is None:
            anchor = character
    return kinds


def _kind_against(character, anchor) -> Optional[str]:
    """Is `character` a script (or a prime) hanging on `anchor`? Which way?"""
    anchor_height = anchor.rect.y1 - anchor.rect.y0
    height = character.rect.y1 - character.rect.y0
    if anchor_height <= 0:
        return None
    shift = character.baseline - anchor.baseline       # top-left: raised < 0
    if not (BASELINE_SHIFT * anchor_height < abs(shift) < NEXT_LINE_SHIFT * anchor_height):
        return None
    if character.rect.x0 < anchor.rect.x1 - TUCK_BACK * anchor_height:
        return None                                    # not to its right: another line
    if _is_prime_coded_as_zero(character, anchor, shift, height, anchor_height):
        return PRIME
    if height >= SCRIPT_HEIGHT * anchor_height:
        return None
    return SUPERSCRIPT if shift < 0 else SUBSCRIPT


def _is_prime_coded_as_zero(character, anchor, shift: float, height: float,
                            anchor_height: float) -> bool:
    """
    T37c fix 3: a maths font that draws the prime (′) with the code of "0".

    PMC9295807's "2′-deoxyguanosine" is stored as "2" + "0": the "0" is in
    another font than the "2", raised by 0.38 of its height and NOT smaller
    (a real superscript zero is set smaller, and is caught as a script). It
    must also be glued to the character before it (no space).
    """
    return (character.text == "0" and not character.space_before
            and shift < 0 and height >= SCRIPT_HEIGHT * anchor_height
            and bool(character.font) and character.font != anchor.font)


def _script_runs(raw: str, mapping: Dict[int, int],
                 kinds: Sequence[Optional[str]]) -> List[ScriptGroup]:
    """Runs of same-kind script characters, split as `write_marked` splits them."""
    runs: List[ScriptGroup] = []
    open_run: Optional[ScriptGroup] = None
    for position in range(len(raw)):
        kind = kinds[mapping[position]] if position in mapping else None
        if open_run is not None and kind != open_run.kind:
            runs.append(open_run)
            open_run = None
        if kind is not None and open_run is None:
            open_run = ScriptGroup(start=position, end=position + 1, kind=kind)
        elif kind is not None:
            open_run.end = position + 1
    if open_run is not None:
        runs.append(open_run)
    return runs


def _is_letter_group(group_text: str) -> bool:
    """A group with at least one letter and no digit (the researcher's scope),
    and no control code (PDFium's line-end hyphen `\\x02` must stay between
    letters for `normalize_harvested_text` to rejoin the word)."""
    return (any(c.isalpha() for c in group_text)
            and not any(c.isdigit() for c in group_text)
            and all(c.isprintable() for c in group_text))


def _touches_a_control_code(raw: str, group: ScriptGroup) -> bool:
    """
    Is the character just before or just after the group a control code?

    `normalize_harvested_text` decides what PDFium's `\\x02` means from the
    letters on each side of it (a hyphen before a capital, a join between
    lower-case letters). A mark beside it would change that decision: S2's
    run found "L$_{n}$\\x02Ln" and "t$_{n}$\\x02tn" read differently from
    main's "Ln-Ln" and "tntn" (eval/glued_scripts/GATE.md, Amendment 2).
    """
    neighbours = []
    if group.start > 0:
        neighbours.append(raw[group.start - 1])
    if group.end < len(raw):
        neighbours.append(raw[group.end])
    return any(not c.isprintable() and not c.isspace() for c in neighbours)


def _is_glued_to_a_letter(group: ScriptGroup, mapping: Dict[int, int],
                          characters: Sequence, kinds: Sequence[Optional[str]]) -> bool:
    """
    The gate's fault exactly (T38b's G4): the group follows its word with no
    space, and the character it hangs on is a letter or digit.

    S1's first replay (eval/glued_scripts/RESULTS.md) found whole words
    "marked" after a large symbol ("■ ASSOCIATED", ") is the membrane"):
    measured against an oversized glyph, ordinary letters look small and
    shifted. A real body script is glued to a letter or digit
    ("tRNATrp", "Vmax", "PLCβ3w").
    """
    first = mapping[group.start]
    if characters[first].space_before:
        return False
    anchor = first - 1
    while anchor >= 0 and kinds[anchor] is not None:
        anchor -= 1                       # back over a script of the other kind
    return anchor >= 0 and characters[anchor].text.isalnum()


def write_marked(raw: str, mapping: Dict[int, int],
                 kinds: Sequence[Optional[str]]) -> Tuple[str, int]:
    """
    The text with each run of same-kind script characters wrapped.

    A run ends at whitespace or a change of kind, so "a,b" is one group and
    "a, b" two.
    """
    out: List[str] = []
    open_kind: Optional[str] = None
    runs = 0
    for position, letter in enumerate(raw):
        kind = kinds[mapping[position]] if position in mapping else None
        if kind == PRIME:
            # A prime is written as itself, never grouped (T37c fix 3).
            kind, letter = None, "′"
        if kind != open_kind:
            if open_kind is not None:
                out.append("}$")
            if kind is not None:
                out.append(f"${kind}{{")
                runs += 1
            open_kind = kind
        out.append(letter)
    if open_kind is not None:
        out.append("}$")
    return "".join(out), runs
