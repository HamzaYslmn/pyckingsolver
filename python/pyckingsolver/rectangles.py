"""`RectanglePacking` (rectangles on sheets, any layout) and `GuillotineCutting` (rectangles cut from plates by
edge-to-edge cuts, in stages)."""

from __future__ import annotations

import enum
import math
from dataclasses import dataclass
from typing import Any

from pyckingsolver._wrappers.options import RectangleGuillotineOptions, RectangleOptions
from pyckingsolver.job import COMMON, CsvDefects, Job, LeftoverValueType, Limits, Objective, Result, Sheet, \
    SheetResult, member, stock_count

_STRIPS = frozenset({Objective.OpenDimensionX, Objective.OpenDimensionY})  # no OpenDimensionXY upstream


@dataclass
class PlacedRectangle:
    """A rectangle where the solver put it: its corner at (`x`, `y`), `width` along x as placed, `rotated` when turned
    a quarter (None for a type read from a file)."""
    key: Any
    x: int
    y: int
    width: int
    height: int
    rotated: bool | None


def _rotated(job: Job, item_type_id: int, width: int, height: int) -> bool | None:
    """The certificate has no turn column: the placed size against the size given (None for a type read from a
    file)."""
    size = job._sizes[item_type_id]
    return None if size is None else [width, height] != size


class RectanglePacking(Limits, CsvDefects, Job):
    """Pack rectangles on sheets, each may turn a quarter::

        job = pk.RectanglePacking(pk.Objective.BinPacking)
        job.add_sheet(2440, 1220, count=None)
        job.add_part(600, 400, count=12, key="door")
        for sheet in job.solve(time_limit=10).sheets:
            for p in sheet.parts:
                print(p.key, p.x, p.y, p.width, p.height, p.rotated)

    `leftover` (a `RectanglePacking.LeftoverMode`), `leftover_value` and `leftover_on_every_sheet` as in
    `Nesting`. `unloading`: the order parts must leave a sheet in, by their `group` (a
    `RectanglePacking.UnloadingConstraint`). `weight_tolerance`: the slack on weight limits."""
    _problem = "rectangle"
    _calls_only = True
    objectives = COMMON | _STRIPS
    _result = SheetResult
    Options = RectangleOptions

    class LeftoverMode(str, enum.Enum):
        """The leftover's shape, for the `*WithLeftovers` objectives."""
        Area = "Area"
        """The L-shape beyond the parts' x_max by y_max (default)."""
        X = "X"
        """The strip right of the parts."""
        Y = "Y"
        """The strip above the parts."""
        AreaCut = "AreaCut"
        """As Area, cut into two rectangles."""
        Staircase = "Staircase"
        """The area beyond the parts' staircase."""

    class UnloadingConstraint(str, enum.Enum):
        """The order parts leave a sheet in, by their `group` (group 0 first)."""
        None_ = "None_"
        """No order (default)."""
        OnlyXMovements = "OnlyXMovements"
        """Parts slide out along x; no part behind a later group's."""
        OnlyYMovements = "OnlyYMovements"
        """Parts slide out along y; no part behind a later group's."""
        IncreasingX = "IncreasingX"
        """Groups in bands along x, group 0 at the far end."""
        IncreasingY = "IncreasingY"
        """Groups in bands along y, group 0 at the far end."""

    def __init__(self, objective: Objective = Objective.BinPacking, *, leftover: LeftoverMode | None = None,
                 leftover_value: LeftoverValueType | None = None, leftover_on_every_sheet: bool = False,
                 unloading: UnloadingConstraint | None = None, weight_tolerance: float | None = None):
        super().__init__(objective)
        self._leftover(RectanglePacking.LeftoverMode, leftover, leftover_value, leftover_on_every_sheet)
        if unloading is not None:
            self._set("unloading_constraint", member(RectanglePacking.UnloadingConstraint, unloading))
        if weight_tolerance is not None:
            self._set("weight_tolerance", weight_tolerance)

    def add_sheet(self, width: int, height: int, *, count: int | None = 1, min_count: int | None = None,
                  cost: float | None = None, max_weight: float | None = None, accepts: list[int] | None = None,
                  key: Any = None) -> int:
        """A sheet; `count=None` is unlimited, `cost` defaults to the area, `accepts`: the part `kind`s it takes.
        Returns its index."""
        return self._add_stock(self._add_bin(width, height, cost=cost, maximum_weight=max_weight,
                                             eligibility_ids=accepts, copies=stock_count(count),
                                             copies_min=min_count), key)

    def add_defect(self, sheet: int, x: int, y: int, width: int, height: int) -> None:
        """A rectangle of the sheet no part may cover."""
        self._call("add_defect", sheet, x, y, width, height)

    def add_part(self, width: int, height: int, *, count: int = 1, key: Any = None, keys: list | None = None,
                 rotate: bool = True, value: float | None = None, min_count: int | None = None,
                 weight: float | None = None, kind: int | None = None, group: int | None = None) -> int:
        """A part; `key` comes back on each placement, or `keys`, one per copy. `rotate=False` keeps it as given.
        `kind`: only sheets that `accept` it. Returns its index."""
        count = self._count(count, keys)
        return self._add_keys(self._add_item(width, height, oriented=not rotate, group_id=group, weight=weight,
                                             eligibility_id=kind, profit=value, copies=count, copies_min=min_count),
                              count, key, keys)

    def check_weight(self, group: int, check: bool = True) -> None:
        """Whether the weight limits apply to the parts of `group`."""
        self._call("set_group_weight_constraints", group, check)

    def _piece(self, rows: list, stock: Any, take) -> Sheet:  # ITEM: TYPE,ID,COPIES,BIN,X,Y,LX,LY,GROUP_ID
        parts = []
        for r in rows:
            if r[0] == "ITEM":
                t, w, h = int(r[1]), int(r[6]), int(r[7])
                parts.append(PlacedRectangle(take(t), int(r[4]), int(r[5]), w, h, _rotated(self, t, w, h)))
        return Sheet(stock, parts)


@dataclass
class Cut:
    """A node of a plate's cut tree: the plate itself, a piece cut further (`"intermediate"`), a `"part"` (with its
    `key`), `"waste"`, or the `"residual"` left over. `depth`: 0 the plate, 1 a first-stage cut, ...; `parent` and
    `children` index `Plate.cuts`."""
    kind: str
    depth: int
    parent: int | None
    children: list[int]
    x: int
    y: int
    width: int
    height: int
    key: Any = None


@dataclass
class Plate:
    """A plate used: its stock key, the parts cut from it and the whole cut tree."""
    stock: Any
    parts: list[PlacedRectangle]
    cuts: list[Cut]


class PlateResult(Result):
    """`GuillotineCutting.solve()`'s result."""
    @property
    def plates(self) -> list[Plate]:
        """The plates used, one per physical plate."""
        return self._used


_KINDS = {-1: "waste", -2: "intermediate", -3: "residual"}


class GuillotineCutting(Limits, CsvDefects, Job):
    """Cut rectangles from plates with edge-to-edge (guillotine) cuts, in stages::

        job = pk.GuillotineCutting(pk.Objective.BinPacking, stages=3, kerf=4)
        job.add_plate(6000, 3210, count=10, left_trim=10, left_trim_type=pk.GuillotineCutting.TrimType.Hard)
        job.add_part(1200, 800, count=20, key="shelf")
        for plate in job.solve(time_limit=10).plates:
            print([(p.key, p.x, p.y) for p in plate.parts], len(plate.cuts))

    `roadef2018`: the ROADEF 2018 challenge rules; `preset`: one of upstream's rule codes (`"3NHO"`, ...); both are
    applied before the rest. `stages`: how many cut stages (`math.inf` for no limit). `cut_type`: a
    `GuillotineCutting.CutType`; `first_cut`: a `GuillotineCutting.CutOrientation`. `kerf`: the cut's width.
    `min_waste`: the shortest waste strip allowed. The `*_cuts` limits bound the distance between and the number of
    first- and second-stage cuts. `waste_cost` and `cut_cost(...)` price `BinPackingCuttingCost`."""
    _problem = "rectangleguillotine"
    _calls_only = True
    objectives = COMMON | _STRIPS | {Objective.BinPackingCuttingCost}
    _result = PlateResult
    Options = RectangleGuillotineOptions

    class CutType(str, enum.Enum):
        """Which guillotine patterns are allowed."""
        Roadef2018 = "Roadef2018"
        """The ROADEF 2018 challenge rules."""
        NonExact = "NonExact"
        """A part may need one last trimming cut."""
        Exact = "Exact"
        """Parts come out exactly, with no trimming cut."""
        Homogenous = "Homogenous"
        """Each strip holds one part type."""

    class CutOrientation(str, enum.Enum):
        """The direction of the first-stage cuts."""
        Horizontal = "Horizontal"
        """First cuts run horizontally."""
        Vertical = "Vertical"
        """First cuts run vertically."""
        Any = "Any"
        """Either; the solver picks."""

    class TrimType(str, enum.Enum):
        """How an edge trim is cut."""
        Soft = "Soft"
        """The strip stays on; the minimum waste counts from the real edge."""
        Hard = "Hard"
        """The strip is cut off; the minimum waste counts from the new edge."""

    def __init__(self, objective: Objective = Objective.BinPacking, *, roadef2018: bool = False,
                 preset: str | None = None, stages: int | float | None = None, cut_type: CutType | None = None,
                 first_cut: CutOrientation | None = None, kerf: int | None = None, min_waste: int | None = None,
                 cut_through_defects: bool | None = None, min_distance_1_cuts: int | None = None,
                 max_distance_1_cuts: int | None = None, min_distance_2_cuts: int | None = None,
                 max_distance_2_cuts: int | None = None, max_number_1_cuts: int | None = None,
                 max_number_2_cuts: int | None = None, waste_cost: int | None = None,
                 leftover_value: LeftoverValueType | None = None):
        super().__init__(objective)
        if roadef2018:
            self._call("set_roadef2018")
        if preset is not None:
            self._call("set_predefined", preset)
        if stages == math.inf:
            self._call("set_number_of_stages_unlimited")
        elif stages is not None:
            self._set("number_of_stages", stages)
        if cut_type is not None:
            self._set("cut_type", member(GuillotineCutting.CutType, cut_type))
        if first_cut is not None:
            self._set("first_stage_orientation", member(GuillotineCutting.CutOrientation, first_cut))
        for name, value in (("cut_thickness", kerf), ("minimum_waste_length", min_waste),
                            ("cut_through_defects", cut_through_defects),
                            ("minimum_distance_1_cuts", min_distance_1_cuts),
                            ("maximum_distance_1_cuts", max_distance_1_cuts),
                            ("minimum_distance_2_cuts", min_distance_2_cuts),
                            ("maximum_distance_2_cuts", max_distance_2_cuts),
                            ("maximum_number_1_cuts", max_number_1_cuts), ("maximum_number_2_cuts", max_number_2_cuts),
                            ("waste_cost", waste_cost)):
            if value is not None:
                self._set(name, value)
        if leftover_value is not None:
            self._set("leftover_value_type", member(LeftoverValueType, leftover_value))

    def cut_cost(self, stage: int, *, fixed: int | None = None, per_length: int | None = None) -> None:
        """The cost of each cut of `stage` (`BinPackingCuttingCost`): `fixed` per cut, `per_length` per unit cut."""
        if fixed is not None:
            self._call("set_fixed_cutting_cost", stage, fixed)
        if per_length is not None:
            self._call("set_variable_cutting_cost", stage, per_length)

    def add_plate(self, width: int, height: int, *, count: int | None = 1, min_count: int | None = None,
                  cost: float | None = None, left_trim: int | None = None, right_trim: int | None = None,
                  bottom_trim: int | None = None, top_trim: int | None = None,
                  left_trim_type: TrimType | None = None, right_trim_type: TrimType | None = None,
                  bottom_trim_type: TrimType | None = None, top_trim_type: TrimType | None = None,
                  key: Any = None) -> int:
        """A plate; `count=None` is unlimited. The `*_trim`s: edge strips nothing is cut from, each `Soft` or `Hard`
        (a `GuillotineCutting.TrimType`). Returns its index."""
        trims = {k: member(GuillotineCutting.TrimType, v) if k.endswith("_type") else v
                 for k, v in (("left_trim", left_trim), ("right_trim", right_trim), ("bottom_trim", bottom_trim),
                              ("top_trim", top_trim), ("left_trim_type", left_trim_type),
                              ("right_trim_type", right_trim_type), ("bottom_trim_type", bottom_trim_type),
                              ("top_trim_type", top_trim_type)) if v is not None}
        return self._add_stock(self._add_bin(width, height, cost=cost, trims=trims or None,
                                             copies=stock_count(count), copies_min=min_count), key)

    def crop_plate(self, plate: int, width: int, height: int) -> None:
        """Shrink a plate to `width` by `height` (e.g. an offcut of it)."""
        self._call("crop_bin_type", plate, width, height)

    def add_defect(self, plate: int, x: int, y: int, width: int, height: int) -> None:
        """A rectangle of the plate no part may cover."""
        self._call("add_defect", plate, x, y, width, height)

    def add_part(self, width: int, height: int, *, count: int = 1, key: Any = None, keys: list | None = None,
                 rotate: bool = True, value: float | None = None, min_count: int | None = None,
                 stack: int | None = None) -> int:
        """A part; `key` comes back on each placement, or `keys`, one per copy. `rotate=False` keeps it as given.
        Parts of one `stack` are cut in the order added (give every part a stack, or none). Returns its index."""
        count = self._count(count, keys)
        return self._add_keys(self._add_item(width, height, oriented=not rotate,
                                             stack_id=-1 if stack is None else stack, profit=value,
                                             copies=count, copies_min=min_count), count, key, keys)

    def _bins(self, certificate: str | None) -> list[tuple[int, int, list]]:
        """`PLATE_ID,COPIES,NODE_ID,X,Y,WIDTH,HEIGHT,TYPE,CUT,PARENT`: a plate's root has no parent and its bin type
        as TYPE; a defect row has NODE_ID -1."""
        plates: list[tuple[int, int, list]] = []
        for r in (line.split(",") for line in (certificate or "").splitlines()[1:] if line):
            if r[2] == "-1":
                continue
            if not r[9]:
                plates.append((int(r[7]), int(r[1]), []))
            plates[-1][2].append(r)
        return plates

    def _piece(self, rows: list, stock: Any, take) -> Plate:
        cuts: list[Cut] = []
        parts = []
        for k, r in enumerate(rows):
            node_id, x, y, w, h, t, d = map(int, r[2:9])
            parent = int(r[9]) - (node_id - k) if r[9] else None  # node ids count across the plates, in a row
            kind = "plate" if parent is None else "part" if t >= 0 else _KINDS[t]
            cuts.append(Cut(kind, d, parent, [], x, y, w, h, take(t) if kind == "part" else None))
            if parent is not None:
                cuts[parent].children.append(k)
            if kind == "part":
                parts.append(PlacedRectangle(cuts[-1].key, x, y, w, h, _rotated(self, t, w, h)))
        return Plate(stock, parts, cuts)
