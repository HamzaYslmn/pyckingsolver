"""MARK: pyckingsolver checks: the instance JSON, every upstream parameter, what the solver does, the watchdog.

Usage:  cd test && uv run python test_pyckingsolver.py
"""

import json
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
from itertools import combinations
from pathlib import Path
from unittest import mock

from shapely.affinity import rotate, scale, translate
from shapely.geometry import Point, Polygon, box

import pyckingsolver as ps
from pyckingsolver.wrapper import child
from pyckingsolver.wrapper import pause as pausing
from pyckingsolver.wrapper.solve import _NOT_SENT

PLATE = Polygon(box(0, 0, 150, 100).exterior,
                [Point(x, y).buffer(12, 16).exterior for x in (25, 125) for y in (25, 75)])
DISC = Point(8, 8).buffer(8, 16)  # a Shapely disc anchored at the origin


def params(module=ps, **kw):
    p = module.OptimizeParameters()
    p.time_limit, p.stall_timeout = 10, 2
    for k, v in kw.items():
        setattr(p, k, v)
    return p


def placed(shape, item):
    """The pose: mirrored (about the y axis), turned about the origin, then moved to `bl_corner`."""
    s = scale(shape, -1, 1, origin=(0, 0)) if item.mirror else shape
    return translate(rotate(s, item.angle, origin=(0, 0)), item.bl_corner.x, item.bl_corner.y)


# MARK: instance JSON


def test_instance_json():
    cw = Polygon([(0, 0, 5), (0, 10, 5), (10, 10, 5), (10, 0, 5)], [[(2, 2), (8, 2), (8, 8), (2, 8)]])
    ib = ps.InstanceBuilder()
    ib.set_objective(ps.Objective.Knapsack)
    ib.set_item_item_minimum_spacing(2.5)
    ib.set_leftover_mode(ps.LeftoverMode.TopRight)
    ib.set_leftover_value_type(ps.LeftoverValueType.Depth)
    b = ib.add_bin_type(Polygon(box(0, 0, 100, 50).exterior, [[(40, 20), (60, 20), (60, 30)]]),
                        item_bin_minimum_spacing=1, copies=3)
    t = ib.add_item_type(cw, profit=7, copies=3, copies_min=1, allowed_rotations=[(0, 0, False), (90, 90, True)])
    ib.add_fixed_item(b, t, (1, 2))
    ib.set_item_types_continuous_rotations()
    d = ib.build().to_json()

    assert d["objective"] == "knapsack"
    assert d["parameters"] == {"item_item_minimum_spacing": 2.5, "leftover_mode": "TopRight",
                               "leftover_value_type": "Depth"}
    item = d["item_types"][0]
    assert item["vertices"] == [{"x": 10, "y": 0}, {"x": 10, "y": 10}, {"x": 0, "y": 10}, {"x": 0, "y": 0}]
    assert item["holes"][0]["vertices"][1] == {"x": 8, "y": 2}, "every ring goes out counter-clockwise"
    assert (item["profit"], item["copies"], item["copies_min"]) == (7, 3, 1)
    assert item["allowed_rotations"] == [{"start": 0, "end": 360, "mirror": False}]
    bin0 = d["bin_types"][0]
    assert "holes" not in bin0 and bin0["defects"][0]["item_defect_minimum_spacing"] == 1, "a bin hole is a defect"
    assert bin0["fixed_items"][0]["bl_corner"] == {"x": 1, "y": 2}
    with tempfile.TemporaryDirectory() as tmp:
        ps.Instance(d).write(Path(tmp, "i.json"))
        ib.read(Path(tmp, "i.json"))
        assert ib.build().to_json() == d, "read() of a written instance is the same instance"
    print("   instance JSON: CCW rings, no Z, bin holes as defects, set_* sweeps, read/write round trip")


def test_every_parameter_is_exposed():
    """Each module's OptimizeParameters and ReductionParameters carry exactly upstream's bound fields, and a
    parameter the old command line never reached changes the run."""
    import dataclasses
    import importlib
    counts = []
    for name in ("irregular", "box", "onedimensional"):
        up = importlib.import_module(f"packingsolver.{name}").OptimizeParameters()
        mine = getattr(ps, name)
        bound = {k for k in dir(up) if not k.startswith("_")} - {"new_solution_callback"}
        fields = {f.name for f in dataclasses.fields(mine.OptimizeParameters)} - _NOT_SENT
        assert fields == bound, f"{name} parameter drift: {sorted(fields ^ bound)}"
        r_bound = {k for k in dir(up.reduction_parameters) if not k.startswith("_")}
        r_fields = {f.name for f in dataclasses.fields(mine.ReductionParameters)}
        assert r_fields == r_bound, f"{name} reduction drift: {sorted(r_fields ^ r_bound)}"
        counts.append(len(fields))
    # Builder methods upstream binds and the instance JSON cannot carry (or that the JSON replaces):
    no_json = {"read_bin_types", "read_item_types", "read_parameters",  # the CSV input; the JSON is ours
               "set_weight_tolerance",  # no JSON key: upstream derives it from the bins
               "set_item_types_profits_auto",  # needs defaults upstream resolves in C++ (weights, infinite copies)
               "add_item_type_precedence"}  # no JSON key
    # rectangleguillotine's and boxstacks' objectives, in the enum every problem type shares:
    others = {"BinPackingCuttingCost", "SequentialOneDimensionalRectangleSubproblem"}
    for name in ("irregular", "box", "onedimensional"):
        up = {k for k in dir(importlib.import_module(f"packingsolver.{name}").InstanceBuilder) if not k.startswith("_")}
        mine = {k for k in dir(getattr(ps, name).InstanceBuilder) if not k.startswith("_")}
        assert up - mine <= no_json, f"{name} builder lacks {sorted(up - mine - no_json)}"
        for enum in ("Objective", "LeftoverMode", "LeftoverValueType", "OptimizationMode"):
            if up := getattr(importlib.import_module(f"packingsolver.{name}"), enum, None):
                lacks = set(up.__members__) - set(getattr(getattr(ps, name), enum).__members__) - others
                assert not lacks, f"{name}.{enum} lacks {sorted(lacks)}"
    try:
        ps.optimize(ps.InstanceBuilder().build(), not_a_parameter=1)
        raise AssertionError("a misspelt parameter was accepted")
    except TypeError:
        pass

    ib = ps.InstanceBuilder()
    ib.set_objective(ps.Objective.Knapsack)
    ib.add_bin_type(ps.build_rectangle(1000, 1000))
    for k in range(20):
        ib.add_item_type(ps.build_shape([(0, 0), (30 + k, 0), (30 + k, 20), (10, 28 + k % 5), (0, 20)]), copies=60)
    instance = ib.build()
    periodic = ps.optimize(instance, time_limit=3).solution.number_of_items()
    other = ps.optimize(instance, time_limit=3, periodic_packing_copies_threshold=10**6,
                        optimization_mode=ps.OptimizationMode.Anytime).solution.number_of_items()
    assert periodic != other, "periodic_packing_copies_threshold had no effect"
    print(f"   parameters: {counts} fields as upstream binds them (irregular, box, onedimensional); "
          f"periodic_packing_copies_threshold moves a run {periodic} -> {other} items; a misspelt name raises")


def test_native_shapes():
    """Upstream's shape types: exact arcs on the wire, exact areas, a Shapely round trip, exact circles solved."""
    import math
    circle = ps.build_circle(10)
    assert circle.to_json() == {"type": "circle", "x": 0.0, "y": 0.0, "radius": 10.0}
    assert abs(circle.compute_area() - math.pi * 100) < 1e-9
    slot = ps.build_shape([(0, 0), (20, 0), (20, 5, 1), (20, 10), (0, 10), (0, 5, 1)])  # a stadium: two half arcs
    assert slot.to_json()["type"] == "general" and abs(slot.compute_area() - (200 + math.pi * 25)) < 1e-9
    assert abs(ps.to_shapely(slot, 512).area - slot.compute_area()) < 0.1
    plate = ps.from_shapely(PLATE)
    assert len(plate.holes) == 4 and abs(plate.compute_area() - PLATE.area) < 1e-6

    ib = ps.InstanceBuilder()
    ib.set_objective(ps.Objective.Knapsack)
    ib.set_item_item_minimum_spacing(2)
    ib.add_bin_type(ps.build_rectangle(100, 40))
    ib.add_item_type(circle, copies=8)
    s = ps.optimize(ib.build(), params()).solution
    centers = [s.shape_scaled(0, k).shape.elements[0].center for k in range(len(s.bin(0).items))]
    gap = min(math.dist((a.x, a.y), (b.x, b.y)) - 20 for a, b in combinations(centers, 2))
    assert len(centers) >= 3 and gap >= 2 - 1e-6, (len(centers), gap)
    print(f"   native shapes: circle JSON, exact arc areas, Shapely round trip; {len(centers)} exact circles, "
          f"closest gap {gap:.3f} (spacing 2)")


# MARK: what the solver does


def test_holes_spacing_and_pose():
    ib = ps.InstanceBuilder()
    ib.set_objective(ps.Objective.Knapsack)
    ib.set_item_item_minimum_spacing(2.0)
    ib.add_bin_type(ps.build_rectangle(150, 100))
    ib.add_item_type(PLATE, copies_min=1)
    ib.add_item_type(DISC, copies=8)
    s = ps.optimize(ib.build(), params()).solution
    items = s.bin(0).items
    shapes = [placed(PLATE if i.item_type_id == 0 else DISC, i) for i in items]
    assert all(abs(p.area - ps.to_shapely(s.shape_scaled(0, k)).area) < 1 for k, p in enumerate(shapes)), "pose != certificate shape"
    holes = [Polygon(r) for p in shapes for r in p.interiors]
    in_holes = sum(any(h.contains(p) for h in holes) for p in shapes if p.area < 1000)
    gap = min(p.distance(q) for p, q in combinations(shapes, 2))
    assert in_holes == 4 and gap >= 2.0 - 1e-6, (in_holes, gap)
    print(f"   holes: {in_holes} discs in the plate's holes, closest pair {gap:.2f} (spacing 2)")


def test_copies_min_fixed_items_resources_infeasible():
    def knapsack(copies_min=None, capacity=None, pins=0):
        ib = ps.InstanceBuilder()
        ib.set_objective(ps.Objective.Knapsack)
        ib.add_bin_type(ps.build_rectangle(100, 100))
        big = ib.add_item_type(ps.build_rectangle(90, 90), profit=1, copies_min=copies_min)
        small = ib.add_item_type(ps.build_rectangle(20, 20), profit=50, copies=25)
        if capacity is not None:
            ib.add_resource_consumption(0, r := ib.add_bin_type_resource(0, capacity), small, [1])
            ib.set_bin_type_resource_tolerance(0, r, 0.5)  # upstream reads the key: a bad one throws
        for k in range(pins):  # identical pinned types: upstream's reduction would merge them and throw
            ib.add_fixed_item(0, ib.add_item_type(ps.build_rectangle(20, 20)), (k * 25, 80))
        return ps.optimize(ib.build(), params(time_limit=5)).solution

    assert knapsack().item_copies(0) == 0 and knapsack(copies_min=1).item_copies(0) == 1
    assert knapsack(capacity=3).item_copies(1) == 3, "a resource capacity caps the copies"
    s = knapsack(pins=3)
    assert sum(i.is_fixed for i in s.bin(0).items) == 3, "pins come back flagged"

    ib = ps.InstanceBuilder()
    ib.set_objective(ps.Objective.BinPacking)
    ib.add_bin_type(ps.build_rectangle(40, 20))
    ib.add_item_type(ps.build_rectangle(10, 30))
    out = ps.optimize(ib.build(), params(time_limit=2))
    assert out.is_proven_infeasible and out.solution.number_of_bins() == 0
    print("   copies_min forces an item, capacity 3 caps at 3, 3 pins flagged, infeasible reported")


def test_leftovers():
    """Upstream's reader takes every leftover shape and value type the builders send, and the objective which refunds
    leftovers solves."""
    import io
    import itertools
    import packingsolver.box
    import packingsolver.irregular
    for module, upstream, add in (
            (ps, packingsolver.irregular, lambda ib: (ib.add_bin_type(ps.build_rectangle(100, 100), copies=2),
                                                      ib.add_item_type(ps.build_rectangle(60, 40), copies=3))),
            (ps.box, packingsolver.box, lambda ib: (ib.add_bin_type(10, 10, 10, copies=2),
                                                    ib.add_item_type(5, 5, 5, copies=9)))):
        for mode, value_type in itertools.product(module.LeftoverMode, module.LeftoverValueType):
            ib = module.InstanceBuilder()
            ib.set_objective(ps.Objective.VariableSizedBinPackingWithLeftovers)
            ib.set_leftover_mode(mode)
            ib.set_leftover_value_type(value_type)
            add(ib)
            instance = ib.build()
            builder = upstream.InstanceBuilder()
            builder.read(io.StringIO(json.dumps(instance.data)))
            builder.build()  # an unknown name throws here
        out = module.optimize(instance, time_limit=10, optimization_mode=ps.OptimizationMode.NotAnytime)
        assert out.solution.number_of_items() == (3 if module is ps else 9), module.__name__
    # Upstream's own case: the long bin (cost 1) leaves 50 refunded 1/100 * 50^2/100 = 0.25, beating the short (cost 10).
    ib = ps.onedimensional.InstanceBuilder()
    ib.set_objective(ps.Objective.VariableSizedBinPackingWithLeftovers)
    ib.add_bin_type(100, cost=1)
    ib.add_bin_type(50, cost=10)
    ib.add_item_type(50)
    sol = ps.onedimensional.optimize(ib.build(), optimization_mode=ps.OptimizationMode.NotAnytimeSequential).solution
    assert [b.bin_type_id for b in sol.bins] == [0] and sol.cost() == 1 and abs(sol.net_cost() - 0.75) < 1e-9, sol.net_cost()
    print(f"   leftovers: {len(ps.LeftoverMode)} + {len(ps.box.LeftoverMode)} shapes x {len(ps.LeftoverValueType)} "
          "value types read, the refund objective solved")


def test_new_solution_callback_and_cancel():
    ib = ps.InstanceBuilder()
    ib.set_objective(ps.Objective.Knapsack)
    ib.add_bin_type(ps.build_rectangle(1000, 1000))
    for shape in (ps.build_rectangle(137, 89), ps.build_shape([(0, 0), (113, 0), (0, 97)]), ps.build_circle(41)):
        ib.add_item_type(shape, copies=40)
    instance = ib.build()
    outputs = []
    t0 = time.monotonic()
    out = ps.optimize(instance, params(time_limit=20, stall_timeout=1.5, new_solution_callback=outputs.append))
    elapsed = time.monotonic() - t0
    assert outputs and outputs[-1].solution.number_of_items() == out.solution.number_of_items() > 0
    assert outputs[-1].solution.profit() > 0, "a provisional output carries the binary's metrics"
    assert elapsed < 12, f"no early stop: {elapsed:.1f} of 20 s"

    cancel = threading.Event()
    threading.Timer(0.5, cancel.set).start()
    try:
        ps.optimize(instance, params(time_limit=20, stall_timeout=None, cancel=cancel))
        raise AssertionError("cancel ignored")
    except ps.OptimizeCancelled:
        pass
    print(f"   new_solution_callback: {len(outputs)} outputs, stopped at {elapsed:.1f} of 20 s; cancel raises")


def test_pause():
    """A paused child stands still, the pause counts in no limit, and once resumed it goes on where it stopped."""
    pause, cancel = threading.Event(), threading.Event()
    certs = [f"layout {i}" for i in range(40)]
    threading.Timer(1, pause.set).start()
    threading.Timer(2.5, pause.clear).start()
    code, text, t, seen = _watch(lambda o: _writer(o, certs, 0.1), stall_timeout=1, time_limit=2, pause=pause)
    assert code == 0 and 3.2 < t < 7, f"2 s of work plus a 1.5 s pause took {t:.1f} s (stall_timeout 1 s meanwhile)"
    assert seen == certs[:len(seen)] and text == seen[-1], "no layout lost or repeated over the pause"

    ib = ps.InstanceBuilder()
    ib.set_objective(ps.Objective.OpenDimensionX)
    ib.add_bin_type(ps.build_rectangle(3000, 300))
    for k in range(40):  # all different, so the local search keeps improving for many seconds
        ib.add_item_type(ps.build_shape([(0, 0), (60 + 7 * k, 0), (30 + 5 * k, 40 + 3 * k), (0, 25 + 2 * k)]),
                         allowed_rotations=[(0, 360, False)])
    layouts = []

    def on_new(output):
        layouts.append((time.monotonic(), output.solution.x_max()))
        if len(layouts) == 1:  # pause, resume, then cancelled while frozen
            for delay, act in ((1, pause.set), (3, pause.clear), (5, pause.set), (5.5, cancel.set)):
                threading.Timer(delay, act).start()

    with mock.patch.object(pausing, "_set_frozen", wraps=pausing._set_frozen) as freeze:
        try:
            ps.optimize(ib.build(), time_limit=60, pause=pause, cancel=cancel, new_solution_callback=on_new,
                        use_local_search_direct_trigonometry=True)
            raise AssertionError("cancel ignored while paused")
        except ps.OptimizeCancelled:
            pass
    paused, resumed = layouts[0][0] + 1.5, layouts[0][0] + 3  # 0.5 s for the freeze to land
    assert not any(paused < t < resumed for t, _ in layouts), "a layout came while it was paused"
    before = [x for t, x in layouts if t <= paused]
    after = [x for t, x in layouts if t >= resumed]
    assert after and max(after) < before[-1], "resumed, it goes on from the layout it had"
    time.sleep(0.1)  # Windows ends the launcher's child a moment later
    assert not _alive(freeze.call_args.args[0]), "the frozen solver outlived the cancel"
    print(f"   pause: frozen, resumed ({len(before)} layouts before, {len(after)} after), killed while frozen")


def _alive(pid):
    if sys.platform == "win32":
        return str(pid) in subprocess.run(["tasklist", "/FI", f"PID eq {pid}"], capture_output=True, text=True).stdout
    try:
        os.kill(pid, 0)
    except ProcessLookupError:
        return False
    return True


# MARK: box and onedimensional


def test_box_and_onedimensional():
    psb = ps.box
    ib = psb.InstanceBuilder()
    ib.set_objective(ps.Objective.BinPacking)
    ib.add_bin_type(10, 10, 10, copies=10)  # one copy by default
    ib.add_item_type(5, 5, 5, copies=9)
    ib.add_item_type(10, 5, 2, copies=2, rotations=[psb.Rotation.XYZ, psb.Rotation.ZYX])
    s = psb.optimize(ib.build(), params(psb, time_limit=5)).solution
    assert s.number_of_items() == 11 and s.number_of_bins() == 2 and s.item_copies(1) == 2, s
    sizes = {0: (5, 5, 5), 1: (10, 5, 2)}
    for b in s.bins:
        boxes = []
        for i in b.items:
            d = sizes[i.item_type_id] if i.rotation == psb.Rotation.XYZ else sizes[i.item_type_id][::-1]
            boxes.append([(c, c + l) for c, l in zip((i.bl_corner.x, i.bl_corner.y, i.bl_corner.z), d)])
            assert all(0 <= lo and hi <= 10 for lo, hi in boxes[-1]), "an item past the bin"
        for u, v in combinations(boxes, 2):
            assert any(a[1] <= b[0] or b[1] <= a[0] for a, b in zip(u, v)), "two items overlap"

    ib = psb.InstanceBuilder()
    ib.set_objective(ps.Objective.Knapsack)
    ib.add_bin_type(10, 10, 20)
    ib.add_item_type(20, 5, 5, rotations=[psb.Rotation.XYZ, psb.Rotation.ZYX])  # fits only turned
    s = psb.optimize(ib.build(), params(psb, time_limit=5)).solution
    assert s.number_of_items() == 1 and s.bin(0).items[0].rotation == psb.Rotation.ZYX, "rotations ignored"

    ib = psb.InstanceBuilder()
    ib.set_objective(ps.Objective.Knapsack)
    ib.add_bin_type(100, 100, 10)
    big = ib.add_item_type(90, 90, 10, profit=1, copies_min=1)
    ib.add_item_type(20, 20, 10, profit=50, copies=25)
    assert psb.optimize(ib.build(), params(psb, time_limit=5)).solution.item_copies(big) == 1, "copies_min ignored"
    try:
        ib.add_item_type(5.5, 5, 5)
        raise AssertionError("a fractional length reached the JSON")
    except ValueError:
        pass

    ps1 = ps.onedimensional
    ib = ps1.InstanceBuilder()
    ib.set_objective(ps.Objective.BinPacking)
    ib.add_bin_type(6000, copies=10)
    ib.add_item_type(1500, copies=7)
    ib.add_item_type(2900, copies=2)
    out = ps1.optimize(ib.build(), params(ps1, time_limit=5))
    s = out.solution
    assert s.number_of_items() == 9 and s.number_of_bins() == 3 and out.is_proven_optimal(), s
    for b in s.bins:
        spans = sorted((i.start, i.start + (1500, 2900)[i.item_type_id]) for i in b.items)
        assert spans[-1][1] <= 6000 and all(x[1] <= y[0] for x, y in zip(spans, spans[1:])), spans

    print("   box: 11 boxes in 2 bins inside and not overlapping, rotations and copies_min honoured; "
          "onedimensional: 9 lengths in 3 bars, proven optimal")


# MARK: watchdog, on stand-in children (deterministic and fast)

_SLEEP = [sys.executable, "-c", "import time; time.sleep(30)"]


def _writer(out, certs, gap, items=None):
    """A child writing each certificate as the worker does (`<n>.cert`, then `<n>.json` last), `gap` apart, then
    hanging: a stalling solve. `items[n]` is the n-th solution's item count (default n + 1)."""
    items = items or list(range(1, len(certs) + 1))
    return [sys.executable, "-c", f"import json,os,time\nout=r'{out}'\n"
            f"open(os.path.join(out,f'{{os.getpid()}}.pid'),'w').close()\n"
            f"for n,(c,k) in enumerate(zip({certs!r},{items!r}),1):\n"
            f"    open(os.path.join(out,f'{{n}}.cert'),'w').write(c)\n"
            f"    open(os.path.join(out,f'{{n}}.json'),'w').write(json.dumps({{'Solution':{{'NumberOfItems':k}}}}))\n"
            f"    time.sleep({gap})\ntime.sleep(30)"]


def _watch(cmd_for, **p):
    seen = []
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp)
        t0 = time.monotonic()
        code, _, found = child.run(cmd_for(out), out, ps.OptimizeParameters(**p), seen.append)
        return code, found and found[0], time.monotonic() - t0, [f[0] for f in seen]


def test_watchdog():
    code, text, t, _ = _watch(lambda o: _SLEEP, first_solution_timeout=1.0)
    assert code == 0 and text is None and t < 5, "a wedged solve stops at first_solution_timeout"

    certs = [f"layout {i}" for i in range(3)]
    code, text, t, seen = _watch(lambda o: _writer(o, certs, 0.3), stall_timeout=1.5)
    assert code == 0 and text == certs[-1] and 1.5 <= t < 6 and seen == certs, "each new layout, last one kept"

    _, _, t, seen = _watch(lambda o: _writer(o, ["same"] * 8, 0.3), stall_timeout=1.0)
    assert t < 2.5 and len(seen) == 1, "rewrites of one layout (bound updates) are not progress"

    _, text, _, seen = _watch(lambda o: _writer(o, ["empty", "layout"], 1.6, items=[0, 5]), stall_timeout=1.0)
    assert text == "layout" and seen == ["layout"], "the empty starting solution started the stall clock"
    print("   watchdog: first/stall stops, each new layout once, bound rewrites and the empty start ignored")


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
    print("All tests passed.")
