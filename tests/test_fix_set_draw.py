"""
Tests for eval/fix_sets/draw_fix_set.py, the shared per-fix paper draw.

For biology researchers: these pin the two corpus rules (researcher,
2026-12-11): the series-2 benchmark corpus never enters the pool, and a
paper is spent only for the fix that used it.
"""
from __future__ import annotations

import csv
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(REPO_ROOT / "eval" / "fix_sets"))
import draw_fix_set as d  # noqa: E402


def write_manifest(path: Path, versions: list[str], tables: int = 1) -> None:
    """A minimal manifest with the columns the pool reads."""
    with open(path, "w", encoding="utf-8", newline="") as handle:
        writer = csv.writer(handle, delimiter="\t", lineterminator="\n")
        writer.writerow(["role", "version", "doi", "pages", "tables"])
        for v in versions:
            writer.writerow(["scored", v, f"10.1/{v}", 10, tables])


class TestPool:
    def test_real_pool_never_holds_the_benchmark_only_corpus(self):
        """Every series-2 paper is absent from the real pool."""
        s2 = d.CORPUS_DIR / "MANIFEST_S2.tsv"
        if not s2.exists():
            pytest.skip("series-2 manifest not present")
        with open(s2, encoding="utf-8") as handle:
            s2_versions = {r["version"] for r in csv.DictReader(handle, delimiter="\t")}
        pool = {p["version"] for p in d.build_pool(d.CORPUS_DIR)}
        assert pool and not (pool & s2_versions)

    def test_benchmark_only_manifest_skipped_and_duplicates_merged(self, tmp_path):
        write_manifest(tmp_path / "MANIFEST.tsv", ["PMC1.1", "PMC2.1"])
        write_manifest(tmp_path / "MANIFEST_X.tsv", ["PMC2.1", "PMC3.1"])
        write_manifest(tmp_path / "MANIFEST_S2.tsv", ["PMC9.1"])
        pool = d.build_pool(tmp_path)
        assert [p["version"] for p in pool] == ["PMC1.1", "PMC2.1", "PMC3.1"]
        assert pool[1]["source"] == "MANIFEST.tsv"     # first manifest names it


class TestDraw:
    def test_same_seed_same_papers(self):
        pool = [{"version": f"PMC{i}.1", "tables": 1} for i in range(50)]
        assert d.draw(pool, 10, 3) == d.draw(pool, 10, 3)
        assert d.draw(pool, 10, 3) != d.draw(pool, 10, 4)

    def test_spent_only_for_the_same_fix(self):
        ledger = [{"fix": "T-A", "version": "PMC1.1"}, {"fix": "T-B", "version": "PMC2.1"}]
        assert d.spent_for_fix(ledger, "T-B") == {"PMC2.1"}
        pool = [{"version": "PMC1.1", "tables": 1}, {"version": "PMC2.1", "tables": 1},
                {"version": "PMC3.1", "tables": 0}]
        kept = d.eligible(pool, d.spent_for_fix(ledger, "T-B"), min_tables=1)
        assert [p["version"] for p in kept] == ["PMC1.1"]   # T-A's paper is unseen for T-B

    def test_a_drawn_round_cannot_be_drawn_again(self):
        ledger = [{"fix": "T-B", "round": "1", "role": "unseen", "version": "PMC1.1"}]
        with pytest.raises(SystemExit):
            d.refuse_if_already_drawn(ledger, "T-B", 1, "unseen")
        d.refuse_if_already_drawn(ledger, "T-B", 1, "development")   # other role: allowed
        d.refuse_if_already_drawn(ledger, "T-B", 2, "unseen")        # next round: allowed

    def test_too_few_papers_stops(self):
        with pytest.raises(SystemExit):
            d.draw([{"version": "PMC1.1", "tables": 1}], 2, 0)
