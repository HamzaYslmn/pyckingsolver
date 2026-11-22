"""The onedimensional `Solution`, `OptimizeParameters` and `optimize`, named as in upstream's
`packingsolver.onedimensional`."""

from __future__ import annotations

import math
from collections.abc import Callable
from dataclasses import dataclass, field
from typing import Any

from pyckingsolver._core.instance import Instance, LinearProgrammingSolver, OptimizationMode
from pyckingsolver._core.solve import CsvSolution, Output, solve


@dataclass
class SolutionItem:
    item_type_id: int
    start: int


@dataclass
class SolutionBin:
    bin_type_id: int
    copies: int
    items: list[SolutionItem]


class Solution(CsvSolution):
    """Upstream's onedimensional certificate (CSV: `TYPE,ID,COPIES,BIN,X,LX`) with its accessors."""
    _bin = SolutionBin

    @staticmethod
    def _item(r: list[str]) -> SolutionItem:
        return SolutionItem(int(r[1]), int(r[4]))

    def item_length(self): return self._metric("ItemLength")
    def bin_length(self): return self._metric("BinLength")


@dataclass
class ReductionParameters:
    """Upstream's `ReductionParameters`; None keeps its default (every switch on)."""
    lift_item_lengths: bool | None = None
    merge_identical_items: bool | None = None
    reduce: bool | None = None
    reduce_dominant_sets: bool | None = None
    reduce_full_bin_items: bool | None = None
    reduce_perfect_pairs: bool | None = None
    remove_dominated_bin_types: bool | None = None
    remove_dominated_items: bool | None = None
    remove_negative_profit_items: bool | None = None
    shrink_bin: bool | None = None


@dataclass
class OptimizeParameters:
    """Upstream's `packingsolver.onedimensional.OptimizeParameters`, every field: None keeps upstream's default."""
    time_limit: float = math.inf
    verbosity_level: int = 0
    new_solution_callback: Callable[[Output], None] | None = None  # f(output) on each new best solution
    reduction_parameters: ReductionParameters = field(default_factory=ReductionParameters)
    column_generation_subproblem_tree_search_queue_size: int | None = None
    json_search_tree_path: str | None = None
    linear_programming_solver_name: LinearProgrammingSolver | None = None
    log_path: str | None = None
    log_to_stderr: bool | None = None
    many_item_type_copies_factor: int | None = None
    many_items_in_bins_threshold: int | None = None
    maximum_size_of_the_solution_pool: int | None = None
    memory_limit_megabytes: int | None = None
    messages_path: str | None = None
    messages_to_stdout: bool | None = None
    mps_prefix: str | None = None
    not_anytime_dichotomic_search_subproblem_tree_search_queue_size: int | None = None
    not_anytime_sequential_single_knapsack_subproblem_tree_search_queue_size: int | None = None
    not_anytime_sequential_value_correction_number_of_iterations: int | None = None
    not_anytime_tree_search_queue_size: int | None = None
    optimization_mode: OptimizationMode | None = None
    sequential_value_correction_restrict_bin_types: bool | None = None
    sequential_value_correction_scarce_item_types_profit_factor_exponent: float | None = None
    sequential_value_correction_subproblem_tree_search_queue_size: int | None = None
    tree_search_guides: list[int] | None = None
    use_column_generation: bool | None = None
    use_dichotomic_search: bool | None = None
    use_dual_feasible_functions: bool | None = None
    use_milp_assignment: bool | None = None
    use_sequential_single_knapsack: bool | None = None
    use_sequential_value_correction: bool | None = None
    use_tree_search: bool | None = None
    # pyckingsolver: the child-process solve
    stall_timeout: float | None = None  # stop once no new solution came for this long
    first_solution_timeout: float | None = None  # stop if no solution came at all by then
    cancel: Any = None  # anything with .is_set(); once set the child is killed and OptimizeCancelled raised


def optimize(instance: Instance, parameters: OptimizeParameters | None = None, **overrides) -> Output:
    """Solve `instance`: `optimize(instance, time_limit=30)` sets parameters inline, on top of `parameters`. The
    output's solution is empty when nothing was found in time; a rejected instance or a crash raises RuntimeError,
    `cancel` OptimizeCancelled."""
    return solve("onedimensional", instance, parameters or OptimizeParameters(), overrides,
                 lambda text, metrics: Solution(text, metrics, instance))
