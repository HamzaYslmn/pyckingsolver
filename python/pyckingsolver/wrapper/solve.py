"""The solve shared by the problem types: upstream's module in a child process (`worker.py`, watched by `child.py`)."""

from __future__ import annotations

import dataclasses
import enum
import json
import math
import sys
import tempfile
from pathlib import Path
from typing import Any

from pyckingsolver.wrapper.child import ChildParameters, run
from pyckingsolver.wrapper.instance import Instance
from pyckingsolver.wrapper.pause import LONGEST_PAUSE

_WORKER = Path(__file__).with_name("worker.py")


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
        # with a pause this process keeps the time instead, pauses left out
        sent = p if p.pause is None else dataclasses.replace(p, time_limit=p.time_limit + LONGEST_PAUSE)
        (out / "parameters.json").write_text(json.dumps(_values(sent)), encoding="utf-8")
        cmd = [sys.executable, "-P", str(_WORKER), problem, str(out / "instance.json"), str(out / "parameters.json"),
               str(out)]

        def output(found: tuple[str, dict] | None) -> Output:
            cert, data = found or (None, {})
            return Output(data, solution(cert, data.get("Solution", {})))

        on_new = p.new_solution_callback and (lambda found: p.new_solution_callback(output(found)))
        code, log, last = run(cmd, out, p, on_new)
        if code:
            raise RuntimeError(f"packingsolver.{problem} failed (exit {code}):\n{log}")
        return output(last)


_NOT_SENT = {"new_solution_callback", *(f.name for f in dataclasses.fields(ChildParameters))}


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
