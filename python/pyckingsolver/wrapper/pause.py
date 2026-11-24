"""Pause and continue: the child process of a solve is frozen where it is and thawed later, its search state kept in
memory."""

from __future__ import annotations

import os
import signal
import time
from pathlib import Path

LONGEST_PAUSE = 24 * 3600  # seconds in all, added to the child's own time limit: its clock runs on while it is frozen


class Pause:
    """Keeps the child frozen while `event` is set, and tells the time without its pauses."""

    def __init__(self, event, out: Path):
        self._event, self._out = event, out
        self._frozen, self._idle, self._tick = False, 0.0, time.monotonic()

    def pid(self) -> int | None:
        """The solver's, once the child is about to call `optimize`."""
        return next((int(f.stem) for f in self._out.glob("*.pid")), None)

    def now(self) -> float:
        """Freeze or thaw the child to match the event → `time.monotonic()` less the time it stood still."""
        now = time.monotonic()
        if self._frozen:
            self._idle += now - self._tick
        self._tick, wanted = now, self._event.is_set()
        if wanted != self._frozen and (pid := self.pid()) and _set_frozen(pid, wanted):
            self._frozen = wanted
        return now - self._idle


def _set_frozen(pid: int, frozen: bool) -> bool:
    """Stop the process, or let it run on → whether it worked (one that is ending refuses; the next poll tries)."""
    if os.name != "nt":
        os.kill(pid, signal.SIGSTOP if frozen else signal.SIGCONT)
        return True
    import ctypes
    kernel, nt = ctypes.WinDLL("kernel32"), ctypes.WinDLL("ntdll")
    kernel.OpenProcess.restype = ctypes.c_void_p
    process = ctypes.c_void_p(kernel.OpenProcess(0x0800, False, pid))  # PROCESS_SUSPEND_RESUME
    if not process:
        return False
    status = (nt.NtSuspendProcess if frozen else nt.NtResumeProcess)(process)
    kernel.CloseHandle(process)
    return status == 0
