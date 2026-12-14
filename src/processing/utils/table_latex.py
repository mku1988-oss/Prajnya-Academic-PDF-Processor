#!/usr/bin/env python3
"""
Write the LaTeX the table reader puts in cells as plain characters (table fix T-L).

For biology researchers: the model that reads a table from its crop writes
some cells in LaTeX: `$\\alpha1$` for α1, `$\\mu m$` for μm,
`$ ^{\\circ} \\mathrm{C} $` for °C, `$48^{a}$` for 48 with a footnote mark.
Studio draws these, but a keyword search for "α1" or "°C" does not find
them. This module rewrites such cells (`eval/table_latex/GATE.md`,
researcher's decisions 2026-12-12):

  * symbols become their characters (α, μ, ±, ×, Å, °, ...);
  * sub- and superscripts keep the project's marks, `$_{5}$` and `$^{a}$`,
    exactly as text-layer pages write them (contract rule 22): `α$_{5}$`;
  * a superscript that is only ° or ′ becomes the plain character (5°);
  * a real formula (a fraction, a root, an equation with `=`, any command
    not in the table below) is left exactly as read;
  * a cell missing one `$` (`95\\%^{b}$`) is repaired when the repaired span
    converts cleanly; otherwise it is left as read.

Only text inside `$...$` changes; nothing around it. CPU only.
"""

from __future__ import annotations

import html
import re
from typing import List, Optional, Tuple

#: One table cell: opening tag, content, closing tag.
_CELL = re.compile(r"(<t[dh]\b[^>]*>)(.*?)(</t[dh]\s*>)", re.DOTALL | re.IGNORECASE)

#: One inline maths span (cells holding `$$` are left whole).
_SPAN = re.compile(r"\$([^$]*)\$")

_GREEK = ("alpha beta gamma delta epsilon zeta eta theta iota kappa lambda mu nu xi "
          "pi rho sigma tau upsilon phi chi psi omega").split()
_GREEK_LETTERS = "αβγδεζηθικλμνξπρστυφχψω"
_GREEK_CAPITALS = {"Gamma": "Γ", "Delta": "Δ", "Theta": "Θ", "Lambda": "Λ", "Xi": "Ξ",
                   "Pi": "Π", "Sigma": "Σ", "Upsilon": "Υ", "Phi": "Φ", "Psi": "Ψ",
                   "Omega": "Ω"}

#: Every command converted to a character (gate step 3).
SYMBOLS = {**dict(zip(_GREEK, _GREEK_LETTERS)), **_GREEK_CAPITALS,
           "varepsilon": "ε", "vartheta": "ϑ", "varphi": "φ",
           "pm": "±", "mp": "∓", "times": "×", "cdot": "·", "AA": "Å", "sim": "~",
           "approx": "≈", "leq": "≤", "le": "≤", "geq": "≥", "ge": "≥", "neq": "≠",
           "dagger": "†", "ddagger": "‡", "prime": "′", "infty": "∞", "partial": "∂",
           "rightarrow": "→", "leftarrow": "←", "leftrightarrow": "↔", "Rightarrow": "⇒",
           "in": "∈", "dots": "…", "ldots": "…", "langle": "⟨", "rangle": "⟩", "circ": "°"}

#: Commands whose braced argument is simply their content.
WRAPPERS = frozenset({"mathrm", "text", "mathbf", "mathit", "operatorname"})

#: Escaped single characters and spacing commands (`\\,` and friends).
_ESCAPES = {"%": "%", "&": "&", "#": "#", "_": "_", "{": "{", "}": "}",
            ",": " ", ";": " ", ":": " ", " ": " ", "!": ""}

#: A superscript that is only one of these is written as the plain character.
_PLAIN_SUPERSCRIPTS = frozenset({"°", "′"})

_RELATION = re.compile(r"[<>≤≥≈≠]")
_LETTER = re.compile(r"[A-Za-zα-ωΑ-Ωϑφε]")

#: One converted piece: kind ("text", "sup", "sub") and its text.
Piece = Tuple[str, str]


class _LeaveAsRead(Exception):
    """Raised while converting a span that must be left exactly as read."""


def plain_cell_latex(grid: Optional[str]) -> Optional[str]:
    """
    The grid with each cell's simple LaTeX written as plain characters.

    Args:
        grid: a table's HTML grid (may be None or "").

    Returns:
        The grid, changed only inside converted `$...$` spans; the grid
        exactly as given when it holds no `$`.
    """
    if not grid or "$" not in grid:
        return grid
    return _CELL.sub(lambda cell: cell.group(1) + _convert_cell(cell.group(2))
                     + cell.group(3), grid)


# --- helpers (after the main function, per CLAUDE.md) ----------------------

def _convert_cell(content: str) -> str:
    """One cell's content with its convertible spans converted (gate steps 1-6)."""
    if "$" not in content or "$$" in content:
        return content
    repaired = _repair(content)
    if repaired is None:
        return content
    left_any = False

    def convert(match: "re.Match[str]") -> str:
        nonlocal left_any
        converted = _convert_span(match.group(1))
        if converted is None:
            left_any = True
            return match.group(0)
        return converted

    result = _SPAN.sub(convert, repaired)
    if repaired != content and left_any:
        return content                      # a repair is kept only when it converts
    return result


def _repair(content: str) -> Optional[str]:
    """
    The cell with a missing `$` put back, the cell itself, or None to leave it.

    Exactly one `$`: at the end of the cell's text, one is put at its start;
    at its start, one is put at its end. Any other odd count: None.
    """
    count = content.count("$")
    if count % 2 == 0:
        return content
    if count != 1:
        return None
    text = content.strip()
    start = content.index(text)
    end = start + len(text)
    if text.endswith("$") and len(text) > 1:
        return content[:start] + "$" + content[start:]
    if text.startswith("$") and len(text) > 1:
        return content[:end] + "$" + content[end:]
    return None


def _convert_span(inner: str) -> Optional[str]:
    """One span's text converted, or None when it must be left as read."""
    if "<" in inner:
        return None                          # a tag inside the span
    text = html.unescape(inner)
    if _is_equation(text):
        return None
    try:
        pieces, end = _parse(text, 0, in_group=False)
    except _LeaveAsRead:
        return None
    return _render(pieces) if end == len(text) else None


def _is_equation(text: str) -> bool:
    """True for an `=`, or a relation with a letter on both sides (gate step 2)."""
    if "=" in text:
        return True
    plain = re.sub(r"\\(leq|le)\b", "≤", text)
    plain = re.sub(r"\\(geq|ge)\b", "≥", plain)
    plain = re.sub(r"\\(approx)\b", "≈", plain)
    plain = re.sub(r"\\(neq)\b", "≠", plain)
    plain = re.sub(r"\\([A-Za-z]+)", lambda m: SYMBOLS.get(m.group(1), ""), plain)
    for relation in _RELATION.finditer(plain):
        if _LETTER.search(plain[:relation.start()]) and _LETTER.search(plain[relation.end():]):
            return True
    return False


def _parse(text: str, position: int, in_group: bool) -> Tuple[List[Piece], int]:
    """
    Read pieces from `position` to the end, or to the `}` closing a group.

    Returns the pieces and the position after what was read (after the `}`
    for a group). Raises _LeaveAsRead on anything the gate does not convert.
    """
    pieces: List[Piece] = []
    while position < len(text):
        character = text[position]
        if character == "}":
            if not in_group:
                raise _LeaveAsRead()
            return pieces, position + 1
        if character == "{":
            inner, position = _parse(text, position + 1, in_group=True)
            pieces.extend(inner)
        elif character == "\\":
            new, position = _command(text, position)
            pieces.extend(new)
        elif character in "^_":
            new, position = _script(text, position + 1, "sup" if character == "^" else "sub")
            pieces.append(new)
        elif character.isspace():
            start = position
            while position < len(text) and text[position].isspace():
                position += 1
            if _space_is_kept(text, start, pieces):
                pieces.append(("text", " "))
        else:
            pieces.append(("text", character))
            position += 1
    if in_group:
        raise _LeaveAsRead()                  # a group never closed
    return pieces, position


def _command(text: str, position: int) -> Tuple[List[Piece], int]:
    """One backslash command at `position`: its pieces and the position after it."""
    name = re.match(r"[A-Za-z]+", text[position + 1:])
    if name is None:
        escaped = text[position + 1:position + 2]
        if escaped not in _ESCAPES:
            raise _LeaveAsRead()
        return [("text", _ESCAPES[escaped])], position + 2
    word, after = name.group(0), position + 1 + len(name.group(0))
    if word in SYMBOLS:
        return [("text", SYMBOLS[word])], after
    if word in WRAPPERS:
        while after < len(text) and text[after].isspace():
            after += 1
        if after >= len(text) or text[after] != "{":
            raise _LeaveAsRead()
        return _parse(text, after + 1, in_group=True)
    raise _LeaveAsRead()                      # a formula command: left as read


def _script(text: str, position: int, kind: str) -> Tuple[Piece, int]:
    """The argument of `^` / `_` at `position`, as one script piece (or plain ° / ′)."""
    while position < len(text) and text[position].isspace():
        position += 1
    if position >= len(text):
        raise _LeaveAsRead()
    if text[position] == "{":
        inner, position = _parse(text, position + 1, in_group=True)
    elif text[position] == "\\":
        inner, position = _command(text, position)
    elif text[position] in "^_}":
        raise _LeaveAsRead()
    else:
        inner, position = [("text", text[position])], position + 1
    if any(piece_kind != "text" for piece_kind, _ in inner):
        raise _LeaveAsRead()                  # a script inside a script
    value = " ".join("".join(piece_text for _, piece_text in inner).split())
    if not value:
        raise _LeaveAsRead()
    if kind == "sup" and value in _PLAIN_SUPERSCRIPTS:
        return ("text", value), position
    return (kind, value), position


def _space_is_kept(text: str, start: int, pieces: List[Piece]) -> bool:
    """
    False for a space that only ends a command word (`\\mu m`) or follows
    a degree sign (`° C`); amendment 1. Spaces at the span's ends are
    dropped later, in `_render`.
    """
    if re.search(r"\\[A-Za-z]+$", text[:start]):
        return False
    return not (pieces and pieces[-1] == ("text", "°"))


def _render(pieces: List[Piece]) -> str:
    """
    The pieces as cell text: plain characters, scripts as `$^{..}$` / `$_{..}$`.

    Scripts that follow each other share one mark (`$_{i}^{e}$`, amendment 1);
    runs of spaces are one space, and none is kept at either end.
    """
    out: List[str] = []
    in_mark = False
    for kind, value in pieces:
        escaped = html.escape(value, quote=False)
        if kind == "text":
            if in_mark:
                out.append("$")
                in_mark = False
            out.append(escaped)
            continue
        if not in_mark:
            out.append("$")
            in_mark = True
        out.append(("^{" if kind == "sup" else "_{") + escaped + "}")
    if in_mark:
        out.append("$")
    return re.sub(r" {2,}", " ", "".join(out)).strip(" ")
