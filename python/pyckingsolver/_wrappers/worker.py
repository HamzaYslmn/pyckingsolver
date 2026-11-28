"""The child process of a solve: upstream's own module, nothing else imported (it starts once per solve).

    python -P worker.py <problem> <calls.json> <parameters.json> <out_dir>

Runs the builder calls (`solve.py`: a `read` of the instance JSON first, for the JSON problems), sets every
given parameter by its name, and writes each new best solution as one `<n>.sol`: `output.to_json()` plus
`IsProvenOptimal` on its first line, upstream's certificate after. It is written under a temporary name and renamed to
a name never used before, so the parent never meets a half-written file, and never one it holds open (Windows refuses
to replace those).
"""

import importlib
import json
import os
import sys
import time


def _decode(module, value):
    """`solve.encode` undone: an enum by class and member name, lists and dicts element by element."""
    if isinstance(value, dict):
        if "__enum__" in value:
            return getattr(getattr(module, value["__enum__"]), value["member"])
        return {k: _decode(module, v) for k, v in value.items()}
    if isinstance(value, list):
        return [_decode(module, v) for v in value]
    return value


def _set(module, target, values: dict) -> None:
    for name, value in _decode(module, values).items():
        current = getattr(target, name)  # a misspelt name fails here, loudly
        if isinstance(value, dict):
            _set(module, current, value)  # the nested reduction parameters
        else:
            setattr(target, name, value)


def _rename(tmp: str, name: str) -> None:
    """Windows: a virus scanner can hold a fresh file and refuse its rename. Retried for up to 5 s, as long as the
    parent's final read waits, then raised."""
    for _ in range(99):
        try:
            os.rename(tmp, name)
            return
        except PermissionError:
            time.sleep(0.05)
    os.rename(tmp, name)  # the 100th try raises


def main(problem: str, calls_path: str, parameters_path: str, out: str) -> None:
    module = importlib.import_module(f"packingsolver.{problem}")
    builder = module.InstanceBuilder()
    with open(calls_path, encoding="utf-8") as f:
        calls = _decode(module, json.load(f))
    for name, args, kwargs in calls:
        getattr(builder, name)(*args, **kwargs)
    instance = builder.build()
    parameters = module.OptimizeParameters()
    with open(parameters_path, encoding="utf-8") as f:
        _set(module, parameters, json.load(f))
    count = 0

    def write(output) -> None:
        nonlocal count
        count += 1
        data = output.to_json()
        data["IsProvenOptimal"] = output.is_proven_optimal()
        base = os.path.join(out, str(count))
        with open(base + ".tmp", "w", encoding="utf-8") as f:
            f.write(json.dumps(data) + "\n")
            output.solution.write(f)
        _rename(base + ".tmp", base + ".sol")

    parameters.new_solution_callback = write
    # For a pause, written here because `optimize` starts upstream's clock. A Windows venv's python is a launcher:
    # the parent knows another pid.
    open(os.path.join(out, f"{os.getpid()}.pid"), "w").close()
    write(module.optimize(instance, parameters))  # the final output: bounds and optimality settled


if __name__ == "__main__":
    main(*sys.argv[1:5])
