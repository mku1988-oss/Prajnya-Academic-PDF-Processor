#!/usr/bin/env python3
"""
Put every table's grid into the page text, where the table was printed.

For biology researchers: on a page the full-page model reads, a table is
also cut out and read from its own crop, which gives a clean grid of rows
and cells (`metadata.tables[].grid`). The full-page read, meanwhile, writes
the same table its own way: as a Markdown table, or as plain lines of words
in which the cells are lost ("Data Analysis and Statistics 6 SECS-S/03").
Until v6.13.0 the page text kept that copy and never received the grid, so
anything reading the page text (a search index, a benchmark) saw the worse
version, and plain-line tables passed for running prose.

This module finds the full-page read's copy of the page's tables and
replaces it with their grids (researcher's decision, 2026-12-11). The copy
is recognised by the PDF's own words: the text layer prints the tables'
words inside their boxes, so lines of the page text made of those words are
the tables. A line is removed only when a grid carries it, so nothing the
crop read missed is lost. A scanned page has no text layer; there each grid
is appended at the end, as the repair path does.

On pages whose tables come from table fix T-C (a full-page read that had
no layout pass), the read sometimes writes the table as an HTML table or,
on maths papers, as a LaTeX array. With `full_read_forms` on, an HTML copy
is replaced by the grid, and a LaTeX array copy is KEPT as written (the
grid then lives only in the table's metadata), so maths papers keep their
formatting (researcher's decision, `eval/table_on_full_reads/GATE.md`,
amendment 2).

The rules and thresholds were fixed in gates before any measurement
(`eval/table_in_text/GATE.md`, `GATE_R2.md`, `GATE_R3.md`); change them
only through a new gate.
"""

from __future__ import annotations

import re
import string
import unicodedata
from collections import Counter
from dataclasses import dataclass
from typing import Dict, List, Optional, Sequence, Tuple

#: Marks a grid placed by this module, so every placement is auditable.
#: `page_body.py` already leaves `<!-- -->` comments and HTML tables out of
#: a page's `body`, so neither leaks into running text.
GRID_MARKER = "<!-- table grid (crop read) {table_id} -->"

#: A Markdown block is a copy when this share of its words are words the PDF
#: prints inside the page's table boxes (GATE.md, rule 1).
MARKDOWN_MIN_SHARE = 0.5

#: A plain line belongs to the tables when this share of its words can be
#: taken from the tables' words (GATE.md, rule 1).
LINE_MIN_SHARE = 0.8

#: A run of belonging lines is a copy only when it holds this share of one
#: table's words: a stray line of table words is not a table.
RUN_MIN_COVERAGE = 0.5

#: A copy may pass over this many consecutive lines that do not belong (a
#: line the full-page read misread, a Markdown table's section row), and may
#: run on by this many rows the box cut off (GATE_R2.md; GATE_R3.md rule 5).
MAX_GAP_LINES = 2

#: A line of the copy is removed only when this share of its words occur in
#: a grid: the grid must carry what it replaces (GATE.md, Amendment 1).
GRID_COVER_SHARE = 0.8

#: Characters stripped from both ends of a word before comparing.
_EDGE_PUNCTUATION = string.punctuation + "–—‘’“”•·"

#: A spacing accent some PDFs store apart from its letter ("Asociacio´ n"),
#: with the space that may follow it (GATE_R3.md, rule 1).
_DETACHED_ACCENT = re.compile("[´˜¨`ˆ¸]\\s?")

#: Look-alike characters made equal before comparing (GATE_R3.md, rule 1).
_LOOK_ALIKES = str.maketrans({"–": "-", "—": "-", "−": "-",
                              "‘": "'", "’": "'",
                              "$": None, "^": None, "{": None, "}": None, "\\": None})

#: A Markdown separator row: only pipes, dashes, colons and spaces.
_MARKDOWN_SEPARATOR = re.compile(r"^[\s|:\-]+$")

#: HTML tags and comments, removed from a grid before its words are compared.
_MARKUP = re.compile(r"<!--.*?-->|<[^>]+>", re.DOTALL)

#: A piece of an HTML table the full-page read left broken inside a line of
#: its copy, e.g. `| | colspan="8">Somatic Depression Symptoms</|`
#: (eval/broken_table_line/GATE.md): a whole table tag, an attribute tail, or
#: an unfinished tag standing before `|` or the line's end. "p < 0.05" and
#: "PLP <20nmol/L" hold none of these.
_TAG_PIECE = re.compile(
    r"</?(?:table|thead|tbody|tr|td|th)\b[^<>|]*>"
    r"|\b(?:col|row)span\s*=\s*[\"']?\d+[\"']?\s*>?"
    r"|<(?:/(?:table|thead|tbody|tr|td|th)?|table|thead|tbody|tr|td|th)\s*(?=\||$)",
    re.IGNORECASE)

#: Two or more blank lines in a row.
_BLANK_RUN = re.compile(r"\n{3,}")

#: A LaTeX table environment inside a maths or tabular span (T-C amendment 2).
_LATEX_TABLE_START = re.compile(r"\\begin\{(array|tabular)\}")

#: LaTeX structure removed before a block is split into cells: the display
#: maths delimiters, `\begin{env}{column spec}`, `\end{env}`, `\hline`.
_LATEX_STRUCTURE = re.compile(
    r"\$\$|\\\[|\\\]|\\begin\{[^}]*\}(\{[^}]*\})?|\\end\{[^}]*\}|\\hline")

#: One cell of an HTML grid.
_GRID_CELL = re.compile(r"<t[dh][^>]*>(.*?)</t[dh]>", re.DOTALL | re.IGNORECASE)


@dataclass
class TableForText:
    """
    One table to put into the page text.

    Attributes:
        table_id: the table's id ("p2_tab1"), named in the marker.
        grid: the crop read's HTML grid.
        box_text: the text the PDF prints inside the table's reading box
            (the body, without caption and footnote); "" on a scan.
    """

    table_id: str
    grid: str
    box_text: str = ""


@dataclass
class _Region:
    """A stretch of page lines that is a copy of the page's tables."""

    start: int
    end: int
    kind: str                                  # "markdown" or "lines"


def place_table_grids(
    page_text: str,
    tables: Sequence[TableForText],
    full_read_forms: bool = False,
) -> Tuple[str, List[Dict]]:
    """
    Replace the page's table copies with the tables' grids.

    Args:
        page_text: the page text as it is about to be stored.
        tables: the page's tables whose grid came from a crop read, in page
            order. Tables the repair path read are already in the text and
            must not be passed.
        full_read_forms: also recognise a copy written as an HTML table
            (replaced by the grid) or as a LaTeX array in display maths
            (kept as the read wrote it; the grid is not put in the text).
            On only for pages whose tables came from table fix T-C
            (`eval/table_on_full_reads/GATE.md`, amendment 2).

    Returns:
        (new page text, one record per table, in table order) where each
        record says what happened: `{"table_id", "placed": "markdown"|
        "lines"|"html"|"appended"|"kept_latex", "lines_replaced",
        "lines_kept"}` (`lines_kept`: lines of the copy no grid carries,
        left in place). With no tables the text comes back unchanged.
    """
    tables = [table for table in tables if table.grid and table.grid.strip()]
    if not tables:
        return page_text, []

    lines = page_text.split("\n")

    # Step 1 (T-C pages only): a LaTeX array copy is kept as the read wrote
    # it; its table leaves the matching so no line is removed on its behalf.
    kept = _latex_copies(lines, tables) if full_read_forms else {}
    placeable = [table for index, table in enumerate(tables) if index not in kept]
    claimed = {line for start, end in kept.values() for line in range(start, end)}

    # Step 2: every other table replaces its copy, or is appended.
    text, records = _place(lines, placeable, claimed, full_read_forms)

    # Step 3: one record per table, in the tables' own order.
    by_id = {record["table_id"]: record for record in records}
    return text, [by_id.get(table.table_id) or _record(table, "kept_latex", 0, 0)
                  for table in tables]


# --- helpers (after the main function, per CLAUDE.md) ----------------------

def _place(lines: List[str], tables: List[TableForText], claimed: set,
           full_read_forms: bool) -> Tuple[str, List[Dict]]:
    """
    T-A's placement of `tables` on the page lines (with HTML copies when
    `full_read_forms`), never touching the `claimed` lines.
    """
    if not tables:
        return "\n".join(lines), []
    table_pools = [_word_pool(table.box_text) for table in tables]
    page_pool = sum(table_pools, Counter())
    flats = [_flat(table.grid) for table in tables]

    regions = _copy_regions(lines, page_pool, table_pools, claimed,
                            full_read_forms) if page_pool else []
    regions = _with_edge_rows(lines, regions, flats, claimed)
    owner = _assign_lines(lines, regions, flats)

    text = _rebuild(lines, regions, owner, tables)
    placed = set(owner.values())
    text = _append_grids(text, [t for i, t in enumerate(tables) if i not in placed])
    return text, _records(lines, tables, regions, owner)


def _copy_regions(lines: List[str], page_pool: Counter, table_pools: List[Counter],
                  claimed: set = frozenset(), html: bool = False) -> List[_Region]:
    """
    Every copy of the page's tables (GATE_R3.md, rule 3): HTML blocks first
    when `html` (T-C amendment 2), then Markdown blocks, then plain runs on
    the lines left, longest first. `claimed` lines are never part of a copy.
    """
    regions: List[_Region] = []
    claimed = set(claimed)
    if html:
        for start, end in _html_copies(lines, page_pool):
            regions.append(_Region(start, end, "html"))
            claimed.update(range(start, end))
    for start, end in _markdown_copies(lines, page_pool):
        if claimed.intersection(range(start, end)):
            continue                         # inside a kept LaTeX or an HTML block
        regions.append(_Region(start, end, "markdown"))
        claimed.update(range(start, end))
    while True:
        span = _plain_copy(lines, page_pool, table_pools, claimed)
        if span is None:
            break
        regions.append(_Region(span[0], span[1], "lines"))
        claimed.update(range(*span))
    return sorted(regions, key=lambda region: region.start)


def _markdown_copies(lines: List[str], pool: Counter) -> List[Tuple[int, int]]:
    """Joined Markdown blocks of two or more rows whose words match the tables."""
    copies = []
    for start, end in _joined_blocks(lines, _markdown_blocks(lines), pool):
        rows = sum(1 for index in range(start, end) if lines[index].count("|") >= 2)
        words = [word for line in lines[start:end] for word in _words(line)]
        if rows >= 2 and words and \
                sum(1 for word in words if word in pool) >= MARKDOWN_MIN_SHARE * len(words):
            copies.append((start, end))
    return copies


def _markdown_blocks(lines: List[str]) -> List[Tuple[int, int]]:
    """
    Spans of consecutive Markdown rows: lines holding two or more `|`.

    A row need not start with `|`: after a section row the full-page read
    often drops the leading pipe ("Male | 2,074,664 (51.6) | ...";
    GATE_R2.md, Amendment 1). Blocks of one row are kept so
    `_joined_blocks` can join them.
    """
    blocks, start = [], None
    for index, line in enumerate(lines + [""]):
        is_row = line.count("|") >= 2
        if is_row and start is None:
            start = index
        elif not is_row and start is not None:
            blocks.append((start, index))
            start = None
    return blocks


def _joined_blocks(lines: List[str], blocks: List[Tuple[int, int]],
                   pool: Counter) -> List[Tuple[int, int]]:
    """
    Markdown blocks joined across section rows (GATE_R2.md, rule 2).

    Two neighbouring blocks are one copy when at most MAX_GAP_LINES lines
    with words lie between them and every one of those lines is made of the
    tables' words ("Antibodies", "Infant sex").
    """
    joined: List[Tuple[int, int]] = []
    for start, end in blocks:
        if joined and _section_rows_between(lines, joined[-1][1], start, pool):
            joined[-1] = (joined[-1][0], end)
        else:
            joined.append((start, end))
    return joined


def _section_rows_between(lines: List[str], start: int, end: int, pool: Counter) -> bool:
    """True when lines[start:end] hold at most MAX_GAP_LINES lines, all table words."""
    worded = [_words(lines[index]) for index in range(start, end) if _words(lines[index])]
    if len(worded) > MAX_GAP_LINES:
        return False
    return all(_take(words, Counter(pool)) >= LINE_MIN_SHARE * len(words) for words in worded)


def _plain_copy(lines: List[str], page_pool: Counter, table_pools: List[Counter],
                claimed: set) -> Optional[Tuple[int, int]]:
    """
    The longest run of lines made of the tables' words, on unclaimed lines.

    Each start line is tried. Each table word may be used as often as the PDF
    prints it, so a prose line made of the same common words twice does not
    ride along. A run counts only when the words it uses hold
    RUN_MIN_COVERAGE of one table's box words. Ties: the one using more.
    """
    best, best_key = None, (0, 0)
    for start in range(len(lines)):
        if start in claimed:
            continue
        run = _run_from(lines, start, page_pool, claimed)
        if run is None:
            continue
        end, used = run
        key = (end - start, sum(used.values()))
        if key > best_key and _holds_one_table(used, table_pools):
            best, best_key = (start, end), key
    return best


def _run_from(lines: List[str], start: int, pool: Counter,
              claimed: set) -> Optional[Tuple[int, Counter]]:
    """
    (end, table words used) of the run starting at `start`, or None.

    The run starts and ends on lines that belong. In between it may pass
    over at most MAX_GAP_LINES consecutive lines that do not (GATE_R2.md,
    rule 1): one line the full-page read misread must not cut a copy in two.
    Gap lines add no table words.
    """
    remaining = Counter(pool)
    end, gap = None, 0
    for index in range(start, len(lines)):
        if index in claimed:
            break
        words = _words(lines[index])
        if not words:
            if end is None:
                return None                  # a run starts on a real line
            continue                         # blank line inside the run
        if _take(words, remaining) < LINE_MIN_SHARE * len(words):
            if end is None:
                return None                  # a run starts on a belonging line
            gap += 1
            if gap > MAX_GAP_LINES:
                break
            continue
        end, gap = index + 1, 0
    return None if end is None else (end, pool - remaining)


def _holds_one_table(used: Counter, table_pools: List[Counter]) -> bool:
    """True when the words used hold RUN_MIN_COVERAGE of at least one table's words."""
    for table_pool in table_pools:
        total = sum(table_pool.values())
        if total and sum(min(count, used[word]) for word, count in table_pool.items()) \
                >= RUN_MIN_COVERAGE * total:
            return True
    return False


def _take(words: List[str], remaining: Counter) -> int:
    """
    How many of the line's words the tables' words can supply.

    Consumes them from `remaining` only when the line belongs (so a line
    that does not belong leaves the pool as it was).
    """
    wanted = Counter(words)
    taken = sum(min(count, remaining[word]) for word, count in wanted.items())
    if taken >= LINE_MIN_SHARE * len(words):
        for word, count in wanted.items():
            remaining[word] -= min(count, remaining[word])
    return taken


def _with_edge_rows(lines: List[str], regions: List[_Region],
                    flats: List[str], claimed: set = frozenset()) -> List[_Region]:
    """
    Each region run on past its end by at most MAX_GAP_LINES lines whose
    whole text occurs inside a grid (GATE_R3.md, rule 5): a last row the
    table's box cut off. The test is strict (the line's folded text, spaces
    removed, inside one grid's), so a heading sharing a grid's words stays.
    An HTML block is whole by its tags and is not run on; `claimed` lines
    (a kept LaTeX copy) are never taken.
    """
    taken = {index for region in regions for index in range(region.start, region.end)}
    taken |= set(claimed)
    for region in regions:
        if region.kind == "html":
            continue
        added, index = 0, region.end
        while index < len(lines) and added < MAX_GAP_LINES and index not in taken:
            if not _words(lines[index]):
                index += 1
                continue
            line_flat = _flat(lines[index].replace("|", " "))
            if not any(line_flat and line_flat in flat for flat in flats):
                break
            added, index = added + 1, index + 1
            region.end = index
            taken.add(index - 1)
    return regions


def _assign_lines(lines: List[str], regions: List[_Region],
                  flats: List[str]) -> Dict[int, int]:
    """
    {line index: table index} for every region line a grid covers
    (GATE_R3.md, rule 4): the grid covering the larger share of its words,
    the earlier table on a tie. Lines no grid covers are not in the map.
    Broken HTML pieces are not words of the table and are not compared.
    """
    owner: Dict[int, int] = {}
    for region in regions:
        if region.kind == "html":
            owner.update(_html_owner(lines, region, flats))
            continue
        for index in range(region.start, region.end):
            words = _words(_without_tag_pieces(lines[index]))
            if not words:
                continue
            shares = [sum(1 for word in words if word in flat) / len(words) for flat in flats]
            best = max(range(len(flats)), key=lambda i: (shares[i], -i))
            if shares[best] >= GRID_COVER_SHARE:
                owner[index] = best
    return owner


def _rebuild(lines: List[str], regions: List[_Region], owner: Dict[int, int],
             tables: List[TableForText]) -> str:
    """
    The page text with covered lines removed and each grid where its first
    removed line was. Lines without words inside a region (blank lines, a
    Markdown `|---|` row) become blank lines; runs of blank lines are cut to one.
    A kept line of a copy loses its broken HTML pieces: an open `</` would
    swallow the `<table>` tag of the grid after it.
    """
    inside = {index for region in regions for index in range(region.start, region.end)}
    html = {index for region in regions if region.kind == "html"
            for index in range(region.start, region.end)}
    first = {}
    for index in sorted(owner):
        first.setdefault(owner[index], index)
    first_line_of = {index: table for table, index in first.items()}
    out: List[str] = []
    for index, line in enumerate(lines):
        if index in first_line_of:
            out += ["", *_grid_block(tables[first_line_of[index]]).split("\n"), ""]
        elif index in owner:
            continue
        elif index in inside and not _words(line):
            out.append("")
        elif index in inside and index not in html:
            out.append(_without_tag_pieces(line))
        else:
            out.append(line)
    return _BLANK_RUN.sub("\n\n", "\n".join(out))


def _without_tag_pieces(line: str) -> str:
    """The line without broken HTML table pieces (`_TAG_PIECE`); most lines hold none."""
    return _TAG_PIECE.sub("", line)


def _append_grids(text: str, tables: List[TableForText]) -> str:
    """Append each grid at the end of the page text, behind its marker."""
    if not tables:
        return text
    return "\n\n".join([text.rstrip()] + [_grid_block(table) for table in tables])


def _grid_block(table: TableForText) -> str:
    """The marker line and the grid."""
    return f"{GRID_MARKER.format(table_id=table.table_id)}\n{table.grid.strip()}"


def _records(lines: List[str], tables: List[TableForText], regions: List[_Region],
             owner: Dict[int, int]) -> List[Dict]:
    """One placement record per table, for the page's metadata."""
    records = []
    for number, table in enumerate(tables):
        mine = sorted(index for index, table_index in owner.items() if table_index == number)
        if not mine:
            records.append(_record(table, "appended", 0, 0))
            continue
        region = next(r for r in regions if r.start <= mine[0] < r.end)
        # A region's kept lines are counted once, on the table placed first in it.
        first_in_region = min(i for i in owner if region.start <= i < region.end)
        kept = 0 if mine[0] != first_in_region else sum(
            1 for index in range(region.start, region.end)
            if index not in owner and _words(lines[index]))
        records.append(_record(table, region.kind, len(mine), kept))
    return records


def _record(table: TableForText, placed: str, lines_replaced: int,
            lines_kept: int) -> Dict:
    """One placement record."""
    return {"table_id": table.table_id, "placed": placed,
            "lines_replaced": lines_replaced, "lines_kept": lines_kept}


# --- HTML and LaTeX copies (T-C pages only; table_on_full_reads amendment 2) --

def _html_copies(lines: List[str], pool: Counter) -> List[Tuple[int, int]]:
    """
    HTML table blocks (rule 2) whose words are at least MARKDOWN_MIN_SHARE
    words the PDF prints inside the page's table boxes.
    """
    copies = []
    for start, end in _html_blocks(lines):
        words = _html_words(lines[start:end])
        if words and sum(1 for word in words if word in pool) >= MARKDOWN_MIN_SHARE * len(words):
            copies.append((start, end))
    return copies


def _html_blocks(lines: List[str]) -> List[Tuple[int, int]]:
    """Spans from a line holding `<table` to the first line holding `</table>`."""
    blocks, index = [], 0
    while index < len(lines):
        if "<table" not in lines[index].lower():
            index += 1
            continue
        end = next((j + 1 for j in range(index, len(lines))
                    if "</table>" in lines[j].lower()), len(lines))
        blocks.append((index, end))
        index = end
    return blocks


def _html_words(block_lines: List[str]) -> List[str]:
    """The block's words with every tag removed."""
    return [word for line in block_lines for word in _words(_MARKUP.sub(" ", line))]


def _html_owner(lines: List[str], region: _Region, flats: List[str]) -> Dict[int, int]:
    """
    {line: table} for every line of an HTML block (rule 3) when one grid
    holds GRID_COVER_SHARE of the block's words; otherwise {} (block kept).
    """
    words = _html_words(lines[region.start:region.end])
    if not words:
        return {}
    shares = [sum(1 for word in words if word in flat) / len(words) for flat in flats]
    best = max(range(len(flats)), key=lambda i: (shares[i], -i))
    if shares[best] < GRID_COVER_SHARE:
        return {}
    return {index: best for index in range(region.start, region.end)}


def _latex_copies(lines: List[str],
                  tables: Sequence[TableForText]) -> Dict[int, Tuple[int, int]]:
    """
    {table index: (start, end)} for each LaTeX array or tabular block that
    is a copy of a table (rule 4): at least MARKDOWN_MIN_SHARE of its cells
    are cells of that table's grid. One block per table, the first found.
    """
    grid_cells = [set(_grid_cells(table.grid)) for table in tables]
    kept: Dict[int, Tuple[int, int]] = {}
    for start, end in _latex_blocks(lines):
        cells = _latex_cells("\n".join(lines[start:end]))
        if not cells:
            continue
        shares = [sum(1 for cell in cells if cell in mine) / len(cells) for mine in grid_cells]
        best = max(range(len(tables)), key=lambda i: (shares[i], -i))
        if shares[best] >= MARKDOWN_MIN_SHARE and best not in kept:
            kept[best] = (start, end)
    return kept


def _latex_blocks(lines: List[str]) -> List[Tuple[int, int]]:
    """
    Display-maths spans (`$$ ... $$`, `\\[ ... \\]`) holding an array or a
    tabular, and bare `\\begin{tabular} ... \\end{tabular}` spans. A span
    that never closes is not a block.
    """
    blocks, index = [], 0
    while index < len(lines):
        end = _latex_block_end(lines, index)
        if end is None:
            index += 1
            continue
        if _LATEX_TABLE_START.search("\n".join(lines[index:end])):
            blocks.append((index, end))
        index = end
    return blocks


def _latex_block_end(lines: List[str], start: int) -> Optional[int]:
    """End (exclusive) of the maths or tabular span opening on `start`, or None."""
    opening = lines[start].strip()
    for opener, closer in (("$$", "$$"), ("\\[", "\\]")):
        if opening.startswith(opener):
            if closer in opening[len(opener):]:
                return start + 1                 # opens and closes on one line
            return next((j + 1 for j in range(start + 1, len(lines))
                         if closer in lines[j]), None)
    if "\\begin{tabular}" in opening:
        return next((j + 1 for j in range(start, len(lines))
                     if "\\end{tabular}" in lines[j]), None)
    return None


def _latex_cells(block: str) -> List[str]:
    """The block's non-empty cells, split at `&`, `\\\\` and line breaks, folded."""
    body = _LATEX_STRUCTURE.sub(" ", block)
    cells = (_cell_fold(cell) for cell in re.split(r"&|\\\\|\n", body))
    return [cell for cell in cells if cell]


def _grid_cells(grid: str) -> List[str]:
    """The HTML grid's non-empty cells, folded as LaTeX cells are."""
    cells = (_cell_fold(cell) for cell in _GRID_CELL.findall(grid or ""))
    return [cell for cell in cells if cell]


def _cell_fold(cell: str) -> str:
    """A cell as compared: T-A's `_flat` folding, then `_` removed."""
    return _flat(cell).replace("_", "")


def _word_pool(text: str) -> Counter:
    """The table's words, counted, as they are compared."""
    return Counter(_words(text))


def _fold(text: str) -> str:
    """
    Text with look-alikes made equal (GATE_R3.md, rule 1): HTML apostrophes,
    detached accents joined to their word, NFKD without combining marks
    (µ becomes μ, "é" becomes "e"), dashes, curly quotes, LaTeX markers;
    lower case.
    """
    text = _DETACHED_ACCENT.sub("", (text or "").replace("&#x27;", "'"))
    text = unicodedata.normalize("NFKD", text)
    text = "".join(ch for ch in text if not unicodedata.combining(ch))
    return text.translate(_LOOK_ALIKES).lower()


def _flat(text: str) -> str:
    """Folded text without markup or spaces: what "a grid holds it" is tested against."""
    return "".join(_fold(_MARKUP.sub(" ", text)).split())


def _words(text: str) -> List[str]:
    """Folded words without surrounding punctuation or `|`; empty ones dropped."""
    if _MARKDOWN_SEPARATOR.match(text or "") and "-" in (text or ""):
        return []                            # a Markdown "|---|---|" row
    words = (word.strip(_EDGE_PUNCTUATION) for word in _fold(text).replace("|", " ").split())
    return [word for word in words if word]
