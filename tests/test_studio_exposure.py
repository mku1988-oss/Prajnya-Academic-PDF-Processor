#!/usr/bin/env python3
"""
Audit 2.4 (6.9.0 assessment, P7): what Prajnya Studio exposes, pinned.

For biology researchers: Studio has no login. Two promises keep that safe on
a lab computer, and these tests fail if either is ever broken:
  1. by default it listens on 127.0.0.1 only (this computer, not the network);
  2. the only files a browser can fetch from it are Studio's own icons and
     the processed output folder (figure and table crops). A path that tries
     to climb out of those folders ("../.env", where API keys live) is refused.
"""

from __future__ import annotations

import sys

import pytest

import run_prajnya_studio as launcher
from src.gui import app as studio_app
from src.gui import theme
from src.gui import persistent_settings
from src.gui.pages.results import image_file


@pytest.fixture
def output_root(tmp_path, monkeypatch):
    """The Settings "Output Root", pointed at a scratch folder inside tmp_path."""
    root = tmp_path / "out"
    root.mkdir()
    monkeypatch.setattr(persistent_settings.SettingsManager, "output_root",
                        staticmethod(lambda: root))
    return root


def file_routes():
    """{URL prefix: the folder it serves} for every file-serving route of Studio."""
    from nicegui import app
    routes = {}
    for route in app.routes:
        path = getattr(route, "path", "")
        handler = _handler_of(route)
        if handler is not None and path.endswith("/{path:path}"):
            routes[path[:-len("/{path:path}")]] = handler
    return routes


class TestLoopbackByDefault:
    def test_the_launcher_binds_studio_to_loopback_without_host(self, monkeypatch):
        seen = {}
        monkeypatch.setattr(sys, "argv", ["run_prajnya_studio.py", "--no-browser"])
        monkeypatch.setattr(launcher, "_port_is_taken", lambda host, port: False)
        monkeypatch.setattr(studio_app, "main", lambda **kwargs: seen.update(kwargs))
        assert launcher.main() == 0
        assert seen["host"] == "127.0.0.1"

    def test_the_app_itself_defaults_to_loopback(self, monkeypatch):
        seen = {}
        monkeypatch.setattr(studio_app.ui, "run", lambda **kwargs: seen.update(kwargs))
        studio_app.main(show=False)
        assert seen["host"] == "127.0.0.1"


class TestWindowOrServerOnly:
    """Studio opens its own desktop window; `--no-browser` starts the server alone.

    NiceGUI switches native mode on whenever a window size is given, and in
    native mode ignores `show`, so for years `--no-browser` changed nothing.
    """

    def _run_kwargs(self, monkeypatch, show):
        seen = {}
        monkeypatch.setattr(studio_app.ui, "run", lambda **kwargs: seen.update(kwargs))
        studio_app.main(show=show)
        return seen

    def test_the_default_opens_the_desktop_window(self, monkeypatch):
        seen = self._run_kwargs(monkeypatch, show=True)
        assert seen["native"] is True
        assert seen["window_size"] is not None

    def test_no_browser_opens_no_window_and_no_tab(self, monkeypatch):
        seen = self._run_kwargs(monkeypatch, show=False)
        assert seen["native"] is False
        assert seen["window_size"] is None    # a size would turn native mode back on
        assert seen["show"] is False


class TestFilesServed:
    """
    v6.12.0 (eval/three_fixes/GATE.md, fix 3): no web route over the output
    folder at all. Only the icons are a folder route; a figure or table crop
    is served one FILE at a time, and only from under the output root.
    """

    def test_only_the_icons_are_a_folder_route(self):
        routes = file_routes()
        assert set(routes) == {"/static"}
        assert routes["/static"].directory == str(theme.ASSETS_DIR)

    @pytest.mark.parametrize("attempt", ["../.env", "..\\.env", "documents/../../.env",
                                         "../run_prajnya.py", "../config/model.ini"])
    def test_a_path_out_of_the_output_folder_is_refused(self, attempt, output_root):
        (output_root.parent / ".env").write_text("SECRET=1", encoding="utf-8")
        assert image_file(attempt) is None

    def test_an_absolute_path_is_refused(self, output_root, tmp_path):
        outside = tmp_path / "outside.png"
        outside.write_bytes(b"x")
        assert image_file(str(outside)) is None

    def test_a_file_inside_the_output_folder_is_found(self, output_root):
        probe = output_root / "figures" / "paper" / "p2_fig1.png"
        probe.parent.mkdir(parents=True)
        probe.write_bytes(b"png")
        assert image_file("figures/paper/p2_fig1.png") == probe.resolve()

    def test_a_missing_file_is_none(self, output_root):
        assert image_file("figures/paper/none.png") is None


# --- helpers (after the tests, per CLAUDE.md) --------------------------------

def _handler_of(route):
    """The static-files handler nicegui's `add_static_files` closes over, or None."""
    endpoint = getattr(route, "endpoint", None)
    code = getattr(endpoint, "__code__", None)
    if code is None or not endpoint.__closure__:
        return None
    cells = dict(zip(code.co_freevars, (cell.cell_contents for cell in endpoint.__closure__)))
    handler = cells.get("handler")
    return handler if hasattr(handler, "lookup_path") else None
