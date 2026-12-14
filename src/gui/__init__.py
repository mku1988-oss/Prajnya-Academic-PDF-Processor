"""
Prajnya Studio.

For biology researchers: this file runs before any Studio screen is loaded, so
it is the one place to settle how Studio turns text into JSON (the format in
which text travels from Prajnya to the screen).

NiceGUI, the toolkit Studio is built with, uses the `orjson` library for this
when it can, and Python's own `json` otherwise. orjson 3.13.0, the newest
release, has published memory-safety flaws with no fixed version (see
SECURITY_REVIEW.md), and Studio would hand it text taken from PDFs. So Studio
tells Python that orjson is not available, and NiceGUI takes its own fallback.

Remove this once a fixed orjson is pinned in requirements.lock.
"""

import sys


def keep_orjson_out() -> None:
    """
    Make every later `import orjson` in this program fail with ImportError.

    `None` in `sys.modules` is Python's own way of saying "this module cannot be
    imported". It must happen before NiceGUI is imported, because NiceGUI chooses
    its JSON library once, at import. The installed package is not touched.
    """
    sys.modules["orjson"] = None  # type: ignore[assignment]


keep_orjson_out()
