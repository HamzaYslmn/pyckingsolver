"""The child process of a solve, watched: its solutions read as they come, its stops, its pauses, its kill.

A child, not this process: a solver crash cannot take the caller down, and a stall or a cancel is a hard kill.
"""

from __future__ import annotations

import json
import os
import signal
import subprocess
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

_POLL = 0.05  # seconds: a kill lands at most this late
LONGEST_PAUSE = 24 * 3600  # seconds in all, added to the child's own time limit: its clock runs on while it is frozen


class Cancelled(RuntimeError):
    """`cancel` was set mid-solve: the child was killed."""


@dataclass(kw_only=True)
class ChildParameters:
    """What every job's `Options` adds to upstream's fields."""
    stall_timeout: float | None = None  # stop once no new solution came for this long
    first_solution_timeout: float | None = None  # stop if no solution came at all by then
    cancel: Any = None  # anything with .is_set(); once set the child is killed and Cancelled raised
    pause: Any = None  # the same; while set the child is frozen, and once cleared it goes on where it stopped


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


class Latest:
    """The newest whole solution the child wrote (`<n>.json` appears last, so its `<n>.cert` is complete). A poll is
    one directory listing; the files are read only when a newer pair appears, and the older pairs are deleted then
    (here, not in the child: a delete failing on Windows must not end the solve)."""

    def __init__(self, out: Path):
        self.out, self.n, self.found = out, 0, None

    def __call__(self, tries: int = 1) -> tuple[str, dict] | None:
        """`tries`: reads of a held file, `_POLL` apart, before keeping the last solution read (the next poll retries)."""
        numbers = [int(f.name[:-5]) for f in self.out.glob("*.json") if f.name[:-5].isdigit()]
        n = max(numbers, default=0)
        if n > self.n:
            cert, data = self.out / f"{n}.cert", self.out / f"{n}.json"
            for left in range(tries, 0, -1):  # Windows: a virus scanner or indexer can hold a fresh file for seconds
                try:
                    self.found = cert.read_text(encoding="utf-8"), json.loads(data.read_text(encoding="utf-8"))
                    break
                except PermissionError:
                    if left == 1:
                        return self.found
                    time.sleep(_POLL)
            for old in numbers:
                if old < n:
                    for f in (self.out / f"{old}.cert", self.out / f"{old}.json"):
                        try:
                            f.unlink(missing_ok=True)
                        except OSError:  # held open the same way: the temporary folder goes at the end anyway
                            pass
            self.n = n
        return self.found


def run(cmd, out: Path, p, on_new) -> tuple[int, str, Any]:
    """Run the child, which writes to `out`, under `p`'s limits → (exit code, log, last solution). A deliberate stop
    (stall, first-solution timeout, deadline) reports 0 and the last solution read. Progress is a new certificate
    holding items: upstream reports an empty starting solution at once, and a rewrite of the same layout (the final
    write after a bound update) is not progress either."""
    latest = Latest(out)
    pause = Pause(p.pause, out) if p.pause is not None else None
    clock = pause.now if pause else time.monotonic
    deadline = p.time_limit + (0 if pause else 30)  # without a pause the child stops itself
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                            errors="replace")
    start = last_change = clock()
    seen = None
    try:
        while True:
            try:
                log, _ = proc.communicate(timeout=_POLL)
                final = latest(tries=100) if not proc.returncode else seen  # no next poll: wait up to 5 s
                if on_new and _has_items(final) and (seen is None or final[0] != seen[0]):
                    on_new(final)
                return proc.returncode, log, final
            except subprocess.TimeoutExpired:
                pass
            if p.cancel is not None and p.cancel.is_set():
                raise Cancelled("optimize cancelled")
            now = clock()
            if pause and not seen and pause.pid() is None:
                start = now  # the limit kept here starts with the child's `optimize`
            found = latest()
            found = found if _has_items(found) else None
            if found and (seen is None or found[0] != seen[0]):
                seen, last_change = found, now
                if on_new:
                    on_new(found)
            elif found:
                seen = found  # same layout, fresher bounds
            limit = p.stall_timeout if seen else p.first_solution_timeout
            if (limit is not None and now - last_change > limit) or now - start > deadline:
                proc.kill()
                proc.communicate()
                return 0, "", seen
    except BaseException:
        if proc.poll() is None:  # never leave the child running behind an error or Ctrl+C
            proc.kill()
            proc.communicate()
        raise


def _has_items(found) -> bool:
    return bool(found and found[1].get("Solution", {}).get("NumberOfItems"))
