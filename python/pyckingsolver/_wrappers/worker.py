"""The child process of a solve: upstream's own module, nothing else imported (it starts once per solve).

    python -X utf8 -P worker.py  < {"problem", "instance", "calls", "parameters"}

Reads the job from stdin, reads the instance JSON (None when the calls build it all), runs the builder calls, sets
every given parameter by its name, and writes frames on stdout, each one line: its pid just before `optimize`, then
each new best as `{"metrics": output.to_json() plus IsProvenOptimal, "certificate": upstream's certificate}`. Nothing
touches the disk.
"""

import importlib
import io
import json
import os
import sys

FRAME = "<pyckingsolver> "  # starts a frame; any other stdout (upstream's own, at a verbosity_level) is log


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


def main() -> None:
    job = json.load(sys.stdin)
    module = importlib.import_module(f"packingsolver.{job['problem']}")
    builder = module.InstanceBuilder()
    if job["instance"] is not None:
        builder.read(io.StringIO(json.dumps(job["instance"])))
    for name, args, kwargs in _decode(module, job["calls"]):
        getattr(builder, name)(*args, **kwargs)
    instance = builder.build()
    parameters = module.OptimizeParameters()
    _set(module, parameters, job["parameters"])

    def send(output) -> None:
        metrics = output.to_json()
        metrics["IsProvenOptimal"] = output.is_proven_optimal()
        certificate = io.StringIO()
        output.solution.write(certificate)
        print(FRAME + json.dumps({"metrics": metrics, "certificate": certificate.getvalue()}), flush=True)

    parameters.new_solution_callback = send
    # For a pause, sent here because `optimize` starts upstream's clock. A Windows venv's python is a launcher:
    # the parent knows another pid.
    print(FRAME + json.dumps({"pid": os.getpid()}), flush=True)
    send(module.optimize(instance, parameters))  # the final output: bounds and optimality settled


if __name__ == "__main__":
    main()
