"""
Amendment A20: the benchmark adapter reads Prajnya's `body`, not its `content`.

For biology researchers: Prajnya now writes, next to a page's `content`, its
`body` - the page text with the running heads, legends, tables and reference
list taken out, and with a drop capital rejoined on the article's first line
("T$^{he}$ germline" -> "The germline"). The benchmark used to rebuild that
text itself from `content` and never saw Prajnya's own version. These tests
check, on hand-made pages whose right answer is known, that the adapter now
reads `body`, that the citation and mention offsets are moved into it, and
that the offset rules copied into the adapter really are Prajnya's. No file,
no model, no PDF.
"""
import sys
from pathlib import Path

import pytest

pytest.importorskip("rapidfuzz")

REPO_ROOT = Path(__file__).resolve().parents[1]
for folder in (REPO_ROOT, REPO_ROOT / "benchmark"):
    if str(folder) not in sys.path:
        sys.path.insert(0, str(folder))

from adapters import prajnya                                        # noqa: E402
from src.processing.utils.page_body import text_without             # noqa: E402


# --- a page without `body` converts exactly as before -------------------------

def test_a_page_without_body_is_converted_as_before():
    """Older outputs carry no `body`: the furniture is blanked with spaces."""
    page = {"page_number": 1,
            "content": "Running head\nThe germline is conserved.",
            "metadata": {"furniture": [{"kind": "running_head", "start": 0, "end": 12}]}}
    assert prajnya.body_text(page) == " " * 12 + "\nThe germline is conserved."


# --- a page with `body`: text and offsets -------------------------------------

# Where each part of the made-up page text stands (see `make_page`).
PLACEHOLDER = 19          # "[[FIGURE 1]]", a whole line left out (with its break: 13)
PLACEHOLDER_END = 31      # just past the "[[" ... "]]" text
RUNNING = 32              # "Cells were fixed and", a kept line
LEGEND = 53               # "**Fig. 1.** ...", a whole line left out (with its break: 58)
LEGEND_LENGTH = 57        # the legend's own length


def make_page():
    """One page: a placeholder line and a legend line left out (a legend
    written in the middle of the page text), each with its line break."""
    content = ("Intro to the study\n"
               "[[FIGURE 1]]\n"
               "Cells were fixed and\n"
               "**Fig. 1.** The fixative was paraformaldehyde and imaged.\n"
               "then imaged on a confocal.\n")
    spans = [{"kind": "placeholder", "start": PLACEHOLDER, "end": PLACEHOLDER_END},
             {"kind": "caption", "start": LEGEND, "end": LEGEND + LEGEND_LENGTH}]
    return {"page_number": 1, "content": content,
            "body": text_without(content, spans),
            "metadata": {"furniture": [], "outside_body": spans}}


def test_body_text_takes_the_pages_own_body():
    """`body` is read as written; Prajnya's headings are still blanked in it."""
    page = make_page()
    page["metadata"]["headings"] = [{"text": "Intro to the study"}]
    text = prajnya.body_text(page)
    assert "Intro to the study" not in text
    assert "paraformaldehyde" not in text            # the legend is gone from `body`
    assert text.startswith(" " * len("Intro to the study"))
    assert "Cells were fixed and\nthen imaged on a confocal." in text


@pytest.mark.parametrize("offset,expected", [
    (0, 0),                     # before everything
    (10, 10),                   # inside the first kept line
    (PLACEHOLDER, 19),          # at the placeholder line's start
    (PLACEHOLDER + 6, 19),      # inside it: it was placed where it stood
    (PLACEHOLDER_END, 19),      # at its end (the line break is left out too)
    (RUNNING, 19),              # just after it: 13 characters gone before it
    (RUNNING + 3, 22),          # 3 characters into that same line
    (LEGEND, 40),               # at the legend's start: 13 characters gone before it
    (LEGEND + 7, 40),           # inside the legend
    (LEGEND + LEGEND_LENGTH, 40),  # at the legend's end
    (1000, 67),                 # past the end of the page: clamped to `body`
])
def test_offsets_move_into_the_body(offset, expected):
    """A `content` offset becomes the offset in `body` where the same text is."""
    page = make_page()
    moved = prajnya.body_offset(page, offset)
    assert moved == expected


def test_the_body_offset_points_at_the_same_word():
    """The mapping is checked on the words, not only on numbers: a word that
    survives (the last line) is found at the same place in `body`."""
    page = make_page()
    content, body = page["content"], page["body"]
    for word in ("then", "confocal"):
        offset = prajnya.body_offset(page, content.rindex(word))
        assert body[offset:offset + len(word)] == word


def test_an_offset_inside_a_removed_span_goes_to_where_the_span_stood():
    """A word that was left out (inside the legend) maps to the place where
    the legend was, not into the text after it."""
    page = make_page()
    offset = prajnya.body_offset(page, page["content"].index("paraformaldehyde"))
    assert offset == 40
    assert page["body"][offset:offset + 4] == "then"


def test_a_rejoined_drop_capital_moves_offsets_after_it():
    """Contract 1.10: `body` may differ from the rebuild by one rejoined
    drop capital; an offset past the change moves by the change in length."""
    content = "T$^{he}$ germline is conserved in mice.\n"
    page = {"page_number": 1, "content": content, "body": "The germline is conserved in mice.\n",
            "metadata": {"furniture": [], "outside_body": []}}
    for word in ("germline", "is", "conserved"):
        offset = prajnya.body_offset(page, content.index(word))
        assert page["body"][offset:offset + len(word)] == word
    assert prajnya.body_offset(page, content.index("T$^{he}$")) == 0


def test_an_offset_inside_the_changed_stretch_goes_to_its_start():
    """An offset that lands in the drop capital itself is put where the
    changed stretch starts (after the shared "T")."""
    content = "T$^{he}$ germline is"
    page = {"page_number": 1, "content": content, "body": "The germline is",
            "metadata": {"furniture": [], "outside_body": []}}
    assert prajnya.body_offset(page, 4) == 1          # inside "T$^{he}$"


def test_an_offset_moves_past_a_span_in_the_middle_of_a_line():
    """A left-out span with text before AND after it on the same line (not a
    whole line, so its break stays): offsets before, inside and after it map
    to where the same text is in `body`."""
    content = "Head\nThe germline is conserved.\n"
    spans = [{"kind": "caption", "start": 9, "end": 17}]      # "germline"
    page = {"page_number": 1, "content": content,
            "body": text_without(content, spans),
            "metadata": {"furniture": [], "outside_body": spans}}
    body = page["body"]
    assert body == "Head\nThe  is conserved.\n"
    assert prajnya.body_offset(page, content.index("The")) == body.index("The")
    assert prajnya.body_offset(page, 9) == 9                 # inside: where it stood
    assert prajnya.body_offset(page, content.index("conserved")) == body.index("conserved")
    assert prajnya.body_offset(page, len(content)) == len(body)


# --- markers and mentions carry body offsets ----------------------------------

def test_markers_and_mentions_get_body_offsets():
    """Both the marker's own offset and the offset found by searching the
    page text are moved into `body`."""
    page = make_page()
    content = page["content"]
    markers = [{"page_number": 1, "content_offset": content.index("then"),
                "numbers": [3, 4]},
               {"page_number": 1, "context_before": "Intro to the study",
                "numbers": [7]}]
    links = prajnya.markers_of(markers, [page])
    assert page["body"][links[0]["offset"]:].startswith("then imaged")
    # The context search ends on the line break after the heading line.
    assert page["body"][links[1]["offset"]:] == "\nCells were fixed and\nthen imaged on a confocal.\n"
    mentions = [{"page_number": 1, "content_offset": content.index("then"),
                 "number": 2, "targets": ["fig1"]}]
    (link,) = prajnya.mention_links(mentions, [page], "figure_ids")
    assert page["body"][link["offset"]:].startswith("then imaged")


def test_a_page_without_body_keeps_its_offsets():
    """No `body`: nothing to move, the offset stays where Prajnya put it."""
    page = {"page_number": 1, "content": "abc def", "metadata": {}}
    assert prajnya.body_offset(page, 4) == 4


# --- the copied rules are Prajnya's -------------------------------------------

@pytest.mark.parametrize("content,spans", [
    ("Intro to the study\n[[FIGURE 1]]\nCells were fixed.",
     [{"kind": "placeholder", "start": 19, "end": 31}]),
    ("A line\n**Fig. 1.** A long legend that spans the line.\nLast line.",
     [{"kind": "caption", "start": 7, "end": 55}]),
    # A span in the middle of a line, and two spans that touch.
    ("Head\nBody text continues here.\nTail\n",
     [{"kind": "running_head", "start": 0, "end": 4},
      {"kind": "table", "start": 5, "end": 9},
      {"kind": "reference_list", "start": 9, "end": 13}]),
    # A span in the middle of a line (text before and after it on that line),
    # beside a whole-line span that takes its line break too.
    ("Running head\nThe germline is conserved in mice.\n[[FIGURE 1]]\nLast line.\n",
     [{"kind": "running_head", "start": 0, "end": 12},
      {"kind": "caption", "start": 17, "end": 25},
      {"kind": "placeholder", "start": 48, "end": 60}]),
    # Overlapping spans, given in no particular order: they grow into one.
    ("One two three four\n",
     [{"kind": "caption", "start": 8, "end": 17},
      {"kind": "table", "start": 4, "end": 12}]),
    # The two cases that proved the first copy wrong (review, round 2): a
    # whole-line span whose raw end stands before the walk's position, with
    # CRLF and bare-CR breaks.
    ("bb\r\n", [{"kind": "placeholder", "start": 3, "end": 3},
                {"kind": "table", "start": 0, "end": 2},
                {"kind": "caption", "start": 0, "end": 1}]),
    ("\raaa\r\nb", [{"kind": "table", "start": 1, "end": 4},
                    {"kind": "placeholder", "start": 5, "end": 5},
                    {"kind": "reference_list", "start": 8, "end": 8}]),
])
def test_the_copied_rebuild_equals_prajnya_text_without(content, spans):
    """The adapter's copy of `text_without` gives the same text, span for span."""
    rebuild = prajnya._text_without(content, prajnya._removed_stretches(content, spans))
    assert rebuild == text_without(content, spans)
