"""The irregular `InstanceBuilder` and its enums, named as in upstream's `packingsolver.irregular`."""

from __future__ import annotations

import enum
from pathlib import Path
from typing import Any

from shapely.geometry import MultiPolygon, Polygon

from pyckingsolver.wrapper.instance import Builder, LeftoverValueType
from pyckingsolver.irregular.shape import Shape, ShapeWithHoles
from pyckingsolver.irregular.shapely_adapter import polygon_json

AnyShape = Shape | ShapeWithHoles | Polygon  # a native shape (exact arcs) or a Shapely polygon


def _json(shape: AnyShape) -> dict[str, Any]:
    return polygon_json(shape) if isinstance(shape, Polygon) else shape.to_json()


def _outer_and_holes(shape: AnyShape) -> tuple[AnyShape, list[AnyShape]]:
    if isinstance(shape, Polygon):
        return Polygon(shape.exterior), [Polygon(r) for r in shape.interiors]
    return (shape.shape, shape.holes) if isinstance(shape, ShapeWithHoles) else (shape, [])


class LeftoverMode(str, enum.Enum):
    BottomLeft = "BottomLeft"
    BottomRight = "BottomRight"
    TopLeft = "TopLeft"
    TopRight = "TopRight"
    Left = "Left"
    Right = "Right"
    Bottom = "Bottom"
    Top = "Top"
    BottomLeftCut = "BottomLeftCut"
    BottomRightCut = "BottomRightCut"
    TopLeftCut = "TopLeftCut"
    TopRightCut = "TopRightCut"
    BottomLeftStaircase = "BottomLeftStaircase"
    BottomRightStaircase = "BottomRightStaircase"
    TopLeftStaircase = "TopLeftStaircase"
    TopRightStaircase = "TopRightStaircase"


class LocalSearchWeightingScheme(str, enum.Enum):
    Multiplicative = "multiplicative"
    Additive = "additive"


class InstanceBuilder(Builder):
    """Upstream's irregular `InstanceBuilder`: ids are the order of the `add_*` calls; `build()` resets the
    builder."""

    def __init__(self):
        super().__init__()
        self._data["parameters"] = {}

    def read(self, instance_path: str | Path) -> None:
        super().read(instance_path)
        self._data.setdefault("parameters", {})

    def set_item_item_minimum_spacing(self, item_item_minimum_spacing: float) -> None:
        self._data["parameters"]["item_item_minimum_spacing"] = item_item_minimum_spacing

    def set_open_dimension_xy_aspect_ratio(self, open_dimension_xy_aspect_ratio: float) -> None:
        self._data["parameters"]["open_dimension_xy_aspect_ratio"] = open_dimension_xy_aspect_ratio

    def set_leftover_mode(self, leftover_mode: LeftoverMode) -> None:
        self._data["parameters"]["leftover_mode"] = LeftoverMode(leftover_mode).value

    def set_leftover_value_type(self, leftover_value_type: LeftoverValueType) -> None:
        self._data["parameters"]["leftover_value_type"] = LeftoverValueType(leftover_value_type).value

    def set_leftover_all_bins(self, leftover_all_bins: bool) -> None:
        self._data["parameters"]["leftover_all_bins"] = leftover_all_bins

    def add_bin_type(self, shape: AnyShape, *, cost: float | None = None, item_bin_minimum_spacing: float | None = None,
                     copies: int | None = None, copies_min: int | None = None) -> int:
        """Add a bin type and return its id. `cost` defaults to the area, `copies` -1 is infinite. Upstream reads a
        bin without holes, so each hole of `shape` becomes a defect."""
        outer, holes = _outer_and_holes(shape)
        bin_type_id = self._add("bin_types", _json(outer), cost=cost, item_bin_minimum_spacing=item_bin_minimum_spacing,
                                copies=copies, copies_min=copies_min)
        for hole in holes:
            defect_id = self.add_defect(bin_type_id, -1, hole)
            if item_bin_minimum_spacing:
                self.set_item_defect_minimum_spacing(bin_type_id, defect_id, item_bin_minimum_spacing)
        return bin_type_id

    def add_defect(self, bin_type_id: int, type: int, shape: AnyShape) -> int:
        d = _json(shape)
        if type != -1:
            d["defect_type"] = type
        defects = self._data["bin_types"][bin_type_id].setdefault("defects", [])
        defects.append(d)
        return len(defects) - 1

    def set_item_defect_minimum_spacing(self, bin_type_id: int, defect_id: int,
                                        item_defect_minimum_spacing: float) -> None:
        self._data["bin_types"][bin_type_id]["defects"][defect_id]["item_defect_minimum_spacing"] = \
            item_defect_minimum_spacing

    def add_fixed_item(self, bin_type_id: int, item_type_id: int, bl_corner: tuple[float, float],
                       angle: float = 0.0, mirror: bool = False) -> None:
        """A placement fixed before the search, in every bin of the type (upstream's C++ builder method; its
        instance JSON reads it, its Python bindings lack it)."""
        self._data["bin_types"][bin_type_id].setdefault("fixed_items", []).append(
            {"item_type_id": item_type_id, "bl_corner": {"x": bl_corner[0], "y": bl_corner[1]},
             "angle": angle, "mirror": mirror})

    def add_item_type(self, shapes: AnyShape | MultiPolygon | list[AnyShape], *,
                      allowed_rotations: list[tuple[float, float, bool]] | None = None, profit: float | None = None,
                      copies: int | None = None, copies_min: int | None = None) -> int:
        """Add an item type and return its id. `shapes`: one shape, or several for one item. `allowed_rotations`:
        `(start_angle, end_angle, mirror)` ranges, replacing the default `[(0, 0, False)]`. `profit` defaults to the
        area, `copies` -1 is infinite, `copies_min` defaults from the objective."""
        parts = list(getattr(shapes, "geoms", shapes if isinstance(shapes, list) else [shapes]))
        it = _json(parts[0]) if len(parts) == 1 else {"shapes": [_json(p) for p in parts]}
        if allowed_rotations is not None:
            it["allowed_rotations"] = [{"start": s, "end": e, "mirror": m} for s, e, m in allowed_rotations]
        return self._add("item_types", it, profit=profit, copies=copies, copies_min=copies_min)

    def set_item_types_continuous_rotations(self) -> None:
        for it in self._data["item_types"]:
            it["allowed_rotations"] = [{"start": 0, "end": 360, "mirror": False}]
