# pyckingsolver

**[PackingSolver](https://github.com/fontanf/packingsolver) from Python: irregular 2D nesting (Shapely polygons welcome), 3D box packing and 1D cutting, used like upstream's own modules, every parameter included, each solve in a crash-proof child process.**

[![PyPI version](https://img.shields.io/pypi/v/pyckingsolver.svg)](https://pypi.org/project/pyckingsolver/)
[![Python 3.13+](https://img.shields.io/pypi/pyversions/pyckingsolver.svg)](https://pypi.org/project/pyckingsolver/)
[![License: AGPL v3](https://img.shields.io/badge/License-AGPL%20v3-blue.svg)](LICENSE)
[![Build](https://github.com/HamzaYslmn/pyckingsolver/actions/workflows/build.yml/badge.svg)](https://github.com/HamzaYslmn/pyckingsolver/actions)

<p align="center">
  <img src="img/laser_sheet.webp" alt="Holed plates, brackets and a gusset on one sheet, small discs inside the bolt holes" width="100%"/>
</p>

## Install

```bash
pip install pyckingsolver
```

It brings upstream's own solver module, `packingsolver` (wheels for Windows x64 and x86, Linux x86_64 and
aarch64 with glibc 2.28 or newer, macOS arm64 and x86_64), pinned to one upstream commit. Python 3.13+.

## Quick start

```python
import pyckingsolver as ps
from shapely.geometry import Point, box

plate = box(0, 0, 150, 100).difference(Point(75, 50).buffer(30))  # Shapely: a plate with a hole
ib = ps.InstanceBuilder()
ib.set_objective(ps.Objective.Knapsack)
ib.set_item_item_minimum_spacing(2)
ib.add_bin_type(ps.build_rectangle(500, 300))
ib.add_item_type(plate, copies=6, allowed_rotations=[(0, 0, False), (90, 90, False)])
ib.add_item_type(ps.build_circle(12, ps.Point(12, 12)), copies=40)  # native: one exact arc

output = ps.optimize(ib.build(), time_limit=10,
                     stall_timeout=2,  # stop 2 s after the last improvement
                     new_solution_callback=lambda o: print("profit", o.solution.profit()))

s = output.solution
for k, item in enumerate(s.bin(0).items):
    placed = ps.to_shapely(s.shape_scaled(0, k))  # the item as placed
    print(item.item_type_id, item.bl_corner.x, item.bl_corner.y, item.angle, item.mirror)
```

Any upstream parameter goes the same way, `ps.optimize(instance, many_items_in_section_threshold=8,
optimization_mode=ps.OptimizationMode.Anytime)`, or on an `ps.OptimizeParameters()` you keep and pass.

A placed item is its shape mirrored about the y axis (when `mirror`), turned `angle` degrees about
the origin, then moved by `bl_corner`; `shape_scaled` returns exactly that.

## Examples

[`examples/example.py`](examples/example.py) runs every scenario below in about 35 s and writes
these images: `cd test && uv run python ../examples/example.py [scenario ...]`.

| | |
|---|---|
| ![](img/laser_sheet.webp) **laser_sheet**: discs nest in the plates' holes; `new_solution_callback` counts improvements | ![](img/bin_packing.webp) **bin_packing**: arc parts from `build_shape` on as few sheets as possible |
| ![](img/knapsack.webp) **knapsack**: the sheet is too small, profit decides | ![](img/resource.webp) **resource**: a bin resource caps the sheet at 20 parts |
| ![](img/strip.webp) **strip**: `OpenDimensionX`, the used length minimised | ![](img/variable_sized.webp) **variable_sized**: three sheet sizes, the cheapest mix |
| ![](img/leftovers.webp) **leftovers**: `BinPackingWithLeftovers`, `LeftoverMode.BottomLeft` | ![](img/defects.webp) **defects**: two defects kept 10 mm clear |
| ![](img/polygon_bin.webp) **polygon_bin**: an offcut bin whose hole becomes a defect | ![](img/rotations.webp) **rotations**: mirrored copies and a continuous 0 to 90 degree range |
| ![](img/fixed_item.webp) **fixed_item**: a frame fixed before the search, parts around and inside it | |

## API

One layout for the three problems: `ps.irregular`, `ps.box` and `ps.onedimensional` each have
`InstanceBuilder`, `OptimizeParameters`, `optimize`, `Output` and `Solution`, named as upstream's
`packingsolver.irregular`, `.box` and `.onedimensional` ([bindings](extern/packingsolver/python/src)).
`import pyckingsolver as ps` puts the irregular names at the top level.

**Shapes** (irregular). `Point`, `ShapeElement`, `Shape`, `ShapeWithHoles`, `build_line_segment`,
`build_circular_arc`, `build_shape(points)` (`(x, y)` vertices, `(x, y, 1)` / `(x, y, -1)` the centre of
an anticlockwise / clockwise arc to the next vertex), `build_path`, `build_triangle`, `build_rectangle`,
`build_square`, `build_circle`. Every shape argument also takes a Shapely `Polygon` (holes included);
`to_shapely` and `from_shapely` convert.

**`InstanceBuilder`** (irregular): ids are the order of the `add_*` calls; `build()` returns an
`Instance` and resets the builder.

| Method | |
|---|---|
| `set_objective(Objective.X)` | `BinPacking`, `BinPackingWithLeftovers`, `OpenDimensionX`, `OpenDimensionY`, `OpenDimensionXY`, `Knapsack`, `VariableSizedBinPacking`, `VariableSizedBinPackingWithLeftovers`, `Feasibility` |
| `set_item_item_minimum_spacing`, `set_open_dimension_xy_aspect_ratio`, `set_leftover_mode`, `set_leftover_value_type`, `set_leftover_all_bins` | instance parameters |
| `add_bin_type(shape, *, cost, item_bin_minimum_spacing, copies, copies_min)` | `cost` defaults to the area, `copies` to 1, -1 is infinite |
| `add_defect(bin_type_id, type, shape)`, `set_item_defect_minimum_spacing(bin_type_id, defect_id, spacing)` | `type` -1 is untyped |
| `add_bin_type_resource(bin_type_id, capacity, penalize, penalty)`, `add_resource_consumption(bin_type_id, resource_id, item_type_id, schedule)`, `set_bin_type_resource_tolerance` | per-copy consumption |
| `add_item_type(shapes, *, allowed_rotations, profit, copies, copies_min)` | `allowed_rotations`: `(start, end, mirror)` ranges, default `[(0, 0, False)]`; `profit` defaults to the area |
| `add_fixed_item(bin_type_id, item_type_id, (x, y), angle=0, mirror=False)` | a placement fixed in every bin of the type |
| `set_bin_types_infinite_copies`, `set_bin_types_unweighted`, `set_item_types_unweighted`, `set_item_types_continuous_rotations`, `read(path)` | |

**`OptimizeParameters`**: every field of upstream's, by the same name (`time_limit`,
`verbosity_level`, `optimization_mode`, the `use_*` algorithm switches, `many_items_in_bins_threshold`,
`periodic_packing_copies_threshold`, `tree_search_guides`, the queue sizes, `reduction_parameters` and
its switches, ...); `None` keeps upstream's default. Plus:

- `new_solution_callback(output)`: called with an `Output` on each new best solution.
- `stall_timeout`: stop once no new solution came for this many seconds.
- `first_solution_timeout`: stop if no solution came at all by then.
- `cancel`: anything with `.is_set()`; once set the solve is killed and `OptimizeCancelled` raised.
- `pause`: anything with `.is_set()`; while set the solve is frozen, using no CPU, and once cleared it goes
  on exactly where it stopped, as often as you like. A pause counts in no limit (`time_limit`,
  `stall_timeout`, `first_solution_timeout`). A solve can be paused for up to a day in all, and lives only as
  long as your process: it is not saved to disk. A `threading.Event` does it, set and cleared from another
  thread: `optimize()` blocks.

**`optimize(instance, parameters=None, **overrides) -> Output`**: `output.solution`, `output.time`, the
bounds (`knapsack_bound`, `bin_packing_bound`, ...), `is_proven_infeasible`, `is_proven_optimal()`. A
solve that found nothing returns an empty solution; a rejected instance or a crash raises `RuntimeError`.

**`Solution`**: `bins`, `bin(i)` (`bin_type_id`, `copies`, `items`), `number_of_bins()`,
`number_of_items()`, `item_copies(t)`, `shape_scaled(bin_pos, item_pos)`, the metrics (`profit()`,
`cost()`, `x_max()`, `full_waste_percentage()`, `leftover_value_orig()`, ...), `to_json()`,
`write(path)`. **`SolutionItem`**: `item_type_id`, `bl_corner.x`/`.y`, `angle`, `mirror`, `is_fixed`.

## Box (3D) and one-dimensional

`pyckingsolver.box` and `pyckingsolver.onedimensional` mirror upstream's `packingsolver.box` and
`packingsolver.onedimensional`, with the same `InstanceBuilder` / `OptimizeParameters` / `optimize`
shape, every upstream parameter, the same child-process solve and the same `stall_timeout`,
`first_solution_timeout`, `cancel`, `pause` and `new_solution_callback`:

```python
import pyckingsolver.box as psb

ib = psb.InstanceBuilder()
ib.set_objective(psb.Objective.BinPacking)
ib.add_bin_type(10, 10, 10, copies=10)          # a bin type has one copy by default
ib.add_item_type(5, 5, 5, copies=9)
ib.add_item_type(10, 5, 2, copies=2, rotations=[psb.Rotation.XYZ, psb.Rotation.ZYX])
for item in psb.optimize(ib.build(), time_limit=10).solution.bin(0).items:
    print(item.item_type_id, item.bl_corner, item.rotation)

import pyckingsolver.onedimensional as ps1

ib = ps1.InstanceBuilder()
ib.set_objective(ps1.Objective.BinPacking)
ib.add_bin_type(6000, copies=10)          # 6 m bars
ib.add_item_type(1500, copies=7)
solution = ps1.optimize(ib.build(), time_limit=10).solution
print(solution.number_of_bins(), [[i.start for i in b.items] for b in solution.bins])
```

A box item is `bl_corner.x/.y/.z` and a `Rotation` (which item axis lies along the bin's x, y, z); a
one-dimensional item is its `start`. Lengths are integers there (upstream's type); scale to a finer
unit, a fractional length raises `ValueError`. `to_csv()` / `write()` give upstream's CSV certificate. Not
reachable (no instance JSON key, or a default resolved inside upstream): `set_weight_tolerance`, box
`set_item_types_profits_auto`, one-dimensional precedences and fixed items, the CSV `read_*` methods.

## Differences from packingsolver's own module

- Each solve runs upstream's module in a child process: a solver crash cannot take your process down,
  and `stall_timeout`, `first_solution_timeout` and `cancel` are hard kills. Starting
  the child costs about 120 ms per solve (Python plus the module import).
- The builders write upstream's instance JSON, which the child reads with upstream's own reader.
- Shapes are pure Python; a Shapely polygon goes wherever a shape does. `build_circle` takes an
  optional centre. A bin's holes are sent as defects (upstream reads a bin without holes).
- `add_fixed_item` is upstream's C++ builder method; its JSON reader takes it, its bindings lack it.
- `optimize(instance, **overrides)` sets parameters inline.
- Defaults that differ: `verbosity_level` 0, and for irregular, reduction off when a bin has fixed
  items (upstream's reduction then throws) and the plain tree search for a Knapsack with `copies_min`
  (the maximal-spaces search ignores it).

## Known solver limits

Measured on the solver:

- **A fixed item's holes can stay empty**: the shape simplification shrinks them below every
  candidate item, and the first beam search then stops (details in [AGENTS.md](AGENTS.md)).
- **A knapsack can settle on a wasteful arrangement**: tree search packs along a skyline, so a gap
  closed by two later parts is never refilled.
- **A resource on one item type leaves free space unused**: in the `knapsack` scenario, capping the
  discs at 4 with a resource gives profit 48; `copies=4` instead gives 64. A resource every item type
  consumes (the `resource` scenario) behaves.

## What's new in 0.12.1

`pause`: freeze a running solve and let it go on where it stopped. Solver at upstream `3ff7abc2`: the objective
`VariableSizedBinPackingWithLeftovers`, `set_leftover_value_type`, new leftover shapes. History in
[CHANGELOG.md](CHANGELOG.md).

## Solver version

The solver is the `packingsolver` pin in [`python/pyproject.toml`](python/pyproject.toml): upstream
publishes each master commit as `0.1.<commits on master>`. `extern/packingsolver` is upstream's checkout,
for reading its sources. Checks: `cd test && uv run python test_pyckingsolver.py`.

## License

AGPL-3.0-or-later, see [LICENSE](LICENSE).

Built on [PackingSolver](https://github.com/fontanf/packingsolver) by Florian Fontan (MIT), installed as
its own `packingsolver` package. Its Python module is built without Clp (EPL-2.0): HiGHS, Boost,
nlohmann/json and every fontanf dependency are MIT or BSL-1.0.
