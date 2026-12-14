# Security review: Prajnya 6.13.0

Reviewed 2026-12-14, before the 6.13.0 release. Repeated for every release.

## What was checked

**Every Python package of a clean install: 108**, the exact set and versions
in [`requirements.lock`](requirements.lock) (the 19 packages Prajnya names
in `requirements.txt` and `benchmark/requirements.txt`, and everything they
pull in). Each version was checked against two advisory databases with
`pip-audit` 2.10.1:

| database | packages checked | known vulnerabilities |
|---|---|---|
| PyPI advisory database (hash-checked against the lock) | 108 | **4, all in orjson** |
| OSV (osv.dev) | 108 | **the same 4** |

The lock itself was tested: a fresh environment installed from it with
`pip install --require-hashes` has exactly these 108 packages, and the full
test suite passes in it.

## Finding: orjson 3.13.0, four advisories, no fixed version

`orjson` turns data into JSON text and back. Prajnya does not name it; NiceGUI,
the toolkit of Prajnya Studio, brings it in. Four advisories were published on
8 to 10 December 2026, and 3.13.0 is the newest release, so there is nothing to
upgrade to yet.

| advisory | what can go wrong |
|---|---|
| CVE-2026-111186, CVE-2026-120506 | memory is overwritten while a list is written as JSON |
| CVE-2026-111189 | memory that was already released is read while JSON is parsed |
| CVE-2026-111182 | keys are mixed up while JSON is parsed |

- **The command line (`run_prajnya.py`) is not affected:** it never loads orjson.
- **Prajnya Studio, up to 6.12.0, uses orjson** to send page content, including
  text taken from your PDFs, to the screen. Whether a crafted PDF can trigger
  the flaws this way was not tested; assume that it can, and update.
- **Prajnya Studio 6.13.0 does not load orjson.** It uses Python's own JSON
  code, which NiceGUI supports as its fallback (`src/gui/__init__.py`). The
  package is still installed, because NiceGUI requires it, so a scanner will
  still report it. `tests/test_studio_json_library.py` fails if Studio ever
  loads it again. All eight Studio screens and nine processed documents showed
  the same text with either library.

The block will be removed when a fixed orjson is out and pinned.

## What this does not cover

A scan of Python package versions cannot see the following; each is named
so that it is not mistaken for covered.

- **PDFium, inside `pypdfium2`.** Prajnya opens PDFs you give it, and
  PDFium is the code that parses them: a crafted PDF is the most likely
  attack on any PDF tool. `pypdfium2` 5.15.2 is pinned because each
  release bundles a different PDFium build that extracts text differently,
  and every published number was measured on this one. A newer PDFium
  can only be taken after a corpus comparison. **Advice:** process PDFs
  you trust, or run Prajnya under an account that holds nothing else of
  value, as you would any document parser.
- **`llama-server` (llama.cpp).** Not a Python package and not shipped:
  you install it yourself. Prajnya only connects to it on `127.0.0.1`.
  Its security is llama.cpp's; keep it to the local machine.
- **Model files.** Not code. Each run compares a model file's size with the
  size its Hugging Face repository publishes, and records the result; the
  sha256 the repository publishes is listed in
  [`models/manifest.yaml`](models/manifest.yaml) with the exact download URL,
  so you can verify a download yourself. Prajnya does not hash model files.
- **Your configuration and keys** (`.env`): never shipped, never logged.

## Exposure

- **Prajnya Studio** listens on `127.0.0.1` (this machine) by default. It
  serves its icons and, one file at a time, the figure and table images of
  the document on screen; no web route exposes the output folder as a whole.
- **Network use by a run:** only the local `llama-server`, and, at the
  `zotero` and `online` citation levels, the services those levels name
  (Zotero; Crossref and OpenAlex), which receive a DOI or a title and first
  author, never page content.

## How findings are handled

Each finding is recorded here with whether Prajnya's use reaches the
vulnerable code and whether a fixed version exists. Raising a pin is its own
step: the new version is installed, the corpus is run again and compared,
and only then does the pin move (a different package version can change the
output). For this release no pin could be raised: the one finding has no fixed
version, so the affected package was taken out of use instead (see above).

## The machine-readable files

- [`requirements.lock`](requirements.lock): every package, exact version,
  sha256 of every file PyPI publishes for it.
- [`sbom.cdx.json`](sbom.cdx.json): CycloneDX 1.6 bill of materials, every
  package and model file with its licence and hashes.
- [`NOTICE`](NOTICE): licences. Every package is OSI-permissive except three
  MPL-2.0 dependencies (certifi, bidict, orjson), used only unmodified as
  pip installs them.
