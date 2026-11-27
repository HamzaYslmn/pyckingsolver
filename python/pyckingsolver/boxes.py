"""`BoxPacking` (boxes in containers) and `BoxStacking` (boxes in stacks on a floor, e.g. a truck)."""

from __future__ import annotations

import enum
from dataclasses import dataclass
from typing import Any

from pyckingsolver._wrappers.options import BoxOptions, BoxStacksOptions
from pyckingsolver.job import COMMON, CsvDefects, CsvInput, Job, LeftoverValueType, Limits, Objective, Result, lengths, \
    member, stock_count
from pyckingsolver.rectangles import RectanglePacking


class Rotation(str, enum.Enum):
    """Which item axis goes along the bin's x, y and z; `XYZ` is the identity."""
    XYZ = "XYZ"
    """As given: x=length, y=width, z=height."""
    YXZ = "YXZ"
    """Placed x=width, y=length, z=height (a quarter turn, upright)."""
    ZYX = "ZYX"
    """Placed x=height, y=width, z=length."""
    YZX = "YZX"
    """Placed x=width, y=height, z=length."""
    XZY = "XZY"
    """Placed x=length, y=height, z=width."""
    ZXY = "ZXY"
    """Placed x=height, y=length, z=width."""


_UPRIGHT = [Rotation.XYZ, Rotation.YXZ]  # turned about the vertical only


@dataclass
class PlacedBox:
    """A box where the solver put it: its corner at (`x`, `y`, `z`), its size along x, y, z as placed (`length`,
    `width`, `height`), and `rotation` (which of its sides lies along x, y, z: `Rotation.XYZ` as given)."""
    key: Any
    x: int
    y: int
    z: int
    length: int
    width: int
    height: int
    rotation: Rotation


@dataclass
class Container:
    """A container used: its stock key and the boxes in it."""
    stock: Any
    boxes: list[PlacedBox]


class ContainerResult(Result):
    """`BoxPacking.solve()`'s result."""
    @property
    def containers(self) -> list[Container]:
        """The containers used, one per physical container."""
        return self._used


class BoxPacking(Limits, CsvInput, Job):
    """Pack boxes in containers::

        job = pk.BoxPacking(pk.Objective.BinPacking)
        job.add_container(1200, 800, 1000, count=None)
        job.add_box(400, 300, 250, count=20, key="carton", rotations=pk.BoxPacking.UPRIGHT)
        for c in job.solve(time_limit=30).containers:
            print([(b.key, b.x, b.y, b.z) for b in c.boxes])

    `stable`: every box fully supported from below. `leftover` (a `BoxPacking.LeftoverMode`), `leftover_value`,
    `leftover_on_every_container`, `stop_at_value`, `give_up_below_value`: as in `Nesting`. `weight_tolerance`: the
    slack on weight limits."""
    _problem = "box"
    objectives = COMMON | {Objective.OpenDimensionX, Objective.OpenDimensionY, Objective.OpenDimensionZ}
    _result = ContainerResult
    Options = BoxOptions
    Rotation = Rotation
    UPRIGHT = _UPRIGHT  # turned about the vertical only; list(Rotation) for all six ways

    class LeftoverMode(str, enum.Enum):
        """The leftover's shape, for the `*WithLeftovers` objectives: the bin minus the used box."""
        X = "X"
        """The used box stops at the boxes along x."""
        Y = "Y"
        """The used box stops at the boxes along y."""
        Z = "Z"
        """The used box stops at the boxes along z."""
        XY = "XY"
        """The used box stops at the boxes along x and y."""
        XZ = "XZ"
        """The used box stops at the boxes along x and z."""
        YZ = "YZ"
        """The used box stops at the boxes along y and z."""
        XYZ = "XYZ"
        """The used box stops at the boxes along x and y and z."""
        XYCut = "XYCut"
        """As XY, the leftover cut into boxes."""
        XZCut = "XZCut"
        """As XZ, the leftover cut into boxes."""
        YZCut = "YZCut"
        """As YZ, the leftover cut into boxes."""
        XYZCut = "XYZCut"
        """As XYZ, the leftover cut into boxes."""
        Staircase = "Staircase"
        """The leftover follows the boxes' staircase."""

    def __init__(self, objective: Objective = Objective.BinPacking, *, stable: bool = False,
                 weight_tolerance: float | None = None, leftover: LeftoverMode | None = None,
                 leftover_value: LeftoverValueType | None = None, leftover_on_every_container: bool = False,
                 stop_at_value: float | None = None, give_up_below_value: float | None = None):
        super().__init__(objective)
        if stable:
            self._set("static_stability", True)
        if weight_tolerance is not None:
            self._call("set_weight_tolerance", weight_tolerance)  # no JSON key
        self._leftover(BoxPacking.LeftoverMode, leftover, leftover_value, leftover_on_every_container)
        self._stop_rules(stop_at_value, give_up_below_value)

    def add_container(self, length: int, width: int, height: int, *, count: int | None = 1,
                      min_count: int | None = None, cost: float | None = None, max_weight: float | None = None,
                      key: Any = None) -> int:
        """A container; `count=None` is unlimited, `cost` defaults to the volume. Returns its index."""
        return self._add_stock(self._add("bin_types", lengths(x=length, y=width, z=height), cost=cost,
                                         maximum_weight=max_weight, copies=stock_count(count), copies_min=min_count),
                               key)

    def add_box(self, length: int, width: int, height: int, *, count: int = 1, key: Any = None,
                keys: list | None = None, rotations: list[Rotation] | None = None, value: float | None = None,
                min_count: int | None = None, weight: float | None = None,
                max_weight_above: float | None = None) -> int:
        """A box; `key` comes back on each placement, or `keys`, one per copy. `rotations`: the `BoxPacking.Rotation`
        members allowed (which of its sides lies along x, y, z); `None` keeps it as given, `BoxPacking.UPRIGHT` also
        turns it about the vertical. `max_weight_above`: what may rest on it. Returns its index."""
        count = self._count(count, keys)
        box = lengths(x=length, y=width, z=height)
        if rotations:
            box["rotations"] = [member(Rotation, r).value for r in rotations]
        return self._add_keys(self._add("item_types", box, weight=weight, maximum_weight_above=max_weight_above,
                                        profit=value, copies=count, copies_min=min_count), count, key, keys)

    def _piece(self, rows: list, stock: Any, take) -> Container:  # ITEM: TYPE,ID,COPIES,BIN,X,Y,Z,LX,LY,LZ,ROTATION
        return Container(stock, [PlacedBox(take(int(r[1])), *map(int, r[4:10]), Rotation(r[10]))
                                 for r in rows if r[0] == "ITEM"])


@dataclass
class Stack:
    """A stack on the floor: its footprint from (`x`, `y`), `length` by `width`, `height` tall, its boxes bottom
    up."""
    x: int
    y: int
    length: int
    width: int
    height: int
    boxes: list[PlacedBox]


@dataclass
class Truck:
    """A truck (or any floor) used: its stock key and its stacks."""
    stock: Any
    stacks: list[Stack]

    @property
    def boxes(self) -> list[PlacedBox]:
        """Every box on the truck, stack by stack."""
        return [b for s in self.stacks for b in s.boxes]


class TruckResult(Result):
    """`BoxStacking.solve()`'s result."""
    @property
    def trucks(self) -> list[Truck]:
        """The trucks used, one per physical truck."""
        return self._used


class BoxStacking(CsvDefects, Job):
    """Load boxes in stacks on a floor (a truck, a container floor)::

        job = pk.BoxStacking(pk.Objective.BinPacking)
        job.add_truck(13600, 2450, 2700, count=3)
        job.add_box(1200, 800, 1000, count=30, key="pallet", stack_group=0, max_stack=2)
        for truck in job.solve(time_limit=30).trucks:
            print([(s.x, s.y, [b.key for b in s.boxes]) for s in truck.stacks])

    `unloading`: the order boxes must leave by their `group` (a `BoxStacking.UnloadingConstraint`). `leftover` (a
    `BoxStacking.LeftoverMode`), `leftover_value`, `leftover_on_every_truck`, `weight_tolerance` as in
    `BoxPacking`."""
    _problem = "boxstacks"
    _calls_only = True
    objectives = COMMON | {Objective.OpenDimensionX, Objective.OpenDimensionY}  # no OpenDimensionZ upstream
    _result = TruckResult
    Options = BoxStacksOptions
    UnloadingConstraint = RectanglePacking.UnloadingConstraint  # upstream shares it

    class LeftoverMode(str, enum.Enum):
        """The leftover's shape, for the `*WithLeftovers` objectives (always the full height)."""
        X = "X"
        """The used floor stops at the stacks along x."""
        Y = "Y"
        """The used floor stops at the stacks along y."""
        XY = "XY"
        """The used floor stops at the stacks along x and y."""
        XYCut = "XYCut"
        """As XY, the leftover cut into two boxes."""
        Staircase = "Staircase"
        """The leftover follows the stacks' staircase."""

    def __init__(self, objective: Objective = Objective.BinPacking, *,
                 unloading: UnloadingConstraint | None = None, weight_tolerance: float | None = None,
                 leftover: LeftoverMode | None = None, leftover_value: LeftoverValueType | None = None,
                 leftover_on_every_truck: bool = False):
        super().__init__(objective)
        if unloading is not None:
            self._set("unloading_constraint", member(BoxStacking.UnloadingConstraint, unloading))
        if weight_tolerance is not None:
            self._set("weight_tolerance", weight_tolerance)
        self._leftover(BoxStacking.LeftoverMode, leftover, leftover_value, leftover_on_every_truck)

    def add_truck(self, length: int, width: int, height: int, *, count: int | None = 1, min_count: int | None = None,
                  cost: float | None = None, max_weight: float | None = None, max_stack_density: float | None = None,
                  axles: dict[str, float] | None = None, key: Any = None) -> int:
        """A truck; `count=None` is unlimited. `axles`: semi-trailer axle weight limits, upstream's keys
        (`tractor_weight`, `rear_axle_maximum_weight`, `middle_axle_maximum_weight`, ...). Returns its index."""
        return self._add_stock(self._add_bin(length, width, height, cost=cost, maximum_weight=max_weight,
                                             maximum_stack_density=max_stack_density,
                                             semi_trailer_truck_parameters=axles, copies=stock_count(count),
                                             copies_min=min_count), key)

    def add_defect(self, truck: int, x: int, y: int, length: int, width: int) -> None:
        """A floor rectangle no stack may stand on."""
        self._call("add_defect", truck, x, y, length, width)

    def add_box(self, length: int, width: int, height: int, *, count: int = 1, key: Any = None,
                keys: list | None = None, rotate: bool = False, value: float | None = None,
                min_count: int | None = None, weight: float | None = None, stack_group: int | None = None,
                nesting_height: int | None = None, max_stack: int | None = None,
                max_weight_above: float | None = None, group: int | None = None) -> int:
        """A box, always upright; `rotate` also allows a quarter turn about the vertical. `key` / `keys` as in
        `BoxPacking.add_box`. Only boxes of one `stack_group` stack together, and they need the same footprint
        (different footprints: different groups). `nesting_height`: how far the next box sinks into it; `max_stack`:
        at most this many in its stack. Returns its index."""
        count = self._count(count, keys)
        return self._add_keys(self._add_item(length, width, height, rotations=_UPRIGHT if rotate else None,
                                             group_id=group, weight=weight, stackability_id=stack_group,
                                             nesting_height=nesting_height, maximum_stackability=max_stack,
                                             maximum_weight_above=max_weight_above, profit=value,
                                             copies=count, copies_min=min_count), count, key, keys)

    def check_weight(self, group: int, check: bool = True) -> None:
        """Whether the weight limits apply to the boxes of `group`."""
        self._call("set_group_weight_constraints", group, check)

    def _piece(self, rows: list, stock: Any, take) -> Truck:
        """A `STACK` row (`TYPE,ID,COPIES,BIN,STACK,X,Y,Z,LX,LY,LZ,GROUP_ID,ROTATION`), then its `ITEM` rows."""
        stacks: list[Stack] = []
        for r in rows:
            if r[0] == "STACK":
                x, y, z, lx, ly, lz = map(int, r[5:11])
                stacks.append(Stack(x, y, lx, ly, z + lz, []))
            elif r[0] == "ITEM":
                s = stacks[-1]
                s.boxes.append(PlacedBox(take(int(r[1])), s.x, s.y, int(r[7]), *map(int, r[8:11]), Rotation(r[12])))
        return Truck(stock, stacks)
