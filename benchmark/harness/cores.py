"""
How many papers an analysis works on at the same time.

For biology researchers: a laptop processor has fast "performance" cores and
slow "efficiency" cores. Every analysis uses at least all the fast ones
(researcher's rule, 2026-12-14). A fast core can run two programs at once and
a slow core only one, so the two counts psutil gives tell them apart:
16 slots on 10 cores = 6 fast cores (2 slots each, 12 slots) + 4 slow ones.
"""
from __future__ import annotations

import psutil


def performance_slots() -> int:
    """The number of programs the performance cores can run at once."""
    slots = psutil.cpu_count(logical=True) or 1
    cores = psutil.cpu_count(logical=False) or slots
    fast_cores = slots - cores          # each adds one extra slot
    return 2 * fast_cores if fast_cores > 0 else slots
