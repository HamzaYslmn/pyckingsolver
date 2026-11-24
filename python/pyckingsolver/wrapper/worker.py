"""The child process of a solve: upstream's own module, nothing else imported (it starts once per solve).

    python -P worker.py <problem> <instance.json> <parameters.json> <out_dir>

Reads the instance JSON, sets every given parameter by its name, and writes each new best solution as
`<n>.cert` (upstream's certificate) then `<n>.json` (`output.to_json()` plus `IsProvenOptimal`). Each file is
written under a temporary name and renamed to a name never used before, so the parent never meets a half-written
file, and never one it holds open (Windows refuses to replace those).
"""

import importlib
import json
import os
import sys


def _set(target, values: dict) -> None:
    for name, value in values.items():
        current = getattr(target, name)  # a misspelt name fails here, loudly
        if isinstance(value, dict):
            _set(current, value)
            continue
        if isinstance(value, str) and not isinstance(current, str):
            value = getattr(type(current), value)  # an enum, sent by member name
        setattr(target, name, value)


def main(problem: str, instance_path: str, parameters_path: str, out: str) -> None:
    module = importlib.import_module(f"packingsolver.{problem}")
    builder = module.InstanceBuilder()
    builder.read(instance_path)
    instance = builder.build()
    parameters = module.OptimizeParameters()
    with open(parameters_path, encoding="utf-8") as f:
        _set(parameters, json.load(f))
    count = 0

    def write(output) -> None:
        nonlocal count
        count += 1
        base = os.path.join(out, str(count))
        output.solution.write(base + ".cert.tmp")
        os.rename(base + ".cert.tmp", base + ".cert")
        data = output.to_json()
        data["IsProvenOptimal"] = output.is_proven_optimal()
        with open(base + ".json.tmp", "w", encoding="utf-8") as f:
            json.dump(data, f)
        os.rename(base + ".json.tmp", base + ".json")  # last: the solution is whole once this exists

    parameters.new_solution_callback = write
    # For a pause, written here because `optimize` starts upstream's clock. A Windows venv's python is a launcher:
    # the parent knows another pid.
    open(os.path.join(out, f"{os.getpid()}.pid"), "w").close()
    write(module.optimize(instance, parameters))  # the final output: bounds and optimality settled


if __name__ == "__main__":
    main(*sys.argv[1:5])
