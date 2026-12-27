#!/usr/bin/env python
"""Figure and table legends the page body still holds (fix T-LG).

For biology researchers: a figure's or table's legend belongs to its record
(`metadata.figures` / `metadata.tables`), and the page's `body` should not
carry it twice. `page_body._caption_spans` finds a legend only when the page
text writes it the same way the record does: the record's first and last six
words, looked up word for word. That fails in three measured ways (gate
`eval/legends_in_body/GATE.md`):

1. **Maths written differently.** The record's caption comes from the PDF's
   text layer ("T1 analysis", "unit twist κ"); the vision model's reading of
   the same page writes the legend with LaTeX ("$T_1$ analysis", "unit twist
   $\\kappa$"). The exact six-word head then matches only inside Prajnya's
   own placeholder comment, which repeats the caption, and is rejected there.
2. **Record on another page.** The legend can print on the page after its
   figure's record; only the page's own records were tried.
3. **Legend split across two pages.** The legend continues on the next page,
   often under a "Fig. 13.1 (continued)" / "Figure 1. Continued" /
   "Fig. 6—Cont'd" line; the record's tail is on the next page, so the tail
   never matches.

This module adds the missing legends as `caption` spans, after the existing
pass, with the same merge rule: a span already marked on the page (a
placeholder, a table, the old pass's caption) always wins, and nothing
overlaps. The comparison is plain (`_plain_words`): LaTeX marks, backslash
commands and tokens carrying any character outside letters and digits are
dropped on both sides, so "$T_1$" and "T1", "κ" and nothing compare equal.
No model name and no file path appears in a span; every caption span that
can be tied to records carries their ids (`figure_ids` / `table_ids`).

Guards learned from real pages (round 2 of the review):

- A legend's end never passes the start of the next span already taken or
  placed after it: a vision model writes the legend, ONE newline, then
  Prajnya's placeholder comment (which repeats the caption), so the walk
  stops at the comment instead of running into it and losing the span.
- A continuation with no "continued" word is accepted only for a record the
  PREVIOUS page split (its legend ran to the page's end there), only at the
  page's first non-furniture text, and only when the record's tail follows
  on this page: a page of running prose that happens to quote eight words of
  some nearby caption is not wiped.
- "continued" / "Cont'd" counts only as a label word (in parentheses, or
  followed by the end of the line, ".", ":", "|", "—" or ")"): "Fig. 3
  continued to rise in all samples" is running text.
- A span placed WITHOUT the record's tail (a split legend marked to the
  page's end, a continuation to a blank line or the page's end) is rejected
  when it is longer than the record's caption times 1.3 plus 200
  characters: a legend cannot be much longer than its own record.
- Supplementary labels ("Fig. S1", "Table S3") continue legends too.

Round 4 (Opus, after the round-3 replay):

- A plain word holding a LaTeX command is dropped whole ("$\\phi^2$").
- On a model-read page a paragraph that opens with a heading line never
  joins the legend: a record caption that ran on into the article must not
  pull the next section out of the body.
- On a text-layer page, a legend whose record caption stops mid-sentence
  (the record kept only its first lines) runs on to the page's end, before
  furniture: the text layer appends legends after the last running line.
- eLife's "Figure N continued on next page" stub is marked also when glued
  to the end of the legend's last line, and it announces the continuation:
  the next page's "Figure N continued" legend is then not held to the size
  guard (the record holds only the first page's part of the legend).
"""
from __future__ import annotations

import re
import unicodedata
from bisect import bisect_left
from typing import Any, Dict, List, Mapping, Optional, Sequence, Tuple

# The label shapes `figure_labels` uses for figure captions ("Fig. 2",
# "Figure 2.1", "IV"): the continuation lines below open with the same
# shapes, so a continuation ties to its record by the label key, never by
# the number alone ("Extended Data Fig. 1" is not "Fig. 1").
from .figure_labels import _KIND_ALIASES, _LABEL as _FIG_LABEL

#: The reading routes whose page text was written by a vision model: on such
#: a page a legend stands as its own paragraph (blank lines around it), and
#: its panel lines follow as further paragraphs. Every other page is treated
#: as text layer, where the legend is appended after the last running line.
MODEL_READ_METHODS = ("glm_fullpage", "glm_repair", "gemini_single_pass")

#: A legend shorter than this is not looked for, as in `page_body`.
MIN_CAPTION_CHARACTERS = 30

#: A legend is found by this many plain words at its start ...
ANCHOR_WORDS = 6

#: ... and its end may sit no further from the start than the caption's plain
#: length times this, plus the tail itself (as `page_body` does).
LENGTH_SLACK = 1.3

#: A span placed without the record's tail is rejected when it is longer
#: than the caption's length times `LENGTH_SLACK` plus this many characters.
#: A legend cannot be much longer than its own record; a whole page of
#: running text marked as legend is the failure this prevents.
_TAIL_LESS_SLACK = 200

#: On a model-read page, a paragraph after the legend's first belongs to the
#: legend while at least this share of its plain words occur in the record's
#: caption. Panel lines ("b | The hierarchical structure ...") pass; the
#: running paragraph after them does not.
PANEL_WORD_SHARE = 0.8

#: On a text-layer page, a legend whose record caption was cut short runs on
#: from the record's last words to the page's end when that end is at most
#: this many characters further (a long legend's remaining panels).
CUT_SHORT_REACH = 4000

#: A record caption ending with one of these was cut at a line-end hyphen
#: (pdfium writes it as "\x02"; some PDFs as a soft hyphen or "-").
_LINE_END_HYPHENS = ("\x02", "­", "-")

#: Words a legend's sentence never ends with: a record caption ending with
#: one stopped mid-sentence.
_NO_SENTENCE_ENDS_WITH = frozenset({
    "a", "an", "the", "of", "in", "on", "at", "to", "by", "for", "from", "with", "via",
    "and", "or", "but", "as", "that", "which", "into", "onto", "under", "between"})

#: A split legend is accepted on the next page without a "continued" word
#: when the page's first text holds this many consecutive words of the
#: record's caption.
CONTINUATION_STRETCH = 8

#: A table's label line ("Table 9.1 (continued)"); `figure_labels` reads
#: figure forms only.
_TABLE_LABEL = re.compile(r"^\s*table\s*\.?\s*(?P<number>[0-9]{1,3}(?:\.[0-9]{1,3})*)",
                          re.IGNORECASE)

#: A supplementary label ("Fig. S1", "Figure S2", "Table S3"): the number
#: carries an "S", which `_FIG_LABEL` and `_TABLE_LABEL` do not read.
_SUPP_LABEL = re.compile(r"^\s*(?P<kind>fig(?:ure|s|ures)?|table)\s*\.?\s*s\s*"
                         r"(?P<number>[0-9]{1,3})(?![0-9A-Za-z])", re.IGNORECASE)

#: The continuation word after the label. "(continued)" in parentheses is a
#: continuation whatever follows it; a bare "continued" / "Cont'd" counts
#: only as a label word: at the end of the line or followed by ".", ":",
#: "|", "—" or ")" — never by running text ("Fig. 3 continued to rise in
#: all samples" is a sentence, not a continuation).
_WORD = r"(?:continued|cont(?:'|\u2019)?d)"
_CONTINUED = re.compile(
    r"\s*[.:|,]*\s*[\u2014\u2013-]?\s*"
    r"(?:\(\s*" + _WORD + r"\s*\)"
    r"|" + _WORD + r"(?=\s*(?:$|[.:|—)]|on\s+(?:the\s+)?next\s+page)))",
    re.IGNORECASE)

#: eLife's stub at a page's foot, "Figure 5 continued on next page": the
#: line is the whole of it, nothing after it belongs to the legend.
_ON_NEXT_PAGE = re.compile(r"\s*on\s+(?:the\s+)?next\s+page\s*\.?\s*$", re.IGNORECASE)

#: eLife opens the next page with "Figure 1 continued" and the legend's text on
#: the same line ("Figure 1 continued estimates of protein pairs ..."). A bare
#: "continued" followed by words is accepted only there, as the page's first
#: text, never inside running text ("Fig. 3 continued to rise ...").
_CONTINUED_WITH_TEXT = re.compile(r"\s*[\u2014\u2013-]?\s*" + _WORD + r"\s+(?=\S)",
                                  re.IGNORECASE)

#: A paragraph of a model-read page that starts with another figure's or
#: table's legend label ends the legend walk here.
_NEW_OBJECT_LABEL = re.compile(r"^(?:fig(?:ure|s|ures)?|table)\s*\d+[A-Za-z]?\s*[.:|]",
                               re.IGNORECASE)

#: A heading line opening a paragraph: a Markdown heading, or a short first
#: line with no closing punctuation that has more text under it
#: ("Conclusion\nIn summary, we present ..."). On a model-read page such a
#: paragraph never joins a legend: a record whose stored caption ran on into
#: the article ("... blue line. Conclusion In summary, ...", PMC8295268 p5)
#: would otherwise pull the next section out of the body.
_HEADING_LINE_CHARACTERS = 80
_HEADING_WORDS = 6

#: eLife's stub "Figure 4 continued on next page" ending a line, at the line's
#: start or glued after the legend's last words ("... score and Figure 4
#: continued on next page"); a stray ")" after it is the model's.
_STUB = re.compile(
    r"(?:(?<=\s)|^)(?P<label>(?:fig(?:ure|s|ures)?|table)\s*\.?\s*[0-9]{1,3}(?:\.[0-9]{1,3})?)"
    r"\s+continued\s+on\s+(?:the\s+)?next\s+page[\s.)]*$", re.IGNORECASE)

#: LaTeX font and text commands: their argument is the legend's own letters
#: ("\\mathrm{CO}_2" is the record's "CO2"), so they do not drop the word.
_FONT_COMMANDS = frozenset({
    "mathrm", "mathbf", "mathit", "mathsf", "mathtt", "mathcal", "mathbb", "boldsymbol",
    "text", "textrm", "textbf", "textit", "textsf", "texttt", "textnormal",
    "operatorname", "rm", "bf", "it", "mbox", "emph"})

#: Two or more line breaks in a row: the blank line between paragraphs.
_BLANK_LINES = re.compile(r"(?:[ \t]*\r?\n){2,}")

#: Characters dropped when comparing plainly: Markdown marks and LaTeX
#: markup, and sentence punctuation (so "Fig." compares as "fig" and the
#: legend's label stays inside its span). Backslash commands ("\kappa",
#: "\text") go with the letters after the backslash.
_DROPPED_CHARS = "*_#$^{}.,:;!?"


def legend_spans(page: Mapping[str, Any], pages: Sequence[Mapping[str, Any]],
                 furniture: Mapping[int, List[Dict[str, Any]]],
                 taken: Sequence[Mapping[str, Any]],
                 previous_splits: Sequence[str] = (),
                 previous_announced: Sequence[str] = ()) -> Tuple[List[Dict[str, Any]],
                                                                  List[str], List[str]]:
    """
    The legends of the figure and table records near this page that its text
    still holds, as `caption` spans with the records' object ids.

    A span is placed for a record when the page text holds the start of the
    record's caption (its first six plain words) outside every span already
    marked on the page. The end never passes the start of the next span
    already taken or placed after the start. On a model-read page the legend's
    paragraph and its panel paragraphs follow; on a text-layer page the
    record's last six plain words, within reach. A legend whose tail is not
    on this page runs to the page's end (before furniture), and the next page
    picks the continuation up there — with a "continued" word, or (only for
    a record the previous page split, and only at the page's first text, and
    only with the record's tail on this page) with none. A line that opens
    with a figure/table label followed by "(continued)", "continued" or
    "Cont'd" is marked for the record whose label key it names, on this page
    or one of the two previous pages (never the next page's).

    Args:
        page: this page (`page_number`, `content`, `metadata`).
        pages: every readable page of the document, in reading order; the
            records of the neighbouring pages are candidates too.
        furniture: {page_number: furniture spans}, to stop before them.
        taken: the spans already marked on this page, in text order.
        previous_splits: the caption texts the page numbered `page_number - 1`
            split (its legend ran to the page's end); a continuation with no
            "continued" word is considered for these records only.

        previous_announced: the caption texts whose "continued on next page"
            stub the previous page carried; only their continuation line is
            exempt from the size guard.

    Returns:
        (spans, split_captions, announced): the caption spans, never
        overlapping `taken`, longest legend first; the caption texts marked
        by the split rule on this page, for the next page's bare
        continuation; and the caption texts this page's stubs announce.
    """
    content = page["content"]
    number = page["page_number"]
    model_read = (page.get("metadata") or {}).get("processing_method") in MODEL_READ_METHODS
    spans: List[Dict[str, Any]] = []
    split_captions: List[str] = []
    for candidate in _candidates(number, pages, include_next=True):
        span, split = _legend_span(content, candidate, model_read, number, furniture,
                                   taken, spans)
        if span is not None:
            spans.append(span)
            if split:
                split_captions.append(candidate["caption"])
    occupied = list(taken) + spans
    continuation_candidates = _candidates(number, pages, include_next=False)
    found = _continuation_spans(content, continuation_candidates, model_read,
                                number, furniture, occupied, list(previous_splits),
                                list(previous_announced))
    # Round 4: eLife's "Figure 4 continued on next page" stub, also where the
    # vision model glued it to the end of the legend's last line. It is
    # marked, and it announces the record's continuation to the next page.
    stubs, announced = _stub_spans(content, continuation_candidates, occupied + found)
    return spans + found + stubs, split_captions, announced


# --- helpers (after the main functions, per CLAUDE.md) ---------------------

def _candidates(number: int, pages: Sequence[Mapping[str, Any]],
                include_next: bool) -> List[Dict[str, Any]]:
    """The records whose legends may print on this page: those of the page
    itself, of the two pages before it (a split legend's record) and, when
    `include_next`, of the next page (the legend prints under its figure's
    record; continuation lines never tie to a NEXT page's record).

    Records are deduplicated by caption text (a figure split into three crops
    shares one caption), longest legend first with ties alphabetical, so the
    result is the same on every run, as in `page_body`.
    """
    by_number = {other["page_number"]: other for other in pages}
    away = (number - 2, number - 1, number, number + 1) if include_next \
        else (number - 2, number - 1, number)
    nearby = [by_number.get(page_number) for page_number in away]
    grouped: Dict[str, Dict[str, Any]] = {}
    for other in nearby:
        if other is None:
            continue
        metadata = other.get("metadata") or {}
        for kind, field in (("figures", "figure_id"), ("tables", "table_id")):
            for item in metadata.get(kind) or []:
                _collect(grouped, item, field, kind)
    candidates = []
    for caption, entry in grouped.items():
        words = _plain_words(caption)[0]
        if len(caption) < MIN_CAPTION_CHARACTERS or not words:
            continue
        tail_words = words[-ANCHOR_WORDS:]
        tail = " ".join(tail_words)
        candidates.append({
            "caption": caption,
            "words": words,
            "head": " ".join(words[:ANCHOR_WORDS]),
            "tail": tail,
            "tail_words": tail_words,
            "reach": int(len(" ".join(words)) * LENGTH_SLACK) + len(tail),
            "label_key": entry["label_key"],
            "ids": entry["ids"],
        })
    return sorted(candidates, key=lambda c: (-len(c["caption"]), c["caption"]))


def _collect(grouped: Dict[str, Dict[str, Any]], item: Mapping[str, Any],
             field: str, kind: str) -> None:
    """One record into the caption groups: its id under `figure_ids` /
    `table_ids`, and the label key a continuation line would name it by."""
    caption = (item.get("caption") or "").strip()
    if len(caption) < MIN_CAPTION_CHARACTERS:
        return
    entry = grouped.setdefault(caption, {"ids": {}, "label_key": None})
    object_id = item.get(field)
    if object_id:
        entry["ids"].setdefault(f"{field}s", []).append(object_id)
    if entry["label_key"] is None:
        entry["label_key"] = item.get("label_key") or _caption_label_key(caption, kind)


def _caption_label_key(caption: str, kind: str) -> Optional[str]:
    """The label key a caption carries ("Fig. 2.1" -> "figure 2.1",
    "Table 9.1" -> "table 9.1", "Fig. S1" -> "figure s1"), or None when it
    opens with no label. Figures follow `figure_labels`; tables and the
    supplementary forms are read here, since that module reads figure forms
    only."""
    if kind == "figures":
        match = _FIG_LABEL.match(caption)
        if match:
            return (f"{_KIND_ALIASES.get(match.group('kind').lower(), 'figure')}"
                    f" {match.group('number').lower()}")
    match = _TABLE_LABEL.match(caption)
    if match:
        return f"table {match.group('number').lower()}"
    match = _SUPP_LABEL.match(caption)
    if match:
        return f"{_label_of(match)} s{match.group('number').lower()}"
    return None


def _label_of(match: "re.Match") -> str:
    """The one word a label's kind collapses to ("Table" -> "table",
    "Fig" -> "figure", via `figure_labels`' alias table)."""
    kind = match.group("kind").lower()
    if kind.startswith("tab"):
        return "table"
    return _KIND_ALIASES.get(kind, "figure")


def _legend_span(content: str, candidate: Mapping[str, Any], model_read: bool,
                 number: int, furniture: Mapping[int, List[Dict[str, Any]]],
                 taken: Sequence[Mapping[str, Any]],
                 spans: Sequence[Mapping[str, Any]]) -> Tuple[Optional[Dict[str, Any]], bool]:
    """The caption span of one candidate record on this page, or (None,
    False) when the page does not hold the legend's start, or every
    placement would overlap a span already marked. Returns `(span, split)`:
    `split` says the legend's tail is not on this page and the span was
    marked to the page's end, so the next page looks for the continuation."""
    words, origins, plain, offsets = _plain_index(content)
    position = _find_head(plain, offsets, origins, candidate["head"], taken, spans,
                          content)
    if position is None:
        return None, False
    start = origins[bisect_left(offsets, position)]
    page_end = _page_stop(content, number, furniture, start)
    # The end never passes the next span already taken or placed after the
    # start (Prajnya writes its placeholder comment one newline after the
    # legend, and that comment repeats the caption).
    limit = _next_span_start(taken, spans, start, page_end)
    split = False
    if model_read:
        end, reached = _model_read_end(content, start, candidate["words"], limit)
        split = reached and limit >= page_end
        # The model can run the next sentence of the article into the
        # legend's own paragraph (no blank line; PMC8295268 p5, Tendon p27):
        # when the record's last words stand before the paragraph's end,
        # the legend ends there.
        tail_end = _tail_end(content, words, origins, plain, offsets,
                             offsets[bisect_left(offsets, position)], candidate)
        if tail_end is not None and start < tail_end < end:
            end, split = tail_end, False
    else:
        end = _tail_end(content, words, origins, plain, offsets,
                        offsets[bisect_left(offsets, position)], candidate)
        if end is None:
            # Split legend: the record's tail is on the next page. Mark to
            # the page's end; the next page picks the continuation up there.
            end, split = limit, True
        elif _cut_short(candidate["caption"], content, end):
            # Round 4: the record stored only the legend's first lines
            # ("... were stimulated at" / "the Schaffer ..."). A text-layer
            # page appends the legend after its last running line, so the
            # rest of the legend runs on to the page's end (before
            # furniture), stopping at the next figure or table label line.
            stretch = _next_label_line(content, end, limit)
            end = stretch if stretch - end <= CUT_SHORT_REACH else min(end, limit)
        else:
            end = min(end, limit)
    if split and not _fits_without_tail(candidate, start, end):
        return None, False
    start, end = _take_bold_marks(content, start, min(end, page_end))
    if any(start < old["end"] and old["start"] < end
           for old in list(taken) + list(spans)):
        return None, False
    return dict(candidate["ids"], kind="caption", start=start, end=end), split


def _cut_short(caption: str, content: str, end: int) -> bool:
    """Whether a record's stored caption stopped mid-sentence: it ends with a
    letter or digit (not punctuation or a closing bracket), AND the page's
    next line after the record's last words starts with a lowercase letter
    (the sentence runs on: "... stimulated at" / "the Schaffer collateral
    ..."). A caption ending "(scale bar, 20 um)", or followed by a new
    sentence, is complete. A caption that ends on a line-end hyphen
    ("Mamo\\x02", PMC6868150) or on a word no sentence ends with ("...
    hematopoiesis via", PMC10480477) is cut short whatever follows."""
    stripped = caption.rstrip()
    if stripped.endswith(_LINE_END_HYPHENS):
        return True
    if not stripped[-1:].isalnum():
        return False
    # As written, never lowercased: "Group A" and "vitamin A" end sentences.
    if stripped.split()[-1] in _NO_SENTENCE_ENDS_WITH:
        return True
    line_break = re.match(r"[ \t]*\r?\n[ \t]*", content[end:])
    if line_break is None:
        return False
    following = content[end + line_break.end():end + line_break.end() + 1]
    return following.islower()


def _next_label_line(content: str, start: int, limit: int) -> int:
    """Where the first line after `start` that opens with a figure or table
    label begins (another legend), or `limit` when none does before it."""
    for line_start, _, line in _lines(content):
        if start < line_start < limit and (_label_end(line) or _SUPP_LABEL.match(line)):
            return line_start
    return limit


def _next_span_start(taken: Sequence[Mapping[str, Any]],
                     spans: Sequence[Mapping[str, Any]], start: int,
                     default: int) -> int:
    """The start of the first span already taken or placed after `start`, or
    `default` (the page's end) when none follows: no legend's end may pass
    it, so the walk stops before a placeholder that repeats the caption."""
    limit = default
    for span in list(taken) + list(spans):
        if start < span["start"] < limit:
            limit = span["start"]
    return limit


def _find_head(plain: str, offsets: Sequence[int], origins: Sequence[int],
               head: str, taken: Sequence[Mapping[str, Any]],
               spans: Sequence[Mapping[str, Any]],
               content: Optional[str] = None) -> Optional[int]:
    """Where the record's first `ANCHOR_WORDS` plain words sit in the page's
    plain text, at a position outside every span already marked on the page
    (Prajnya's placeholder comments repeat captions and do not count). The
    head must stand as whole words: "of the" does not match inside "of
    them". When `content` is given, the head must also open its line (only
    spaces or Markdown bold marks before it): a printed legend starts a line,
    and a record whose stored caption is really running text (a known
    caption-capture fault, PMC7293213 p17) must not take a sentence out of
    the middle of a paragraph.
    """
    if not head:
        return None
    position = plain.find(head)
    while position >= 0:
        after = position + len(head)
        if after == len(plain) or plain[after] == " ":
            index = bisect_left(offsets, position)
            if index < len(offsets) and offsets[index] == position:
                origin = origins[index]
                if (not any(span["start"] <= origin < span["end"]
                            for span in list(taken) + list(spans))
                        and (content is None or _opens_its_line(content, origin))):
                    return position
        position = plain.find(head, position + 1)
    return None


def _opens_its_line(content: str, origin: int) -> bool:
    """Whether only spaces and Markdown bold marks stand between the start of
    `origin`'s line and `origin`."""
    line_start = content.rfind("\n", 0, origin) + 1
    return content[line_start:origin].strip(" \t*_") == ""


def _model_read_end(content: str, start: int, caption_words: Sequence[str],
                    limit: int) -> Tuple[int, bool]:
    """(end, reached): where the legend ends on a model-read page, and
    whether the walk ran to `limit` (the page's end, or the start of the
    next span already taken). The end is the legend's paragraph, then each
    following paragraph while at least `PANEL_WORD_SHARE` of its plain words
    occur in the record's caption and it does not start with another
    figure's or table's label. The walk never passes `limit`."""
    caption_set = set(caption_words)
    position, end = start, start
    while True:
        paragraph_end = _paragraph_end(content, position)
        text = content[position:min(paragraph_end, limit)]
        if position > start and not _joins_the_legend(text, caption_set):
            return end, False
        if paragraph_end > limit:
            return limit, True
        end = paragraph_end
        blank = _BLANK_LINES.match(content, paragraph_end)
        if blank is None:
            return end, end >= limit
        position = blank.end()
        if content[position:].strip() == "":
            return end, end >= limit


def _joins_the_legend(text: str, caption_set: set) -> bool:
    """Whether a paragraph after a model-read legend's first is part of the
    legend: enough of its words occur in the record's caption, and it opens
    neither with another figure's or table's label nor with a heading line."""
    if _NEW_OBJECT_LABEL.match(text.strip()):
        return False
    if _opens_with_heading(text):
        return False
    words = _plain_words(text)[0]
    if not words:
        return False
    return sum(word in caption_set for word in words) / len(words) >= PANEL_WORD_SHARE


def _opens_with_heading(text: str) -> bool:
    """Whether a paragraph opens with a heading line: a Markdown heading
    ("## Conclusion"), or a first line of at most `_HEADING_LINE_CHARACTERS`
    characters, ending without punctuation, with more text under it
    ("Conclusion\\nIn summary, ...")."""
    stripped = text.strip()
    if stripped.startswith("#"):
        return True
    first, newline, rest = stripped.partition("\n")
    first = first.strip(" \t*_\r")
    # A heading is a few words opening with a capital ("Conclusion",
    # "Materials and methods"); a hard-wrapped panel line ("(b)
    # Quantification of band intensity in lysates") is not.
    return (bool(newline) and bool(rest.strip()) and 0 < len(first) <= _HEADING_LINE_CHARACTERS
            and len(first.split()) <= _HEADING_WORDS and first[0].isupper()
            and not first.endswith((".", ":", ";", ",", "|", ")")))


def _paragraph_end(content: str, position: int) -> int:
    """Where the paragraph holding `position` ends: at the next blank line,
    or at the end of the page."""
    match = _BLANK_LINES.search(content, position)
    return match.start() if match else len(content)


def _tail_end(content: str, words: Sequence[str], origins: Sequence[int],
              plain: str, offsets: Sequence[int], from_offset: int,
              candidate: Mapping[str, Any]) -> Optional[int]:
    """Where the record's legend ends: after its last `ANCHOR_WORDS` plain
    words, when they stand as whole words (so "the cell" does not end on
    "the cells") after `from_offset` and within reach. None when they are
    not on this page (the legend is split)."""
    tail = candidate["tail"]
    if not tail:
        return None
    limit = from_offset + candidate["reach"]
    position = plain.find(tail, from_offset, limit)
    while position >= 0 and not (position == 0 or plain[position - 1] == " "):
        position = plain.find(tail, position + 1, limit)
    while position >= 0 and len(plain) > position + len(tail) and plain[position + len(tail)] != " ":
        position = plain.find(tail, position + 1, limit)
    if position < 0:
        return None
    index = bisect_left(offsets, position)
    return _word_end(content, words, origins, index + len(candidate["tail_words"]) - 1)


def _fits_without_tail(candidate: Mapping[str, Any], start: int, stop: int) -> bool:
    """The size guard for a span placed WITHOUT the record's tail (a split
    legend marked to the page's end, a continuation to a blank line or the
    page's end): a legend cannot be much longer than its own record, so a
    span longer than the caption's length times `LENGTH_SLACK` plus
    `_TAIL_LESS_SLACK` characters is rejected — it is a page of running
    text, not a legend."""
    return stop - start <= len(candidate["caption"]) * LENGTH_SLACK + _TAIL_LESS_SLACK


def _continuation_spans(content: str, candidates: Sequence[Mapping[str, Any]],
                        model_read: bool, number: int,
                        furniture: Mapping[int, List[Dict[str, Any]]],
                        occupied: Sequence[Mapping[str, Any]],
                        previous_splits: Sequence[str],
                        previous_announced: Sequence[str] = ()) -> List[Dict[str, Any]]:
    """Spans for the legends that continue here: a line opening with a
    figure/table label followed by "(continued)", "continued" or "Cont'd",
    whose label key names a candidate record (by label, never by number
    alone; this page or the two previous pages, never the next); and a split
    legend's continuation without any such word, for the records the
    previous page split, when the page's first text holds a stretch of the
    record's caption and the record's tail follows on this page."""
    words, origins, plain, offsets = _plain_index(content)
    found: List[Dict[str, Any]] = []
    first_text = _first_text_start(content, number, furniture)
    for start, end, line in _lines(content):
        parsed = _split_continuation(line, opens_page=(start == first_text))
        if parsed is None:
            continue
        key, after_label = parsed
        candidate = next((c for c in candidates if c["label_key"] == key), None)
        if candidate is None:
            continue
        if (_CONTINUED.match(line[_label_end(line):]) is None
                and not _continues_the_caption(line[after_label:], candidate)):
            continue        # "Figure 1 continued <words>" whose words are not the legend's
        carries_text = bool(line[after_label:].strip())
        if _ON_NEXT_PAGE.match(line[after_label:]):
            carries_text = False                    # the stub line alone
        elif not carries_text:
            # A bare label line whose legend follows on the next lines of the
            # same paragraph ("Figure 1. Continued\n10 mm. Dashed white
            # arrows ...") marks those lines too; a line followed by a blank
            # line ("Table 9.1 (continued)") is marked by itself.
            if _BLANK_LINES.match(content, end) is None and content[end:].strip():
                carries_text = True
        # Announced by the previous page's "continued on next page" stub:
        # the continued legend may be longer than the record, which holds
        # only the first page's part, so the size guard does not apply.
        announced = candidate["caption"] in previous_announced
        span = _continuation_span(content, words, origins, plain, offsets, start, end,
                                  candidate, model_read, number, furniture,
                                  occupied, found, carries_text, announced)
        if span is not None:
            found.append(span)
    split_candidates = [c for c in candidates if c["caption"] in previous_splits]
    found.extend(_bare_continuation(content, split_candidates, number,
                                    furniture, occupied + found))
    return found


def _stub_spans(content: str, candidates: Sequence[Mapping[str, Any]],
                occupied: Sequence[Mapping[str, Any]]) -> Tuple[List[Dict[str, Any]],
                                                                List[str]]:
    """(spans, announced): eLife's "Figure N continued on next page" stub at
    the end of a line, whose label key names a candidate record (this page or
    the two before it). The stub is marked from its label to the line's end
    unless a span already holds it (a line-start stub marked by the
    continuation rule, or a record caption that ends with the stub); either
    way the record's caption is announced, so the next page's "Figure N
    continued" legend is marked whatever its length."""
    spans: List[Dict[str, Any]] = []
    announced: List[str] = []
    for start, end, line in _lines(content):
        match = _STUB.search(line)
        if match is None:
            continue
        parsed = _split_continuation(match.group("label") + " continued")
        candidate = next((c for c in candidates if parsed and c["label_key"] == parsed[0]), None)
        if candidate is None:
            continue
        if candidate["caption"] not in announced:
            announced.append(candidate["caption"])
        stub_start = start + match.start("label")
        if any(stub_start < old["end"] and old["start"] < end
               for old in list(occupied) + spans):
            continue
        spans.append(dict(candidate["ids"], kind="caption", start=stub_start, end=end))
    return spans, announced


def _label_end(line: str) -> int:
    """Where the figure/table label that opens `line` ends (0 when none)."""
    for pattern in (_FIG_LABEL, _SUPP_LABEL, _TABLE_LABEL):
        match = pattern.match(line)
        if match is not None:
            return match.end()
    return 0


def _continues_the_caption(text: str, candidate: Mapping[str, Any]) -> bool:
    """Whether the words after a page-opening "Figure 1 continued" are the
    record's legend: its first plain words (up to `ANCHOR_WORDS`, at least
    three) stand together in the record's caption. "Fig. 3 continued to rise
    in all samples" opening a page is a sentence, and its words are not."""
    words = _plain_words(text)[0][:ANCHOR_WORDS]
    if len(words) < 3:
        return False
    return f" {' '.join(words)} " in f" {' '.join(candidate['words'])} "


def _split_continuation(line: str, opens_page: bool = False) -> Optional[Tuple[str, int]]:
    """(label key, offset after the continuation word) when a line opens a
    legend continuation ("Fig. 13.1 (continued)", "Figure 1. Continued",
    "Fig. 6—Cont'd", "Table 9.1 (continued)", "Fig. S1 (continued)"), else
    None. A line opening with "Extended Data Fig. 1" names no main "Fig. 1"
    record: the label regex is anchored at the line's start. A bare
    "continued" followed by running text ("Fig. 3 continued to rise") is no
    continuation: `_CONTINUED` requires the word at the end of the line, before
    ".", ":", "|", "—" or ")", or before "on next page" (eLife's stub). Only
    when the line `opens_page` (the page's first text) may running words
    follow a bare "continued" (eLife: "Figure 1 continued estimates ...")."""
    match = _FIG_LABEL.match(line)
    if match is not None:
        key = (f"{_KIND_ALIASES.get(match.group('kind').lower(), 'figure')}"
               f" {match.group('number').lower()}")
        after = match.end()
    else:
        match = _SUPP_LABEL.match(line)
        if match is not None:
            key = f"{_label_of(match)} s{match.group('number').lower()}"
            after = match.end()
        else:
            match = _TABLE_LABEL.match(line)
            if match is None:
                return None
            key = f"table {match.group('number').lower()}"
            after = match.end()
    marker = _CONTINUED.match(line[after:])
    if marker is None and opens_page:
        marker = _CONTINUED_WITH_TEXT.match(line[after:])
    if marker is None:
        return None
    return key, after + marker.end()


def _continuation_span(content: str, words: Sequence[str], origins: Sequence[int],
                       plain: str, offsets: Sequence[int], start: int, end: int,
                       candidate: Mapping[str, Any], model_read: bool, number: int,
                       furniture: Mapping[int, List[Dict[str, Any]]],
                       occupied: Sequence[Mapping[str, Any]],
                       found: Sequence[Mapping[str, Any]], carries_text: bool,
                       announced: bool = False) -> Optional[Dict[str, Any]]:
    """The span of one continuation line: the line itself when it carries no
    legend text ("Table 9.1 (continued)" alone), else to the record's last
    plain words when they follow within reach, else to the next blank line
    (model-read) or the page's end before furniture (text layer) — that
    last placement under the size guard, since no tail anchors it, unless
    the previous page `announced` this continuation with its stub."""
    stop, tail_found = (end, True)
    if carries_text:
        stop, tail_found = _continuation_end(content, words, origins, plain, offsets,
                                             start, end, candidate, model_read,
                                             number, furniture)
        if not tail_found and not announced and not _fits_without_tail(candidate, start, stop):
            return None
    start, stop = _take_bold_marks(content, start, stop)
    if any(start < old["end"] and old["start"] < stop
           for old in list(occupied) + list(found)):
        return None
    return dict(candidate["ids"], kind="caption", start=start, end=stop)


def _continuation_end(content: str, words: Sequence[str], origins: Sequence[int],
                      plain: str, offsets: Sequence[int], start: int, end: int,
                      candidate: Mapping[str, Any], model_read: bool, number: int,
                      furniture: Mapping[int, List[Dict[str, Any]]]) -> Tuple[int, bool]:
    """(stop, tail_found) for a continuation line's legend: after the
    record's last plain words when they follow within reach, else as the
    continuation rules decide (next blank line on a model-read page, page
    end before furniture on a text-layer page)."""
    index = _word_index_at(origins, start)
    stop = _tail_end(content, words, origins, plain, offsets, offsets[index], candidate)
    if stop is not None:
        return stop, True
    if model_read:
        blank = _BLANK_LINES.search(content, end)
        if blank is not None:
            return blank.start(), False
    return _page_stop(content, number, furniture, start), False


def _bare_continuation(content: str, candidates: Sequence[Mapping[str, Any]],
                       number: int, furniture: Mapping[int, List[Dict[str, Any]]],
                       occupied: Sequence[Mapping[str, Any]]) -> List[Dict[str, Any]]:
    """A split legend's continuation without a "continued" word — only for
    a real split: `candidates` are the records the PREVIOUS page split (its
    legend ran to the page's end, tail not found). Accepted only at the
    page's first non-furniture text when it holds `CONTINUATION_STRETCH`
    consecutive plain words of the record's caption, and only when the
    record's last plain words follow on this page: a page of running prose
    that quotes the caption, or a continuation whose tail is missing, is
    marked as nothing."""
    if not candidates:
        return []
    first = _first_text_start(content, number, furniture)
    if first is None:
        return []
    block_end = _paragraph_end(content, first)
    block_words = _plain_words(content[first:block_end])[0]
    candidate = _stretched_candidate(block_words, candidates)
    if candidate is None:
        return []
    words, origins, plain, offsets = _plain_index(content)
    stop = _tail_end(content, words, origins, plain, offsets,
                     offsets[_word_index_at(origins, first)], candidate)
    if stop is None:
        return []
    start, stop = _take_bold_marks(content, first, stop)
    if any(start < old["end"] and old["start"] < stop for old in occupied):
        return []
    return [dict(candidate["ids"], kind="caption", start=start, end=stop)]


def _stretched_candidate(block_words: Sequence[str],
                         candidates: Sequence[Mapping[str, Any]]
                         ) -> Optional[Mapping[str, Any]]:
    """The candidate record whose caption the page's first text stretches:
    `CONTINUATION_STRETCH` of its consecutive plain words stand in a row
    there. The first candidate in order (longest legend first) that does."""
    for candidate in candidates:
        caption_words = candidate["words"]
        windows = {" ".join(caption_words[i:i + CONTINUATION_STRETCH])
                   for i in range(len(caption_words) - CONTINUATION_STRETCH + 1)}
        if any(" ".join(block_words[i:i + CONTINUATION_STRETCH]) in windows
               for i in range(len(block_words) - CONTINUATION_STRETCH + 1)):
            return candidate
    return None


def _first_text_start(content: str, number: int,
                      furniture: Mapping[int, List[Dict[str, Any]]]) -> Optional[int]:
    """Where the page's first non-furniture text starts: the first non-blank
    line outside every furniture span, or None when the page has none."""
    spans = furniture.get(number, [])
    for start, _, _ in _lines(content):
        if not any(span["start"] <= start < span["end"] for span in spans):
            return start
    return None


def _plain_words(text: str) -> Tuple[List[str], List[int]]:
    """Text compared plainly, so a page read by a vision model and a record
    read from the PDF's text layer can meet: like `page_body._normalised`,
    and also drop LaTeX marks (`$`, `{`, `}`, `^`, `_`), sentence
    punctuation (`"Fig."` compares as `"fig"`) and backslash commands
    (`\\kappa`, `\\text` ...), plus every token that still holds a
    character outside letters and digits ("κ", "~185" go on both sides the
    same way; "13.1" compares as "131" on both), lowercased. Returns the
    words and, for each, its start index in the original `text`, so a match
    can be turned back into a span of `content`.
    """
    words: List[str] = []
    origins: List[int] = []
    current: List[str] = []
    start = -1
    in_command = False
    # A token holding a symbol command is dropped whole (round 4): the
    # command's sub- and superscripts would otherwise survive ("$\phi^2$"
    # -> "2", "\sum_i" -> "i") where the record's "φ2" and "∑i" leave
    # nothing, and the record's head no longer meets the page's. A font
    # command ("\mathrm{CO}_2", "k_{\text{cat}}") keeps its letters: the
    # record writes them ("CO2", "kcat"), so its token stays.
    has_command = False
    command: List[str] = []
    for index, char in enumerate(text):
        for folded in unicodedata.normalize("NFKC", char):
            if in_command:
                if folded.isalpha():
                    command.append(folded)
                    continue
                in_command = False
                if "".join(command) not in _FONT_COMMANDS:
                    has_command = True
            if folded == "\\":
                in_command, command = True, []
                continue
            if folded in _DROPPED_CHARS:
                continue
            if folded.isspace():
                if current and not has_command:
                    words.append("".join(current).lower())
                    origins.append(start)
                current, has_command = [], False
                continue
            if not current:
                start = index
            current.append(folded)
    if in_command and "".join(command) not in _FONT_COMMANDS:
        has_command = True
    if current and not has_command:
        words.append("".join(current).lower())
        origins.append(start)
    kept = [(word, origin) for word, origin in zip(words, origins)
            if word.isascii() and word.isalnum()]
    return [word for word, _ in kept], [origin for _, origin in kept]


def _plain_index(content: str) -> Tuple[List[str], List[int], str, List[int]]:
    """The page's plain words, their origins in `content`, the words joined
    by single spaces (for searching), and each word's offset in that string."""
    words, origins = _plain_words(content)
    plain = " ".join(words)
    offsets: List[int] = []
    position = 0
    for word in words:
        offsets.append(position)
        position += len(word) + 1
    return words, origins, plain, offsets


def _word_index_at(origins: Sequence[int], offset: int) -> int:
    """The index of the first plain word starting at or after `offset`."""
    for index, origin in enumerate(origins):
        if origin >= offset:
            return index
    return max(len(origins) - 1, 0)


def _word_end(content: str, words: Sequence[str], origins: Sequence[int],
              index: int) -> int:
    """Where plain word `index` ends in `content`: at the next word's start,
    with the whitespace between them left out. The plain word may stand for
    more characters than itself ("T_1" for "t1"), so the span keeps every
    character up to the next word."""
    stop = origins[index + 1] if index + 1 < len(words) else len(content)
    while stop > origins[index] + 1 and content[stop - 1].isspace():
        stop -= 1
    return stop


def _page_stop(content: str, number: int,
               furniture: Mapping[int, List[Dict[str, Any]]], start: int) -> int:
    """The page's end for a span that runs to it: the end of `content`, held
    back before any furniture line that starts after `start` (a text-layer
    page writes its header at the foot)."""
    stop = len(content)
    for span in furniture.get(number, []):
        if span["start"] > start:
            stop = min(stop, span["start"])
    return stop


def _take_bold_marks(content: str, start: int, end: int) -> Tuple[int, int]:
    """The span extended through the Markdown bold marks around it, as
    `page_body._caption_spans` does."""
    while start > 0 and content[start - 1] in "*_":
        start -= 1
    while end < len(content) and content[end] in "*_":
        end += 1
    return start, end


def _lines(content: str) -> List[Tuple[int, int, str]]:
    """(start, end, text) of every non-blank line, as `page_body` reads them."""
    lines, position = [], 0
    for raw in content.splitlines(keepends=True):
        text = raw.rstrip("\r\n")
        if text.strip():
            lines.append((position, position + len(text), text))
        position += len(raw)
    return lines