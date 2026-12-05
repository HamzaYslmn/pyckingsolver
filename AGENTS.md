# pyckingsolver: Agent Knowledge

Packing and cutting from Python on [fontanf/packingsolver](https://github.com/fontanf/packingsolver).
Wrapper `1.0.7`; solver `packingsolver==0.1.1410` from PyPI (upstream `1501aa9d`).

## Design

- **Public jobs** (`job.py`, `nesting.py`, `rectangles.py`, `bars.py`, `boxes.py`, `shapes.py`): one plain
  vocabulary for all six. 2D `width` (x) / `height` (y); 3D `length` / `width` / `height`; positions `x`,
  `y`, `z`; `count` (`None`: unlimited stock), `min_count`, `cost`, `value`, `key`. Every choice is an enum
  member under upstream's name (`pk.Objective`, `Job.LeftoverMode`, `GuillotineCutting.CutType`), never a
  string (the owner's rule; `member()` raises TypeError on one). A new argument reuses a name another job
  already has. `Job.objectives` lists only what upstream really solves for that problem.
- **Jobs own the wire** (`job.py`): no mirror of upstream's modules. A job writes upstream's instance JSON or
  records builder calls itself, parses the certificate rows straight into its `Placed*` objects, and fixes
  upstream's traps in one hook (`Job._workarounds`) that reads the instance data, so files from `load()` are
  covered. `_wrappers/` is the plumbing: `solve.py` (the job for the child, `encode`, `native`, `Output`),
  `child.py` (the watch: limits, pause, kill), `worker.py` (the child), `options.py` (each problem's
  `OptimizeParameters` / `ReductionParameters`, explicit field lists, public as `Job.Options`; the drift
  test checks both ways).
- Keys: `Job._keys[item_type_id]` holds one key per copy; `_read` hands them out in certificate order and
  expands a bin with `copies=k` into k pieces. Pins and types read from files are `_Same` (one key for all,
  never unplaced); file types are padded in only when a later type is added, and a type or bin with no entry
  comes back with no key and its index as its stock key.
- Placed sizes come from the certificates (box `LX,LY,LZ`, bar `LX`, irregular placed shapes), never
  recomputed from a type and a rotation.

## Wire (the non-obvious parts)

- irregular, box, onedimensional (`Nesting`, `BoxPacking`, `BarCutting`) write upstream's instance JSON; a
  method the JSON has no key for goes in `builder_calls`, run after the read (upstream's reader skips the
  key). rectangle, rectangleguillotine, boxstacks (`_calls_only`) record every call. Upstream needs each
  wire for some features, so no problem moves from one to the other. The child gets the instance (or null)
  and one call list either way; a `read` call from `load()` keeps the user's file path.
- Enums cross as `{"__enum__": class, "member": name}`: a list default is empty, so no type can be inferred.
  The enum class names must stay upstream's (`LeftoverMode` nested in each job keeps its `__name__`).
- Upstream reads a bin without holes: a bin's holes go as defects. Arcs are polylined to 64-gons on the
  way back (`ARC_SEGMENTS`). Box and bar lengths are int64: fractions are refused, never truncated.
- Nothing but `Result.save()` touches the disk. The child (`python -X utf8 -P worker.py`, stdlib plus
  `packingsolver` only, ~120 ms per solve) reads the job as one JSON document on stdin and answers in
  one-line frames behind `FRAME` on stdout: its pid, then each new best. Other output is the log. One reader
  thread keeps the newest whole frame, parsed when a poll asks; a line cut off by a kill counts for nothing.
  Upstream reports an empty start at once; progress is a new certificate that holds items.
- Pause freezes the child (`SIGSTOP`, `NtSuspendProcess`); the pid comes from the child's first frame
  because a Windows venv `python` is a launcher. Upstream's clock runs on while frozen, so the child gets
  `time_limit` + 24 h and the parent keeps the time. Measured: pauses leave results within run-to-run spread.

## Upstream traps (at the pin)

- Pins: only under Knapsack on a bin type of one copy (else "fixed item type id not found in sub-instance
  mapping"), and a pin that is the only item type loses its position; `Nesting.pin` refuses the first two.
  Reduction must be off with pins (`Nesting` turns it off).
- Open dimensions: no `OpenDimensionXY` in rectangle / rectangleguillotine, no `OpenDimensionZ` in
  boxstacks (crashes, or a silently wrong stack with one truck).
- onedimensional precedences hold only in `use_milp_assignment`; `BarCutting` forces it when one is set and
  no algorithm (`use_*`) is chosen.
- Knapsack with `copies_min`: auto-selection may pick maximal spaces, which ignores it; `Nesting` forces
  tree search, under the same condition.
- A pinned part's holes can stay empty: the coarse first pass shrinks them below every candidate and
  `tree_search.cpp` breaks on an "optimal" coarse result (patched build filled them; not upstream).
- Knapsack never refills a gap closed by two later parts (skyline).
- boxstacks: only upright rotations; same `stackability_id` needs the same footprint. Guillotine: named
  and unnamed stacks cannot mix. Box `set_item_types_profits_auto` gives 0 (reads totals `build()` has not
  computed), so no job sends it.
- Not reachable: irregular quality rules (no binding, no JSON key), onedimensional fixed items (no builder
  method).
- `packingsolver==0.1.<n>` is one ~30 MB release per master commit; if PyPI prunes old ones the exact pin
  breaks. Fallback: build the abi3 wheel from `extern/packingsolver` (`uv build --wheel -C
  build-dir=<short path> -C cmake.define.PACKINGSOLVER_USE_CLP=OFF`, under `vcvars64` on Windows).

## Release

Bump `pyproject.toml` (repo root; the package lives in `python/pyckingsolver`), `__version__`, the pyckingsolver
entry in `uv.lock`, the line above, `CHANGELOG.md`. Pushing tag `vX.Y.Z` tests on four OSes and publishes to
PyPI. Moving the solver pin: bump, `uv lock`, regenerate the fields in `_wrappers/options.py` until the drift
test passes.

## Checks

`uv run python test/test_pyckingsolver.py` from the repo root (a couple of minutes): the jobs (keys,
geometry, the instance JSON, option and enum drift, solver behaviour), then the watchdog on stand-in children.
