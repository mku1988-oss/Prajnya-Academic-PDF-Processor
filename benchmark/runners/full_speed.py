"""Keep a benchmark run at full speed on Windows.

For biology researchers: Windows 11 can decide that a program without a
visible window is unimportant and move it to the processor's slow "efficiency"
cores. That made the first attempt at series 2, round 1 unusable for timing
(the layout model took ~4 s a page instead of ~0.4 s). This helper watches the
run and, for EVERY program it starts (every tool alike), tells Windows
  1. not to slow it down (power throttling off), and
  2. to give it "above normal" priority.
It changes no tool's code or settings. It ends when the run ends.

Usage: python full_speed.py <process id of the run> <log file>
"""
import ctypes
import sys
import time
from ctypes import wintypes

import psutil

POLL_SECONDS = 1.0
PROCESS_SET_AND_QUERY = 0x0200 | 0x1000   # set information | query limited information
POWER_THROTTLING_CLASS = 4                # ProcessPowerThrottling
EXECUTION_SPEED = 0x1                     # the "run on slow cores" switch


class PowerThrottlingState(ctypes.Structure):
    """Windows' PROCESS_POWER_THROTTLING_STATE."""
    _fields_ = [("Version", wintypes.ULONG), ("ControlMask", wintypes.ULONG),
                ("StateMask", wintypes.ULONG)]


def main() -> None:
    """Watch the run's whole process tree until the run ends."""
    root = psutil.Process(int(sys.argv[1]))
    handled: set[tuple[int, float]] = set()
    with open(sys.argv[2], "a", encoding="utf-8") as log_file:
        while root.is_running():
            for process in process_tree(root):
                speed_up_once(process, handled, log_file)
            time.sleep(POLL_SECONDS)


def process_tree(root: psutil.Process) -> list[psutil.Process]:
    """The run itself and everything it has started so far."""
    try:
        return [root] + root.children(recursive=True)
    except psutil.Error:
        return []


def speed_up_once(process: psutil.Process, handled: set, log_file) -> None:
    """Apply both settings to a program the first time it is seen, and log it."""
    try:
        key = (process.pid, process.create_time())
        if key in handled:
            return
        handled.add(key)
        name = process.name()
        unthrottled = throttling_off(process.pid)
        process.nice(psutil.ABOVE_NORMAL_PRIORITY_CLASS)
        result = "ok" if unthrottled else "THROTTLING NOT SWITCHED OFF"
    except psutil.Error as error:       # ended already, or not ours to change
        name, result = str(process.pid), f"skipped: {type(error).__name__}"
    log_file.write(f"{time.strftime('%Y-%m-%dT%H:%M:%S')} {process.pid} {name} {result}\n")
    log_file.flush()


def throttling_off(pid: int) -> bool:
    """Tell Windows never to slow this program down."""
    kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel32.OpenProcess.restype = wintypes.HANDLE
    kernel32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    kernel32.SetProcessInformation.argtypes = [
        wintypes.HANDLE, ctypes.c_int, ctypes.c_void_p, wintypes.DWORD]
    kernel32.CloseHandle.argtypes = [wintypes.HANDLE]
    handle = kernel32.OpenProcess(PROCESS_SET_AND_QUERY, False, pid)
    if not handle:
        return False
    # ControlMask says which switch we decide; StateMask 0 means "off".
    state = PowerThrottlingState(1, EXECUTION_SPEED, 0)
    done = kernel32.SetProcessInformation(
        handle, POWER_THROTTLING_CLASS, ctypes.byref(state), ctypes.sizeof(state))
    kernel32.CloseHandle(handle)
    return bool(done)


if __name__ == "__main__":
    main()
