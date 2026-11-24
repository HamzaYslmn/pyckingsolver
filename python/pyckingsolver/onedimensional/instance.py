"""The onedimensional `InstanceBuilder`, named as in upstream's `packingsolver.onedimensional`."""

from __future__ import annotations

from pyckingsolver.wrapper.instance import Builder, lengths


class InstanceBuilder(Builder):
    """Upstream's onedimensional `InstanceBuilder`: ids are the order of the `add_*` calls; `build()` resets the
    builder. Lengths are integers (upstream's type); a bin type has one copy unless told otherwise."""

    def set_bin_packing_goal(self, bin_packing_goal: int) -> None:
        self._data["bin_packing_goal"] = bin_packing_goal

    def set_knapsack_goal(self, knapsack_goal: float) -> None:
        self._data["knapsack_goal"] = knapsack_goal

    def set_variable_sized_bin_packing_goal(self, variable_sized_bin_packing_goal: float) -> None:
        self._data["variable_sized_bin_packing_goal"] = variable_sized_bin_packing_goal

    def add_bin_type(self, length: int, *, cost: float | None = None, maximum_weight: float | None = None,
                     eligibility_ids: list[int] | None = None, copies: int | None = None,
                     copies_min: int | None = None) -> int:
        """Add a bin type and return its id. `cost` defaults to the length, `copies` -1 is infinite."""
        return self._add("bin_types", lengths(length=length), cost=cost, maximum_weight=maximum_weight,
                         eligibility_ids=eligibility_ids, copies=copies, copies_min=copies_min)

    def add_item_type(self, length: int, *, weight: float | None = None, nesting_length: int | None = None,
                      maximum_stackability: int | None = None, maximum_weight_after: float | None = None,
                      eligibility_id: int | None = None, profit: float | None = None, copies: int | None = None,
                      copies_min: int | None = None) -> int:
        """Add an item type and return its id. `profit` defaults to the length."""
        return self._add("item_types", lengths(length=length), weight=weight, nesting_length=nesting_length,
                         maximum_stackability=maximum_stackability, maximum_weight_after=maximum_weight_after,
                         eligibility_id=eligibility_id, profit=profit, copies=copies, copies_min=copies_min)

    def set_item_types_infinite_copies(self) -> None:
        """As many copies of each item type as fit the longest bin (upstream's rule)."""
        longest = max(b["length"] for b in self._data["bin_types"])
        for it in self._data["item_types"]:
            it["copies"] = -(-longest // it["length"])
