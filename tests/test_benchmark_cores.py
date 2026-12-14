"""The benchmark analysis uses at least all performance cores (researcher, 2026-12-14)."""
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "benchmark"))
from harness import cores  # noqa: E402


@pytest.mark.parametrize("slots, physical, expected", [
    (16, 10, 12),     # 6 fast (2 slots each) + 4 slow: the benchmark laptop
    (16, 8, 16),      # 8 fast cores, no slow ones
    (8, 8, 8),        # one slot per core: cannot tell them apart, use all
])
def test_every_performance_slot_is_used(monkeypatch, slots, physical, expected):
    monkeypatch.setattr(cores.psutil, "cpu_count", lambda logical: slots if logical else physical)
    assert cores.performance_slots() == expected
