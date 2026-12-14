#!/usr/bin/env python3
"""
Read a figure legend to its end when it runs over a page break.

For biology researchers: a long legend often does not fit under its figure.
The journal then prints the rest on the NEXT page, and until v6.13.0 the
stored caption simply stopped at the foot of the first page. Three ways of
printing it, all seen in the corpus (eval/cut_captions/GATE.md):

    PLOS          no notice at all; the legend goes on at the top of the next
                  page, in the same small type, above the article's text
    Cell Press    "(legend continued on next page)"; the rest stands at the
                  foot (or top) of the next page
    eLife         "Figure 1 continued on next page", then "Figure 1 continued"
                  at the top of the next page

THE TRAP: gluing somebody else's small print (a table note, another figure's
legend) onto a caption. So a continuation is looked for only with evidence on
the FIRST page (a printed notice; or the legend is the last thing on its page
and stops in mid-sentence), and is accepted on the next page only when it is
set in the legend's own font and size, opens with no figure label of its own,
and does not follow on from another legend's lines.
"""

from __future__ import annotations

import os
import re
from dataclasses import dataclass
from typing import Any, Callable, Dict, List, Optional, Sequence, Tuple

from src.processing.utils import figure_label_pass as label_pass
from src.processing.utils.figure_label_pass import LabelLine
from src.processing.utils.figure_labels import parse_printed_label
from src.processing.utils.text_normalization import normalize_harvested_text

#: One text line: (text, x0, y0, x1, y1), page units.
Line = Tuple[str, float, float, float, float]

#: "(legend continued on next page)", "Figure 1 continued on next page",
#: and Frontiers' "(Continued)".
NOTICE = re.compile(r"\(?\s*(?:(?:figure\s+)?legend|fig(?:ure|\.)?\s*\d+)?\s*"
                    r"continue[sd]\s+on\s+(?:the\s+)?(?:next|following)\s+page\s*\.?\s*\)?"
                    r"|\(\s*continued\s*\)\s*$", re.I)

#: "Figure 1 continued", the heading over the rest of the legend (eLife).
RESUMES = re.compile(r"^\W*(?:fig(?:ure|\.)?)\s*\.?\s*\d+\S*\s*[.,:(]?\s*(?:continued|cont\.?|cont[’']d)\W*$", re.I)

#: Lines starting lower than this share of the page are its footer; lines
#: starting higher than HEADER_SHARE are its running header.
FOOTER_SHARE = 0.93
HEADER_SHARE = 0.08
#: Without a printed notice the rest must open the next page: above this.
TOP_SHARE = 0.20

#: Letters that must agree at the end of the stored caption and of the text
#: layer's reading before anything is added (`same_ending`).
ENDING_CHARS = 24

#: Share of a short caption that must agree from the start (`begins_the_same`).
SAME_START_SHARE = 0.6

#: A legend runs over at most this many page breaks.
MAX_PAGE_BREAKS = 3


@dataclass(frozen=True)
class PageText:
    """One page as the caption reader needs it."""

    lines: Sequence[Line]
    typography: Any
    height: float


#: page number (1-based) -> its text, or None past the end or without a text layer.
PageReader = Callable[[int], Optional[PageText]]


def read_legend(label_line: LabelLine, page_number: int,
                read_page: PageReader) -> Tuple[str, str]:
    """
    A legend in full: the part on its own page, and the part after the break.

    Args:
        label_line: the legend's opening line ("Fig 2. Control of ...").
        page_number: the page that line is printed on (1-based).
        read_page: gives a page's text.

    Returns:
        (text on its own page, text on the following pages); the second is ""
        when the legend ends on its own page. ("", "") without a text layer.
    """
    page = read_page(page_number)
    if page is None:
        return "", ""
    taken = label_pass.harvest_caption_lines(label_line, page.lines, page.typography)
    taken = [line for line in taken if not NOTICE.fullmatch(line[0].strip())]
    own, rest = label_pass.join_caption_lines(taken), []
    for step in range(1, MAX_PAGE_BREAKS + 1):
        following = read_page(page_number + step)
        if page is None or following is None or page.typography is None or not taken:
            break
        notice = has_notice(page, taken[-1])
        if not notice and not stands_at_the_foot(page, taken[-1]):
            break
        # A finished sentence at the foot may be the legend's end: then only
        # PLOS's own link under the rest ("...g003" for Fig 3) proves there is more.
        finished = not notice and bool(label_pass.SENTENCE_END.search(taken[-1][0]))
        taken = continuation_lines(page, taken, following, label_line.key, notice, finished)
        if not taken:
            break
        rest.append(without_label(label_pass.join_caption_lines(taken), label_line.key))
        page = following
    return own, " ".join(rest)


def extend_captions_over_page_breaks(figures_by_page: Dict[int, List[dict]],
                                     read_page: PageReader) -> int:
    """
    Add the rest of the legend to every stored caption that stops at a page break.

    A caption is touched only when the text layer's reading of the same legend
    ends exactly where the stored caption ends, so the addition is the next
    words of the same text; or when the stored caption is the first part of
    that reading (`is_truncation_of`). The second case is a page with several
    crops where the label pass paired the legend with only one of them.

    Args:
        figures_by_page: page number -> that page's figure records (changed in
            place).
        read_page: gives a page's text.

    Returns:
        How many figure records were extended.
    """
    extended = 0
    for number, figures in figures_by_page.items():
        page = read_page(number)
        if page is None or page.typography is None:
            continue
        starts = label_pass.find_label_lines(page.lines)
        rests: Dict[int, Tuple[str, str]] = {}
        for figure in figures:
            for index, start in enumerate(starts):
                if not figure.get("label_key") or start.key != figure["label_key"]:
                    continue
                if index not in rests:
                    rests[index] = read_legend(start, number, read_page)
                own, rest = rests[index]
                stored = NOTICE.sub("", figure.get("caption") or "").rstrip()
                if same_ending(stored, own):
                    whole = f"{stored} {rest}" if rest else ""
                else:
                    whole = f"{own} {rest}" if begins_the_same(stored, own) else ""
                if whole:
                    figure["caption"] = normalize_harvested_text(whole.strip())
                    extended += 1
                    break
    return extended


# --- helpers (after the main function, per CLAUDE.md) ------------------------

def same_ending(stored: str, own: str) -> bool:
    """Whether the two texts end in the same characters (spaces ignored)."""
    ends = [re.sub(r"\W+", "", normalize_harvested_text(text)).lower()[-ENDING_CHARS:]
            for text in (stored, own)]
    return len(ends[0]) >= ENDING_CHARS // 2 and ends[0] == ends[1]


def begins_the_same(stored: str, own: str) -> bool:
    """`is_truncation_of`, and most of the stored text really agrees: for a
    short caption the truncation test alone allows a different text."""
    keys = [_comparison_key(normalize_harvested_text(text)) for text in (stored, own)]
    agreeing = len(os.path.commonprefix(keys))
    return is_truncation_of(stored, own) and agreeing >= SAME_START_SHARE * len(keys[0])


def is_bracketed_citation(text: str) -> bool:
    """A sentence's end that cites a figure ("Fig. 15). Remarkably, ..."), no caption."""
    return bool(re.match(r"^\D{0,12}\d+[a-z]?\s*[)\],]", text))


def has_notice(page: PageText, last: Line) -> bool:
    """Whether "continued on next page" is printed under the legend's last line."""
    return any(NOTICE.search(line[0]) and line[2] >= last[2] - 1.0
               and line[2] - last[4] <= 4 * (last[4] - last[2])
               for line in page.lines)


def stands_at_the_foot(page: PageText, last: Line) -> bool:
    """The legend is the last thing on its page."""
    footer = FOOTER_SHARE * page.height
    return all(line[2] >= footer for line in page.lines if line[2] > last[4] - 1.0)


def continuation_lines(page: PageText, taken: Sequence[Line], following: PageText,
                       key: Optional[str], notice: bool, needs_link: bool = False) -> List[Line]:
    """The legend's lines on the next page, [] when nothing there is safely its own."""
    legend = legend_style(page, taken)
    if legend is None:
        return []
    lines = label_pass.join_split_rows(following.lines)
    heading = next((line for line in lines if RESUMES.match(line[0].strip())
                    and parse_printed_label(line[0].strip())[1] == key), None)
    blocks = []
    for line in lines:
        if not opens_a_block(line, lines, following, legend, heading, key if notice else None):
            continue
        if heading is None and not notice and not opens_the_page(line, lines, following):
            continue
        block = [line] + label_pass._walk_caption_column(
            line[1:], label_pass._lines_below(LabelLine(line[0], "", "", line[1:]), lines),
            following.typography, following.typography.style_in(line[1:]),
            label_pass.MAX_CAPTION_LINES, line[0])
        if needs_link and not figure_link_below(block[-1], lines, key):
            continue
        blocks.append([part for part in block if not NOTICE.fullmatch(part[0].strip())])
        if heading is not None:
            break
    return max(blocks, key=lambda block: sum(len(part[0]) for part in block), default=[])


def figure_link_below(last: Line, lines: Sequence[Line], key: Optional[str]) -> bool:
    """PLOS prints each figure's own link right under its legend: "...1011454.g003"."""
    number = re.search(r"\d+$", key or "")
    below = [line for line in lines if line[2] > last[2] + 1.0 and line[2] - last[4] <= 2 * (last[4] - last[2])]
    return number is not None and any(
        (link := re.search(r"doi\.org/\S+\.g(\d+)\s*$", line[0])) and int(link.group(1)) == int(number.group())
        for line in below)


def legend_style(page: PageText, taken: Sequence[Line]):
    """The type of the legend's last line that can be measured."""
    for line in reversed(taken):
        style = page.typography.style_in(line[1:])
        if style is not None and style.x_height:
            return style
    return None


def without_label(text: str, key: Optional[str]) -> str:
    """The rest of a legend without its reprinted label ("FIGURE 1 | analysis and ...")."""
    if parse_printed_label(text)[1] != key:
        return text
    return re.sub(r"^.*?\d+\s*[|.:]?\s*", "", text, count=1)


def opens_a_block(line: Line, lines: Sequence[Line], page: PageText, legend, heading,
                  reprinted: Optional[str] = None) -> bool:
    """
    Whether `line` can be the first line of the legend's rest.

    `reprinted`: after a printed notice, the figure's own key; Frontiers sets
    the label again before the rest.
    """
    if not label_pass._in_style(page.typography, line[1:], legend):
        return False
    if RESUMES.match(line[0].strip()):
        return False
    if heading is not None:
        return line[2] > heading[2]
    if not HEADER_SHARE * page.height <= line[2] < FOOTER_SHARE * page.height:
        return False                # the running header and foot can be in the legend's type
    label = parse_printed_label(label_pass.ORNAMENT_PREFIX.sub("", line[0]))[1]
    if label:
        return label == reprinted
    return not label_pass._continues_a_line_above(line, lines, page.typography, legend)


def opens_the_page(line: Line, lines: Sequence[Line], page: PageText) -> bool:
    """Only the running header stands above `line`."""
    if line[2] > TOP_SHARE * page.height:
        return False
    return all(other[2] < HEADER_SHARE * page.height for other in lines
               if other[2] < line[2] - 1.0)


#: How many trailing characters of the stored caption may disagree with the
#: text-layer caption and still count as "the same caption, cut short".
#: MEASURED on the 101 stored figures (session 30, eval/caption_source/GATE.md):
#: the six real truncations diverge by 0 to 16 characters (a title with no
#: body, or a box whose last words are a stray fragment), while the first
#: interleaved-column caption in the book diverges by 59. 30 sits between them.
MAX_DIVERGENT_TAIL = 30


def is_truncation_of(stored: str, harvested: str) -> bool:
    """
    True when `stored` is the first part of `harvested`, cut short.

    For biology researchers: the detector's caption box sometimes holds only the
    figure's TITLE ("Figure 7 Preferences for ring conformation in proline"),
    or stops mid-caption, while the text layer holds the whole legend (panels
    A to E, abbreviations). Taking the longer text is only safe when it is the
    SAME text continued, so the test is how far the two agree from the start:
    a truncated caption agrees right to its end, whereas a two-column book
    caption interleaved with body prose disagrees early and is left alone.

    Args:
        stored: the caption the figure already carries.
        harvested: the caption read from the text layer.

    Returns:
        True if the harvested caption is longer and the stored one tracks it to
        within `MAX_DIVERGENT_TAIL` characters of its end.
    """
    if is_bracketed_citation(stored):
        return False
    stored_key = _comparison_key(stored)
    harvested_key = _comparison_key(normalize_harvested_text(harvested))
    if len(harvested_key) <= len(stored_key):
        return False
    agreeing = len(os.path.commonprefix([stored_key, harvested_key]))
    if len(stored_key) - agreeing <= MAX_DIVERGENT_TAIL:
        return True
    return _ends_inside(stored, harvested)


def _ends_inside(stored: str, harvested: str) -> bool:
    """
    The stored caption's last words stand in the harvested one at the same depth.

    For biology researchers: a superscript read in a different order ("Ca2+ e"
    against "Ca2+e") makes the two copies part early though the rest agrees.
    Letters and digits only are compared. When columns were interleaved, the
    foreign text pushes the last words deeper, beyond `MAX_DIVERGENT_TAIL`.
    """
    stored_key, harvested_key = (re.sub(r"[\W_]+", "", text).lower() for text in (stored, harvested))
    tail = stored_key[-MAX_DIVERGENT_TAIL:]
    if len(stored_key) < 2 * MAX_DIVERGENT_TAIL or stored_key[:12] != harvested_key[:12]:
        return False
    expected = len(stored_key) - len(tail)
    found = harvested_key.find(tail, max(0, expected - MAX_DIVERGENT_TAIL))
    return 0 <= found <= expected + MAX_DIVERGENT_TAIL


def _comparison_key(text: str) -> str:
    """Lower-case text with all whitespace removed, so line breaks and
    hyphenation spaces cannot make two copies of one caption look different."""
    return re.sub(r"\s+", "", text).lower()
