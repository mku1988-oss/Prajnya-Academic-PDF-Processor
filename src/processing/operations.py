"""
The operations report: where a run's time and memory went (v6.12.0).

For biology researchers: Prajnya's output says WHAT was read; this says what
it COST. For each document: the time spent in each stage (title page, body
pages, references, ...), how often and how long the models were loaded and
called, and the peak memory used. It is written to `batch_summary.json`
beside the run's other totals, never into a document's JSON (timings change
on every run). Gate: `eval/operations_report/GATE.md`.

The memory part also watches for a GPU memory SPILL: on Windows, when a model
no longer fits on the graphics card, the driver quietly moves part of it into
system RAM. The output stays the same but the run gets about 3x slower, and
`nvidia-smi` does not show it (T40). Windows' own counters do; a spill is
written to the log as a warning and listed in the report.

How code reports to it: call `current()` anywhere. When no report is being
made (Prajnya Studio, tests, the switch off), `current()` returns a recorder
that does nothing, so callers never check.
"""
from __future__ import annotations

import logging
import threading
import time
from collections import defaultdict
from contextlib import contextmanager
from typing import Any, Dict, Iterator, List, Optional

from .operations_memory import MemoryReader

LOG = logging.getLogger(__name__)

#: Seconds between memory readings. nvidia-smi is a separate program (~90 ms
#: a call on this PC), so it is asked only every NVIDIA_SMI_EVERY-th reading;
#: the per-process Windows counters (~0.3 ms) are read every time.
SAMPLE_SECONDS = 1.0
NVIDIA_SMI_EVERY = 30

#: Shared GPU memory of a llama-server above this many MB counts as a spill.
#: GLM loaded and idle holds ~110 MB of shared memory on this PC (normal);
#: T40's spill was ~566 MB.
SPILL_MB = 256

#: The stage that takes whatever no named stage measured.
OTHER = "other"

#: The peaks kept per document and per run (see operations_memory.py).
PEAKS = ("gpu_used_mb", "llama_server_dedicated_mb", "llama_server_shared_mb",
         "prajnya_ram_mb", "llama_server_ram_mb")


class OperationsRecorder:
    """
    Collects one run's operations report. Thread-safe: the memory sampler
    runs in its own thread.
    """

    def __init__(self, reader: Optional[MemoryReader] = None,
                 sample_seconds: float = SAMPLE_SECONDS,
                 logger: Optional[logging.Logger] = None):
        self.logger = logger or LOG
        self.reader = reader if reader is not None else MemoryReader()
        self.sample_seconds = sample_seconds
        self._lock = threading.Lock()
        self._stop = threading.Event()
        self._thread: Optional[threading.Thread] = None
        self._documents: Dict[str, Dict[str, Any]] = {}
        self._current: Optional[str] = None
        self._stack: List[list] = []                    # open stages: [name, start, nested]
        self._run = _empty_part()
        self._spills: List[Dict[str, Any]] = []
        self._sampler = {"samples": 0, "busy_seconds": 0.0}
        self._started = time.perf_counter()

    # --- the run ----------------------------------------------------------

    def start(self) -> None:
        """Start the memory sampler (a background thread)."""
        self._started = time.perf_counter()
        self._thread = threading.Thread(target=self._sample_loop, name="operations-sampler",
                                        daemon=True)
        self._thread.start()

    def stop(self) -> None:
        """Stop the memory sampler and take one last reading."""
        self._stop.set()
        if self._thread is not None:
            self._thread.join(timeout=10)
        self._take_sample()

    def report(self) -> Dict[str, Any]:
        """The run's part of the report (the documents' parts: `document_report`)."""
        with self._lock:
            return {"seconds": round(time.perf_counter() - self._started, 1),
                    "calls": _rounded_calls(self._run["calls"]),
                    "memory": _rounded_peaks(self._run["peaks"]),
                    "spills": list(self._spills),
                    "sampler": {"samples": self._sampler["samples"],
                                "busy_seconds": round(self._sampler["busy_seconds"], 2),
                                "unavailable": self.reader.unavailable()}}

    # --- documents ----------------------------------------------------------

    @contextmanager
    def document(self, key: str) -> Iterator[None]:
        """Everything recorded inside belongs to document `key` (may be re-entered)."""
        with self._lock:
            previous, self._current = self._current, key
            self._documents.setdefault(key, _empty_part())
        try:
            yield
        finally:
            with self._lock:
                self._current = previous

    def document_report(self, key: str, seconds: Optional[float]) -> Optional[Dict[str, Any]]:
        """
        One document's report. `seconds` is its total time as the run counts it;
        whatever no stage measured is reported as `other`.
        """
        with self._lock:
            part = self._documents.get(key)
            if part is None:
                return None
            stages = {name: round(value, 2) for name, value in part["stages"].items()}
            if seconds is not None:
                stages[OTHER] = round(max(0.0, seconds - sum(part["stages"].values())), 2)
            return {"seconds": None if seconds is None else round(seconds, 1),
                    "stages": stages, "calls": _rounded_calls(part["calls"]),
                    "memory": _rounded_peaks(part["peaks"])}

    # --- what callers record ---------------------------------------------------

    @contextmanager
    def stage(self, name: str) -> Iterator[None]:
        """
        Time a stage of the current document. A stage inside another is
        subtracted from it, so the stages never count a second twice.
        """
        frame = [name, time.perf_counter(), 0.0]
        with self._lock:
            self._stack.append(frame)
        try:
            yield
        finally:
            self._close_stage(frame)

    def add_stage(self, name: str, seconds: float) -> None:
        """A stage measured elsewhere (a batch's title phase)."""
        with self._lock:
            if self._current is not None:
                self._documents[self._current]["stages"][name] += seconds

    def call(self, kind: str, name: str, seconds: float) -> None:
        """One model load, model call, detection or retry (`kind`), by model or kind (`name`)."""
        with self._lock:
            for part in self._parts():
                entry = part["calls"][kind][name]
                entry[0] += 1
                entry[1] += seconds

    @contextmanager
    def timed_call(self, kind: str, name: str) -> Iterator[None]:
        """`call`, timing the block."""
        start = time.perf_counter()
        try:
            yield
        finally:
            self.call(kind, name, time.perf_counter() - start)

    # --- helpers (after the main methods, per CLAUDE.md) -------------------------

    def _close_stage(self, frame: list) -> None:
        with self._lock:
            if frame in self._stack:
                self._stack.remove(frame)
            elapsed = time.perf_counter() - frame[1]
            if self._stack:
                self._stack[-1][2] += elapsed           # the parent loses this time
            if self._current is not None:
                self._documents[self._current]["stages"][frame[0]] += elapsed - frame[2]

    def _parts(self) -> List[Dict[str, Any]]:
        """The run, and the current document if there is one."""
        parts = [self._run]
        if self._current is not None:
            parts.append(self._documents[self._current])
        return parts

    def _sample_loop(self) -> None:
        while not self._stop.wait(self.sample_seconds):
            self._take_sample()

    def _take_sample(self) -> None:
        start = time.perf_counter()
        try:
            with_smi = self._sampler["samples"] % NVIDIA_SMI_EVERY == 0
            reading = self.reader.read(include_nvidia_smi=with_smi)
        except Exception as error:                      # a reading must never stop a run
            self.logger.debug("Memory reading failed: %s", error)
            reading = {}
        with self._lock:
            self._sampler["samples"] += 1
            self._sampler["busy_seconds"] += time.perf_counter() - start
            for part in self._parts():
                _raise_peaks(part["peaks"], reading)
            self._check_spill(reading)

    def _check_spill(self, reading: Dict[str, Optional[float]]) -> None:
        shared = reading.get("llama_server_shared_mb")
        if shared is None or shared < SPILL_MB:
            return
        if self._spills and self._spills[-1]["document"] == self._current:
            self._spills[-1]["shared_mb"] = max(self._spills[-1]["shared_mb"], round(shared))
            return
        self._spills.append({"document": self._current, "shared_mb": round(shared)})
        self.logger.warning(
            "GPU memory spilled into system RAM: llama-server uses %d MB of shared GPU "
            "memory. Expect a much slower run (a model does not fit on the card; close "
            "other programs using the GPU, or lower the model's batch settings).", shared)


class _NoRecorder:
    """The recorder used when no report is made: every call does nothing."""

    @contextmanager
    def document(self, key: str) -> Iterator[None]:
        yield

    @contextmanager
    def stage(self, name: str) -> Iterator[None]:
        yield

    @contextmanager
    def timed_call(self, kind: str, name: str) -> Iterator[None]:
        yield

    def add_stage(self, name: str, seconds: float) -> None:
        return None

    def call(self, kind: str, name: str, seconds: float) -> None:
        return None


_NO_RECORDER = _NoRecorder()
_active: Optional[OperationsRecorder] = None


def current():
    """The run's recorder, or one that records nothing."""
    return _active if _active is not None else _NO_RECORDER


def model_call(kind: str, provider: Any, read):
    """
    Run `read()` (one call to `provider`'s model) and record it: its time
    under `kind` and the model's name, and any retries the provider made.
    """
    recorder = current()
    name = getattr(getattr(provider, "model_profile", None), "model_name", None) or "model"
    retries_before = getattr(provider, "retry_count", 0)
    with recorder.timed_call(kind, name):
        result = read()
    for _ in range(max(0, getattr(provider, "retry_count", 0) - retries_before)):
        recorder.call("retry", name, 0.0)
    return result


def activate(recorder: Optional[OperationsRecorder]) -> None:
    """Make `recorder` the one `current()` returns (None: stop recording)."""
    global _active
    _active = recorder


# --- helpers (after the main functions, per CLAUDE.md) ----------------------

def _empty_part() -> Dict[str, Any]:
    return {"stages": defaultdict(float),
            "calls": defaultdict(lambda: defaultdict(lambda: [0, 0.0])),
            "peaks": {name: None for name in PEAKS}}


def _raise_peaks(peaks: Dict[str, Optional[float]], reading: Dict[str, Optional[float]]) -> None:
    for name in PEAKS:
        value = reading.get(name)
        if value is not None and (peaks[name] is None or value > peaks[name]):
            peaks[name] = value


def _rounded_calls(calls) -> Dict[str, Dict[str, Dict[str, float]]]:
    return {kind: {name: {"count": count, "seconds": round(seconds, 2)}
                   for name, (count, seconds) in sorted(by_name.items())}
            for kind, by_name in sorted(calls.items())}


def _rounded_peaks(peaks: Dict[str, Optional[float]]) -> Dict[str, Optional[int]]:
    return {f"{name}_peak": (None if value is None else round(value)) for name, value in peaks.items()}
