"""The child process of a solve, watched: its solutions read as they come, its stops, its pauses, its kill.

A child, not this process: a solver crash cannot take the caller down, and a stall or a cancel is a hard kill.
"""

from __future__ import annotations

import contextlib
import json
import os
import signal
import subprocess
import threading
import time
from dataclasses import dataclass
from typing import Any

from pyckingsolver._wrappers.worker import FRAME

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

    def __init__(self, event, out: Stdout):
        self._event, self._out = event, out
        self._frozen, self._idle, self._tick = False, 0.0, time.monotonic()

    def now(self) -> float:
        """Freeze or thaw the child to match the event → `time.monotonic()` less the time it stood still."""
        now = time.monotonic()
        if self._frozen:
            self._idle += now - self._tick
        self._tick, wanted = now, self._event.is_set()
        if wanted != self._frozen and (pid := self._out.pid) and _set_frozen(pid, wanted):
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


class Stdout:
    """The child's stdout, drained by one thread: the solver's pid (sent once the child is about to call `optimize`),
    the newest whole frame (kept raw, parsed only when asked for) and every other line as the log."""

    def __init__(self, stream):
        self.pid: int | None = None
        self._log: list[str] = []
        self._raw = self._parsed = self._found = None
        self._thread = threading.Thread(target=self._drain, args=(stream,), daemon=True)
        self._thread.start()

    def _drain(self, stream) -> None:
        for line in stream:
            text, _, frame = line.partition(FRAME)
            if text:
                self._log.append(text)  # also upstream's output a frame landed behind on the same line
            if not frame.endswith("\n"):
                continue  # no frame, or one cut off by a kill
            if self.pid is None:
                self.pid = json.loads(frame)["pid"]
            else:
                self._raw = frame

    def newest(self) -> dict[str, Any] | None:
        """The newest whole solution frame: `{"metrics": ..., "certificate": ...}`, None before the first."""
        raw = self._raw
        if raw is not self._parsed:
            self._parsed = raw
            try:
                self._found = json.loads(raw)
            except ValueError:  # cut into by upstream's own output to stdout: the last frame that parsed stands
                pass
        return self._found

    def wait(self) -> str:
        """Wait for the stream to end (every process holding it gone, a venv launcher's child too) → the log."""
        self._thread.join()
        return "".join(self._log)


def run(cmd, job: str, p, on_new) -> tuple[int, str, dict[str, Any] | None]:
    """Run the child on `job` (its stdin) under `p`'s limits → (exit code, log, last solution frame). A deliberate stop
    (stall, first-solution timeout, deadline) reports 0 and the last solution seen. Progress is a new certificate
    holding items: upstream reports an empty starting solution at once, and a rewrite of the same layout (the final
    write after a bound update) is not progress either."""
    proc = subprocess.Popen(cmd, stdin=subprocess.PIPE, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                            encoding="utf-8", errors="replace")
    out = Stdout(proc.stdout)
    pause = Pause(p.pause, out) if p.pause is not None else None
    clock = pause.now if pause else time.monotonic
    deadline = p.time_limit + (0 if pause else 30)  # without a pause the child stops itself
    start = last_change = clock()
    seen = None
    try:
        with contextlib.suppress(OSError):  # a child that died before reading it: its exit code and log say why
            proc.stdin.write(job)
        with contextlib.suppress(OSError):
            proc.stdin.close()
        while True:
            try:
                proc.wait(timeout=_POLL)
            except subprocess.TimeoutExpired:
                pass
            else:
                log = out.wait()  # every frame the child sent is in
                final = out.newest()
                if on_new and _has_items(final) and (seen is None or final["certificate"] != seen["certificate"]):
                    on_new(final)
                return proc.returncode, log, final
            if p.cancel is not None and p.cancel.is_set():
                raise Cancelled("optimize cancelled")
            now = clock()
            if pause and not seen and out.pid is None:
                start = now  # the limit kept here starts with the child's `optimize`
            found = out.newest()
            found = found if _has_items(found) else None
            if found and (seen is None or found["certificate"] != seen["certificate"]):
                seen, last_change = found, now
                if on_new:
                    on_new(found)
            elif found:
                seen = found  # same layout, fresher bounds
            limit = p.stall_timeout if seen else p.first_solution_timeout
            if (limit is not None and now - last_change > limit) or now - start > deadline:
                proc.kill()
                out.wait()
                return 0, "", seen
    except BaseException:
        if proc.poll() is None:  # never leave the child running behind an error or Ctrl+C
            proc.kill()
            out.wait()
        raise


def _has_items(found) -> bool:
    return bool(found and found["metrics"].get("Solution", {}).get("NumberOfItems"))
