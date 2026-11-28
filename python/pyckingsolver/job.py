"""What every job shares: the objectives, the wire to upstream, `solve()`, the result, and your keys handed back onto
the placements.

One vocabulary for all six jobs: 2D sizes are `width` (along x) and `height` (along y); 3D sizes are `length` (x),
`width` (y) and `height` (z); positions are `x`, `y`, `z`. Stock and things placed take `count`, `min_count`,
`cost` / `value` and `key`. A job's `add_*` methods return the index other methods take. Every choice is an enum
member, named as upstream names it (`pk.Objective.Knapsack`, `pk.Nesting.LeftoverMode.BottomLeft`), never a string.
"""

from __future__ import annotations

import enum
import itertools
import json
import math
from collections.abc import Callable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from pyckingsolver._wrappers.solve import Output, encode, solve


class Objective(str, enum.Enum):
    """What a solve optimizes (each job solves a subset: `Job.objectives`). Values are upstream's JSON tokens."""
    BinPacking = "bin-packing"
    """Place everything on the fewest bins."""
    BinPackingWithLeftovers = "bin-packing-with-leftovers"
    """Fewest bins, the last one's leftover kept in one piece."""
    OpenDimensionX = "open-dimension-x"
    """One bin, open along x: use the shortest length."""
    OpenDimensionY = "open-dimension-y"
    """One bin, open along y: use the shortest length."""
    OpenDimensionZ = "open-dimension-z"
    """One bin, open along z (boxes): use the lowest height."""
    OpenDimensionXY = "open-dimension-xy"
    """One bin, open along x and y: the smallest rectangle."""
    Knapsack = "knapsack"
    """Fill the bins you have with the most value; some items may stay out."""
    VariableSizedBinPacking = "variable-sized-bin-packing"
    """Place everything on the cheapest mix of bin sizes."""
    VariableSizedBinPackingWithLeftovers = "variable-sized-bin-packing-with-leftovers"
    """Cheapest mix of bin sizes, less a refund for each leftover."""
    SequentialOneDimensionalRectangleSubproblem = "sequential-onedimensional-rectangle-subproblem"
    """Upstream-internal (boxstacks' subproblem); no job takes it."""
    Feasibility = "feasibility"
    """Only check that everything fits."""
    BinPackingCuttingCost = "bin-packing-cutting-cost"
    """Guillotine: fewest plates, then the cheapest cuts."""


class OptimizationMode(str, enum.Enum):
    """How upstream runs its algorithms (the `optimization_mode` option)."""
    Anytime = "Anytime"
    """Keep improving until a limit; each better solution reported (default)."""
    NotAnytime = "NotAnytime"
    """One run of fixed effort, in parallel; one solution."""
    NotAnytimeDeterministic = "NotAnytimeDeterministic"
    """As NotAnytime, the same result every run."""
    NotAnytimeSequential = "NotAnytimeSequential"
    """As NotAnytime, on one thread."""
    Exact = "Exact"
    """Anytime, aimed at proving optimality (research)."""


class LeftoverValueType(str, enum.Enum):
    """How a leftover is valued, for the `*WithLeftovers` objectives."""
    SquaredArea = "SquaredArea"
    """Its area squared: one big leftover beats several small ones (default)."""
    Depth = "Depth"
    """Area times average depth: a compact leftover beats a thin one."""


class LinearProgrammingSolver(str, enum.Enum):
    """The LP solver upstream's column generation uses (the wheel ships HiGHS)."""
    CLP = "CLP"
    """COIN-OR CLP (not in the PyPI wheel)."""
    Highs = "Highs"
    """HiGHS, bundled (default)."""
    CPLEX = "CPLEX"
    """IBM CPLEX (not in the PyPI wheel)."""
    Xpress = "Xpress"
    """FICO Xpress (not in the PyPI wheel)."""
    Knitro = "Knitro"
    """Artelys Knitro (not in the PyPI wheel)."""


COMMON = frozenset({  # every job's; each adds the open sides upstream solves for it
    Objective.BinPacking, Objective.BinPackingWithLeftovers, Objective.VariableSizedBinPacking,
    Objective.VariableSizedBinPackingWithLeftovers, Objective.Knapsack, Objective.Feasibility})


def member(enum_cls: type[enum.Enum], value: Any) -> enum.Enum:
    """`value` if it is a member of `enum_cls`, else a TypeError naming the members."""
    if isinstance(value, enum_cls):
        return value
    raise TypeError(f"{value!r}: use a {enum_cls.__name__} member ({', '.join(m.name for m in enum_cls)})")


def stock_count(count: int | None) -> int:
    """`count=None` (unlimited) as upstream's -1."""
    return -1 if count is None else count


def objective_of(token: str) -> Objective:
    """An instance file's objective: ours write `"bin-packing"`, upstream's own writer `"BinPacking"`."""
    return Objective.__members__.get(token) or Objective(token)


def lengths(**values) -> dict[str, int]:
    """Box and bar lengths are integers upstream (`Length` is int64): its JSON reader would cut 5.5 to 5 silently, so
    a fractional length is refused. Scale to a finer unit instead."""
    for k, v in values.items():
        if v != int(v):
            raise ValueError(f"{k}={v}: lengths are integers (scale to a finer unit)")
    return {k: int(v) for k, v in values.items()}


def _absolute(path: str | Path) -> str:
    return str(Path(path).resolve())


def _csv_rows(path: str | Path) -> int:
    """The types an upstream CSV file holds: one per line after the header."""
    return sum(1 for line in Path(path).read_text(encoding="utf-8").splitlines()[1:] if line.strip())


@dataclass
class _Same:
    """Every placement of this type gets `key`, and none is unplaced: a pin, or a type read from a file."""
    key: Any


@dataclass
class Sheet:
    """A sheet used (`Nesting`, `RectanglePacking`): its stock key and the parts on it."""
    stock: Any
    parts: list


class Result:
    """What `solve()` found: the stock used (named by the job: `sheets`, `plates`, `bars`, `containers`, `trucks`),
    one entry per physical piece, the `unplaced` keys, and the numbers. False when nothing was found."""

    def __init__(self, output: Output, used: list, unplaced: list, certificate: str | None, saved: Callable[..., str]):
        self._used, self.unplaced, self._certificate, self._saved = used, unplaced, certificate, saved
        self.metrics: dict[str, Any] = output.metrics  # upstream's numbers: the bounds, every metric under "Solution"
        self.time: float = self.metrics.get("Time", 0.0)
        self.proven_optimal: bool = self.metrics.get("IsProvenOptimal", False)
        s = self.metrics.get("Solution", {})
        self.cost: float = s.get("BinCost", 0)
        self.value: float = s.get("ItemProfit", 0)
        self.waste_percentage: float = s.get("FullWastePercentage", 0)

    def __bool__(self) -> bool:
        return bool(self._used)

    def save(self, path: str | Path) -> None:
        """Upstream's certificate of the solution."""
        Path(path).write_text(self._saved(self._certificate), encoding="utf-8")

    def __repr__(self) -> str:
        return f"{type(self).__name__}({len(self._used)} used, {len(self.unplaced)} unplaced, cost {self.cost:g})"


class SheetResult(Result):
    """`Nesting.solve()` and `RectanglePacking.solve()`'s result."""
    @property
    def sheets(self) -> list[Sheet]:
        """The sheets used, one per physical sheet."""
        return self._used


class Job:
    """The base of the six jobs, and their wire to upstream's `packingsolver.<_problem>`. irregular, box and
    onedimensional send upstream's instance JSON (`_data`), plus under `builder_calls` the calls it has no key for, run
    after the read (upstream's reader skips that key). rectangle, rectangleguillotine and boxstacks (`_calls_only`)
    send every call, recorded under `builder_calls`. Subclasses give `_problem`, `Options`, `objectives` (the
    `Objective` members upstream solves for it), `_result`, and `_piece(rows, stock_key, take)` for one bin of the
    certificate as `_bins` reads it (upstream's CSV by default)."""
    _problem: str
    _calls_only = False
    _section: str | None = None  # the JSON object holding the `set_*` keys, when not the top level
    Options: Any
    objectives: frozenset[Objective]
    _result: type[Result]

    def __init__(self, objective: Objective):
        if member(Objective, objective) not in self.objectives:
            raise ValueError(f"{type(self).__name__} cannot solve {objective.name}: "
                             f"{', '.join(sorted(o.name for o in self.objectives))}")
        self._data: dict[str, Any] = {"builder_calls": []} if self._calls_only else {"bin_types": [], "item_types": []}
        if self._section:
            self._data[self._section] = {}
        self._sizes: list[list[int] | None] = []  # call wire: per item type its sizes, None when read from a file
        self._resources: list[int] = []  # call wire: per bin type its resource count
        self._set("objective", objective)
        self._keys: list[list | _Same] = []  # per upstream item type: the keys of its copies, in hand-out order
        self._stock: list = []  # per upstream bin type: its key

    @classmethod
    def load(cls, path: str | Path) -> Job:
        """A job from upstream's instance JSON, its own settings included; add more to it as usual."""
        job = cls()
        data = json.loads(Path(path).read_text(encoding="utf-8"))
        if job._calls_only:
            job._sizes += [None] * len(data.get("item_types", ()))
            job._resources += [len(b.get("resources", ())) for b in data.get("bin_types", ())]
            job._call("read", _absolute(path))
        else:
            job._data = data
            if job._section:
                data.setdefault(job._section, {})
        job._sync()
        return job

    def solve(self, time_limit: float = math.inf, *, idle_limit: float | None = None,
              first_solution_limit: float | None = None, on_progress: Callable[[Result], None] | None = None,
              cancel: Any = None, pause: Any = None, **options) -> Result:
        """Solve in a child process. `idle_limit`: stop that many seconds after the last improvement;
        `first_solution_limit`: give up if nothing is found by then; `on_progress(result)` on each better solution;
        `cancel` / `pause`: anything with `.is_set()` (a `threading.Event`), checked while solving, `cancel` raising
        `Cancelled`. `options`: any field of the job's `Options` (upstream's tuning, by its upstream name)."""
        if isinstance(options.get("reduction_parameters"), dict):
            reduction = type(self.Options().reduction_parameters)
            options["reduction_parameters"] = reduction(**options["reduction_parameters"])
        self._workarounds(options, chosen=any(k.startswith("use_") for k in options))
        p = self.Options(**{"time_limit": time_limit, "stall_timeout": idle_limit,
                            "first_solution_timeout": first_solution_limit, "cancel": cancel, "pause": pause,
                            "new_solution_callback": on_progress and (lambda out: on_progress(self._read(out))),
                            **options})
        instance = None if self._calls_only else self._data
        return self._read(solve(self._problem, instance, self._data.get("builder_calls", []), p))

    def _workarounds(self, options: dict[str, Any], chosen: bool) -> None:
        """Upstream traps steered around, read from the instance data (so files loaded are covered): `options` may
        gain a setting; `chosen`: an algorithm (`use_*`) was picked."""

    # MARK: the wire

    def _call(self, name: str, *args, **kwargs) -> None:
        """A call upstream's builder runs in the child; a None keyword keeps upstream's default."""
        kwargs = {k: v for k, v in kwargs.items() if v is not None}
        self._data.setdefault("builder_calls", []).append(encode([name, args, kwargs]))

    def _set(self, name: str, value: Any) -> None:
        """Upstream's `set_<name>(value)`: its JSON key, else a call."""
        if self._calls_only:
            self._call(f"set_{name}", value)
            return
        target = self._data[self._section] if self._section and name != "objective" else self._data
        target[name] = value.value if isinstance(value, enum.Enum) else value

    def _add(self, key: str, entry: dict[str, Any], **optional) -> int:
        """JSON wire: a bin or item type (`key`) → its id."""
        entry.update((k, v) for k, v in optional.items() if v is not None)
        self._data[key].append(entry)
        return len(self._data[key]) - 1

    def _add_bin(self, *args, **kwargs) -> int:
        """Call wire: a bin type → its id."""
        self._call("add_bin_type", *args, **kwargs)
        self._resources.append(0)
        return len(self._resources) - 1

    def _add_item(self, *sizes, **kwargs) -> int:
        """Call wire: an item type → its id."""
        self._call("add_item_type", *sizes, **kwargs)
        self._sizes.append(list(sizes))
        return len(self._sizes) - 1

    def _stop_rules(self, stop_at_value: float | None, give_up_below_value: float | None) -> None:
        """Knapsack (JSON wire): stop once a solution reaches `stop_at_value`; when nothing below
        `give_up_below_value` is of use, stop once the bound proves it out of reach."""
        if stop_at_value is not None:
            self._data["knapsack_goal"] = stop_at_value
        if give_up_below_value is not None:
            self._data["knapsack_cutoff"] = give_up_below_value

    def _leftover(self, mode_enum: type[enum.Enum], leftover, leftover_value, every: bool) -> None:
        if leftover is not None:
            self._set("leftover_mode", member(mode_enum, leftover))
        if leftover_value is not None:
            self._set("leftover_value_type", member(LeftoverValueType, leftover_value))
        if every:
            self._set("leftover_all_bins", True)

    # MARK: the result, keys handed out

    def _read(self, output: Output) -> Result:
        feeds = [itertools.repeat(k.key) if isinstance(k, _Same) else iter(k) for k in self._keys]

        def take(item_type_id: int) -> Any:
            return next(feeds[item_type_id], None) if item_type_id < len(feeds) else None

        used = [self._piece(rows, self._stock_key(bin_type_id), take)
                for bin_type_id, copies, rows in self._bins(output.certificate) for _ in range(copies)]
        unplaced = [k for keys, feed in zip(self._keys, feeds) if not isinstance(keys, _Same) for k in feed]
        return self._result(output, used, unplaced, output.certificate, self._saved)

    def _bins(self, certificate: str | None) -> list[tuple[int, int, list]]:
        """Upstream's CSV certificate (a header, then a `BIN` row and that bin's rows) → per bin: its type id, its
        copies, its rows."""
        bins: list[tuple[int, int, list]] = []
        for r in (line.split(",") for line in (certificate or "").splitlines()[1:] if line):
            if r[0] == "BIN":
                bins.append((int(r[1]), int(r[2]), []))
            else:
                bins[-1][2].append(r)
        return bins

    @staticmethod
    def _saved(certificate: str | None) -> str:
        """What `Result.save` writes."""
        return certificate or ""

    def _piece(self, rows: list, stock: Any, take: Callable[[int], Any]) -> Any:
        raise NotImplementedError

    def _stock_key(self, bin_type_id: int) -> Any:
        return self._stock[bin_type_id] if bin_type_id < len(self._stock) else bin_type_id

    def _add_stock(self, bin_type_id: int, key: Any) -> int:
        self._stock += list(range(len(self._stock), bin_type_id))  # stock read from files keeps its index
        self._stock.append(bin_type_id if key is None else key)
        return bin_type_id

    @staticmethod
    def _count(count: int, keys: list | None) -> int:
        if keys is not None and count not in (1, len(keys)):
            raise ValueError(f"count={count} but {len(keys)} keys: give one or the other")
        return count if keys is None else len(keys)

    def _add_keys(self, item_type_id: int, count: int, key: Any, keys: list | None) -> int:
        """`keys`: one per copy; else `count` copies of `key`, by default the index this returns."""
        self._sync(item_type_id)
        self._keys.append(list(keys) if keys is not None else [item_type_id if key is None else key] * count)
        return item_type_id

    def _sync(self, upto: int | None = None) -> None:
        """Types the job did not add itself (read from files) get no keys of their own; after a file read, `upto` is
        every type the wire knows."""
        if upto is None:
            upto = len(self._sizes) if self._calls_only else len(self._data["item_types"])
            bins = len(self._resources) if self._calls_only else len(self._data["bin_types"])
            self._stock += list(range(len(self._stock), bins))
        self._keys += [_Same(None)] * (upto - len(self._keys))

    def _pin(self, item_type_id: int, key: Any) -> None:
        self._sync(item_type_id)
        self._keys.append(_Same(key))


class Limits:
    """`add_limit`, for the jobs whose solver has resources."""

    def add_limit(self: Any, stock: int, capacity: float, use: dict[int, float | list[float]], *,
                  penalty: float | None = None, tolerance: float | None = None) -> None:
        """A capacity per copy of `stock` (e.g. machine minutes) and what each type uses of it: `use` maps the index an
        `add_*` returned to an amount per copy, or to a list of them, copy by copy (the last one repeats). With a
        `penalty` going over is allowed, at that cost per unit."""
        schedules = [(t, list(a) if isinstance(a, list) else [a]) for t, a in use.items()]
        if self._calls_only:
            self._call("add_bin_type_resource", stock, capacity, penalty is not None, penalty or 0.0)
            r = self._resources[stock]
            self._resources[stock] += 1
            if tolerance is not None:
                self._call("set_bin_type_resource_tolerance", stock, r, tolerance)
            for type_id, schedule in schedules:
                self._call("add_resource_consumption", stock, r, type_id, schedule)
            return
        resource = {"capacity": capacity, "penalize": penalty is not None, "penalty": penalty or 0.0,
                    "consumptions": [{"item_type_id": t, "consumption_schedule": s} for t, s in schedules]}
        if tolerance is not None:
            resource["tolerance"] = tolerance
        self._data["bin_types"][stock].setdefault("resources", []).append(resource)


class CsvInput:
    """`load_csv`, for the jobs upstream reads CSV files for."""

    @classmethod
    def load_csv(cls: Any, items: str | Path, bins: str | Path, parameters: str | Path | None = None) -> Job:
        """A job from upstream's CSV files (the files are read again when solving, so keep them until then)."""
        job = cls()
        if parameters is not None:
            job._call("read_parameters", _absolute(parameters))
        job._call("read_bin_types", _absolute(bins))
        job._call("read_item_types", _absolute(items))
        if job._calls_only:  # on the JSON wire the types read come after the JSON's, which keep their ids
            job._resources += [0] * _csv_rows(bins)
            job._sizes += [None] * _csv_rows(items)
        job._sync()
        return job


class CsvDefects(CsvInput):
    """`load_csv` with a defects file, for the jobs whose upstream builder reads one."""

    @classmethod
    def load_csv(cls: Any, items: str | Path, bins: str | Path, parameters: str | Path | None = None,
                 defects: str | Path | None = None) -> Job:
        """A job from upstream's CSV files (the files are read again when solving, so keep them until then)."""
        job = super().load_csv(items, bins, parameters)
        if defects is not None:
            job._call("read_defects", _absolute(defects))
        return job
