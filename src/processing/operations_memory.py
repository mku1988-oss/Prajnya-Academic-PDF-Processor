"""
Memory readings for the operations report (see operations.py).

For biology researchers: three sources, each optional. Whatever a machine
cannot give is reported as "unavailable"; nothing here can stop a run.

- **RAM** of Prajnya and of the llama-server processes: psutil (BSD-3),
  on every operating system.
- **GPU memory in use** on the card: `nvidia-smi`, the NVIDIA driver's own
  tool, when it is installed.
- **Windows only: GPU memory per llama-server process, dedicated and
  SHARED.** Read from Windows' performance counters
  (`\\GPU Process Memory(pid_*)\\Shared Usage`). Shared usage is the part
  of a model the driver moved into system RAM because the card was full:
  the spill that made runs ~3x slower in T40, which `nvidia-smi` does not
  show. As far as we know the silent spill is a Windows driver feature; on
  Linux a model that does not fit fails to load instead.
"""
from __future__ import annotations

import ctypes
import shutil
import subprocess
import sys
from typing import Dict, List, Optional

try:                                    # optional: the report degrades without it
    import psutil
except ImportError:                     # pragma: no cover
    psutil = None

MB = 1024 * 1024

#: Process names of the model server (llama-server.exe on Windows).
SERVER_NAME = "llama-server"

#: How many readings between two searches for llama-server processes.
REFRESH_SERVERS_EVERY = 10

#: Windows performance counters for GPU memory per process.
DEDICATED_COUNTER = "\\GPU Process Memory(*)\\Dedicated Usage"
SHARED_COUNTER = "\\GPU Process Memory(*)\\Shared Usage"


class MemoryReader:
    """Reads the current memory figures, in MB (None when unavailable)."""

    def __init__(self):
        self._servers: List[int] = []
        self._readings = 0
        self._gpu_used: Optional[float] = None
        self._smi = shutil.which("nvidia-smi")
        self._counters = _WindowsGpuCounters.open() if sys.platform == "win32" else None

    def read(self, include_nvidia_smi: bool = True) -> Dict[str, Optional[float]]:
        """One reading. `nvidia-smi` is a separate program, so it can be skipped."""
        if self._readings % REFRESH_SERVERS_EVERY == 0:
            self._servers = _server_pids()
        self._readings += 1
        if include_nvidia_smi:
            self._gpu_used = _nvidia_smi_used(self._smi)
        reading = {"gpu_used_mb": self._gpu_used,
                   "prajnya_ram_mb": _ram_mb([None]),
                   "llama_server_ram_mb": _ram_mb(self._servers) if self._servers else None}
        reading.update(self._gpu_per_server())
        return reading

    def unavailable(self) -> List[str]:
        """Which sources this machine does not have."""
        missing = []
        if psutil is None:
            missing.append("psutil (RAM, llama-server processes)")
        if self._smi is None:
            missing.append("nvidia-smi (GPU memory in use)")
        if self._counters is None:
            missing.append("Windows GPU counters (dedicated and shared GPU memory per process)")
        return missing

    # --- helpers (after the main methods, per CLAUDE.md) -------------------

    def _gpu_per_server(self) -> Dict[str, Optional[float]]:
        if self._counters is None or not self._servers:
            return {"llama_server_dedicated_mb": None, "llama_server_shared_mb": None}
        values = self._counters.read()
        if values is None:
            return {"llama_server_dedicated_mb": None, "llama_server_shared_mb": None}
        dedicated, shared = values
        pids = set(self._servers)
        return {"llama_server_dedicated_mb": sum(v for p, v in dedicated.items() if p in pids) / MB,
                "llama_server_shared_mb": sum(v for p, v in shared.items() if p in pids) / MB}


class _WindowsGpuCounters:
    """The two GPU memory counters, read through Windows' PDH library."""

    PDH_FMT_LARGE = 0x00000400
    PDH_MORE_DATA = 0x800007D2

    def __init__(self, pdh, query, dedicated, shared):
        self.pdh, self.query, self.dedicated, self.shared = pdh, query, dedicated, shared

    @classmethod
    def open(cls) -> Optional["_WindowsGpuCounters"]:
        """The counters, or None when this Windows has none (no GPU, old driver)."""
        try:
            pdh = ctypes.WinDLL("pdh")
            query = ctypes.c_void_p()
            if pdh.PdhOpenQueryW(None, None, ctypes.byref(query)) != 0:
                return None
            counters = []
            for path in (DEDICATED_COUNTER, SHARED_COUNTER):
                handle = ctypes.c_void_p()
                if pdh.PdhAddEnglishCounterW(query, ctypes.c_wchar_p(path), None,
                                             ctypes.byref(handle)) != 0:
                    return None
                counters.append(handle)
            return cls(pdh, query, *counters)
        except (OSError, AttributeError):
            return None

    def read(self) -> Optional[tuple]:
        """({pid: bytes} dedicated, {pid: bytes} shared), or None if unreadable."""
        if self.pdh.PdhCollectQueryData(self.query) != 0:
            return None
        dedicated = self._values(self.dedicated)
        shared = self._values(self.shared)
        if dedicated is None or shared is None:
            return None
        return dedicated, shared

    def _values(self, counter) -> Optional[Dict[int, float]]:
        size, count = ctypes.c_ulong(0), ctypes.c_ulong(0)
        status = self.pdh.PdhGetFormattedCounterArrayW(counter, self.PDH_FMT_LARGE,
                                                        ctypes.byref(size), ctypes.byref(count), None)
        if (status & 0xFFFFFFFF) != self.PDH_MORE_DATA:
            return {} if status == 0 else None
        buffer = (ctypes.c_byte * size.value)()
        if self.pdh.PdhGetFormattedCounterArrayW(counter, self.PDH_FMT_LARGE, ctypes.byref(size),
                                                 ctypes.byref(count), buffer) != 0:
            return None
        items = ctypes.cast(buffer, ctypes.POINTER(_CounterItem))
        values: Dict[int, float] = {}
        for index in range(count.value):
            pid = _pid_from_instance(items[index].name)
            if pid is not None:
                values[pid] = values.get(pid, 0.0) + float(items[index].value.large)
        return values


class _CounterValue(ctypes.Structure):
    _fields_ = [("status", ctypes.c_ulong), ("large", ctypes.c_longlong)]


class _CounterItem(ctypes.Structure):
    _fields_ = [("name", ctypes.c_wchar_p), ("value", _CounterValue)]


# --- helpers (after the main classes, per CLAUDE.md) ------------------------

def _pid_from_instance(name: Optional[str]) -> Optional[int]:
    """'pid_1234_luid_0x..._phys_0' -> 1234."""
    if not name or not name.startswith("pid_"):
        return None
    digits = name[4:].split("_", 1)[0]
    return int(digits) if digits.isdigit() else None


def _server_pids() -> List[int]:
    """Process ids of every running llama-server (the router and its model children)."""
    if psutil is None:
        return []
    pids = []
    for process in psutil.process_iter(["name"]):
        name = (process.info.get("name") or "").lower()
        if name.startswith(SERVER_NAME):
            pids.append(process.pid)
    return pids


def _ram_mb(pids: List[Optional[int]]) -> Optional[float]:
    """Resident memory of these processes (None: this process), in MB."""
    if psutil is None:
        return None
    total = 0
    for pid in pids:
        try:
            total += psutil.Process(pid).memory_info().rss
        except (psutil.NoSuchProcess, psutil.AccessDenied):
            continue
    return total / MB


def _nvidia_smi_used(executable: Optional[str]) -> Optional[float]:
    """GPU memory in use on the first card, in MB, from nvidia-smi."""
    if executable is None:
        return None
    flags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
    try:
        answer = subprocess.run([executable, "--query-gpu=memory.used",
                                 "--format=csv,noheader,nounits"], capture_output=True,
                                text=True, timeout=5, creationflags=flags)
        return float(answer.stdout.strip().splitlines()[0])
    except (OSError, subprocess.SubprocessError, ValueError, IndexError):
        return None
