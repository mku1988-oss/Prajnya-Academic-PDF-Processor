#!/usr/bin/env python3
"""
v6.12.0 (eval/three_fixes/GATE.md, fix 3): Studio reads where batches write.

For biology researchers: a batch writes to the Settings "Output Root", but
Results, the Review Queue and the Ledger export used to read the
repository's run_outputs/ whatever the setting said. One function now gives
the output root, and every reader asks it.
"""
from __future__ import annotations

from src.gui import persistent_settings
from src.processing.paths import DEFAULT_OUTPUT_ROOT

MANAGER = persistent_settings.SettingsManager


def settings_with(monkeypatch, **values):
    monkeypatch.setattr(MANAGER, "load", staticmethod(lambda: {**MANAGER.DEFAULT_SETTINGS,
                                                               **values}))


class TestOutputRoot:
    def test_blank_is_the_repository_default(self, monkeypatch):
        settings_with(monkeypatch, output_root="")
        assert MANAGER.output_root() == DEFAULT_OUTPUT_ROOT

    def test_spaces_only_is_blank(self, monkeypatch):
        settings_with(monkeypatch, output_root="   ")
        assert MANAGER.output_root() == DEFAULT_OUTPUT_ROOT

    def test_a_set_folder_is_used(self, monkeypatch, tmp_path):
        settings_with(monkeypatch, output_root=f" {tmp_path} ")
        assert MANAGER.output_root() == tmp_path


class TestEveryReaderAsksIt:
    def test_results_review_and_export_read_the_setting(self, monkeypatch, tmp_path):
        """The three pages resolve under the setting, not under run_outputs/."""
        from src.gui.pages import review, results
        from src.processing.ledger.semantic_ledger import LedgerRecord

        settings_with(monkeypatch, output_root=str(tmp_path))
        assert results._documents_dir() == tmp_path / "documents"

        (tmp_path / "documents").mkdir()
        (tmp_path / "documents" / "paper.v6.json").write_text("{}", encoding="utf-8")
        record = LedgerRecord(document_id="d1", pdf_filename="paper.pdf",
                              validation_confidence=0.5, validation_source="test",
                              last_updated="2026-12-03T00:00:00", source_hash="d1",
                              document_type="research_article")
        assert review._document_json_path(record) == tmp_path / "documents" / "paper.v6.json"

    def test_the_export_folder_follows_the_setting(self):
        import inspect

        from src.gui.pages import ledger
        source = inspect.getsource(ledger._download_and_save)
        assert "output_root()" in source and "DEFAULT_OUTPUT_ROOT" not in source
