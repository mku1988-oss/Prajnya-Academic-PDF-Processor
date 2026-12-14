"""
Prajnya Studio must not use orjson (unpatched memory-safety flaws, see
SECURITY_REVIEW.md). These tests fail if any way of starting Studio loads it.

Each check runs in a fresh Python process: NiceGUI chooses its JSON library once,
at import, so inside the test run the answer would depend on which test came first.
"""

from __future__ import annotations

import subprocess
import sys

import pytest

from src.processing.paths import REPO_ROOT

REPORT = """
import sys
import nicegui.json
print(nicegui.json.dumps.__module__, sys.modules.get("orjson"))
"""


def json_library_after(first_lines: str) -> str:
    """What NiceGUI uses for JSON in a new process that starts with `first_lines`."""
    done = subprocess.run([sys.executable, "-X", "utf8", "-c", first_lines + REPORT],
                          cwd=REPO_ROOT, capture_output=True, text=True,
                          encoding="utf-8", timeout=180)
    assert done.returncode == 0, done.stderr
    return done.stdout.strip().splitlines()[-1]


@pytest.mark.parametrize("first_lines", [
    "import src.gui.app",
    "import src.gui.pages.results",
    # Studio's desktop window is a second process, which loads the launcher only.
    "import run_prajnya_studio",
])
def test_studio_uses_pythons_own_json(first_lines):
    assert json_library_after(first_lines) == "nicegui.json.builtin_wrapper None"
