"""A solve: the wire written to files, upstream's module run on it in a child process (`worker.py`, watched by
`child.py`)."""

from __future__ import annotations

import dataclasses
import enum
import json
import math
import sys
import tempfile
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pyckingsolver._wrappers.child import LONGEST_PAUSE, ChildParameters, run

_WORKER = Path(__file__).with_name("worker.py")
_NOT_SENT = {"new_solution_callback", *(f.name for f in dataclasses.fields(ChildParameters))}


@dataclass
class Output:
    """What the child wrote: upstream's `Output.to_json()` plus `IsProvenOptimal`, and the certificate (None when
    nothing was found)."""
    metrics: dict[str, Any]
    certificate: str | None


def encode(value: Any) -> Any:
    """A value for the child: an enum goes as its class and member name (the child resolves them on upstream's
    class of the same name), lists and dicts element by element."""
    if isinstance(value, enum.Enum):
        return {"__enum__": type(value).__name__, "member": value.name}
    if isinstance(value, (list, tuple)):
        return [encode(v) for v in value]
    if isinstance(value, dict):
        return {k: encode(v) for k, v in value.items()}
    return value


def native(value: Any) -> Any:
    """`json.dumps(default=...)`: a numpy scalar (common next to Shapely) as its Python number."""
    if hasattr(value, "item"):
        return value.item()
    raise TypeError(f"{type(value).__name__} is not JSON serializable")


def solve(problem: str, instance: dict[str, Any] | None, calls: list, p) -> Output:
    """Solve with `packingsolver.<problem>`: `instance` is upstream's instance JSON (None when `calls` build it all),
    `calls` the builder calls run after it, `p` a job's `Options`. A rejected instance or a crash raises RuntimeError,
    `p.cancel` Cancelled; a solve that found nothing returns an Output without a certificate."""
    with tempfile.TemporaryDirectory(prefix="packingsolver_") as tmp:
        out = Path(tmp)
        if instance is not None:
            (out / "instance.json").write_text(json.dumps(instance, default=native), encoding="utf-8")
            calls = [["read", [str(out / "instance.json")], {}], *calls]
        (out / "calls.json").write_text(json.dumps(calls, default=native), encoding="utf-8")
        # with a pause this process keeps the time instead, pauses left out
        sent = p if p.pause is None else dataclasses.replace(p, time_limit=p.time_limit + LONGEST_PAUSE)
        (out / "parameters.json").write_text(json.dumps(_values(sent), default=native), encoding="utf-8")
        cmd = [sys.executable, "-P", str(_WORKER), problem, str(out / "calls.json"), str(out / "parameters.json"),
               str(out)]

        def output(found: tuple[str, dict] | None) -> Output:
            cert, data = found or (None, {})
            return Output(data, cert)

        on_new = p.new_solution_callback and (lambda found: p.new_solution_callback(output(found)))
        code, log, last = run(cmd, out, p, on_new)
        if code:
            raise RuntimeError(f"packingsolver.{problem} failed (exit {code}):\n{log}")
        return output(last)


def _values(p) -> dict[str, Any]:
    """The parameters the child sets: every field that is not None, enums encoded, nested dataclasses as dicts."""
    values = {}
    for f in dataclasses.fields(p):
        v = getattr(p, f.name)
        if f.name in _NOT_SENT or v is None:
            continue
        if dataclasses.is_dataclass(v):
            v = {k: x for k, x in dataclasses.asdict(v).items() if x is not None}
            if not v:
                continue
        elif isinstance(v, float) and math.isinf(v):
            continue  # upstream's default time limit is already infinite
        values[f.name] = encode(v)
    return values
