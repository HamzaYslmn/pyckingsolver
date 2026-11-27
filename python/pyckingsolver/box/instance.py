"""The box `InstanceBuilder` and its enums, named as in upstream's `packingsolver.box`."""

from __future__ import annotations

import enum
import math

from pyckingsolver.wrapper.instance import Builder, LeftoverValueType, lengths


class Rotation(str, enum.Enum):
    """Which item axis goes along the bin's x, y and z; `XYZ` is the identity."""
    XYZ = "XYZ"
    YXZ = "YXZ"
    ZYX = "ZYX"
    YZX = "YZX"
    XZY = "XZY"
    ZXY = "ZXY"


class LeftoverMode(str, enum.Enum):
    X = "X"
    Y = "Y"
    Z = "Z"
    XY = "XY"
    XZ = "XZ"
    YZ = "YZ"
    XYZ = "XYZ"
    XYCut = "XYCut"
    XZCut = "XZCut"
    YZCut = "YZCut"
    XYZCut = "XYZCut"
    Staircase = "Staircase"


class InstanceBuilder(Builder):
    """Upstream's box `InstanceBuilder`: ids are the order of the `add_*` calls; `build()` resets the builder.
    Lengths are integers (upstream's type); a bin type has one copy unless told otherwise."""

    def set_leftover_mode(self, leftover_mode: LeftoverMode) -> None:
        self._data["leftover_mode"] = LeftoverMode(leftover_mode).value

    def set_leftover_value_type(self, leftover_value_type: LeftoverValueType) -> None:
        self._data["leftover_value_type"] = LeftoverValueType(leftover_value_type).value

    def set_leftover_all_bins(self, leftover_all_bins: bool) -> None:
        self._data["leftover_all_bins"] = leftover_all_bins

    def set_static_stability(self, static_stability: bool) -> None:
        self._data["static_stability"] = static_stability

    def add_bin_type(self, x: int, y: int, z: int, *, cost: float | None = None,
                     maximum_weight: float | None = None, copies: int | None = None,
                     copies_min: int | None = None) -> int:
        """Add a bin type and return its id. `cost` defaults to the volume, `copies` -1 is infinite."""
        return self._add("bin_types", lengths(x=x, y=y, z=z), cost=cost, maximum_weight=maximum_weight,
                         copies=copies, copies_min=copies_min)

    def add_item_type(self, x: int, y: int, z: int, *, rotations: list[Rotation] | None = None,
                      weight: float | None = None, maximum_weight_above: float | None = None,
                      profit: float | None = None, copies: int | None = None, copies_min: int | None = None) -> int:
        """Add an item type and return its id. `rotations` is the full allowed list (default `[Rotation.XYZ]`);
        `weight` and `profit` default to the volume."""
        it = lengths(x=x, y=y, z=z)
        if rotations:
            it["rotations"] = [Rotation(r).value for r in rotations]
        return self._add("item_types", it, weight=weight, maximum_weight_above=maximum_weight_above, profit=profit,
                         copies=copies, copies_min=copies_min)

    def set_bin_types_infinite_x(self) -> None:
        """Bins as long along x as every item laid end to end on its longest side (upstream's rule)."""
        for b in self._data["bin_types"]:
            b["x"] = self._items_max_length_sum()

    def set_bin_types_infinite_y(self) -> None:
        for b in self._data["bin_types"]:
            b["y"] = self._items_max_length_sum()

    def _items_max_length_sum(self) -> int:
        return sum(it.get("copies", 1) * max(it["x"], it["y"], it["z"]) for it in self._data["item_types"])

    def set_item_types_infinite_copies(self) -> None:
        """As many copies of each item type as fit the largest bin by volume (upstream's rule)."""
        volume = max(b["x"] * b["y"] * b["z"] for b in self._data["bin_types"])
        for it in self._data["item_types"]:
            it["copies"] = math.ceil(volume / (it["x"] * it["y"] * it["z"]))

    def set_item_types_oriented(self) -> None:
        for it in self._data["item_types"]:
            it.pop("rotations", None)  # the default is XYZ only
