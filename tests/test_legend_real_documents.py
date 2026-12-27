"""The legend pass (fix T-LG, contract 1.11) on the nine stored documents.

For biology researchers: round 1 of the review left whole pages of running
text marked as legend (JRuberti p3 and the Collagen structure p6 fell to 0
characters of body). These tests re-check the nine stored documents:

1. the two round-one regressions keep their full stored body;
2. the legend pass never marks a page of running text: on every page the
   legend pass pushes below half its stored body, each caption span is made
   mostly (at least half) of the words of a figure or table record's caption
   near the page — a legend is its own record's words, running prose is not
   (measured on these documents: 0.64 to 1.00 for genuine legends).

Pages of the documents' own front matter, back matter or abstract are not
the legend pass's doing: they drop the same way with the legend pass off
(the stored bodies predate those contracts), so the second test compares
against a rebuild with the legend pass disabled. Skipped when the stored
run outputs are not on this machine, so the tests never depend on them.
"""
import os
from pathlib import Path

import json
import pytest
from unittest import mock

import src.processing.utils.page_body as page_body
from src.processing.utils.legend_spans import _plain_words
from src.processing.utils.page_body import pages_with_body
from src.processing.paths import REPO_ROOT

#: The nine documents the round-1 and round-2 reviews measured on: the
#: repository's stored v6.13.0 run outputs (not shipped; the tests skip
#: without them). `PRAJNYA_LEGEND_DOCUMENTS` points elsewhere, e.g. from a
#: worktree, which has no run outputs of its own.
DOCUMENTS = Path(os.environ.get("PRAJNYA_LEGEND_DOCUMENTS")
                 or REPO_ROOT / "run_outputs_v6.13.0" / "documents")

#: The two pages round 1 wiped (whole pages of running text marked as
#: legend); they must keep their full stored body.
ROUND_ONE_REGRESSIONS = (("JRuberti.v6.json", 3),
                         ("Collagen structure- new tricks from a very old dog.v6.json", 6))


@pytest.mark.skipif(not DOCUMENTS.is_dir(),
                    reason="the stored run outputs are not on this machine")
def test_the_round_one_page_wipes_are_fixed():
    """JRuberti p3 and the Collagen structure p6 keep their whole stored
    body: no legend pass runs over a page of running text there."""
    for name, number in ROUND_ONE_REGRESSIONS:
        with open(DOCUMENTS / name, encoding="utf-8") as handle:
            document = json.load(handle)
        stored = next(page for page in document["pages"] if page["page_number"] == number)
        written = next(page for page in pages_with_body(_stripped(document))
                       if page["page_number"] == number)
        assert len(written["body"]) == len(stored.get("body") or ""), (name, number)


@pytest.mark.skipif(not DOCUMENTS.is_dir(),
                    reason="the stored run outputs are not on this machine")
def test_the_legend_pass_never_marks_a_page_of_running_text():
    """On every page the legend pass pushes below half its stored body, each
    caption span it placed is made mostly of the words of a record's caption
    near the page: the pass marks genuine legends, never running prose."""
    with_pass = _rebuild(False)
    without_pass = _rebuild(True)
    overreached = []
    for name, (document, rows) in with_pass.items():
        baseline = {written["page_number"]: written
                    for written, _ in without_pass[name][1]}
        for written, stored_body in rows:
            base = baseline[written["page_number"]]
            if not (stored_body and len(written["body"]) < stored_body / 2
                    <= len(base["body"])):
                continue  # not the legend pass's doing (front/back matter, ...)
            caption_words = _caption_words(document, written["page_number"])
            for span in written["metadata"]["outside_body"]:
                if span["kind"] != "caption":
                    continue
                words = _plain_words(written["content"][span["start"]:span["end"]])[0]
                share = sum(word in caption_words for word in words) / max(len(words), 1)
                if share < 0.5:
                    overreached.append((name, written["page_number"], span["start"],
                                        span["end"], round(share, 2)))
    assert not overreached, overreached


def _stripped(document):
    """The document's pages without their stored `body`, `outside_body` and
    `furniture`, so `pages_with_body` rebuilds them from the text alone."""
    pages = []
    for page in document["pages"]:
        copy = {key: value for key, value in page.items() if key != "body"}
        metadata = dict(copy.get("metadata") or {})
        metadata.pop("outside_body", None)
        metadata.pop("furniture", None)
        copy["metadata"] = metadata
        pages.append(copy)
    return pages


def _rebuild(with_legend_pass):
    """{document name: (document, [(rebuilt page, stored body length), ...])}
    for the nine stored documents; with `with_legend_pass` off, the legend
    pass places nothing and the other passes still run."""
    result = {}
    for path in sorted(DOCUMENTS.glob("*.v6.json")):
        with open(path, encoding="utf-8") as handle:
            document = json.load(handle)
        pages = _stripped(document)
        if with_legend_pass:
            written = pages_with_body(pages)
        else:
            with mock.patch.object(page_body, "legend_spans",
                                   lambda *args, **kwargs: ([], [], [])):
                written = pages_with_body(pages)
        stored = [len(page.get("body") or "") for page in document["pages"]]
        result[path.name] = (document, list(zip(written, stored)))
    return result


def _caption_words(document, number):
    """The plain words of every figure or table record's caption on this page
    or the two around it: the vocabulary a genuine legend on the page is
    made of."""
    words = set()
    for page in document["pages"]:
        if abs(page["page_number"] - number) > 2:
            continue
        metadata = page.get("metadata") or {}
        for kind in ("figures", "tables"):
            for item in metadata.get(kind) or []:
                caption = (item.get("caption") or "").strip()
                if len(caption) >= 30:
                    words.update(_plain_words(caption)[0])
    return words