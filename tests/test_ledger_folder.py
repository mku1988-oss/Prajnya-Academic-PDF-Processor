#!/usr/bin/env python3
"""
v6.12.0 item 4, part A (eval/small_bugs/GATE.md): a FOLDER as the ledger path.

For biology researchers: the ledger is one CSV file, the library's record
book. With a folder in "Ledger File" (or `PRAJNYA_LEDGER_PATH`), Prajnya used to
open an EMPTY ledger whose every save went into a stray ".tmp" file inside
the folder, so nothing was ever recorded and every file was re-run each time.
Now Settings refuses to save a folder, and `open_ledger` refuses one loudly
and runs without a ledger. A file path and a blank field are unchanged.
"""
from __future__ import annotations

import logging

from src.gui.pages.settings import _ledger_path_problem
from src.processing.ledger.csv_backend import CsvLedgerBackend
from src.processing.runner import open_ledger

LOG = logging.getLogger("test_ledger_folder")


class TestOpenLedger:
    def test_a_folder_is_refused_and_nothing_is_written(self, tmp_path, caplog):
        folder = tmp_path / "ledgers"
        folder.mkdir()
        with caplog.at_level(logging.WARNING):
            assert open_ledger(LOG, ledger_path=folder) is None
        assert "is a folder" in caplog.text
        assert list(folder.iterdir()) == []
        assert sorted(p.name for p in tmp_path.iterdir()) == ["ledgers"]

    def test_a_folder_from_the_environment_is_refused(self, tmp_path, monkeypatch):
        monkeypatch.setenv("PRAJNYA_LEDGER_PATH", str(tmp_path))
        monkeypatch.setenv("PRAJNYA_LEDGER_PATH", str(tmp_path))
        assert open_ledger(LOG) is None
        assert list(tmp_path.iterdir()) == []

    def test_a_new_file_in_a_new_folder_is_created_as_before(self, tmp_path):
        path = tmp_path / "new" / "scratch.csv"
        ledger = open_ledger(LOG, ledger_path=path)
        assert isinstance(ledger, CsvLedgerBackend)
        assert path.is_file()

    def test_an_absent_file_is_not_created_when_not_asked(self, tmp_path):
        assert open_ledger(LOG, create=False, ledger_path=tmp_path / "none.csv") is None


class TestSettingsCheck:
    def test_a_folder_cannot_be_saved(self, tmp_path):
        assert "not a folder" in _ledger_path_problem(str(tmp_path))
        assert "not a folder" in _ledger_path_problem(f"  {tmp_path}  ")

    def test_blank_and_file_paths_can(self, tmp_path):
        assert _ledger_path_problem("") == ""
        assert _ledger_path_problem(None) == ""
        assert _ledger_path_problem(str(tmp_path / "semantic_ledger.csv")) == ""
        existing = tmp_path / "existing.csv"
        existing.write_text("a\n", encoding="utf-8")
        assert _ledger_path_problem(str(existing)) == ""
