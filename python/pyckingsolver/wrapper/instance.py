"""What the three problem types share: the enums, `Instance` (upstream's instance JSON) and the builder base.

Each builder writes upstream's instance JSON directly: that JSON is what the solver reads, so it is the one
representation (no Python mirror of every field to keep in sync).
"""

from __future__ import annotations

import enum
import json
from pathlib import Path
from typing import Any


class Objective(str, enum.Enum):
    """Upstream's objectives (each problem type solves a subset); values are the instance JSON strings."""
    BinPacking = "bin-packing"
    BinPackingWithLeftovers = "bin-packing-with-leftovers"
    OpenDimensionX = "open-dimension-x"
    OpenDimensionY = "open-dimension-y"
    OpenDimensionZ = "open-dimension-z"
    OpenDimensionXY = "open-dimension-xy"
    Knapsack = "knapsack"
    VariableSizedBinPacking = "variable-sized-bin-packing"
    VariableSizedBinPackingWithLeftovers = "variable-sized-bin-packing-with-leftovers"
    Feasibility = "feasibility"


class OptimizationMode(str, enum.Enum):
    Anytime = "Anytime"
    NotAnytime = "NotAnytime"
    NotAnytimeDeterministic = "NotAnytimeDeterministic"
    NotAnytimeSequential = "NotAnytimeSequential"
    Exact = "Exact"


class LeftoverValueType(str, enum.Enum):
    SquaredArea = "SquaredArea"
    Depth = "Depth"


class LinearProgrammingSolver(str, enum.Enum):
    CLP = "CLP"
    Highs = "Highs"
    CPLEX = "CPLEX"
    Xpress = "Xpress"
    Knitro = "Knitro"


class Instance:
    """A built instance: upstream's instance JSON. Build it with an `InstanceBuilder`."""

    def __init__(self, data: dict[str, Any]):
        self.data = data

    def objective(self) -> Objective:
        return Objective(self.data["objective"])

    def number_of_bin_types(self) -> int:
        return len(self.data["bin_types"])

    def number_of_item_types(self) -> int:
        return len(self.data["item_types"])

    def to_json(self) -> dict[str, Any]:
        return self.data

    def write(self, instance_path: str | Path) -> None:
        Path(instance_path).write_text(json.dumps(self.data), encoding="utf-8")

    def __repr__(self) -> str:
        return f"Instance({self.data.get('objective')}, {self.number_of_bin_types()} bin types, " \
               f"{self.number_of_item_types()} item types)"


class Builder:
    """The `InstanceBuilder` methods every problem type has: ids are the order of the `add_*` calls, `build()` resets
    the builder."""

    def __init__(self):
        self._data: dict[str, Any] = {"bin_types": [], "item_types": []}

    def read(self, instance_path: str | Path) -> None:
        """Read an instance from upstream's JSON format."""
        self._data = json.loads(Path(instance_path).read_text(encoding="utf-8"))

    def set_objective(self, objective: Objective) -> None:
        self._data["objective"] = Objective(objective).value

    def add_bin_type_resource(self, bin_type_id: int, capacity: float, penalize: bool = False,
                              penalty: float = 0.0) -> int:
        """Add a resource to a bin type and return its id within that bin type."""
        resources = self._data["bin_types"][bin_type_id].setdefault("resources", [])
        resources.append({"capacity": capacity, "penalize": penalize, "penalty": penalty, "consumptions": []})
        return len(resources) - 1

    def set_bin_type_resource_tolerance(self, bin_type_id: int, resource_id: int, tolerance: float) -> None:
        """Absolute tolerance of the consumption comparisons; unset, upstream derives it from the capacity."""
        self._data["bin_types"][bin_type_id]["resources"][resource_id]["tolerance"] = tolerance

    def add_resource_consumption(self, bin_type_id: int, resource_id: int, item_type_id: int,
                                 schedule: list[float]) -> None:
        """Per-copy consumption of an item type; a copy past the end repeats the last entry."""
        self._data["bin_types"][bin_type_id]["resources"][resource_id]["consumptions"].append(
            {"item_type_id": item_type_id, "consumption_schedule": list(schedule)})

    def set_bin_types_infinite_copies(self) -> None:
        for b in self._data["bin_types"]:
            b["copies"] = -1

    def set_bin_types_unweighted(self) -> None:
        for b in self._data["bin_types"]:
            b.pop("cost", None)  # the default cost is the bin's size

    def set_item_types_unweighted(self) -> None:
        for it in self._data["item_types"]:
            it.pop("profit", None)  # the default profit is the item's size

    def build(self) -> Instance:
        """Build the instance; the builder is reset afterwards."""
        instance = Instance(self._data)
        self.__init__()
        return instance

    def _add(self, key: str, entry: dict[str, Any], **optional) -> int:
        entry.update((k, v) for k, v in optional.items() if v is not None)
        self._data[key].append(entry)
        return len(self._data[key]) - 1


def lengths(**values) -> dict[str, int]:
    """Box and onedimensional lengths are integers upstream (`Length` is int64): its JSON reader would cut 5.5 to 5
    silently, so a fractional length is refused. Scale to a finer unit instead."""
    for k, v in values.items():
        if v != int(v):
            raise ValueError(f"{k}={v}: lengths are integers (scale to a finer unit)")
    return {k: int(v) for k, v in values.items()}
