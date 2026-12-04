#!/usr/bin/env python3
"""
PyMuPDF (`fitz`) implementation of the PDF interface.

**Licence warning: PyMuPDF is AGPL-3.0** (or a paid Artifex licence). It is the
fastest option and is what V5 used, so it remains the default for local work —
but it cannot ship in a closed-source or hosted product without resolving that.
See `pypdfium_backend.py` for the permissive alternative and CLAUDE.md for the
project rule.

PyMuPDF already uses a top-left origin, so no coordinate flipping is needed here.
"""

from __future__ import annotations

from dataclasses import replace
from pathlib import Path
from typing import Iterator, List, Optional

from PIL import Image

from .base import (
    DrawingBlock,
    GlyphStyle,
    ImageBlock,
    LEADER_MIN_ASPECT,
    PrintedChar,
    Rect,
    group_characters_into_lines,
    styled_line_from_characters,
    StyledLine,
    Word,
    render_scale,
    vertical_direction_from_steps,
    words_in_rect,
)

try:
    import fitz  # PyMuPDF
except ImportError as exc:  # pragma: no cover
    raise ImportError(
        "PyMuPDF is not installed. It is AGPL-3.0 and deliberately not listed in "
        "requirements.txt — install it explicitly, or use the pypdfium2 backend."
    ) from exc


# Bit 4 of a PyMuPDF span's `flags` marks a bold face. Named because a
# bare `1 << 4` in the middle of a character walk is unreadable.
_BOLD_FLAG = 1 << 4

class PyMuPdfPage:
    """One page, backed by a `fitz.Page`."""

    def __init__(self, page: "fitz.Page", index: int) -> None:
        self._page = page
        self._index = index
        self._words: Optional[List[Word]] = None
        self._characters: Optional[List[PrintedChar]] = None

    @property
    def number(self) -> int:
        return self._index

    @property
    def size(self) -> tuple[float, float]:
        rect = self._page.rect
        return (rect.width, rect.height)

    def text(self) -> str:
        return self._page.get_text("text")

    def words(self) -> List[Word]:
        """
        Word boxes from PyMuPDF's `get_text("words")`.

        Cached because the coverage check and caption extraction both want them,
        and re-parsing the page for each is pure waste.
        """
        if self._words is None:
            self._words = [
                Word(text=item[4], rect=Rect(item[0], item[1], item[2], item[3]))
                for item in self._page.get_text("words")
            ]
        return self._words


    def styled_lines(self) -> List[StyledLine]:
        """
        Typeset lines with cap-height, weight and case, from `rawdict` spans.

        **`cap_height` is deliberately left at 0.0 ("unknown") on this
        backend, and that is a library limitation rather than an omission.**
        Cap-height means the ink height of a capital glyph, which is what
        makes an ALL-CAPS heading comparable with mixed-case prose. PyMuPDF
        reports every character's box as the whole LINE box -- `rawdict` and
        `get_texttrace()` both give 'C' and 'o' the identical height -- so
        the measurement simply is not available here. pypdfium2's
        `FPDFText_GetCharBox` does give ink boxes, and pypdfium2 is the
        shipping backend.

        Emitting `span["size"]` in its place was rejected: it is the true
        point size, which is a DIFFERENT quantity, and a consumer comparing
        it against pypdfium2's cap heights would be comparing two things that
        happen to share a field name. `weight` and `caps_fraction` are
        computed identically on both backends and do agree.
        """
        try:
            raw = self._page.get_text("rawdict")
        except Exception:                                   # pragma: no cover
            return []

        height = self.size[1]
        lines: List[StyledLine] = []
        for block in raw.get("blocks", []):
            for line in block.get("lines", []):
                chars = []
                for span in line.get("spans", []):
                    weight = 700.0 if span.get("flags", 0) & _BOLD_FLAG else 400.0
                    for char in span.get("chars", []):
                        character = char.get("c") or ""
                        if not character or not character.isprintable():
                            continue
                        x0, y0, x1, y1 = char.get("bbox", (0, 0, 0, 0))
                        chars.append({
                            "ch": character,
                            "x0": x0, "x1": x1,
                            # rawdict is already top-left origin, and the
                            # helper expects a bottom-up box, so flip here.
                            "y0": height - y1, "y1": height - y0,
                            "weight": weight,
                        })
                built = styled_line_from_characters(chars, height)
                if built is not None:
                    # See the docstring: this backend cannot measure ink
                    # height, so it must not claim to.
                    lines.append(replace(built, cap_height=0.0))
        return lines

    def suspect_characters(self) -> list:
        """[] always: the wrong-character flags read PDFium's characters only."""
        return []

    def hangul_range_characters(self) -> list:
        """
        [] always: the cut-code repair reads PDFium's evidence only.

        PyMuPDF decodes text in its own way; whether it ever cuts a maths
        code short has not been measured, so nothing here claims it does.
        """
        return []

    def characters(self) -> List[PrintedChar]:
        """
        Every printed character from `rawdict`, with its baseline (the span
        origin's y), font and weight, cached. PyMuPDF's character boxes are
        whole-line boxes (see `styled_lines`), which is what a loose box is.
        A span is turned when its writing direction is not left-to-right.
        """
        if self._characters is not None:
            return self._characters
        try:
            raw = self._page.get_text("rawdict")
        except Exception:                                   # pragma: no cover
            raw = {}
        characters: List[PrintedChar] = []
        for block in raw.get("blocks", []):
            for line in block.get("lines", []):
                turned = abs(line.get("dir", (1.0, 0.0))[1]) > 0.7
                space_pending = True
                for span in line.get("spans", []):
                    weight = 700.0 if span.get("flags", 0) & _BOLD_FLAG else 400.0
                    font = span.get("font", "").split("+")[-1]
                    for char in span.get("chars", []):
                        character = char.get("c") or ""
                        if not character or character.isspace() or not character.isprintable():
                            space_pending = True
                            continue
                        x0, y0, x1, y1 = char.get("bbox", (0, 0, 0, 0))
                        characters.append(PrintedChar(
                            text=character, rect=Rect(x0, y0, x1, y1),
                            baseline=char.get("origin", (x0, y1))[1], font=font,
                            weight=weight, space_before=space_pending, turned=turned))
                        space_pending = False
        self._characters = characters
        return characters

    def text_in(self, rect: Rect) -> str:
        return " ".join(w.text for w in words_in_rect(self.words(), rect))

    def vertical_text_direction(self, rect: Rect) -> str:
        """
        "up", "down" or "" for the vertical text inside `rect`.

        `rawdict` already lists each line's characters in reading order, with
        top-left-origin boxes, so the steps between neighbouring letters can
        be taken directly. The vote is `vertical_direction_from_steps`, the
        same rule the PDFium backend uses.
        """
        try:
            raw = self._page.get_text("rawdict")
        except Exception:                                   # pragma: no cover
            return ""
        steps = []
        for block in raw.get("blocks", []):
            for line in block.get("lines", []):
                previous = None
                for span in line.get("spans", []):
                    for char in span.get("chars", []):
                        x0, y0, x1, y1 = char.get("bbox", (0, 0, 0, 0))
                        centre = ((x0 + x1) / 2, (y0 + y1) / 2)
                        inside = (rect.x0 <= centre[0] <= rect.x1
                                  and rect.y0 <= centre[1] <= rect.y1)
                        if not (char.get("c") or "").isalnum() or not inside:
                            previous = None
                            continue
                        if previous is not None:
                            steps.append((centre[0] - previous[0], centre[1] - previous[1]))
                        previous = centre
        return vertical_direction_from_steps(steps)

    def images(self) -> List[ImageBlock]:
        """
        Embedded raster images, located by their placement on the page.

        `get_image_info` gives the on-page bbox directly, which is what we want —
        `get_images` would give the resource entries without placement.
        """
        blocks: List[ImageBlock] = []
        for info in self._page.get_image_info():
            bbox = info.get("bbox")
            if bbox:
                blocks.append(ImageBlock(rect=Rect(*bbox).normalized()))
        return blocks

    def glyph_styles(self) -> List[GlyphStyle]:
        """
        Every printed character's centre and font name, from `rawdict`.

        x_height is None: PyMuPDF's character boxes are LOOSE (ascent to
        descent), so they cannot measure an x-height. The typography rules
        then work from font names alone, which is all a local-development
        backend needs.
        """
        glyphs: List[GlyphStyle] = []
        for block in self._page.get_text("rawdict").get("blocks", []):
            for line in block.get("lines", []):
                for span in line.get("spans", []):
                    font = (span.get("font") or "").split("+")[-1]
                    for char in span.get("chars", []):
                        if (char.get("c") or " ").isspace():
                            continue
                        x0, y0, x1, y1 = char["bbox"]
                        glyphs.append(GlyphStyle(x=(x0 + x1) / 2, y=(y0 + y1) / 2,
                                                 font=font))
        return glyphs

    def leaders(self) -> List[Rect]:
        """
        Boxes of the horizontal text runs that carry no letter or digit.

        PyMuPDF reads dot leaders as words (".", ". . ."), so a leader is the
        union of the letterless words on one typeset line, kept when it is at
        least `LEADER_MIN_ASPECT` times wider than tall. See the pypdfium2
        backend for why this is a separate call from `words()`.
        """
        runs: dict = {}
        for item in self._page.get_text("words"):
            text, block, line = item[4], item[5], item[6]
            if any(ch.isalnum() for ch in text):
                continue
            box = Rect(item[0], item[1], item[2], item[3])
            key = (block, line)
            if key in runs:
                old = runs[key]
                box = Rect(min(old.x0, box.x0), min(old.y0, box.y0),
                           max(old.x1, box.x1), max(old.y1, box.y1))
            runs[key] = box
        return [rect for rect in runs.values()
                if rect.height > 0 and rect.width >= LEADER_MIN_ASPECT * rect.height]

    def drawings(self, limit: Optional[int] = None) -> List[DrawingBlock]:
        # PyMuPDF builds its whole drawing list in one call, so `limit` caps
        # what we keep, not what it reads. Local development only (AGPL).
        blocks: List[DrawingBlock] = []
        for drawing in self._page.get_drawings():
            bbox = drawing.get("rect")
            if bbox is not None:
                blocks.append(DrawingBlock(rect=Rect(bbox.x0, bbox.y0, bbox.x1, bbox.y1).normalized()))
                if limit is not None and len(blocks) > limit:
                    break
        return blocks

    def render(self, *, dpi: Optional[int] = None, max_edge: Optional[int] = None) -> Image.Image:
        scale = render_scale(self.size, dpi=dpi, max_edge=max_edge)
        pixmap = self._page.get_pixmap(matrix=fitz.Matrix(scale, scale), alpha=False)
        return Image.frombytes("RGB", (pixmap.width, pixmap.height), pixmap.samples)


class PyMuPdfDocument:
    """An open PDF held by a single `fitz.Document` handle."""

    def __init__(self, path: Path | str) -> None:
        self._doc = fitz.open(str(path))
        self._path = Path(path)

    @property
    def page_count(self) -> int:
        return self._doc.page_count

    def page(self, index: int) -> PyMuPdfPage:
        return PyMuPdfPage(self._doc[index], index)

    def pages(self) -> Iterator[PyMuPdfPage]:
        for index in range(self.page_count):
            yield self.page(index)

    def close(self) -> None:
        self._doc.close()

    def __enter__(self) -> "PyMuPdfDocument":
        return self

    def __exit__(self, *exc: object) -> None:
        self.close()

    def __repr__(self) -> str:
        return f"PyMuPdfDocument({self._path.name!r}, pages={self.page_count})"


class PyMuPdfBackend:
    """Fast, feature-rich, and AGPL-3.0. See the module docstring."""

    @property
    def name(self) -> str:
        return "pymupdf"

    @property
    def licence(self) -> str:
        return "AGPL-3.0-or-later"

    def open(self, path: Path | str) -> PyMuPdfDocument:
        return PyMuPdfDocument(path)
