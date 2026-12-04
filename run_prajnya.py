#!/usr/bin/env python
"""
Shastrasaara V6 entrypoint — process a PDF, or a folder of them.

For biology researchers: point this at a paper and it runs the whole pipeline
— CPU pre-pass, classification, title-page metadata, body reading, table
repair, figure extraction — and writes the result as JSON.

    run_prajnya.py --pdf "paper.pdf"
    run_prajnya.py --pdf "paper.pdf" --pages 1 4 7
    run_prajnya.py --pdf "C:/papers"                    a whole folder
    run_prajnya.py --pdf "C:/papers" --recursive --noninteractive
    run_prajnya.py --review                             fix flagged metadata

**Every document is recorded, and incomplete ones are flagged.** A citation
needs a title, authors, a DOI and a journal; anything short of all four is
written to the ledger as `provisional` and offered for correction — at the end
of a batch, never in the middle of one. `--review` picks up whatever is still
flagged, from any earlier run, without reading a PDF or calling a model.

**Books are asked about, not assumed.** Whatever a document turns out to be is
decided before it is read, because the difference between a paper and a
345-page volume is minutes versus hours of GPU. Point this at a folder and it
classifies everything first, shows you what it found, and settles what to do
with any book *before* the first GPU call. Then it runs unattended.

`--chapters` answers the same question from a script, and `--noninteractive`
takes the cheap default (front matter and chapter map only) — never the
expensive one, since nobody is watching to stop it.

The local llama-server (router mode) must already be running for the offline
path; see CLAUDE.md, "Running things".

---

**This file is a front end, and only a front end.** The work itself lives in
`src/processing/runner.py`, so that the graphical interface can do exactly the
same work without importing argparse or a terminal prompt. What stays here is
the command line, logging setup, the terminal's way of asking questions, and
the exit code. Everything below the line "hand it to the runner" is shared.
"""

from __future__ import annotations

import sys

# =============================================================================
# Interpreter guard -- see run_prajnya_studio.py for the full reasoning
# =============================================================================
#
# Short version, all of it measured: the shebang above says `python`, not
# `python3`, because running this file by its own filename on Windows hands it
# to `C:\WINDOWS\py.exe`, which resolves a `/usr/bin/env <name>` shebang
# against PATH -- and a conda env ships only `python.exe`, no `python3.exe`.
# `python3` therefore misses and py.exe falls back to its highest REGISTERED
# interpreter (C:\Python313), ignoring the activated environment. `python`
# hits the env and the obvious command works.
#
# The version check is what makes that safe: with `python` and the env NOT
# activated, PATH falls through to miniconda3 base, which has Python 3.12.9,
# numpy 2.0.1 AND python-dotenv -- it would run happily on the wrong numpy
# major version, which is the silent failure this project cannot afford.
#
# Duplicated in the two entrypoints rather than shared: an entrypoint that
# imports a helper in order to report that imports are broken has a
# bootstrapping problem. Messages are ASCII-only (Windows console is cp1252).

#: The `prajnya` conda env is Python 3.14.10 (raised from 3.10 in session 48:
#: 3.10 reached end of life in Oct 2026). A pin, not a discovery -- change this
#: line if the environment is ever deliberately upgraded. 3.14 still tells the
#: right env apart from miniconda base (3.12) and the system Python (3.13).
_REQUIRED_PYTHON = (3, 14)


def _wrong_interpreter(problem: str) -> None:
    """Stop with an explanation instead of a traceback about a package that,
    on the correct interpreter, is installed."""
    sys.exit(
        f"\nShastrasaara could not start: {problem}\n"
        "\n"
        f"  interpreter : {sys.executable}\n"
        f"  version     : {sys.version.split()[0]}"
        f"   (this project needs {_REQUIRED_PYTHON[0]}.{_REQUIRED_PYTHON[1]}.x)\n"
        "\n"
        "Use the project's environment -- a conda env named 'prajnya',\n"
        "created from requirements.txt:\n"
        "\n"
        "  conda activate prajnya\n"
        "  python run_prajnya.py --pdf \"paper.pdf\"\n"
        "\n"
        "If activation cannot find it by name, it is registered by path.\n"
        "'conda env list' prints where it is, and naming its interpreter\n"
        "directly always works:\n"
        "\n"
        "  <env>/python.exe run_prajnya.py --pdf \"paper.pdf\"\n"
        "\n"
        "See MANUAL.md, 'Installation in detail'.\n"
    )


if sys.version_info[:2] != _REQUIRED_PYTHON:
    _wrong_interpreter("the wrong Python is running this file.")

# load_dotenv() BEFORE any project import: config/loader.py interpolates
# ${ENV} from os.environ but does not read .env itself (see CLAUDE.md,
# "Modularity contracts"). Skipping this silently disables Zotero.
try:
    from dotenv import load_dotenv
except ModuleNotFoundError:
    _wrong_interpreter("this Python has none of the project's dependencies.")

load_dotenv()

import argparse
import logging
import os
import time
from pathlib import Path
from typing import Any, Dict, Optional

from src.processing.batch import PreflightEntry, find_pdfs, write_batch_summary
from src.processing.book_prompt import ask_about_book, show_preflight
from src.processing.citations.level import CITATION_LEVELS, require_built, resolve_level
from src.processing.env_settings import env_setting
from src.processing.citations.recite import SKIPPED as RECITE_SKIPPED, recite_documents
from src.processing.cli_support import parse_chapters, parse_pages
from src.processing.config.loader import ConfigLoader
from src.processing import operations

# Several names below are imported but not called here. That is deliberate:
# they used to be DEFINED in this file, and callers — the test suite among them
# — still reach for `run_prajnya.build_document_json`, `record_document`,
# `resolve_document_output` and friends. Re-exporting keeps this module the
# stable public face of a run while the implementations live under `src/`,
# where a second front end can reach them without importing a command line.
from src.processing.document_json import (
    PIPELINE_VERSION,
    build_document_json,
    last_resort_encoder as _last_resort_encoder,
    write_result as _write_result,
)
from src.processing.extractors.front_matter import DEFAULT_FRONT_MATTER_PAGES
from src.processing.ledger.semantic_ledger import LedgerRecord
from src.processing.paths import (
    CONFIG_ROOT,
    DEFAULT_LEDGER_PATH,
    DEFAULT_OUTPUT_ROOT,
    resolve_batch_output,
    resolve_document_output,
)
from src.processing.review import regenerate_document_json, regenerate_from_ledger
from src.processing.review_prompt import (
    offer_deferred_review,
    review_ledger,
    review_record,
)
from src.processing.run_request import RunRequest
from src.processing.utils.log_privacy import silence_http_request_logs
from src.processing.runner import (
    build_document_profile,
    decide_for_single,
    describe_book,
    open_ledger as _open_ledger,
    process_batch,
    process_one,
    read_title_pages,
    record_document,
    record_outcome,
    resolve_decisions,
    run_preflight,
)
from src.processing.title_page_store import TitlePageStore


def main() -> int:
    args = _parse_args()
    _setup_logging(args.verbose)
    log = logging.getLogger("run_prajnya")

    # V5 accepted "--pages 2-5"; keep that habit working, and let --chapters
    # take the same shorthand.
    args.pages = parse_pages(args.pages)
    args.chapters = parse_chapters(args.chapters, log)

    if args.review:
        return run_review(log)

    if args.recite:
        return run_recite(args, log)

    if not args.pdf:
        log.error("Give me a --pdf (a file or a folder), or --review.")
        return 1

    if not _citation_level_is_usable(args, log):
        return 1

    target = Path(args.pdf)
    if target.is_dir():
        return run_folder(target, args, log)
    if not target.is_file():
        log.error("Not a PDF or a folder: %s", target)
        return 1
    return run_one_document(target, args, log)


def run_review(log: logging.Logger) -> int:
    """
    Work through the ledger's flagged records — no PDF, no GPU, no model.

    For biology researchers: this is `--review` on its own. It opens the
    library's record book, finds every document whose metadata came out
    incomplete, and lets you fix them one at a time. Nothing is re-read.
    """
    ledger = _open_ledger(log, create=False)
    if ledger is None:
        log.error("No ledger to review (looked for %s).",
                  env_setting("LEDGER_PATH", DEFAULT_LEDGER_PATH))
        return 1

    review_ledger(ledger, logger=log)
    return 0


def run_recite(args: argparse.Namespace, log: logging.Logger) -> int:
    """
    Re-cite documents that are already processed. No PDF is read, no model runs.

    For biology researchers: this is `--recite`. Use it after changing the
    citation level (`citations.level` in the config, or `--citations`): it
    works out each document's bibliographic record again at that level from
    what its run already read, in well under a second per paper, and
    leaves every page, figure and table exactly as it was.

        run_prajnya.py --recite                       every document in run_outputs/
        run_prajnya.py --recite --citations local     at a level, for this once
        run_prajnya.py --recite --pdf <file|folder>   only these PDFs' documents
        run_prajnya.py --recite --out <run dir>       documents of another run

    A record somebody corrected by hand is never replaced.
    """
    if not _citation_level_is_usable(args, log):
        return 1

    out_root = resolve_batch_output(args.out)
    json_paths, missing = _documents_to_recite(args, out_root)
    for pdf in missing:
        log.warning("%s has not been processed yet (no %s): nothing to re-cite.",
                    pdf.name, f"{pdf.stem}.v6.json")
    if not json_paths:
        log.error("No processed documents to re-cite under %s.", out_root / "documents")
        return 1

    config = ConfigLoader(CONFIG_ROOT, logger=log).strategy()
    results = recite_documents(json_paths, config, override=args.citations,
                               ledger=_open_ledger(log), logger=log)
    _report_recite(results, log)
    return 2 if any(result.status == RECITE_SKIPPED for result in results) else 0


def run_folder(folder: Path, args: argparse.Namespace,
               log: logging.Logger) -> int:
    """
    Process every PDF in a folder, deciding the expensive questions first.

    For biology researchers: this classifies everything up front — cheap, CPU
    only — shows you what it found, and settles what to do with any book
    BEFORE any GPU work starts. Then it runs without interruption, so the
    batch can be left alone. A document that fails is recorded and the rest
    continue.

    All this function does is supply the terminal's answers — a table to show
    the pre-flight, a prompt to ask about a book, a question at the end about
    incomplete metadata. The run itself belongs to `runner.process_batch`.
    """
    paths = find_pdfs(folder, recursive=args.recursive)
    if not paths:
        log.error("No PDFs in %s", folder)
        return 1

    request = RunRequest.from_args(args, paths=paths)
    entries = run_preflight(request, logger=log)
    show_preflight(entries)
    resolve_decisions(entries, request,
                      prompt=None if args.noninteractive else ask_about_book,
                      logger=log)

    ledger = _open_ledger(log)
    recorder = _start_operations_report(log)
    start = time.time()
    try:
        results = process_batch(entries, request, ledger, logger=log)
    finally:
        if recorder is not None:
            recorder.stop()
            operations.activate(None)
    elapsed = time.time() - start

    _offer_review(results, ledger, args, log)

    summary_path = write_batch_summary(entries, results, request.out_root, elapsed,
                                       operations=recorder, run_id=request.run_id)
    failed = sum(1 for value in results.values() if value.get("error"))
    log.info("Batch done: %d processed, %d failed, %.1fs -> %s",
             len(results) - failed, failed, elapsed, summary_path)
    return 2 if failed else 0


def _start_operations_report(log: logging.Logger):
    """
    Start the operations report for a folder run (`operations_report` in the
    strategy config, on by default), or return None when it is switched off.
    """
    try:
        config = ConfigLoader(CONFIG_ROOT, logger=log).strategy() or {}
        enabled = bool(config.get("operations_report", True))
    except Exception as error:
        log.warning("Could not read operations_report (%s); the report stays on.", error)
        enabled = True
    if not enabled:
        return None
    recorder = operations.OperationsRecorder(logger=log)
    operations.activate(recorder)
    recorder.start()
    return recorder


def run_one_document(pdf_path: Path, args: argparse.Namespace,
                     log: logging.Logger) -> int:
    """
    Process a single PDF, asking about a book unless told not to.

    A single document takes the SAME path a batch takes — it is built into a
    one-entry pre-flight list and handed to `runner.process_one`. Keeping one
    document and thirty on one code path is what stops them drifting apart.
    """
    request = RunRequest.from_args(args)
    backend = _backend_for(request)
    profile = build_document_profile(pdf_path, backend, args.front_matter_pages)
    decision = decide_for_single(
        profile, pdf_path, request,
        prompt=None if args.noninteractive else ask_about_book,
        backend=backend, logger=log)

    entry = PreflightEntry(path=pdf_path, document_type=profile.document_type,
                           confidence=profile.classification_confidence or 0.0,
                           page_count=profile.page_count, decision=decision)
    # A single PDF is a chunk of one (T39): the same title phase, then the
    # same body phase, as a batch. Its saved title page is removed once the
    # document is done; after a crash it stays for the re-run.
    title_pages = TitlePageStore(request.out_root, logger=log)
    read_title_pages([entry], request, backend, title_pages, log)
    # The profile is handed on rather than rebuilt: deciding whether this was a
    # book already cost one full front-matter scan, and the answer has not
    # changed since.
    outcome = process_one(entry, request, backend=backend, logger=log,
                          profile=profile, title_pages=title_pages)
    title_pages.discard(pdf_path)

    if outcome.error:
        log.error("Failed: %s", outcome.error)
        return 2

    ledger = _open_ledger(log)
    record = record_outcome(pdf_path, outcome.metadata, outcome.document_type,
                            outcome.output, ledger, log)
    if record.requires_review and not args.noninteractive:
        _review_now(record, outcome.output, ledger, log)

    if outcome.errors:
        log.error("Completed with errors: %s", outcome.errors)
        return 2
    return 0


# --- helpers (after the main functions, per CLAUDE.md) ----------------------

def _documents_to_recite(args: argparse.Namespace, out_root: Path):
    """
    The output files `--recite` should work on, and the PDFs that have none.

    With `--pdf`, only the documents of that PDF (or of the PDFs in that
    folder); without it, every document in the run directory.

    Returns:
        `(json_paths, pdfs_without_a_document)`.
    """
    documents = out_root / "documents"
    if not args.pdf:
        return sorted(documents.glob("*.v6.json")), []

    target = Path(args.pdf)
    pdfs = find_pdfs(target, recursive=args.recursive) if target.is_dir() else [target]
    found, missing = [], []
    for pdf in pdfs:
        json_path = documents / f"{pdf.stem}.v6.json"
        (found if json_path.is_file() else missing).append(json_path if json_path.is_file() else pdf)
    return found, missing


def _report_recite(results, log: logging.Logger) -> None:
    """One line per document that changed, then the totals."""
    for result in results:
        for name, (before, after) in result.changed.items():
            log.info("  %s  %s: %r -> %r", result.document[:40], name, before, after)
        if result.level_after == "online" and result.reference_list_status:
            log.info("  %s  references: %s", result.document[:40],
                     _reference_summary(result))
    counts = {status: sum(1 for r in results if r.status == status)
              for status in ("recited", "level_recorded", RECITE_SKIPPED)}
    flagged = sum(1 for r in results if r.requires_review)
    level = next((r.level_after for r in results if r.level_after), "?")
    log.info("Re-cited at level %s: %d derived again, %d kept (level recorded), "
             "%d skipped; %d flagged for review.", level, counts["recited"],
             counts["level_recorded"], counts[RECITE_SKIPPED], flagged)


def _reference_summary(result) -> str:
    """'254 (found)' when a list was written, else just its status, e.g. 'not_available'."""
    if result.reference_count:
        return f"{result.reference_count} ({result.reference_list_status})"
    return str(result.reference_list_status)


def _citation_level_is_usable(args: argparse.Namespace, log: logging.Logger) -> bool:
    """
    Check the citation level ONCE, before any PDF is opened or model loaded.

    For biology researchers: the level decides what may leave this computer.
    A misspelt level in the config, or a level that is not built yet, must
    stop the run here with a plain message, not after the first document's
    GPU work, and never by quietly running at some other level.

    Returns:
        Whether the run can go ahead.
    """
    try:
        config = ConfigLoader(CONFIG_ROOT, logger=log).strategy()
        level, set_by = resolve_level(config, args.citations)
        require_built(level)
    except (ValueError, NotImplementedError) as error:
        log.error("%s", error)
        return False
    log.info("Citation level for this run: %s (set by %s)", level, set_by)
    return True


def _backend_for(request: RunRequest):
    """The PDF backend this run uses — built once and shared, as a batch does."""
    from src.processing.pdf import get_backend

    return get_backend(request.backend)


def _review_now(record: LedgerRecord, out_path: Optional[Path], ledger,
                log: logging.Logger) -> None:
    """
    Fix one document's metadata straight away, then re-write its JSON.

    Only ever reached for a SINGLE document at a terminal. A batch defers all
    of this to the end (see `offer_deferred_review`) — a run that stops to ask
    a question halfway is a run nobody can leave alone.
    """
    corrected = review_record(record)
    if corrected is None:            # EOF or Ctrl-C: leave it flagged
        return

    from src.processing.review import save_record

    save_record(ledger, corrected, log)
    if out_path is not None:
        regenerate_document_json(out_path, corrected, log)


def _offer_review(results: Dict[str, Any], ledger, args: argparse.Namespace,
                  log: logging.Logger) -> None:
    """
    Once the batch is done, offer to fix everything that came out incomplete.

    For biology researchers: this is the end-of-run moment. Whatever needed
    your attention was collected while the batch ran without interrupting it;
    now you are asked once. Corrections are written back into the affected
    JSON files, and only those.
    """
    pending = {Path(path): Path(value["output"])
               for path, value in results.items()
               if value.get("requires_review") and value.get("output")}

    if not pending:
        return

    if args.noninteractive or ledger is None:
        log.info("%d document(s) need metadata review — run with --review.",
                 len(pending))
        return

    if not offer_deferred_review(list(pending), ledger, logger=log):
        return

    updated = regenerate_from_ledger(pending, ledger, log)
    log.info("Re-wrote %d output file(s) from the corrected ledger.", updated)


def _parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Process a research article PDF (V6)")
    parser.add_argument("--pdf", default=None,
                        help="path to a PDF, or to a FOLDER of PDFs")
    parser.add_argument("--review", action="store_true",
                        help="review flagged metadata in the ledger and stop "
                             "(no PDF is read, no model is called)")
    parser.add_argument("--recursive", action="store_true",
                        help="with a folder, search subdirectories too")
    parser.add_argument("--noninteractive", action="store_true",
                        help="never prompt; books take the safe default "
                             "(front matter and chapter map only)")
    parser.add_argument("--pages", nargs="*", default=None,
                        help="1-based pages: '4', '2-5', or '1 3-5' (default: all)")
    parser.add_argument("--force", action="store_true",
                        help="re-process even if the ledger already has the document")
    parser.add_argument("--recite", action="store_true",
                        help="re-cite documents ALREADY processed, at the current citation "
                             "level, and stop: no PDF is read and no model is called. "
                             "With --pdf, only those documents; without, every document "
                             "in the run directory (--out, default run_outputs)")
    parser.add_argument("--citations", default=None, choices=CITATION_LEVELS,
                        help="how the bibliographic record is established, for this run only: "
                             "local (nothing leaves the machine), zotero (your Zotero "
                             "library) or online (Crossref and OpenAlex; also builds the "
                             "reference list and links in-text citations). Default: `citations.level` "
                             "in config/research_article_strategy.yaml")
    parser.add_argument("--out", default=None,
                        help="where results go: the run directory (documents/, "
                             "figures/, tables/ beneath it). For one PDF, a path "
                             "ending in .json is the output file itself. Default: "
                             f"{DEFAULT_OUTPUT_ROOT} (documents/, figures/, tables/ "
                             "and the batch summary all live under it)")
    parser.add_argument("--chapters", nargs="*", default=None,
                        help="BOOKS ONLY: which chapters to read, e.g. --chapters 3 4 "
                             "or --chapters 3-5. "
                             "Omit to read the front matter and chapter map only "
                             "(seconds, no GPU). Passing this with no numbers reads "
                             "EVERY chapter, which for a full volume is hours of GPU")
    parser.add_argument("--max-pages", type=int, default=None,
                        help="BOOKS ONLY: ceiling on how many body pages to read")
    parser.add_argument("--front-matter-pages", type=int,
                        default=DEFAULT_FRONT_MATTER_PAGES,
                        help="how many leading pages to scan for DOI/ISBN/ISSN "
                             f"(default: {DEFAULT_FRONT_MATTER_PAGES})")
    parser.add_argument("--backend", default=None,
                        help="PDF backend name (default: pypdfium2)")
    parser.add_argument("--chunk-size", type=int, default=None,
                        help="documents per chunk in a folder run: the title model reads "
                             "every title page of a chunk, then the body model every "
                             "body, so models swap twice per chunk instead of twice per "
                             "paper. 1 = title then body per document. Default: "
                             "`batching.chunk_size` in config/research_article_strategy.yaml")
    parser.add_argument("--verbose", action="store_true", help="DEBUG logging")
    return parser.parse_args()


def _setup_logging(verbose: bool) -> None:
    logging.basicConfig(
        level=logging.DEBUG if verbose else logging.INFO,
        format="%(asctime)s %(levelname)-7s %(name)s: %(message)s",
        datefmt="%H:%M:%S",
    )
    # The HTTP libraries print request addresses, and Zotero's address holds
    # the user's API key. See src/processing/utils/log_privacy.py.
    silence_http_request_logs()


if __name__ == "__main__":
    sys.exit(main())
