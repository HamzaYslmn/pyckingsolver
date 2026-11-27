"""`BarCutting`: pieces cut from bars (one dimension: profiles, pipes, rolls)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Any

from pyckingsolver._wrappers.options import OneDimensionalOptions
from pyckingsolver.job import COMMON, CsvInput, Job, Limits, Objective, Result, lengths, stock_count


@dataclass
class Piece:
    """A piece where it is cut from its bar: from `x` to `x + length`."""
    key: Any
    x: int
    length: int


@dataclass
class Bar:
    """A bar used: its stock key and the pieces cut from it."""
    stock: Any
    pieces: list[Piece]


class BarResult(Result):
    """`BarCutting.solve()`'s result."""
    @property
    def bars(self) -> list[Bar]:
        """The bars used, one per physical bar."""
        return self._used


class BarCutting(Limits, CsvInput, Job):
    """Cut pieces from bars::

        job = pk.BarCutting(pk.Objective.BinPacking)
        job.add_bar(6000, count=None)
        job.add_piece(1500, count=7, key="post")
        for bar in job.solve(time_limit=10).bars:
            print([(p.key, p.x, p.length) for p in bar.pieces])

    `weight_tolerance`: the slack on weight limits. Stop early once `stop_at_bins` bars do (`BinPacking`), once the
    cost is down to `stop_at_cost` (`VariableSizedBinPacking`), once a solution is worth `stop_at_value`
    (`Knapsack`), and once the bound proves nothing reaches `give_up_below_value`."""
    _problem = "onedimensional"
    objectives = COMMON
    _result = BarResult
    Options = OneDimensionalOptions

    def __init__(self, objective: Objective = Objective.BinPacking, *, weight_tolerance: float | None = None,
                 stop_at_bins: int | None = None, stop_at_cost: float | None = None,
                 stop_at_value: float | None = None, give_up_below_value: float | None = None):
        super().__init__(objective)
        if weight_tolerance is not None:
            self._call("set_weight_tolerance", weight_tolerance)  # no JSON key
        if stop_at_bins is not None:
            self._set("bin_packing_goal", stop_at_bins)
        if stop_at_cost is not None:
            self._set("variable_sized_bin_packing_goal", stop_at_cost)
        self._stop_rules(stop_at_value, give_up_below_value)

    def add_bar(self, length: int, *, count: int | None = 1, min_count: int | None = None, cost: float | None = None,
                max_weight: float | None = None, accepts: list[int] | None = None, key: Any = None) -> int:
        """A bar; `count=None` is unlimited, `cost` defaults to the length, `accepts`: the piece `kind`s it takes.
        Returns its index."""
        return self._add_stock(self._add("bin_types", lengths(length=length), cost=cost, maximum_weight=max_weight,
                                         eligibility_ids=accepts, copies=stock_count(count), copies_min=min_count),
                               key)

    def add_piece(self, length: int, *, count: int = 1, key: Any = None, keys: list | None = None,
                  value: float | None = None, min_count: int | None = None, weight: float | None = None,
                  nesting_length: int | None = None, max_stack: int | None = None,
                  max_weight_after: float | None = None, kind: int | None = None) -> int:
        """A piece; `key` comes back on each placement, or `keys`, one per copy. `nesting_length`: how much of it the
        next piece overlaps. `max_stack`: at most this many on a bar; `max_weight_after`: the weight the pieces after
        it may add. `kind`: only bars that `accept` it. Returns its index."""
        count = self._count(count, keys)
        return self._add_keys(self._add("item_types", lengths(length=length), weight=weight,
                                        nesting_length=nesting_length, maximum_stackability=max_stack,
                                        maximum_weight_after=max_weight_after, eligibility_id=kind, profit=value,
                                        copies=count, copies_min=min_count), count, key, keys)

    def use_up_first(self, first: int, then: int) -> None:
        """No copy of piece `then` is used before every copy of piece `first` is."""
        self._call("add_item_type_precedence", then, first)  # no JSON key

    def _workarounds(self, options: dict[str, Any], chosen: bool) -> None:
        if not chosen and any(c[0] == "add_item_type_precedence" for c in self._data.get("builder_calls", ())):
            options["use_milp_assignment"] = True  # the only algorithm upstream enforces precedences in

    def _piece(self, rows: list, stock: Any, take) -> Bar:  # ITEM: TYPE,ID,COPIES,BIN,X,LX
        return Bar(stock, [Piece(take(int(r[1])), int(r[4]), int(r[5])) for r in rows if r[0] == "ITEM"])
