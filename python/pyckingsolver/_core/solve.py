"""The solve shared by the problem types: upstream's module in a child process (`worker.py`), watched from here.

A child, not this process: a solver crash cannot take the caller down, and a stall or a cancel is a hard kill.
"""

from __future__ import annotations

import dataclasses
import enum
import json
import math
import subprocess
import sys
import tempfile
import time
from pathlib import Path
from typing import Any

from pyckingsolver._core.instance import Instance

_WORKER = Path(__file__).with_name("worker.py")
_POLL = 0.05  # seconds: a kill lands at most this late


class OptimizeCancelled(RuntimeError):
    """`OptimizeParameters.cancel` was set mid-solve: the child was killed."""


class Output:
    """Upstream's `Output`: the best solution, the time, the bounds. `to_json()` is upstream's `Output.to_json()`."""

    def __init__(self, output: dict[str, Any], solution):
        self._json = output
        self.solution = solution
        self.time = output.get("Time", 0.0)
        self.knapsack_bound = output.get("KnapsackBound")
        self.bin_packing_bound = output.get("BinPackingBound")
        self.variable_sized_bin_packing_bound = output.get("VariableSizedBinPackingBound")
        self.open_dimension_x_bound = output.get("OpenDimensionXBound")
        self.open_dimension_y_bound = output.get("OpenDimensionYBound")
        self.open_dimension_z_bound = output.get("OpenDimensionZBound")
        self.is_proven_infeasible = output.get("IsProvenInfeasible", False)
        self.infeasible_subset = output.get("InfeasibleSubset", [])

    def is_proven_optimal(self) -> bool:
        return self._json.get("IsProvenOptimal", False)  # upstream's own verdict, written by the child

    def to_json(self) -> dict[str, Any]:
        return self._json

    def __repr__(self) -> str:
        return f"Output({self.solution!r}, time={self.time:.2f})"


def solve(problem: str, instance: Instance, p, overrides: dict[str, Any], solution) -> Output:
    """Solve `instance` with `packingsolver.<problem>`: `p` its OptimizeParameters (`overrides` set on a copy),
    `solution(certificate text or None, metrics)` builds the solution. A rejected instance or a crash raises
    RuntimeError, `p.cancel` OptimizeCancelled; a solve that found nothing returns an empty solution."""
    p = dataclasses.replace(p, **overrides) if overrides else p
    with tempfile.TemporaryDirectory(prefix="packingsolver_") as tmp:
        out = Path(tmp)
        instance.write(out / "instance.json")
        (out / "parameters.json").write_text(json.dumps(_values(p)), encoding="utf-8")
        cmd = [sys.executable, "-P", str(_WORKER), problem, str(out / "instance.json"), str(out / "parameters.json"),
               str(out)]
        deadline = p.time_limit + 30 if math.isfinite(p.time_limit) else math.inf

        def output(found: tuple[str, dict] | None) -> Output:
            cert, data = found or (None, {})
            return Output(data, solution(cert, data.get("Solution", {})))

        on_new = p.new_solution_callback and (lambda found: p.new_solution_callback(output(found)))
        code, log, last = _run(cmd, _Latest(out), deadline, p.stall_timeout, p.first_solution_timeout,
                               p.cancel, on_new)
        if code:
            raise RuntimeError(f"packingsolver.{problem} failed (exit {code}):\n{log}")
        return output(last)


_NOT_SENT = {"new_solution_callback", "stall_timeout", "first_solution_timeout", "cancel"}


def _values(p) -> dict[str, Any]:
    """The parameters the child sets: every field that is not None, enums by member name, nested dataclasses as
    dicts."""
    values = {}
    for f in dataclasses.fields(p):
        v = getattr(p, f.name)
        if f.name in _NOT_SENT or v is None:
            continue
        if dataclasses.is_dataclass(v):
            v = {k: x for k, x in dataclasses.asdict(v).items() if x is not None}
            if not v:
                continue
        elif isinstance(v, enum.Enum):
            v = v.name
        elif isinstance(v, float) and math.isinf(v):
            continue  # upstream's default time limit is already infinite
        values[f.name] = v
    return values


class _Latest:
    """The newest whole solution the child wrote (`<n>.json` appears last, so its `<n>.cert` is complete). A poll is
    one directory listing; the files are read only when a newer pair appears, and the older pairs are deleted then
    (here, not in the child: a delete failing on Windows must not end the solve)."""

    def __init__(self, out: Path):
        self.out, self.n, self.found = out, 0, None

    def __call__(self) -> tuple[str, dict] | None:
        numbers = [int(f.name[:-5]) for f in self.out.glob("*.json") if f.name[:-5].isdigit()]
        n = max(numbers, default=0)
        if n > self.n:
            cert, data = self.out / f"{n}.cert", self.out / f"{n}.json"
            self.found = cert.read_text(encoding="utf-8"), json.loads(data.read_text(encoding="utf-8"))
            for old in numbers:
                if old < n:
                    for f in (self.out / f"{old}.cert", self.out / f"{old}.json"):
                        f.unlink(missing_ok=True)
            self.n = n
        return self.found


def _run(cmd, latest, deadline: float, stall, first, cancel, on_new) -> tuple[int, str, Any]:
    """Run the child, polling `latest()` → (exit code, log, last solution). A deliberate stop (stall, first-solution
    timeout, deadline) reports 0 and the last solution read. Progress is a new certificate holding items: upstream
    reports an empty starting solution at once, and a rewrite of the same layout (the final write after a bound
    update) is not progress either."""
    proc = subprocess.Popen(cmd, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True, encoding="utf-8",
                            errors="replace")
    start = last_change = time.monotonic()
    seen = None
    try:
        while True:
            try:
                log, _ = proc.communicate(timeout=_POLL)
                final = latest() if not proc.returncode else seen
                if on_new and _has_items(final) and (seen is None or final[0] != seen[0]):
                    on_new(final)
                return proc.returncode, log, final
            except subprocess.TimeoutExpired:
                pass
            now = time.monotonic()
            if cancel is not None and cancel.is_set():
                raise OptimizeCancelled("optimize cancelled")
            found = latest()
            found = found if _has_items(found) else None
            if found and (seen is None or found[0] != seen[0]):
                seen, last_change = found, now
                if on_new:
                    on_new(found)
            elif found:
                seen = found  # same layout, fresher bounds
            limit = stall if seen else first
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


def csv_rows(text: str) -> list[list[str]]:
    """A box or onedimensional certificate: upstream's CSV, a header then one row per bin and per item."""
    return [line.split(",") for line in text.splitlines()[1:] if line]


class CsvSolution:
    """A box or onedimensional certificate with upstream's accessors. The metrics come from the child's output; a
    solution with none (nothing found) answers 0. Subclasses give `_bin` and `_item(row)`."""

    def __init__(self, certificate: str | None, metrics: dict[str, Any], instance: Instance):
        self._csv = certificate or ""
        self._metrics = metrics
        self.objective = instance.objective()
        self.bins = []
        for r in csv_rows(self._csv):
            if r[0] == "BIN":
                self.bins.append(self._bin(int(r[1]), int(r[2]), []))
            else:
                self.bins[-1].items.append(self._item(r))

    def number_of_bins(self) -> int:
        return sum(b.copies for b in self.bins)

    def number_of_different_bins(self) -> int:
        return len(self.bins)

    def bin(self, bin_pos: int):
        return self.bins[bin_pos]

    def number_of_items(self) -> int:
        return sum(len(b.items) * b.copies for b in self.bins)

    def item_copies(self, item_type_id: int) -> int:
        return sum(b.copies for b in self.bins for i in b.items if i.item_type_id == item_type_id)

    def to_csv(self) -> str:
        return self._csv

    def write(self, certificate_path: str | Path) -> None:
        Path(certificate_path).write_text(self._csv, encoding="utf-8")

    def _metric(self, key: str) -> float:
        return self._metrics.get(key, 0)

    def cost(self): return self._metric("BinCost")
    def profit(self): return self._metric("ItemProfit")
    def waste(self): return self._metric("Waste")
    def waste_percentage(self): return self._metric("WastePercentage")
    def full_waste(self): return self._metric("FullWaste")
    def full_waste_percentage(self): return self._metric("FullWastePercentage")

    def __repr__(self) -> str:
        return f"Solution({self.number_of_bins()} bins, {self.number_of_items()} items)"
