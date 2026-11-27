"""`Nesting`: parts of any shape (Shapely polygons, or `pyckingsolver.shapes` with exact arcs) on sheets."""

from __future__ import annotations

import enum
import json
from dataclasses import dataclass, field
from functools import cached_property
from numbers import Real
from typing import Any

from shapely.geometry import MultiPolygon, Polygon

from pyckingsolver._wrappers.options import IrregularOptions, IrregularReduction
from pyckingsolver.job import COMMON, Job, LeftoverValueType, Limits, Objective, Sheet, SheetResult, objective_of, \
    stock_count
from pyckingsolver.shapes import (AnyShape, Point, Shape, ShapeElement, ShapeElementOrientation, ShapeElementType,
                                  ShapeWithHoles, rectangle, shape_json, to_shapely)


@dataclass
class PlacedPart:
    """A part where the solver put it: flipped about the y axis if `mirrored`, turned `angle` degrees about its
    origin, then moved by (`x`, `y`). `pinned` for the parts `Nesting.pin` fixed."""
    key: Any
    x: float
    y: float
    angle: float
    mirrored: bool
    pinned: bool
    _shapes: list = field(repr=False)  # the certificate's placed shapes

    @cached_property
    def polygon(self) -> Polygon | MultiPolygon:
        """The part as it lies on the sheet, from the solver's exact shapes (arcs polylined)."""
        polys = [to_shapely(ShapeWithHoles(_ring(s["shape"]), [_ring(h) for h in s.get("holes", [])]))
                 for s in self._shapes]
        return polys[0] if len(polys) == 1 else MultiPolygon(polys)


def _ring(elements: list) -> Shape:
    """A certificate's ring: elements as `xs, ys, xe, ye, xc, yc`."""
    return Shape([ShapeElement(ShapeElementType(e["type"]), Point(e["xs"], e["ys"]), Point(e["xe"], e["ye"]),
                               Point(e.get("xc", 0.0), e.get("yc", 0.0)),
                               ShapeElementOrientation(e.get("orientation", "Anticlockwise"))) for e in elements])


def _outer_and_holes(shape: AnyShape) -> tuple[AnyShape, list[AnyShape]]:
    if isinstance(shape, Polygon):
        return Polygon(shape.exterior), [Polygon(r) for r in shape.interiors]
    return (shape.shape, shape.holes) if isinstance(shape, ShapeWithHoles) else (shape, [])


class Nesting(Limits, Job):
    """Nest parts of any shape on sheets::

        job = pk.Nesting(pk.Objective.BinPacking, spacing=5)
        job.add_sheet(3000, 1500, count=10)
        job.add_part(bracket, count=12, key="BR-7", rotations=[0, 90, 180, 270])
        for sheet in job.solve(time_limit=30).sheets:
            for p in sheet.parts:
                print(p.key, p.x, p.y, p.angle, p.polygon)

    `spacing`: the gap between parts. `aspect_ratio`: width / height for `OpenDimensionXY`. `leftover`: where the
    last sheet's leftover gathers for the `*WithLeftovers` objectives (a `Nesting.LeftoverMode`), worth
    `leftover_value` (a `pk.LeftoverValueType`), on every sheet if `leftover_on_every_sheet`. For `Knapsack`: stop
    once a solution is worth `stop_at_value`, and once the bound proves nothing reaches `give_up_below_value`."""
    _problem = "irregular"
    _section = "parameters"
    objectives = COMMON | {Objective.OpenDimensionX, Objective.OpenDimensionY, Objective.OpenDimensionXY}
    _result = SheetResult
    Options = IrregularOptions  # every tuning option `solve(**options)` takes

    class LeftoverMode(str, enum.Enum):
        """Where the parts gather, for the `*WithLeftovers` objectives; the leftover is the rest."""
        BottomLeft = "BottomLeft"
        """Parts gather bottom-left; the leftover is an L-shape."""
        BottomRight = "BottomRight"
        """Parts gather bottom-right; the leftover is an L-shape."""
        TopLeft = "TopLeft"
        """Parts gather top-left; the leftover is an L-shape."""
        TopRight = "TopRight"
        """Parts gather top-right; the leftover is an L-shape."""
        Left = "Left"
        """Parts gather on the left; the leftover is a strip on the right."""
        Right = "Right"
        """Parts gather on the right; the leftover is a strip on the left."""
        Bottom = "Bottom"
        """Parts gather on the bottom; the leftover is a strip on the top."""
        Top = "Top"
        """Parts gather on the top; the leftover is a strip on the bottom."""
        BottomLeftCut = "BottomLeftCut"
        """As BottomLeft, the L cut into two rectangles."""
        BottomRightCut = "BottomRightCut"
        """As BottomRight, the L cut into two rectangles."""
        TopLeftCut = "TopLeftCut"
        """As TopLeft, the L cut into two rectangles."""
        TopRightCut = "TopRightCut"
        """As TopRight, the L cut into two rectangles."""
        BottomLeftStaircase = "BottomLeftStaircase"
        """As BottomLeft, the leftover follows the parts' staircase."""
        BottomRightStaircase = "BottomRightStaircase"
        """As BottomRight, the leftover follows the parts' staircase."""
        TopLeftStaircase = "TopLeftStaircase"
        """As TopLeft, the leftover follows the parts' staircase."""
        TopRightStaircase = "TopRightStaircase"
        """As TopRight, the leftover follows the parts' staircase."""

    def __init__(self, objective: Objective = Objective.BinPacking, *, spacing: float = 0,
                 aspect_ratio: float | None = None, leftover: LeftoverMode | None = None,
                 leftover_value: LeftoverValueType | None = None, leftover_on_every_sheet: bool = False,
                 stop_at_value: float | None = None, give_up_below_value: float | None = None):
        super().__init__(objective)
        if spacing:
            self._set("item_item_minimum_spacing", spacing)
        if aspect_ratio is not None:
            self._set("open_dimension_xy_aspect_ratio", aspect_ratio)
        self._leftover(Nesting.LeftoverMode, leftover, leftover_value, leftover_on_every_sheet)
        self._stop_rules(stop_at_value, give_up_below_value)

    def add_sheet(self, width: float | AnyShape, height: float | None = None, *, count: int | None = 1,
                  min_count: int | None = None, cost: float | None = None, edge_gap: float | None = None,
                  key: Any = None) -> int:
        """A sheet: `add_sheet(3000, 1500)`, or any shape (`add_sheet(offcut)`; its holes become defects).
        `count=None` is unlimited; `cost` defaults to the area; `edge_gap`: the parts' distance from the edge.
        Returns the sheet's index."""
        outer, holes = _outer_and_holes(rectangle(width, height) if height is not None else width)
        sheet = self._add("bin_types", shape_json(outer), cost=cost, item_bin_minimum_spacing=edge_gap,
                          copies=stock_count(count), copies_min=min_count)
        for hole in holes:  # upstream reads a bin without holes
            self.add_defect(sheet, hole, gap=edge_gap or None)
        return self._add_stock(sheet, key)

    def add_defect(self, sheet: int, shape: AnyShape, *, gap: float | None = None) -> None:
        """An area of the sheet no part may cover, kept `gap` away from the parts."""
        defect = shape_json(shape)
        if gap is not None:
            defect["item_defect_minimum_spacing"] = gap
        self._data["bin_types"][sheet].setdefault("defects", []).append(defect)

    def add_part(self, shape: AnyShape | list[AnyShape], *, count: int = 1, key: Any = None, keys: list | None = None,
                 rotations: list[float | tuple[float, float]] = (0,), mirror: bool = False, value: float | None = None,
                 min_count: int | None = None) -> int:
        """A part (a list of shapes: one part of several pieces). `key` comes back on each placement, or `keys`, one
        per copy. `rotations`: angles in degrees, or `(start, end)` ranges for any angle between (`[(0, 360)]` turns
        freely); `mirror` also allows each flipped. `value` (for `Knapsack`) defaults to the area. Returns the
        part's index."""
        turns = [(a, a) if isinstance(a, Real) else tuple(a) for a in rotations]
        count = self._count(count, keys)
        part = _part_json(shape)
        part["allowed_rotations"] = [{"start": s, "end": e, "mirror": m}
                                     for m in ((False, True) if mirror else (False,)) for s, e in turns]
        return self._add_keys(self._add("item_types", part, profit=value, copies=count, copies_min=min_count),
                              count, key, keys)

    def pin(self, sheet: int, shape: AnyShape, at: tuple[float, float], *, angle: float = 0, mirror: bool = False,
            key: Any = None) -> None:
        """A part fixed before the search, its origin at `at`; it comes back `pinned`. Upstream takes pins only with
        `Knapsack` on a sheet of `count=1` (others throw inside upstream at 0.1.1391), and ignores a pin's position
        when it is the only part."""
        data = self._data
        if objective_of(data["objective"]) != Objective.Knapsack or data["bin_types"][sheet].get("copies", 1) != 1:
            raise ValueError("pin needs Objective.Knapsack and a sheet of count=1 (upstream's limit)")
        t = self._add("item_types", _part_json(shape))
        data["bin_types"][sheet].setdefault("fixed_items", []).append(  # upstream's instance JSON reads them
            {"item_type_id": t, "bl_corner": {"x": at[0], "y": at[1]}, "angle": angle, "mirror": mirror})
        self._pin(t, key)

    def _workarounds(self, options: dict[str, Any], chosen: bool) -> None:
        d = self._data
        if "reduction_parameters" not in options and any("fixed_items" in b for b in d["bin_types"]):
            options["reduction_parameters"] = IrregularReduction(reduce=False)
            # upstream's reduction drops the type mapping fixed items need, and the build throws
        if (not chosen and "objective" in d and objective_of(d["objective"]) == Objective.Knapsack
                and any(t.get("copies_min", 0) > 0 for t in d["item_types"])):
            options["use_tree_search"] = True  # auto-selection may pick maximal spaces, which ignores copies_min

    def _bins(self, certificate: str | None) -> list[tuple[int, int, list]]:
        return [(b["id"], b["copies"], b["items"]) for b in _solution(certificate)["bins"]]

    @staticmethod
    def _saved(certificate: str | None) -> str:
        return json.dumps(_solution(certificate))

    def _piece(self, rows: list, stock: Any, take) -> Sheet:
        return Sheet(stock, [PlacedPart(take(i["id"]), i["x"], i["y"], i["angle"], i["mirror"], "fixed_item_pos" in i,
                                        i["item_shapes"]) for i in rows])


def _solution(certificate: str | None) -> dict[str, Any]:
    """Upstream's solution JSON; an infeasible instance's certificate is `null`."""
    return (json.loads(certificate) if certificate else None) or {"bins": []}


def _part_json(shapes: AnyShape | MultiPolygon | list[AnyShape]) -> dict[str, Any]:
    """One shape, or several for one part."""
    parts = list(getattr(shapes, "geoms", shapes if isinstance(shapes, list) else [shapes]))
    return shape_json(parts[0]) if len(parts) == 1 else {"shapes": [shape_json(p) for p in parts]}
