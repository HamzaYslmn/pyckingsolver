"""MARK: pyckingsolver checks: the six jobs (keys, geometry, the wire they send, every upstream option and enum, what
the solver does with it) and the watchdog.

Usage (from the repo root):  uv run python test/test_pyckingsolver.py
"""

import dataclasses
import enum
import importlib
import io
import itertools
import json
import math
import os
import subprocess
import sys
import tempfile
import threading
import time
import typing
import unittest
from itertools import combinations
from pathlib import Path
from unittest import mock

import numpy as np
from shapely.affinity import rotate, scale, translate
from shapely.geometry import Point, Polygon, box

import pyckingsolver as pk
from pyckingsolver._wrappers import child, worker
from pyckingsolver._wrappers.options import Direction, LocalSearchWeightingScheme
from pyckingsolver._wrappers.solve import _NOT_SENT
from pyckingsolver.job import LinearProgrammingSolver, OptimizationMode

PLATE = Polygon(box(0, 0, 150, 100).exterior,
                [Point(x, y).buffer(12, 16).exterior for x in (25, 125) for y in (25, 75)])
DISC = Point(8, 8).buffer(8, 16)  # a Shapely disc anchored at the origin
JOBS = {"irregular": pk.Nesting, "box": pk.BoxPacking, "onedimensional": pk.BarCutting,
        "rectangle": pk.RectanglePacking, "rectangleguillotine": pk.GuillotineCutting, "boxstacks": pk.BoxStacking}
QUICK = {"time_limit": 10, "idle_limit": 2}
raises = unittest.TestCase().assertRaises


def parts(result, stock="sheets", what="parts"):
    """Every placement of a result, stock by stock."""
    return [p for s in getattr(result, stock) for p in getattr(s, what)]


def placed(shape, part):
    """The pose: mirrored (about the y axis), turned about the origin, then moved to (x, y)."""
    s = scale(shape, -1, 1, origin=(0, 0)) if part.mirrored else shape
    return translate(rotate(s, part.angle, origin=(0, 0)), part.x, part.y)


def _apart(u, v):
    """Two boxes as (lo, hi) per axis: touching is fine, overlapping is not."""
    return any(a[1] <= b[0] or b[1] <= a[0] for a, b in zip(u, v))


def busy_nesting(objective=pk.Objective.Knapsack, **kw):
    """20 different shapes, 60 copies each, on one big sheet: a solve that keeps improving."""
    job = pk.Nesting(objective, **kw)
    job.add_sheet(1000, 1000)
    for k in range(20):
        job.add_part(pk.shapes.polygon([(0, 0), (30 + k, 0), (30 + k, 20), (10, 28 + k % 5), (0, 20)]), count=60)
    return job


# MARK: the jobs


def test_nesting():
    """Keys per type and per copy come back on the placements, polygons lie inside their sheet and apart, stock keys,
    unplaced keys, choices only as enum members, an upstream JSON loaded."""
    job = pk.Nesting(pk.Objective.BinPacking, spacing=2)
    job.add_sheet(100, 100, count=3, key="S")
    job.add_part(box(0, 0, 40, 30), count=np.int64(5), key="A", rotations=[np.int64(0), 90])  # numpy reaches JSON
    job.add_part(pk.shapes.circle(10, pk.shapes.Point(10, 10)), keys=["c1", "c2"])
    result = job.solve(**QUICK)
    assert result and not result.unplaced, result
    assert sorted(p.key for p in parts(result)) == ["A"] * 5 + ["c1", "c2"] and all(s.stock == "S" for s in result.sheets)
    for s in result.sheets:
        polys = [p.polygon for p in s.parts]
        assert all(box(0, 0, 100, 100).contains(q) for q in polys), "a part off its sheet"
        assert all(a.distance(b) >= 2 - 1e-6 for a, b in combinations(polys, 2)), "spacing broken"

    job = pk.Nesting(pk.Objective.Knapsack)
    job.add_sheet(50, 50)
    job.add_part(box(0, 0, 40, 40), keys=["big1", "big2"])  # one fits
    result = job.solve(**QUICK)
    assert [p.key for p in result.sheets[0].parts] == ["big1"] and result.unplaced == ["big2"], result

    for make, error in ((lambda: pk.RectanglePacking(pk.Objective.OpenDimensionXY), ValueError),  # upstream lacks it
                        (lambda: pk.BoxStacking(pk.Objective.OpenDimensionZ), ValueError),
                        (lambda: pk.Nesting("bin-packing"), TypeError),  # enum members only, never strings
                        (lambda: pk.Nesting(leftover="BottomLeft"), TypeError),
                        (lambda: pk.Nesting().pin(0, box(0, 0, 1, 1), (0, 0)), ValueError)):  # pins: Knapsack only
        with raises(error):
            make()

    with tempfile.TemporaryDirectory() as tmp:
        Path(tmp, "i.json").write_text(json.dumps({"objective": "bin-packing", "bin_types": [
            {"type": "rectangle", "width": 100, "height": 100, "copies": 2}],
            "item_types": [{"type": "rectangle", "width": 50, "height": 50, "copies": 4}]}))
        job = pk.Nesting.load(Path(tmp, "i.json"))
        job.add_part(box(0, 0, 50, 50), key="extra")
        assert sorted(str(p.key) for p in parts(job.solve(**QUICK))) == ["None"] * 4 + ["extra"], "file parts: no key"
    print("   Nesting: keys per type and per copy, inside and apart, unplaced, enum members only, load")


def test_rectangles_bars_boxes():
    """The other five jobs: a real solve each, keys back, sizes as placed, inside their stock and apart, files read."""
    job = pk.RectanglePacking(pk.Objective.Knapsack)
    job.add_sheet(10, 20, key="tall")
    job.add_part(20, 5, key="long")  # fits only turned
    p = job.solve(**QUICK).sheets[0].parts[0]
    assert (p.key, p.width, p.height, p.rotated) == ("long", 5, 20, True), p
    import packingsolver.rectangle as up  # files from upstream's own writer: "BinPacking", not "bin-packing"
    ib = up.InstanceBuilder()
    ib.set_objective(up.Objective.BinPacking)
    ib.add_bin_type(10, 10, copies=4)
    ib.add_item_type(5, 5, copies=4)
    with tempfile.TemporaryDirectory() as tmp:
        instance = ib.build()
        instance.write(str(Path(tmp, "r.json")), up.InstanceFormat.Json)
        instance.write(str(Path(tmp, "r")))  # CSV: r_items.csv, r_bins.csv, r_parameters.csv
        for job in (pk.RectanglePacking.load(Path(tmp, "r.json")),
                    pk.RectanglePacking.load_csv(Path(tmp, "r_items.csv"), Path(tmp, "r_bins.csv"),
                                                 Path(tmp, "r_parameters.csv"))):
            assert job.add_part(10, 5, key="wide") == 1, "ids count the file's types"
            placements = parts(job.solve(**QUICK))
            assert sorted(str(p.key) for p in placements) == ["None"] * 4 + ["wide"], placements
            assert all((p.rotated is None) == (p.key is None) for p in placements), "only a read type has no size"

        Path(tmp, "p.csv").write_text("NAME,VALUE\nobjective,knapsack\n")
        Path(tmp, "b.csv").write_text("WIDTH,HEIGHT,COPIES\n10,10,1\n")
        Path(tmp, "i.csv").write_text("WIDTH,HEIGHT,COPIES\n5,10,2\n")
        Path(tmp, "d.csv").write_text("BIN,X,Y,WIDTH,HEIGHT\n0,0,0,5,10\n")  # the left half
        placements = parts(pk.RectanglePacking.load_csv(Path(tmp, "i.csv"), Path(tmp, "b.csv"), Path(tmp, "p.csv"),
                                                        Path(tmp, "d.csv")).solve(**QUICK))
        assert [p.x for p in placements] == [5], f"the defects file was not read: {placements}"
        for job in (pk.BarCutting, pk.BoxPacking):  # upstream's builders read no defects file
            with raises(TypeError):
                job.load_csv(Path(tmp, "i.csv"), Path(tmp, "b.csv"), defects=Path(tmp, "d.csv"))

        Path(tmp, "b1.csv").write_text("X,COPIES\n10,5\n")
        Path(tmp, "i1.csv").write_text("X,COPIES\n4,4\n")
        job = pk.BarCutting.load_csv(items=Path(tmp, "i1.csv"), bins=Path(tmp, "b1.csv"))
        job.add_piece(6, key="six")
        result = job.solve(**QUICK)
        assert sorted(str(p.key) for p in parts(result, "bars", "pieces")) == ["None"] * 4 + ["six"], result

    job = pk.BarCutting()
    job.add_bar(6000, count=None, key="6m")
    post = job.add_piece(1500, count=7, key="post")
    rail = job.add_piece(2900, count=2, key="rail")
    job.use_up_first(post, then=rail)
    result = job.solve(**QUICK)
    pieces = parts(result, "bars", "pieces")
    assert len(result.bars) == 3 and sorted(p.key for p in pieces) == ["post"] * 7 + ["rail"] * 2, result
    assert all(p.length == {"post": 1500, "rail": 2900}[p.key] for p in pieces)
    assert all(sum(p.length for p in bar.pieces) <= 6000 and bar.stock == "6m" for bar in result.bars)
    for bar in result.bars:
        spans = sorted((p.x, p.x + p.length) for p in bar.pieces)
        assert all(x[1] <= y[0] for x, y in zip(spans, spans[1:])), spans
    job = pk.BarCutting(pk.Objective.Knapsack)  # the auto-selected algorithms ignore precedences
    job.add_bar(100, count=2)
    a, b = job.add_piece(60, count=2, key="A"), job.add_piece(50, count=2, key="B")
    job.use_up_first(a, then=b)
    assert sorted(p.key for p in parts(job.solve(**QUICK), "bars", "pieces")) == ["A", "A"], "precedence ignored"
    job = pk.BarCutting(pk.Objective.Knapsack)
    bar = job.add_bar(100)
    job.add_limit(bar, 3, {job.add_piece(10, count=20): 1})  # a capacity of 3, one per piece
    assert len(job.solve(**QUICK).bars[0].pieces) == 3, "add_limit ignored"

    for job, stock in ((pk.BoxPacking(), "containers"), (pk.BoxStacking(), "trucks")):
        add_stock = job.add_container if stock == "containers" else job.add_truck
        add_stock(10, 10, 10, count=5)
        job.add_box(10, 5, 2, count=2, key="flat", **({"rotations": list(pk.BoxPacking.Rotation)} if stock == "containers" else
                                                     {"rotate": True, "stack_group": 1}))
        job.add_box(5, 5, 5, count=9 if stock == "containers" else 4, key="cube")
        used = getattr(job.solve(**QUICK), stock)
        boxes = [b for c in used for b in c.boxes]
        assert sorted(b.key for b in boxes).count("flat") == 2, boxes
        for c in used:
            cubes = [((b.x, b.x + b.length), (b.y, b.y + b.width), (b.z, b.z + b.height)) for b in c.boxes]
            assert all(0 <= lo and hi <= 10 for cube in cubes for lo, hi in cube), cubes
            assert all(_apart(u, v) for u, v in combinations(cubes, 2)), cubes
        assert all(sorted((b.length, b.width, b.height)) == ([2, 5, 10] if b.key == "flat" else [5, 5, 5])
                   for b in boxes), "a placed size is not the box turned"
    print("   RectanglePacking, BarCutting, BoxPacking, BoxStacking: keys, sizes, inside and apart; files, defects file")


def test_box_and_bar_rules():
    job = pk.BoxPacking(pk.Objective.Knapsack)
    job.add_container(10, 10, 20)
    job.add_box(20, 5, 5, rotations=[pk.BoxPacking.Rotation.XYZ, pk.BoxPacking.Rotation.ZYX])  # fits only turned
    b = parts(job.solve(**QUICK), "containers", "boxes")
    assert [(x.rotation, x.length, x.width, x.height) for x in b] == [(pk.BoxPacking.Rotation.ZYX, 5, 5, 20)], b

    job = pk.BoxPacking(pk.Objective.Knapsack)
    job.add_container(100, 100, 10)
    job.add_box(90, 90, 10, value=1, min_count=1, key="big")
    job.add_box(20, 20, 10, value=50, count=25)
    assert [x.key for x in parts(job.solve(**QUICK), "containers", "boxes")].count("big") == 1, "min_count ignored"
    for fraction in (lambda: job.add_box(5.5, 5, 5), lambda: pk.BarCutting().add_piece(2.5)):
        with raises(ValueError):  # never truncated on the way
            fraction()

    job = pk.BarCutting()
    job.add_bar(6000, count=10)
    job.add_piece(1500, count=7)
    job.add_piece(2900, count=2)
    result = job.solve(time_limit=5)
    assert len(parts(result, "bars", "pieces")) == 9 and len(result.bars) == 3 and result.proven_optimal, result
    print("   box: rotations and min_count honoured, fractions refused; bars: 9 pieces in 3 bars, proven optimal")


def test_guillotine_and_stacks():
    """Defects avoided, a hard trim kept clear, the cut tree nested; stacks inside the floor and apart, bottom up."""
    job = pk.RectanglePacking(unloading=pk.RectanglePacking.UnloadingConstraint.None_, weight_tolerance=0.5)
    job.add_sheet(10, 10, count=5)
    job.add_defect(0, 0, 9, 1, 1)
    job.add_defect(0, 9, 9, 1, 1)
    job.add_part(5, 3, count=3, group=0)
    job.add_part(4, 9, group=0)
    job.check_weight(0)
    result = job.solve(**QUICK, tree_search_directions=[Direction.X, Direction.Y])
    assert len(result.sheets) == 1 and len(parts(result)) == 4, result
    rects = [((p.x, p.x + p.width), (p.y, p.y + p.height)) for p in parts(result)]
    assert all(0 <= x[0] and x[1] <= 10 and 0 <= y[0] and y[1] <= 10 for x, y in rects), rects
    assert all(_apart(u, v) for u, v in combinations(rects + [((0, 1), (9, 10)), ((9, 10), (9, 10))], 2)), rects

    job = pk.GuillotineCutting(stages=3, cut_type=pk.GuillotineCutting.CutType.NonExact,
                               first_cut=pk.GuillotineCutting.CutOrientation.Vertical)
    job.add_plate(10, 10, count=5, left_trim=1, left_trim_type=pk.GuillotineCutting.TrimType.Hard)
    job.add_defect(0, 8, 8, 1, 1)
    job.add_part(4, 3, count=4, key="a", stack=0)  # upstream refuses named and unnamed stacks mixed
    job.add_part(5, 9, count=3, key="b", stack=1)
    result = job.solve(**QUICK)
    assert sorted(p.key for p in parts(result, "plates")) == ["a"] * 4 + ["b"] * 3 and len(result.plates) >= 2
    for plate in result.plates:
        root = plate.cuts[0]
        assert (root.kind, root.depth, root.parent, root.width, root.height) == ("plate", 0, None, 10, 10)
        assert all(c.parent is not None for c in plate.cuts[1:]), "one root per plate, ids per plate"
        for k, c in enumerate(plate.cuts):
            for kid in (plate.cuts[i] for i in c.children):
                assert kid.parent == k and c.x <= kid.x and kid.x + kid.width <= c.x + c.width and c.y <= kid.y \
                    and kid.y + kid.height <= c.y + c.height, (c, kid)
        assert sorted(c.key for c in plate.cuts if c.kind == "part") == sorted(p.key for p in plate.parts)
        rects = [((p.x, p.x + p.width), (p.y, p.y + p.height)) for p in plate.parts]
        assert all(x[0] >= 1 for x, _ in rects), "a part in the hard left trim"
        assert all(_apart(u, v) for u, v in combinations(rects + [((8, 9), (8, 9))], 2)), rects

    job = pk.BoxStacking()
    job.add_truck(10, 10, 10, count=5)
    job.add_box(5, 5, 4, count=5, rotate=True)
    job.add_box(4, 9, 5, count=2, stack_group=1)
    result = job.solve(**QUICK)
    assert len(parts(result, "trucks", "boxes")) == 7, result
    for truck in result.trucks:
        floor = [((s.x, s.x + s.length), (s.y, s.y + s.width)) for s in truck.stacks]
        assert all(0 <= x[0] and x[1] <= 10 and 0 <= y[0] and y[1] <= 10 for x, y in floor), floor
        assert all(_apart(u, v) for u, v in combinations(floor, 2)), floor
        assert all(s.height <= 10 and [b.z for b in s.boxes] == sorted(b.z for b in s.boxes) for s in truck.stacks)
    print(f"   rectangle defects, guillotine trim and cut tree, {sum(len(t.stacks) for t in result.trucks)} stacks; "
          "enum arguments and options reach upstream")


# MARK: the wire


def test_instance_json():
    cw = Polygon([(0, 0, 5), (0, 10, 5), (10, 10, 5), (10, 0, 5)], [[(2, 2), (8, 2), (8, 8), (2, 8)]])
    job = pk.Nesting(pk.Objective.Knapsack, spacing=2.5, leftover=pk.Nesting.LeftoverMode.TopRight,
                     leftover_value=pk.LeftoverValueType.Depth)
    sheet = job.add_sheet(Polygon(box(0, 0, 100, 50).exterior, [[(40, 20), (60, 20), (60, 30)]]), edge_gap=1)
    job.add_part(cw, value=7, count=3, min_count=1, rotations=[0, 90], mirror=True)
    job.pin(sheet, box(0, 0, 5, 5), at=(1, 2))
    d = job._data
    assert d["objective"] == "knapsack"
    assert d["parameters"] == {"item_item_minimum_spacing": 2.5, "leftover_mode": "TopRight",
                               "leftover_value_type": "Depth"}
    item = d["item_types"][0]
    assert item["vertices"] == [{"x": 10, "y": 0}, {"x": 10, "y": 10}, {"x": 0, "y": 10}, {"x": 0, "y": 0}]
    assert item["holes"][0]["vertices"][1] == {"x": 8, "y": 2}, "every ring goes out counter-clockwise"
    assert (item["profit"], item["copies"], item["copies_min"]) == (7, 3, 1)
    assert [(r["start"], r["mirror"]) for r in item["allowed_rotations"]] == [(0, False), (90, False), (0, True),
                                                                               (90, True)]
    bin0 = d["bin_types"][0]
    assert "holes" not in bin0 and bin0["defects"][0]["item_defect_minimum_spacing"] == 1, "a bin hole is a defect"
    assert bin0["fixed_items"][0]["bl_corner"] == {"x": 1, "y": 2}
    with tempfile.TemporaryDirectory() as tmp:
        Path(tmp, "i.json").write_text(json.dumps(d))
        assert pk.Nesting.load(Path(tmp, "i.json"))._data == d, "load() of a written instance is the same instance"
    print("   instance JSON: CCW rings, no Z, bin holes as defects, rotations with mirror, pins, load round trip")


def test_every_option_and_enum():
    """Each job's Options and their reduction parameters carry exactly upstream's bound fields; each enum a job
    takes, as an argument or an option, has upstream's members under upstream's name (the child resolves it so);
    an option the old command line never reached changes the run."""
    counts = []
    for name, job in JOBS.items():
        module = importlib.import_module(f"packingsolver.{name}")
        up = module.OptimizeParameters()
        bound = {k for k in dir(up) if not k.startswith("_")} - {"new_solution_callback"}
        fields = {f.name for f in dataclasses.fields(job.Options)} - _NOT_SENT
        assert fields == bound, f"{name} option drift: {sorted(fields ^ bound)}"
        r_bound = {k for k in dir(up.reduction_parameters) if not k.startswith("_")}
        r_fields = {f.name for f in dataclasses.fields(type(job.Options().reduction_parameters))}
        assert r_fields == r_bound, f"{name} reduction drift: {sorted(r_fields ^ r_bound)}"
        counts.append(len(fields))

        def enums(t):
            return {t} if isinstance(t, type) and issubclass(t, enum.Enum) else \
                {e for a in typing.get_args(t) for e in enums(a)}
        mine = {v for v in vars(job).values() if isinstance(v, type) and issubclass(v, enum.Enum)}
        mine |= {pk.Objective} | {e for t in typing.get_type_hints(job.Options).values() for e in enums(t)}
        for e in mine:
            up_enum = getattr(module, e.__name__, None)
            assert up_enum and set(up_enum.__members__) == set(e.__members__), f"{name}.{e.__name__}"
    with raises(TypeError):
        pk.Nesting().solve(not_a_parameter=1)

    periodic = len(parts(busy_nesting().solve(time_limit=3)))
    other = len(parts(busy_nesting().solve(time_limit=3, periodic_packing_copies_threshold=10**6,
                                           optimization_mode=OptimizationMode.Anytime)))
    assert periodic != other, "periodic_packing_copies_threshold had no effect"
    job = pk.Nesting(pk.Objective.Knapsack)
    job.add_sheet(100, 100)
    job.add_part(box(0, 0, 10, 10), count=5)
    assert job.solve(time_limit=3, linear_programming_solver_name=LinearProgrammingSolver.Highs,
                     local_search_weighting_scheme=LocalSearchWeightingScheme.Additive)
    print(f"   options: {counts} fields as upstream binds them ({', '.join(JOBS)}); every enum a job takes; "
          f"periodic_packing_copies_threshold moves a run {periodic} -> {other} parts; a misspelt name raises")


def test_native_shapes():
    """Exact arcs on the wire, exact areas, a Shapely round trip, exact circles solved."""
    circle = pk.shapes.circle(10)
    assert circle.to_json() == {"type": "circle", "x": 0.0, "y": 0.0, "radius": 10.0}
    assert abs(circle.compute_area() - math.pi * 100) < 1e-9
    slot = pk.shapes.polygon([(0, 0), (20, 0), (20, 5, 1), (20, 10), (0, 10), (0, 5, 1)])  # a stadium: two half arcs
    assert slot.to_json()["type"] == "general" and abs(slot.compute_area() - (200 + math.pi * 25)) < 1e-9
    assert abs(pk.shapes.to_shapely(slot, 512).area - slot.compute_area()) < 0.1
    plate = pk.shapes.from_shapely(PLATE)
    assert len(plate.holes) == 4 and abs(plate.compute_area() - PLATE.area) < 1e-6

    job = pk.Nesting(pk.Objective.Knapsack, spacing=2)
    job.add_sheet(100, 40)
    job.add_part(circle, count=8)
    centers = [(p.x, p.y) for p in parts(job.solve(**QUICK))]  # a circle about its origin: the centre is (x, y)
    gap = min(math.dist(a, b) - 20 for a, b in combinations(centers, 2))
    assert len(centers) >= 3 and gap >= 2 - 1e-6, (len(centers), gap)
    print(f"   native shapes: circle JSON, exact arc areas, Shapely round trip; {len(centers)} exact circles, "
          f"closest gap {gap:.3f} (spacing 2)")


# MARK: what the solver does


def test_holes_spacing_and_pose():
    job = pk.Nesting(pk.Objective.Knapsack, spacing=2)
    job.add_sheet(150, 100)
    job.add_part(PLATE, min_count=1, key="plate")
    job.add_part(DISC, count=8, key="disc")
    found = parts(job.solve(**QUICK))
    shapes = [placed(PLATE if p.key == "plate" else DISC, p) for p in found]
    assert all(s.symmetric_difference(p.polygon).area < 1 for s, p in zip(shapes, found)), "pose != placed polygon"
    holes = [Polygon(r) for s in shapes for r in s.interiors]
    in_holes = sum(any(h.contains(s) for h in holes) for s in shapes if s.area < 1000)
    gap = min(s.distance(t) for s, t in combinations(shapes, 2))
    assert in_holes == 4 and gap >= 2.0 - 1e-6, (in_holes, gap)
    print(f"   holes: {in_holes} discs in the plate's holes, closest pair {gap:.2f} (spacing 2)")


def test_min_count_limits_pins_infeasible():
    def knapsack(min_count=None, capacity=None, pins=0):
        job = pk.Nesting(pk.Objective.Knapsack)
        job.add_sheet(100, 100)
        job.add_part(pk.shapes.rectangle(90, 90), value=1, min_count=min_count, key="big")
        small = job.add_part(pk.shapes.rectangle(20, 20), value=50, count=25, key="small")
        if capacity is not None:
            job.add_limit(0, capacity, {small: 1}, tolerance=0.5)  # upstream reads the key: a bad one throws
        for k in range(pins):  # identical pinned types: upstream's reduction would merge them and throw
            job.pin(0, pk.shapes.rectangle(20, 20), at=(k * 25, 80), key="pin")
        return parts(job.solve(time_limit=5, idle_limit=2))

    assert "big" not in [p.key for p in knapsack()] and [p.key for p in knapsack(min_count=1)].count("big") == 1
    assert [p.key for p in knapsack(capacity=3)].count("small") == 3, "a limit caps the copies"
    assert [p.key for p in knapsack(pins=3) if p.pinned] == ["pin"] * 3, "pins come back flagged"

    job = pk.Nesting()
    job.add_sheet(40, 20)
    job.add_part(box(0, 0, 10, 30), key="tall")
    result = job.solve(time_limit=2)
    assert not result and result.metrics.get("IsProvenInfeasible") and result.unplaced == ["tall"], result
    print("   min_count forces a part, a limit of 3 caps at 3, 3 pins flagged, infeasible reported")


def test_leftovers():
    """Upstream's reader takes every leftover shape and value type the jobs send, and the objective which refunds
    leftovers solves."""
    import packingsolver.box
    import packingsolver.irregular
    for job_cls, upstream, add, n in (
            (pk.Nesting, packingsolver.irregular, lambda j: (j.add_sheet(100, 100, count=2),
                                                             j.add_part(box(0, 0, 60, 40), count=3)), 3),
            (pk.BoxPacking, packingsolver.box, lambda j: (j.add_container(10, 10, 10, count=2),
                                                          j.add_box(5, 5, 5, count=9)), 9)):
        for mode, value_type in itertools.product(job_cls.LeftoverMode, pk.LeftoverValueType):
            job = job_cls(pk.Objective.VariableSizedBinPackingWithLeftovers, leftover=mode, leftover_value=value_type)
            add(job)
            builder = upstream.InstanceBuilder()
            builder.read(io.StringIO(json.dumps(job._data)))
            builder.build()  # an unknown name throws here
        result = job.solve(time_limit=10, optimization_mode=OptimizationMode.NotAnytime)
        s = result.metrics["Solution"]
        assert len(parts(result, *(("containers", "boxes") if n == 9 else ()))) == n, job_cls.__name__
        assert s["TotalLeftoverValue"] > 0 and s["NetCost"] < result.cost, (job_cls.__name__, s)
    # Upstream's own case: the long bar (cost 1) leaves 50 refunded 1/100 * 50^2/100 = 0.25, beating the short (cost 10).
    job = pk.BarCutting(pk.Objective.VariableSizedBinPackingWithLeftovers)
    job.add_bar(100, cost=1)
    job.add_bar(50, cost=10)
    job.add_piece(50)
    result = job.solve(optimization_mode=OptimizationMode.NotAnytimeSequential)
    net = result.metrics["Solution"]["NetCost"]
    assert [b.stock for b in result.bars] == [0] and result.cost == 1 and abs(net - 0.75) < 1e-9, net
    print(f"   leftovers: {len(pk.Nesting.LeftoverMode)} + {len(pk.BoxPacking.LeftoverMode)} shapes x "
          f"{len(pk.LeftoverValueType)} value types read, the refund objective solved, net cost below cost")


def test_stop_rules_and_calls():
    """The knapsack goal and cutoff ride the JSON; the calls it has no key for reach upstream's builder in the
    child."""
    for make in (lambda **kw: (j := pk.Nesting(pk.Objective.Knapsack, **kw), j.add_sheet(100, 100),
                               j.add_part(box(0, 0, 10, 10), count=200))[0],
                 lambda **kw: (j := pk.BoxPacking(pk.Objective.Knapsack, **kw), j.add_container(10, 10, 10),
                               j.add_box(5, 5, 5, count=20))[0],
                 lambda **kw: (j := pk.BarCutting(pk.Objective.Knapsack, **kw), j.add_bar(100),
                               j.add_piece(10, count=20))[0]):
        for cutoff in (10, 10**9):  # above every bound, nothing is worth finding
            job = make(stop_at_value=50, give_up_below_value=cutoff)
            assert (job._data["knapsack_goal"], job._data["knapsack_cutoff"]) == (50, cutoff)
            result = job.solve(**QUICK)
            assert result.value >= 50 if cutoff == 10 else not result, (type(job).__name__, cutoff)

    for dominating in (7, 0):  # no piece 7: upstream's builder refuses it, so the call reached it
        job = pk.BarCutting(weight_tolerance=0.5)
        job.add_bar(10, count=5)
        job.add_piece(4, count=2)
        then = job.add_piece(6, count=2)
        job.use_up_first(dominating, then=then)
        try:
            pieces = parts(job.solve(**QUICK), "bars", "pieces")
            assert dominating == 0 and len(pieces) == 4, pieces
        except RuntimeError as e:
            assert dominating == 7 and "dominating_item_type_id" in str(e), e
    job = pk.BoxPacking(pk.Objective.Knapsack, weight_tolerance=0.1)
    job.add_container(10, 10, 10)
    job.add_box(5, 5, 5, count=8)
    assert len(parts(job.solve(**QUICK), "containers", "boxes")) == 8
    print("   knapsack goal and cutoff sent; precedences and weight tolerance reach upstream")


def test_progress_and_cancel():
    job = pk.Nesting(pk.Objective.Knapsack)
    job.add_sheet(1000, 1000)
    for shape in (pk.shapes.rectangle(137, 89), pk.shapes.polygon([(0, 0), (113, 0), (0, 97)]), pk.shapes.circle(41)):
        job.add_part(shape, count=40)
    seen = []
    t0 = time.monotonic()
    result = job.solve(time_limit=20, idle_limit=1.5, on_progress=seen.append)
    elapsed = time.monotonic() - t0
    assert seen and isinstance(seen[-1], pk.Result) and len(parts(seen[-1])) == len(parts(result)) > 0
    assert seen[-1].value > 0, "a provisional result carries the solver's metrics"
    assert elapsed < 12, f"no early stop: {elapsed:.1f} of 20 s"

    cancel = threading.Event()
    threading.Timer(0.5, cancel.set).start()
    with raises(pk.Cancelled):
        busy_nesting().solve(time_limit=20, cancel=cancel)
    print(f"   on_progress: {len(seen)} results, stopped at {elapsed:.1f} of 20 s; cancel raises")


def test_pause():
    """A paused child stands still, the pause counts in no limit, and once resumed it goes on where it stopped."""
    pause, cancel = threading.Event(), threading.Event()
    certs = [f"layout {i}" for i in range(40)]
    threading.Timer(1, pause.set).start()
    threading.Timer(2.5, pause.clear).start()
    code, text, t, seen = _watch(lambda o: _writer(o, certs, 0.1), stall_timeout=1, time_limit=2, pause=pause)
    assert code == 0 and 3.2 < t < 7, f"2 s of work plus a 1.5 s pause took {t:.1f} s (stall_timeout 1 s meanwhile)"
    assert seen == certs[:len(seen)] and text == seen[-1], "no layout lost or repeated over the pause"

    job = pk.Nesting(pk.Objective.OpenDimensionX)
    job.add_sheet(3000, 300)
    for k in range(40):  # all different, so the local search keeps improving for many seconds
        job.add_part(pk.shapes.polygon([(0, 0), (60 + 7 * k, 0), (30 + 5 * k, 40 + 3 * k), (0, 25 + 2 * k)]),
                     rotations=[(0, 360)])
    layouts = []

    def on_progress(result):
        layouts.append((time.monotonic(), result.metrics["Solution"]["XMax"]))
        if len(layouts) == 1:  # pause, resume, then cancelled while frozen
            for delay, act in ((1, pause.set), (3, pause.clear), (5, pause.set), (5.5, cancel.set)):
                threading.Timer(delay, act).start()

    with mock.patch.object(child, "_set_frozen", wraps=child._set_frozen) as freeze, raises(pk.Cancelled):
        job.solve(time_limit=60, pause=pause, cancel=cancel, on_progress=on_progress,
                  use_local_search_direct_trigonometry=True)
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


# MARK: watchdog, on stand-in children (deterministic and fast)

_SLEEP = [sys.executable, "-c", "import time; time.sleep(30)"]


def _writer(out, certs, gap, items=None):
    """A child writing each certificate as the worker does (`<n>.sol`: the metrics line, then it), `gap` apart, then
    hanging: a stalling solve. `items[n]` is the n-th solution's item count (default n + 1)."""
    items = items or list(range(1, len(certs) + 1))
    return [sys.executable, "-c", f"import json,os,time\nout=r'{out}'\n"
            f"open(os.path.join(out,f'{{os.getpid()}}.pid'),'w').close()\n"
            f"for n,(c,k) in enumerate(zip({certs!r},{items!r}),1):\n"
            f"    open(os.path.join(out,f'{{n}}.tmp'),'w').write(json.dumps({{'Solution':{{'NumberOfItems':k}}}})+chr(10)+c)\n"
            f"    os.rename(os.path.join(out,f'{{n}}.tmp'),os.path.join(out,f'{{n}}.sol'))\n"
            f"    time.sleep({gap})\ntime.sleep(30)"]


def _watch(cmd_for, **p):
    seen = []
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp)
        t0 = time.monotonic()
        code, _, found = child.run(cmd_for(out), out, pk.Nesting.Options(**p), seen.append)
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

    with tempfile.TemporaryDirectory() as tmp:  # Windows: a scanner holding a fresh file made the read raise
        out, real, calls = Path(tmp), Path.read_text, []
        (out / "1.sol").write_text('{"Solution": {"NumberOfItems": 1}}\nheld')

        def held_once(self, *args, **kwargs):
            calls.append(self.name)
            if len(calls) == 1:
                raise PermissionError(13, "held open")
            return real(self, *args, **kwargs)
        Path.read_text = held_once
        try:
            latest = child.Latest(out)
            first, found = latest(), latest()
        finally:
            Path.read_text = real
        assert first is None and found and found[0] == "held", "a held file waits for the next poll, never raises"

    with mock.patch.object(worker.time, "sleep"), mock.patch.object(worker.os, "rename") as rename:
        rename.side_effect = [PermissionError(13, "held open"), PermissionError(13, "held open"), None]
        worker._rename("1.tmp", "1.sol")
        assert rename.call_count == 3, "a held temporary file is renamed once it is let go"
        rename.side_effect = PermissionError(13, "held open")
        with raises(PermissionError):
            worker._rename("1.tmp", "1.sol")
    print("   watchdog: first/stall stops, each new layout once, bound rewrites, the empty start, held files")


if __name__ == "__main__":
    for name, fn in list(globals().items()):
        if name.startswith("test_"):
            fn()
    print("All tests passed.")
