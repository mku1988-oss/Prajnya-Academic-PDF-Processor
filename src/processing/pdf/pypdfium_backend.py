#!/usr/bin/env python3
"""
pypdfium2 (Google's PDFium) implementation of the PDF interface.

**This is the permissively-licensed path**: pypdfium2 is Apache-2.0 OR
BSD-3-Clause and PDFium itself is BSD-3-Clause, so unlike PyMuPDF it carries no
copyleft obligation. V5 already depended on it for rendering.

## The coordinate flip

PDFium uses a **bottom-left** origin with y increasing upward; this interface
promises a **top-left** origin with y increasing downward. Every rectangle
leaving this module therefore passes through `flip_y`. Getting this wrong would
crop figures from the mirrored part of the page — which is exactly the class of
bug the shared interface exists to prevent, so the cross-backend agreement test
in `tests/test_pdf_backend.py` checks it explicitly.
"""

from __future__ import annotations

from pathlib import Path
import ctypes
import hashlib
import io
import math
import statistics
from typing import Iterator, List, Optional

import pypdfium2 as pdfium
import pypdfium2.raw as pdfium_raw
from PIL import Image, ImageChops

from .base import (
    DrawingBlock,
    FontedChar,
    GlyphStyle,
    ImageBlock,
    LEADER_MIN_ASPECT,
    MATHS_FONT_LATIN1,
    PrintedChar,
    Rect,
    group_characters_into_lines,
    styled_line_from_characters,
    StyledLine,
    SuspectChar,
    Word,
    flip_y,
    render_scale,
    vertical_direction_from_steps,
    words_in_rect,
)

#: PDFium page-object type constants, named for readability at the call site.
_OBJ_IMAGE = pdfium_raw.FPDF_PAGEOBJ_IMAGE
_OBJ_PATH = pdfium_raw.FPDF_PAGEOBJ_PATH
_OBJ_TEXT = pdfium_raw.FPDF_PAGEOBJ_TEXT

#: The Korean-syllable code range, and the part of it where PDFium's cut
#: maths codes land (U+1D400-U+1D7FF minus 0x10000). See `FontedChar`.
_HANGUL_FIRST, _HANGUL_LAST = 0xAC00, 0xD7FF
#: Unicode's private codes: a font may give them any meaning.
_PRIVATE_FIRST, _PRIVATE_LAST = 0xE000, 0xF8FF
_CUT_CODE_FIRST = 0xD400
_PLANE_1 = 0x10000

#: U+FFFD, and how much text a wrong-character flag shows (see `SuspectChar`).
_REPLACEMENT = "\ufffd"
_CONTEXT_CHARACTERS = 30


class PyPdfiumPage:
    """One page, backed by a PDFium page handle."""

    def __init__(self, page: "pdfium.PdfPage", index: int) -> None:
        self._page = page
        self._index = index
        self._textpage: Optional["pdfium.PdfTextPage"] = None
        self._words: Optional[List[Word]] = None
        self._glyphs: Optional[List[GlyphStyle]] = None
        self._characters: Optional[List[PrintedChar]] = None

    @property
    def number(self) -> int:
        return self._index

    @property
    def size(self) -> tuple[float, float]:
        return self._page.get_size()

    def _text_page(self) -> "pdfium.PdfTextPage":
        """Lazily build the text page — it is expensive and not always needed."""
        if self._textpage is None:
            self._textpage = self._page.get_textpage()
        return self._textpage

    def text(self) -> str:
        return self._text_page().get_text_bounded()

    def words(self) -> List[Word]:
        """
        Word boxes, built from PDFium's individual character boxes.

        For biology researchers: a word's box says where on the page it sits.
        Gutters between table columns, the gap between a journal page's two
        columns, and which words fall inside a figure's caption box are all
        read from these boxes, so they must be where the ink is.

        PDFium has no "give me words" call. Walking its characters in text
        order, a word is a run of characters that are not whitespace (the
        same rule as `str.split()`), and its box is the union of its
        characters' LOOSE boxes: font ascent to descent, glyph origin to
        advance, the same kind of box PyMuPDF reports.

        **Until v6.4.0 this split each PDFium text rectangle (often several
        words, sometimes a whole table row) by character count, which erased
        every gap between words.** That made gutter-based column counting
        report one column (ledger T18) and defeated the column-gap rule in
        `group_words_into_lines`. Measured against the old boxes and PyMuPDF
        in `eval/word_boxes/GATE.md` (ledger T19).
        """
        if self._words is not None:
            return self._words

        text_page = self._text_page()
        try:
            count = pdfium_raw.FPDFText_CountChars(text_page)
        except Exception:                                   # pragma: no cover
            count = 0

        words: List[Word] = []
        letters: List[str] = []
        boxes: List[tuple] = []
        turns: List[bool] = []
        origins: List[float] = []
        for index in range(count):
            character = _character_at(text_page, index)
            if character is None:
                continue
            if character.isspace():
                _close_word(words, letters, boxes, turns, origins, self.size[1])
                continue
            box = _character_box(text_page, index)
            # PDFium joins a word hyphenated at a line end ("pro\x02posed")
            # with no whitespace, so a line break must also end the word, or
            # its box would span two lines.
            if box is not None and boxes and not _on_one_line(boxes[-1], box):
                _close_word(words, letters, boxes, turns, origins, self.size[1])
            letters.append(character)
            if box is not None:
                boxes.append(box)
            turned = _character_is_turned(text_page, index)
            if turned is not None:
                turns.append(turned)
            origin = _character_baseline(text_page, index)
            if origin is not None:
                origins.append(origin)
        _close_word(words, letters, boxes, turns, origins, self.size[1])

        self._words = words
        return words


    def styled_lines(self) -> List[StyledLine]:
        """
        Typeset lines with cap-height, weight and case, from a character walk.

        PDFium exposes font data per CHARACTER, not per word, so this walks
        the text page once and groups characters into lines by baseline.

        **`FPDFText_GetFontSize` is not usable here and that is not a bug in
        this code.** PDFium reports the size in text space, which is 1.0 for
        every character in every file we process because the real size lives
        in the text matrix. The rendered glyph box is the honest measurement,
        so cap-height is taken from `FPDFText_GetCharBox`.
        """
        try:
            text_page = self._text_page()
            count = pdfium_raw.FPDFText_CountChars(text_page)
        except Exception:                                   # pragma: no cover
            return []
        if not count:
            return []

        height = self.size[1]
        chars = []
        for index in range(count):
            try:
                code = pdfium_raw.FPDFText_GetUnicode(text_page, index)
                left, right, bottom, top = (ctypes.c_double() for _ in range(4))
                pdfium_raw.FPDFText_GetCharBox(
                    text_page, index, ctypes.byref(left), ctypes.byref(right),
                    ctypes.byref(bottom), ctypes.byref(top))
                weight = pdfium_raw.FPDFText_GetFontWeight(text_page, index)
            except Exception:                               # pragma: no cover
                continue
            character = chr(code) if code else ""
            # Spaces are kept: they are the word boundaries of the line's
            # text. They are excluded from the MEASUREMENTS further down,
            # where a zero-height box would drag a median.
            if not character or not character.isprintable():
                continue
            chars.append({
                "ch": character,
                "x0": left.value, "x1": right.value,
                "y0": bottom.value, "y1": top.value,
                "weight": float(weight) if weight and weight > 0 else 0.0,
            })

        lines = []
        for group in group_characters_into_lines(chars):
            line = styled_line_from_characters(group, height)
            if line is not None:
                lines.append(line)
        return lines

    def text_in(self, rect: Rect) -> str:
        return " ".join(w.text for w in words_in_rect(self.words(), rect))

    def vertical_text_direction(self, rect: Rect) -> str:
        """
        "up", "down" or "" for the vertical text inside `rect`.

        Walks PDFium's characters in their stored (reading) order and records
        the step from each letter to the next, for every pair of NEIGHBOURING
        letters whose centres both lie inside `rect`. The vote itself is
        `vertical_direction_from_steps`, shared with the other backend.
        """
        try:
            text_page = self._text_page()
            count = pdfium_raw.FPDFText_CountChars(text_page)
        except Exception:                                   # pragma: no cover
            return ""
        height = self.size[1]
        steps, previous = [], None
        for index in range(count):
            centre = self._letter_centre(text_page, index, height)
            if centre is None or not (rect.x0 <= centre[0] <= rect.x1
                                      and rect.y0 <= centre[1] <= rect.y1):
                previous = None          # a gap breaks the chain of neighbours
                continue
            if previous is not None:
                steps.append((centre[0] - previous[0], centre[1] - previous[1]))
            previous = centre
        return vertical_direction_from_steps(steps)

    def _letter_centre(self, text_page, index: int, height: float):
        """Top-left-origin centre of character `index`, or None if not a letter/digit."""
        try:
            code = pdfium_raw.FPDFText_GetUnicode(text_page, index)
            if not code or not chr(code).isalnum():
                return None
            left, right, bottom, top = (ctypes.c_double() for _ in range(4))
            pdfium_raw.FPDFText_GetCharBox(
                text_page, index, ctypes.byref(left), ctypes.byref(right),
                ctypes.byref(bottom), ctypes.byref(top))
        except Exception:                                   # pragma: no cover
            return None
        return ((left.value + right.value) / 2,
                height - (bottom.value + top.value) / 2)

    def _object_rects(self, object_type: int, limit: Optional[int] = None) -> List[Rect]:
        """Bounding boxes of the page objects of the given PDFium type.

        With `limit`, the walk stops once it holds `limit + 1` boxes, so its
        cost is bounded however much the page draws (see `drawings`).
        """
        height = self.size[1]
        rects: List[Rect] = []
        for obj in self._page.get_objects():
            if obj.type != object_type:
                continue
            left, bottom, right, top = _object_bounds(obj)
            rects.append(flip_y(Rect(left, bottom, right, top), height).normalized())
            if limit is not None and len(rects) > limit:
                break
        return rects

    def images(self) -> List[ImageBlock]:
        return [ImageBlock(rect=r) for r in self._object_rects(_OBJ_IMAGE)]

    def drawings(self, limit: Optional[int] = None) -> List[DrawingBlock]:
        return [DrawingBlock(rect=r) for r in self._object_rects(_OBJ_PATH, limit)]

    def glyph_styles(self) -> List[GlyphStyle]:
        """
        Every printed character's centre, font name and x-height, cached.

        The centre and height come from PDFium's TIGHT glyph box (the ink),
        so an x-height letter measures the font's x-height. The font name is
        `FPDFText_GetFontInfo`'s, with any subset prefix ("ABCDEF+") removed.
        """
        if self._glyphs is not None:
            return self._glyphs
        glyphs: List[GlyphStyle] = []
        try:
            text_page = self._text_page()
            count = pdfium_raw.FPDFText_CountChars(text_page)
        except Exception:                                   # pragma: no cover
            count = 0
        height = self.size[1]
        name = ctypes.create_string_buffer(256)
        flags = ctypes.c_int()
        for index in range(count):
            glyph = _glyph_style(text_page, index, height, name, flags)
            if glyph is not None:
                glyphs.append(glyph)
        self._glyphs = glyphs
        return glyphs

    def characters(self) -> List[PrintedChar]:
        """
        Every printed character with its loose box, baseline, font and weight, cached.

        One walk over PDFium's characters. Whitespace is not returned; it
        sets `space_before` on the next printed character instead. See
        `PdfPage.characters` for why this exists beside `styled_lines`.
        """
        if self._characters is not None:
            return self._characters
        try:
            text_page = self._text_page()
            count = pdfium_raw.FPDFText_CountChars(text_page)
        except Exception:                                   # pragma: no cover
            count = 0
        height = self.size[1]
        name = ctypes.create_string_buffer(256)
        flags = ctypes.c_int()
        characters: List[PrintedChar] = []
        space_pending = False
        for index in range(count):
            character = _character_at(text_page, index)
            if _is_line_end_hyphen(text_page, index, character, characters):
                character = "-"
            if character is None or character.isspace() or not character.isprintable():
                space_pending = space_pending or (character is not None and character.isspace())
                continue
            printed = _printed_character(text_page, index, character, height, name, flags, space_pending)
            if printed is not None:
                characters.append(printed)
            space_pending = False
        self._characters = characters
        return characters

    def hangul_range_characters(self) -> List[FontedChar]:
        """
        Every character from U+AC00 to U+D7FF, with its font's evidence.

        One walk over PDFium's characters; a font program is read once per
        font on the page, and only when a character in this range uses it.
        See `PdfPage.hangul_range_characters`.
        """
        try:
            text_page = self._text_page()
            count = pdfium_raw.FPDFText_CountChars(text_page)
        except Exception:                                   # pragma: no cover
            count = 0
        fonts: dict = {}
        found: List[FontedChar] = []
        for index in range(count):
            code = pdfium_raw.FPDFText_GetUnicode(text_page, index)
            if not _HANGUL_FIRST <= code <= _HANGUL_LAST:
                continue
            name, digest, program = _font_facts(text_page, index, fonts)
            named = None
            if code >= _CUT_CODE_FIRST and program is not None:
                named = f"u{code + _PLANE_1:X}".encode("ascii") in program
            found.append(FontedChar(character=chr(code), font=name,
                                    font_sha256=digest, glyph_named=named))
        return found

    def private_use_characters(self) -> List[FontedChar]:
        """Every private-use character with its font's name (see `PdfPage`)."""
        try:
            text_page = self._text_page()
            count = pdfium_raw.FPDFText_CountChars(text_page)
        except Exception:                                   # pragma: no cover
            return []
        found: List[FontedChar] = []
        for index in range(count):
            code = pdfium_raw.FPDFText_GetUnicode(text_page, index)
            if _PRIVATE_FIRST <= code <= _PRIVATE_LAST:
                font = _font_name_and_key(text_page, index)
                found.append(FontedChar(character=chr(code), font=font[0] if font else "",
                                        font_sha256=None, glyph_named=None))
        return found

    def suspect_characters(self) -> List[SuspectChar]:
        """
        Lost symbols and maths-font Latin-1 characters on this page.

        One walk over PDFium's characters: each letter's font is counted to
        find the page's main text font, and each suspect is kept with its
        font and the text around it. Font programs are not read here (the
        font's NAME and its handle are enough), so this stays cheap.
        """
        try:
            text_page = self._text_page()
            count = pdfium_raw.FPDFText_CountChars(text_page)
        except Exception:                                   # pragma: no cover
            return []
        codes = [pdfium_raw.FPDFText_GetUnicode(text_page, index) for index in range(count)]
        text = "".join(chr(code) if code else " " for code in codes)
        letters: dict = {}
        found = []
        for index, character in enumerate(text):
            font = _font_name_and_key(text_page, index) if (
                character.isalpha() or _is_suspect(text, index)) else None
            if font is None:
                continue
            if character.isalpha() and character not in MATHS_FONT_LATIN1:
                letters[font[1]] = letters.get(font[1], 0) + 1
            else:
                found.append((index, character, font))
        main = max(letters, key=letters.get) if letters else None
        return [SuspectChar(character=character, font=name, main_font=(key == main),
                            context=_suspect_context(text, index))
                for index, character, (name, key) in found]

    def leaders(self) -> List[Rect]:
        """
        Boxes of the horizontal text runs that carry no letter or digit.

        For biology researchers: on a book's contents page the dots between a
        chapter title and its page number ("Life . . . . . 45") are printed as
        their own run of text. This finds those runs by their PAGE OBJECT, not
        by the extracted text, and that difference is the whole point:

        **pypdfium2 5.x's PDFium no longer extracts any characters from a dot
        leader** (4.30 reads it as ". . . ."), so the dots vanish from
        `text()` and `words()` alike. The text object itself is still on the
        page, with a box spanning exactly the gap. Measured on the Springer
        book's contents page (2026-11-13): the same 9 objects at the same
        positions under both versions; 4.30 reads dots, 5.15.2 reads nothing.

        Kept: text objects whose extracted text has no letter or digit, at
        least `LEADER_MIN_ASPECT` times wider than tall (a run, not one stray
        full stop). These are CANDIDATES: runs of spaces or symbol glyphs pass
        too, and `utils/contents_leaders.py` keeps only those filling the gap
        before a page number. Cost: median ~8 ms per page (one object walk).
        """
        height = self.size[1]
        text_page = self._text_page()
        rects: List[Rect] = []
        for obj in self._page.get_objects():
            if obj.type != _OBJ_TEXT:
                continue
            if any(ch.isalnum() for ch in _text_object_text(obj, text_page)):
                continue
            left, bottom, right, top = _object_bounds(obj)
            rect = flip_y(Rect(left, bottom, right, top), height).normalized()
            if rect.height > 0 and rect.width >= LEADER_MIN_ASPECT * rect.height:
                rects.append(rect)
        return rects

    def render(self, *, dpi: Optional[int] = None, max_edge: Optional[int] = None) -> Image.Image:
        scale = render_scale(self.size, dpi=dpi, max_edge=max_edge)
        bitmap = self._page.render(scale=scale)
        return _with_undrawn_images(self._page, bitmap.to_pil().convert("RGB"))


#: Image formats whose raw PDF data is a complete picture file Pillow can open.
_PICTURE_FILE_FILTERS = (["DCTDecode"], ["JPXDecode"])


def _with_undrawn_images(page, picture: Image.Image) -> Image.Image:
    """
    The rendered page with the pictures PDFium could not read put in.

    For biology researchers: some PDFs leave a required setting out of a
    figure's colour profile. Other viewers guess it; PDFium draws nothing,
    so the figure would be a white hole for every model. PDFium reports such
    an image as "colour space unknown, 0 bits per pixel"; its own JPEG is
    then taken from the PDF and laid in its place. The darker of the two
    pixels is kept, so labels printed over the figure stay
    (eval/blank_images/GATE.md). A picture that is turned, or sits inside a
    form, is left out as before.
    """
    if page.get_rotation() != 0:
        return picture
    for item in page.get_objects(filter=[_OBJ_IMAGE], max_depth=1):
        try:
            details = item.get_metadata()
            if details.colorspace != pdfium_raw.FPDF_COLORSPACE_UNKNOWN or details.bits_per_pixel:
                continue
            _lay_in(page, picture, item)
        except Exception:                        # unreadable for Pillow too: as before
            continue
    return picture


def _lay_in(page, picture: Image.Image, item) -> None:
    """Draw one unread image into `picture`, in place, if it stands upright."""
    matrix = item.get_matrix()
    upright = matrix.a > 0 and matrix.d > 0 and abs(matrix.b) < 1e-3 and abs(matrix.c) < 1e-3
    if not upright or list(item.get_filters()) not in _PICTURE_FILE_FILTERS:
        return
    figure = Image.open(io.BytesIO(bytes(item.get_data(decode_simple=False)))).convert("RGB")
    x0, y0 = _to_pixels(page, picture.size, matrix.e, matrix.f + matrix.d)
    x1, y1 = _to_pixels(page, picture.size, matrix.e + matrix.a, matrix.f)
    if x1 <= x0 or y1 <= y0:
        return
    figure = figure.resize((x1 - x0, y1 - y0), Image.Resampling.LANCZOS)
    under = picture.crop((x0, y0, x1, y1))       # outside the page counts as black
    inside = Image.new("L", picture.size, 255).crop((x0, y0, x1, y1))
    picture.paste(ImageChops.darker(under, figure), (x0, y0), inside)


def _to_pixels(page, size, x: float, y: float) -> tuple:
    """A point in PDF coordinates as a pixel of the rendered page."""
    column, row = ctypes.c_int(), ctypes.c_int()
    pdfium_raw.FPDF_PageToDevice(page, 0, 0, size[0], size[1], 0, x, y,
                                 ctypes.byref(column), ctypes.byref(row))
    return column.value, row.value


#: PDFium's code for a hyphen printed at a line end ("Lomvar\x02das").
LINE_END_HYPHEN = "\x02"


def _is_line_end_hyphen(text_page, index: int, character: Optional[str],
                        printed: List[PrintedChar]) -> bool:
    """
    Whether this character is PDFium's line-end hyphen, between two letters.

    For biology researchers: PDFium writes the hyphen that ends a line as a
    control code, not "-", although a hyphen glyph is printed there (it has a
    box at the column edge). Dropped, a name broken over a line reads
    "Lomvar das" and can no longer be matched to its reference (ledger T30).
    Kept as "-", the lines that carry it can be mended where they are joined.
    Only a code with a letter on both sides counts; one standing alone stood
    for a symbol the font lost, and stays dropped.
    """
    if character != LINE_END_HYPHEN or not printed or not printed[-1].text.isalpha():
        return False
    following = _character_at(text_page, index + 1)
    return following is not None and following.isalpha()


def _is_suspect(text: str, index: int) -> bool:
    """A lost symbol (a control character that is not a line-end hyphen
    between letters, or U+FFFD) or one of the maths-font Latin-1 characters."""
    character = text[index]
    if character in MATHS_FONT_LATIN1 or character == _REPLACEMENT:
        return True
    if ord(character) >= 32 or character in "\r\n\t":
        return False
    if character == LINE_END_HYPHEN:
        before = text[index - 1] if index else " "
        after = text[index + 1] if index + 1 < len(text) else " "
        return not (before.isalpha() and after.isalpha())
    return True


def _font_name_and_key(text_page, index: int) -> Optional[tuple]:
    """(font name without subset prefix, a key for the font on this page)."""
    text_object = pdfium_raw.FPDFText_GetTextObject(text_page, index)
    font = pdfium_raw.FPDFTextObj_GetFont(text_object) if text_object else None
    if not font:
        return None
    length = pdfium_raw.FPDFFont_GetBaseFontName(font, None, 0)
    buffer = ctypes.create_string_buffer(max(length, 1))
    pdfium_raw.FPDFFont_GetBaseFontName(font, buffer, length)
    name = buffer.value.decode("utf-8", "replace").split("+")[-1]
    return name, ctypes.cast(font, ctypes.c_void_p).value


def _suspect_context(text: str, index: int) -> str:
    """The text around a suspect, one line, a control character shown as [?]."""
    start, end = max(0, index - _CONTEXT_CHARACTERS), index + 1 + _CONTEXT_CHARACTERS
    target = text[index]
    shown = "[?]" if (ord(target) < 32 or target == _REPLACEMENT) else target

    def clean(part: str) -> str:
        return "".join(" " if ch in "\r\n\t" else ch for ch in part if ord(ch) >= 32 or ch in "\r\n\t")
    return " ".join((clean(text[start:index]) + shown + clean(text[index + 1:end])).split())


def _font_facts(text_page, index: int, fonts: dict) -> tuple:
    """
    (name, SHA-256, program bytes) of the font that draws character `index`.

    The hash and program are None when the font is not embedded: PDFium
    would hand back a substitute system font, which says nothing about this
    PDF. `fonts` caches the answer per font handle for one page.
    """
    text_object = pdfium_raw.FPDFText_GetTextObject(text_page, index)
    font = pdfium_raw.FPDFTextObj_GetFont(text_object) if text_object else None
    if not font:
        return ("", None, None)
    key = ctypes.cast(font, ctypes.c_void_p).value
    if key not in fonts:
        fonts[key] = _read_font(font)
    return fonts[key]


def _read_font(font) -> tuple:
    """The font's name without its subset prefix, and its embedded program."""
    length = pdfium_raw.FPDFFont_GetBaseFontName(font, None, 0)
    buffer = ctypes.create_string_buffer(max(length, 1))
    pdfium_raw.FPDFFont_GetBaseFontName(font, buffer, length)
    name = buffer.value.decode("utf-8", "replace").split("+")[-1]
    if not pdfium_raw.FPDFFont_GetIsEmbedded(font):
        return (name, None, None)
    size = ctypes.c_size_t(0)
    pdfium_raw.FPDFFont_GetFontData(font, None, 0, ctypes.byref(size))
    if not size.value:
        return (name, None, None)
    data = (ctypes.c_uint8 * size.value)()
    if not pdfium_raw.FPDFFont_GetFontData(font, data, size.value, ctypes.byref(size)):
        return (name, None, None)
    program = bytes(data)
    return (name, hashlib.sha256(program).hexdigest(), program)


def _character_at(text_page, index: int) -> Optional[str]:
    """The character at `index`, or None for an empty code (PDFium's 0)."""
    try:
        code = pdfium_raw.FPDFText_GetUnicode(text_page, index)
    except Exception:                                       # pragma: no cover
        return None
    return chr(code) if code else None


def _character_box(text_page, index: int) -> Optional[tuple]:
    """(left, bottom, right, top) of one character in PDF space, or None.

    The LOOSE box first (font ascent to descent, origin to advance), so every
    letter on a line has the same height and a word box does not shrink to
    its ink. A loose box with no area falls back to the tight glyph box; a
    character with neither (a generated or invisible one) has no box.
    """
    loose = pdfium_raw.FS_RECTF()
    try:
        if pdfium_raw.FPDFText_GetLooseCharBox(text_page, index, ctypes.byref(loose)):
            box = (min(loose.left, loose.right), min(loose.bottom, loose.top),
                   max(loose.left, loose.right), max(loose.bottom, loose.top))
            if box[2] > box[0] and box[3] > box[1]:
                return box
        left, right, bottom, top = (ctypes.c_double() for _ in range(4))
        if pdfium_raw.FPDFText_GetCharBox(text_page, index, ctypes.byref(left), ctypes.byref(right),
                                          ctypes.byref(bottom), ctypes.byref(top)):
            box = (left.value, bottom.value, right.value, top.value)
            if box[2] > box[0] or box[3] > box[1]:
                return box
    except Exception:                                       # pragma: no cover
        pass
    return None


def _on_one_line(previous: tuple, current: tuple) -> bool:
    """Whether two character boxes sit on one printed line, horizontal or sideways.

    On one horizontal line two letters share their height; on one sideways
    line they share their width. Sharing more than half of the smaller extent
    on EITHER axis counts as one line (eval/word_boxes/GATE.md, Addendum 1).
    """
    def shared(low_a, high_a, low_b, high_b) -> bool:
        overlap = min(high_a, high_b) - max(low_a, low_b)
        return overlap > 0.5 * min(high_a - low_a, high_b - low_b)

    return (shared(previous[1], previous[3], current[1], current[3])
            or shared(previous[0], previous[2], current[0], current[2]))


#: Letters whose glyph height is the font's x-height (see utils/text_style.py).
_X_HEIGHT_LETTERS = frozenset("acemnorsuvwxz")


def _glyph_style(text_page, index: int, page_height: float,
                 name, flags) -> Optional[GlyphStyle]:
    """One character as a GlyphStyle, or None for whitespace and unreadables."""
    character = _character_at(text_page, index)
    if character is None or character.isspace():
        return None
    try:
        left, right, bottom, top = (ctypes.c_double() for _ in range(4))
        pdfium_raw.FPDFText_GetCharBox(text_page, index, ctypes.byref(left),
                                       ctypes.byref(right), ctypes.byref(bottom),
                                       ctypes.byref(top))
        length = pdfium_raw.FPDFText_GetFontInfo(text_page, index, name, 256,
                                                 ctypes.byref(flags))
    except Exception:                                       # pragma: no cover
        return None
    font = name.raw[:max(length - 1, 0)].decode("latin-1").split("+")[-1]
    x_height = (top.value - bottom.value) if character in _X_HEIGHT_LETTERS else None
    return GlyphStyle(x=(left.value + right.value) / 2,
                      y=page_height - (bottom.value + top.value) / 2,
                      font=font, x_height=x_height)


def _printed_character(text_page, index: int, character: str, page_height: float,
                       name, flags, space_before: bool) -> Optional[PrintedChar]:
    """One character as a PrintedChar (top-left coordinates), or None if it has no box or origin."""
    box = _character_box(text_page, index)
    origin = _character_baseline(text_page, index)
    if box is None or origin is None:
        return None
    try:
        length = pdfium_raw.FPDFText_GetFontInfo(text_page, index, name, 256, ctypes.byref(flags))
        weight = pdfium_raw.FPDFText_GetFontWeight(text_page, index)
    except Exception:                                       # pragma: no cover
        length, weight = 0, 0
    font = name.raw[:max(length - 1, 0)].decode("latin-1").split("+")[-1]
    rect = flip_y(Rect(box[0], box[1], box[2], box[3]), page_height).normalized()
    return PrintedChar(text=character, rect=rect, baseline=page_height - origin, font=font,
                       weight=float(weight) if weight and weight > 0 else 0.0,
                       space_before=space_before,
                       turned=bool(_character_is_turned(text_page, index)))


def _character_baseline(text_page, index: int) -> Optional[float]:
    """
    The y of a character's ORIGIN (the point on its baseline), in PDF space.

    Unlike a box top, a baseline does not depend on the font's ascent: a
    degree sign, a symbol-font minus or a bold label sit on the same baseline
    as their line, while their boxes start up to ~2 pt higher. Identical
    under pypdfium2 4.30 and 5.x (measured, book p21).
    """
    try:
        x, y = ctypes.c_double(), ctypes.c_double()
        if not pdfium_raw.FPDFText_GetCharOrigin(text_page, index,
                                                 ctypes.byref(x), ctypes.byref(y)):
            return None
    except Exception:                                       # pragma: no cover
        return None
    return y.value


def _character_is_turned(text_page, index: int) -> Optional[bool]:
    """Whether a character is set more than 45 degrees from upright, or None if PDFium cannot say.

    PDFium reports the angle in radians: 0 for ordinary text, about 1.57 (a
    quarter turn) for the "Downloaded from ..." stamp down a margin. It
    returns -1 when it has no answer, which must not be read as an angle.
    """
    try:
        angle = pdfium_raw.FPDFText_GetCharAngle(text_page, index)
    except Exception:                                       # pragma: no cover
        return None
    if angle is None or angle < 0:
        return None
    return abs(math.sin(angle)) > math.sin(math.radians(45))


def _close_word(words: List[Word], letters: List[str], boxes: List[tuple],
                turns: List[bool], origins: List[float], page_height: float) -> None:
    """Turn the letters gathered so far into a Word (box = union of its letters), then reset.

    A word none of whose letters has a box keeps its text, placed as a
    zero-size box where the previous word ended, so text is never lost. The
    word is `rotated` when most of its letters are turned; None when PDFium
    gave no angle for any of them. Its `baseline` is its FIRST letter's
    origin (top-left coordinates), so a raised or lowered character later in
    the word does not move it: "R2" and "Rbp" sit where their R sits. Both
    alternatives were measured and failed: the median put "R2" halfway to its
    subscript, and the most common origin put "Rbp" ON its subscript; either
    way the word left its line ("... in the R2 position" split in two, NMR
    Fig. 5). A word that STARTS raised (a bare superscript citation) is a true
    fragment, folded back by `figure_label_pass`. None when PDFium gave none.
    """
    baseline = (page_height - origins[0]) if origins else None
    rotated = (sum(turns) > len(turns) / 2) if turns else None
    if letters:
        if boxes:
            union = Rect(min(b[0] for b in boxes), min(b[1] for b in boxes),
                         max(b[2] for b in boxes), max(b[3] for b in boxes))
            rect = flip_y(union, page_height).normalized()
        elif words:
            last = words[-1].rect
            rect = Rect(last.x1, last.y0, last.x1, last.y1)
        else:
            rect = Rect(0.0, 0.0, 0.0, 0.0)
        words.append(Word(text="".join(letters), rect=rect, rotated=rotated,
                          baseline=baseline))
    letters.clear()
    turns.clear()
    boxes.clear()
    origins.clear()


def _text_object_text(obj, text_page) -> str:
    """
    The text PDFium extracts from one text object ("" when it extracts none).

    Called twice on purpose: once with no buffer to learn the length (in
    UTF-16 units, including the terminating zero), then to fill the buffer.
    """
    try:
        length = pdfium_raw.FPDFTextObj_GetText(obj.raw, text_page.raw, None, 0)
        if length <= 1:
            return ""
        buffer = ctypes.create_string_buffer(length * 2)
        pdfium_raw.FPDFTextObj_GetText(
            obj.raw, text_page.raw,
            ctypes.cast(buffer, ctypes.POINTER(pdfium_raw.FPDF_WCHAR)), length)
    except Exception:                                       # pragma: no cover
        return ""
    return buffer.raw.decode("utf-16-le", errors="replace").rstrip("\x00")


def _object_bounds(obj) -> tuple:
    """(left, bottom, right, top) of a page object, on pypdfium2 4.x and 5.x alike.

    pypdfium2 5.0 renamed `PdfObject.get_pos()` to `get_bounds()` with no
    fallback. `requirements.txt` allowed any version >= 4.24, so a fresh
    install of v6.3.0 got 5.x and the page classifier crashed on EVERY page
    (`'PdfImage' object has no attribute 'get_pos'`). Found 2026-11-13.
    """
    if hasattr(obj, "get_bounds"):
        return obj.get_bounds()
    return obj.get_pos()


class PyPdfiumDocument:
    """An open PDF held by a single PDFium document handle."""

    def __init__(self, path: Path | str) -> None:
        self._doc = pdfium.PdfDocument(str(path))
        self._path = Path(path)

    @property
    def page_count(self) -> int:
        return len(self._doc)

    def page(self, index: int) -> PyPdfiumPage:
        return PyPdfiumPage(self._doc[index], index)

    def pages(self) -> Iterator[PyPdfiumPage]:
        for index in range(self.page_count):
            yield self.page(index)

    def close(self) -> None:
        self._doc.close()

    def __enter__(self) -> "PyPdfiumDocument":
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    def __repr__(self) -> str:
        return f"PyPdfiumDocument({self._path.name!r}, pages={self.page_count})"


class PyPdfiumBackend:
    """The permissively-licensed backend. See the module docstring."""

    @property
    def name(self) -> str:
        return "pypdfium2"

    @property
    def licence(self) -> str:
        return "Apache-2.0 OR BSD-3-Clause"

    def open(self, path: Path | str) -> PyPdfiumDocument:
        return PyPdfiumDocument(path)
