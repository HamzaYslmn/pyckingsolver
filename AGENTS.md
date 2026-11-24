# pyckingsolver: Agent Knowledge

Python front end to [fontanf/packingsolver](https://github.com/fontanf/packingsolver)'s irregular (2D
nesting), box (3D) and onedimensional problems. Wrapper `0.12.0`; solver `packingsolver==0.1.1382` from
PyPI (upstream master `fd246f7f`).

**Design rule.** Each module mirrors upstream's own Python module of the same name
(`extern/packingsolver/python/src/<problem>.cpp`, `common.hpp`): same class, method, argument, field and
enum member names, and every bound parameter. Where the bindings lack something the C++ has, follow the
C++ name (`add_fixed_item`). Deliberate differences: shapes may be Shapely polygons, the builder writes
upstream's instance JSON, `optimize()` solves in a child process (crash isolation, a hard kill, stall and
first-solution stops, cancel), and `optimize(instance, **overrides)` sets parameters inline. No
compatibility layer for older APIs. `import pyckingsolver as ps` is irregular at the top level (base
relies on it) plus `ps.irregular`, `ps.box`, `ps.onedimensional`.

## MARK: The solver dependency

- Upstream publishes every master commit to PyPI as `packingsolver==0.1.<commits on master>`: one
  `cp312-abi3` wheel per platform (Windows x64/x86, manylinux_2_28 x86_64/aarch64, macOS arm64/x86_64),
  HiGHS included. `git -C extern/packingsolver rev-list --count <commit>` gives a commit's version.
- The pin in `python/pyproject.toml` is the solver version; the submodule is only the working checkout
  for reading upstream and preparing PRs (it is no longer built). Moving the pin: bump it, `uv lock` in
  `python/` and `test/`, run the checks (the parameter drift test catches new or removed fields).
- Risk: each release adds ~30 MB and upstream has ~200 of them, near PyPI's default 10 GB project limit;
  if old versions get pruned, an exact pin stops resolving. Fallback: build the same abi3 wheel from the
  submodule (`uv build --wheel -C build-dir=<short path> -C cmake.define.PACKINGSOLVER_USE_CLP=OFF` under
  `vcvars64` on Windows; a long build path fails cl.exe with C1083) and ship it ourselves.

## MARK: Version tags

A release bump touches `python/pyproject.toml` `version`, `python/pyckingsolver/__init__.py`
`__version__`, the `name = "pyckingsolver"` entry in `python/uv.lock` and `test/uv.lock`, the version
line above, and a `CHANGELOG.md` entry. Pushing the tag `vX.Y.Z` runs the checks on four OSes, builds one
universal wheel and publishes it to PyPI (`.github/workflows/build.yml`).

## MARK: Layout

```
python/pyckingsolver/
├── __init__.py          # irregular at the top level, the three modules, __version__
├── wrapper/             # shared by the three modules
│   ├── instance.py      # Objective, OptimizationMode, LinearProgrammingSolver, Instance, Builder base, lengths()
│   ├── solve.py         # solve(): the parameters to the child, its result; Output
│   ├── child.py         # run(): the poll loop, the stops, the kill; ChildParameters, Latest, OptimizeCancelled
│   ├── pause.py         # Pause: freeze and thaw the child, the clock without its pauses
│   ├── csv_solution.py  # CsvSolution: the box and onedimensional certificates
│   └── worker.py        # the child: upstream's module, every parameter set by name, solutions to files
├── irregular/           # instance.py (builder, enums), shape.py, shapely_adapter.py, solve.py
├── box/                 # instance.py (builder, Rotation, LeftoverMode), solve.py
└── onedimensional/      # instance.py (builder), solve.py
test/test_pyckingsolver.py   # the checks
extern/packingsolver/        # upstream's checkout (reading, PRs); not built
```

Each `<problem>/solve.py` holds `Solution`, `ReductionParameters`, `OptimizeParameters` and `optimize`.
The parameter classes list every upstream field explicitly (autocompletion); `None` keeps upstream's
default; our own four come from `wrapper.child.ChildParameters`. They were generated from the bindings; after a pin move, regenerate or edit them until
`test_every_parameter_is_exposed` passes.

## MARK: Wire format

- The instance JSON (what `instance_builder.cpp::read` parses) is the single representation:
  `InstanceBuilder` writes it directly, `Instance.data` is that dict, `read()` / `write()` round trip
  it. Ids are the order of the `add_*` calls; `build()` resets the builder.
- Every shape goes out as `type:"polygon"`, every ring counter-clockwise (holes too), no closing
  vertex, Z dropped. Arcs are polylined: `build_circle` is a 64-gon (`ARC_SEGMENTS`).
- Upstream reads a bin as a plain `Shape`, so its holes would be dropped: `add_bin_type` sends the
  exterior and each hole as a defect (type -1) with `item_bin_minimum_spacing` as its spacing.
- Unset values are left out and upstream fills them: profit and bin cost are the area, `copies` 1,
  item `copies_min` -1 resolves to 0 under Knapsack and to `copies` otherwise (any other value outside
  Knapsack throws in `build()`), no rotations means `(0, 0, False)`, a fixed item's angle/mirror 0/false.
- Resources (`add_bin_type_resource`, `add_resource_consumption`) are read from the JSON since
  `8b083c66`; a capacity-3 resource caps a knapsack at 3 copies (measured). `set_bin_type_resource_tolerance` writes `tolerance` (since `d4f0bafb`); unset, upstream derives it from the capacity.
- Pose: an item is mirrored about the y axis, turned `angle` degrees about the origin, then moved to
  `bl_corner`. Certificate items also carry their placed shapes, which `shape_scaled` reads. Fixed items
  come back with the packed ones, carrying `fixed_item_pos` (since `d982595c`), which `is_fixed` reads.

## MARK: The child solve (`wrapper/`)

- The parent writes `instance.json` and `parameters.json` (every field not None; enums by member name,
  `reduction_parameters` as a dict, an infinite time limit left out) and runs `python -I worker.py`.
  `-P` and the file path keep the child to the standard library plus `packingsolver` (no Shapely, no
  pyckingsolver import; `-P` rather than `-I` so a `--user` or `PYTHONPATH` install still resolves): start-up is ~66 ms of the ~120 ms a trivial solve costs (the old binary: 31 ms).
- The worker reads the instance with upstream's own JSON reader (fixed items included), sets each
  parameter with `setattr` (a misspelt name raises in the parent already, through `dataclasses.replace`
  or the dataclass constructor), and on each new best solution writes `<n>.cert` (upstream's
  certificate: JSON for irregular, CSV for box and onedimensional) then `<n>.json` (`output.to_json()`
  plus `IsProvenOptimal`). Each goes under a temporary name, renamed to a name never used before: the
  parent never reads a half-written file, and never holds open a file being replaced (Windows refuses).
  After `optimize` returns it writes the final output once more (bounds and optimality settled).
- The parent polls every 50 ms for the highest `<n>.json`: one directory listing, the pair read only when a
  newer one appears, the older pairs deleted then (by the parent: a failed delete in the child would end
  the solve). Progress is a certificate holding items whose
  text differs from the last one: upstream reports an empty starting solution at once (it started the
  stall clock early and a loaded run returned it), and a final rewrite with fresher bounds is not new. `new_solution_callback(output)` runs
  on the calling thread, once per new layout. Stops: `stall_timeout` after the last new layout,
  `first_solution_timeout` with none, `time_limit + 30` s as a hard deadline; each kills the child and
  returns the last solution read. `cancel.is_set()` kills it and raises `OptimizeCancelled`; a non-zero
  exit raises RuntimeError with the child's output; any exception or Ctrl+C kills the child.
- **Pause** (`pause.py`): `pause.is_set()` freezes the child, `SIGSTOP` / `SIGCONT`, on Windows `NtSuspendProcess` /
  `NtResumeProcess` (as psutil does). The pid is the one the worker leaves as `<pid>.pid`: a Windows venv's
  `python` is a launcher, so `Popen.pid` is not the solver (killing the launcher does end it, frozen or not:
  checked by `test_pause`). Upstream's timer is wall clock and runs on while frozen, so with `pause` given the
  child gets `time_limit` + 24 h (all its pauses together) and the parent keeps the time, pauses left out, from
  that file, written right before `optimize`, where upstream resets its timer. It then kills the
  child, so the final write (settled bounds, `IsProvenOptimal`) is lost unless the solve ended by itself, and
  `output.time` includes the pauses. A caller killed outright during a pause leaves the child suspended; one
  killed while it runs leaves it until that limit. Measured: `users/2026-11-15`, local search, 8 s of search, 7
  reps: the x_max with 1 or 3 pauses is within 1.8% of the same rep without (0.1% on 5 reps; without any pause
  the machine's own speed moves it from 619.5 to 645.1). With `pause` given and never set, Knapsack,
  BinPacking, BinPackingWithLeftovers and VariableSizedBinPacking at 2 and 5 s give the same solutions as without.
- `is_proven_optimal()` is upstream's own verdict. Nothing found: a solution with 0 bins.
- Irregular defaults kept from the CLI days, as parameter values: `reduction_parameters.reduce=False` when
  a bin type has fixed items (upstream's reduction drops the type mapping fixed items need, and the build
  throws), and `use_tree_search=True` for a Knapsack with `copies_min > 0` and no `use_*` set (the
  maximal-spaces search ignores `copies_min`; box honours it, measured).
- Lost with the command-line binaries (their `main.cpp` has them, the bindings do not): `seed`,
  `anchor`, `anchor_x_weight`, `anchor_y_weight`, `group_identical_bins`,
  `post_process_last_bin_maximum_number_of_items`,
  `anytime_sequential_value_correction_growing_queue_maximum_number_of_iterations`. Base used none.

## MARK: Upstream limits (measured on the `8b083c66` binary, still the same solver code)

- **A pinned item's holes can stay empty.** A 150x100 KNAPSACK bin with a pinned 150x100 plate (four
  R=12 holes) and 8 R=8 discs, tree search, places 0 discs at the default approximation ratio and 4 at
  `initial_maximum_approximation_ratio=0.01`. Cause: the coarse first pass shrinks the holes below every
  disc, the beam search has nothing to branch on and reports optimal, and `tree_search.cpp` breaks on
  `if (ibs_output.optimal) break;` before refining the ratio. A patch breaking only when
  `ibs_output.optimal && maximum_approximation_ratio <= min_ratio`, built on `be6c3192`, filled all 4.
- **"face area is not positive".** The 2.6x3.4 mm "N" polygon
  `[[0,3.43],[1.95,1.27],[1.95,3.4],[2.63,3.41],[2.62,0.02],[0.65,2.18],[0.66,0.04],[0.03,0]]`, 17
  copies, spacing 3, bin 2000x1000, 4 rotations, KNAPSACK: exit 1 with that message; 16 copies solve.
- **KNAPSACK cannot leave a wasteful arrangement.** Tree search builds along a skyline, so a gap
  enclosed by two later parts is never refilled. 700x450 bracket/disc example: profit 70, against 71
  found by forcing the dropped type with `copies_min`, the only lever measured.
- **Periodic packing** (source, `optimize.cpp`): on one bin, auto-selection runs it once item types with
  more than 16 copies cover over 80% of the free bin area or of the item area; tree search runs beside
  it only when fewer than 64 items fit. So pass identical parts as one type with `copies=N`.
- **Maximal spaces** (source, `optimize.cpp`, since `a7c579e5`): on one bin, Knapsack or Feasibility,
  auto-selection runs the tree search with maximal spaces instead of the tree search once bin height /
  mean item height and bin width / mean item width both exceed 4 (`many_items_in_section_threshold`).
- `set_item_item_minimum_spacing` is the true gap between items (checked); never pre-buffer shapes.

## MARK: box and onedimensional

- Same shape as irregular: the builder writes upstream's instance JSON (`x`/`y`/`z` or `length` per bin
  and item type, top-level `objective`, `leftover_mode`, `static_stability`, goals) and `optimize()` runs
  the same child solve.
- Their certificates are CSV (`TYPE,ID,COPIES,BIN,...`, a `BIN` row then its `ITEM` rows), parsed by
  `wrapper.csv_solution.CsvSolution`.
- Lengths are integers (`Length` is int64 in both): upstream's JSON reader would cut `5.5` to `5`
  silently, so `wrapper.instance.lengths` refuses a fractional one and positions come back as `int`.
- A bin type has one copy unless told otherwise: a bin packing with too few copies returns empty.
- Builder methods upstream binds but the instance JSON cannot carry, listed in the test (`no_json`):
  the CSV `read_bin_types` / `read_item_types` / `read_parameters`, `set_weight_tolerance` (no key;
  derived from the bins), box `set_item_types_profits_auto` (needs defaults resolved in C++: item weights,
  infinite copies), onedimensional `add_item_type_precedence` (no key). Quality rules (irregular) likewise.

## MARK: Checks

```bash
cd test && uv run python test_pyckingsolver.py
```

About a minute: the instance JSON (rings, bin holes as defects, sweeps, read/write); every parameter as
upstream binds it (64 irregular, 36 box, 31 onedimensional, plus the reduction switches), a misspelt one
raising, and `periodic_packing_copies_threshold` visibly moving a run; holes plus spacing plus pose
against the certificate, `copies_min`, resources, pins with reduction off, infeasibility,
`new_solution_callback` with an early stop, cancel, pause; box and onedimensional bin packings checked for
bounds and overlaps, a box that fits only turned, box `copies_min`, the fractional-length refusal; the
watchdog on stand-in child processes.
