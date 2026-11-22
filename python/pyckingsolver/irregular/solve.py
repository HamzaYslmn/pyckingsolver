"""The irregular `Solution`, `OptimizeParameters` and `optimize`, named as in upstream's `packingsolver.irregular`."""

from __future__ import annotations

import json
import math
from collections.abc import Callable
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from pyckingsolver._core.instance import Instance, LinearProgrammingSolver, Objective, OptimizationMode
from pyckingsolver._core.solve import Output, solve
from pyckingsolver.irregular.instance import LocalSearchWeightingScheme
from pyckingsolver.irregular.shape import Point, Shape, ShapeWithHoles, _element


@dataclass
class SolutionItem:
    item_type_id: int
    bl_corner: Point
    angle: float
    mirror: bool
    is_fixed: bool


@dataclass
class SolutionBin:
    bin_type_id: int
    copies: int
    items: list[SolutionItem]


class Solution:
    """A certificate (upstream's solution JSON) with upstream's accessors. The metrics come from the solver's
    output; a solution with none (nothing found) answers 0."""

    def __init__(self, certificate: dict[str, Any] | None, metrics: dict[str, Any], instance: Instance):
        self._json = certificate or {"bins": []}
        self._metrics = metrics
        self.objective = instance.objective()
        self.bins = [SolutionBin(b["id"], b["copies"], [
            SolutionItem(i["id"], Point(i["x"], i["y"]), i["angle"], i["mirror"], "fixed_item_pos" in i)
            for i in b["items"]]) for b in self._json["bins"]]

    def number_of_bins(self) -> int:
        return sum(b.copies for b in self.bins)

    def number_of_different_bins(self) -> int:
        return len(self.bins)

    def bin(self, bin_pos: int) -> SolutionBin:
        return self.bins[bin_pos]

    def number_of_items(self) -> int:
        return sum(len(b.items) * b.copies for b in self.bins)

    def item_copies(self, item_type_id: int) -> int:
        return sum(b.copies for b in self.bins for i in b.items if i.item_type_id == item_type_id)

    def shape_scaled(self, bin_pos: int, item_pos: int, item_shape_pos: int = 0,
                     scale_value: float = 1.0) -> ShapeWithHoles:
        """The placed item shape, exact (the solver writes it turned, mirrored and moved into place);
        `to_shapely` makes it a polygon."""
        s = self._json["bins"][bin_pos]["items"][item_pos]["item_shapes"][item_shape_pos]

        def ring(elements):
            out = Shape([_element(e) for e in elements])
            for e in out.elements if scale_value != 1.0 else ():
                for p in (e.start, e.end, e.center):
                    p.x, p.y = p.x * scale_value, p.y * scale_value
            return out
        return ShapeWithHoles(ring(s["shape"]), [ring(h) for h in s.get("holes", [])])

    def to_json(self) -> dict[str, Any]:
        return self._json

    def write(self, certificate_path: str | Path) -> None:
        Path(certificate_path).write_text(json.dumps(self._json), encoding="utf-8")

    def _metric(self, key: str) -> float:
        return self._metrics.get(key, 0)

    def cost(self): return self._metric("BinCost")
    def profit(self): return self._metric("ItemProfit")
    def item_area(self): return self._metric("ItemArea")
    def bin_area(self): return self._metric("BinArea")
    def full_waste(self): return self._metric("FullWaste")
    def full_waste_percentage(self): return self._metric("FullWastePercentage")
    def x_min(self): return self._metric("XMin")
    def y_min(self): return self._metric("YMin")
    def x_max(self): return self._metric("XMax")
    def y_max(self): return self._metric("YMax")
    def density_x(self): return self._metric("DensityX")
    def density_y(self): return self._metric("DensityY")
    def open_dimension_xy_area(self): return self._metric("OpenDimensionXYArea")
    def leftover_value_orig(self): return self._metric("LeftoverValue")

    def __repr__(self) -> str:
        return f"Solution({self.number_of_bins()} bins, {self.number_of_items()} items)"


@dataclass
class ReductionParameters:
    """Upstream's `ReductionParameters`; None keeps its default (every switch on)."""
    merge_identical_items: bool | None = None
    reduce: bool | None = None
    remove_dominated_bin_types: bool | None = None
    remove_negative_profit_items: bool | None = None


@dataclass
class OptimizeParameters:
    """Upstream's `packingsolver.irregular.OptimizeParameters`, every field: None keeps upstream's default."""
    time_limit: float = math.inf
    verbosity_level: int = 0
    new_solution_callback: Callable[[Output], None] | None = None  # f(output) on each new best solution
    reduction_parameters: ReductionParameters = field(default_factory=ReductionParameters)
    anytime_sequential_single_knapsack_subproblem_local_search_initial_maximum_number_of_moves_factor: int | None = None
    anytime_sequential_single_knapsack_subproblem_tree_search_initial_queue_size: int | None = None
    anytime_sequential_single_knapsack_subproblem_tree_search_maximal_spaces_initial_queue_size: int | None = None
    anytime_sequential_single_knapsack_subproblem_tree_search_periodic_packing_initial_queue_size: int | None = None
    benders_decomposition_bottom_up_maximum_number_of_cuts: int | None = None
    benders_decomposition_bottom_up_maximum_number_of_subproblem_solves: int | None = None
    benders_decomposition_use_lifting: bool | None = None
    benders_decomposition_use_tree_search_relative_positions: bool | None = None
    column_generation_subproblem_tree_search_queue_size: int | None = None
    initial_maximum_approximation_ratio: float | None = None
    json_search_tree_path: str | None = None
    linear_programming_solver_name: LinearProgrammingSolver | None = None
    local_search_weighting_scheme: LocalSearchWeightingScheme | None = None
    log_path: str | None = None
    log_to_stderr: bool | None = None
    many_item_type_copies_factor: int | None = None
    many_items_in_bins_threshold: int | None = None
    many_items_in_section_threshold: int | None = None
    maximum_approximation_ratio_factor: float | None = None
    maximum_size_of_the_solution_pool: int | None = None
    memory_limit_megabytes: int | None = None
    messages_path: str | None = None
    messages_to_stdout: bool | None = None
    minimum_maximum_approximation_ratio: float | None = None
    mps_prefix: str | None = None
    not_anytime_dichotomic_search_subproblem_tree_search_queue_size: int | None = None
    not_anytime_local_search_maximum_number_of_failed_separations: int | None = None
    not_anytime_local_search_maximum_number_of_moves_factor: int | None = None
    not_anytime_maximum_approximation_ratio: float | None = None
    not_anytime_sequential_single_knapsack_subproblem_local_search_maximum_number_of_moves_factor: int | None = None
    not_anytime_sequential_single_knapsack_subproblem_tree_search_maximal_spaces_queue_size: int | None = None
    not_anytime_sequential_single_knapsack_subproblem_tree_search_periodic_packing_queue_size: int | None = None
    not_anytime_sequential_single_knapsack_subproblem_tree_search_queue_size: int | None = None
    not_anytime_sequential_value_correction_number_of_iterations: int | None = None
    not_anytime_tree_search_maximal_spaces_queue_size: int | None = None
    not_anytime_tree_search_periodic_packing_queue_size: int | None = None
    not_anytime_tree_search_queue_size: int | None = None
    optimization_mode: OptimizationMode | None = None
    periodic_packing_copies_threshold: int | None = None
    periodic_packing_max_items_threshold: int | None = None
    sequential_value_correction_restrict_bin_types: bool | None = None
    sequential_value_correction_scarce_item_types_profit_factor_exponent: float | None = None
    sequential_value_correction_subproblem_tree_search_queue_size: int | None = None
    tree_search_guides: list[int] | None = None
    tree_search_maximal_spaces_use_sequential_feasibility: bool | None = None
    tree_search_relative_positions_growing_subsets: bool | None = None
    use_benders_decomposition: bool | None = None
    use_column_generation: bool | None = None
    use_dichotomic_search: bool | None = None
    use_global_nonlinear_programming: bool | None = None
    use_local_search_black_box_optimization: bool | None = None
    use_local_search_direct_trigonometry: bool | None = None
    use_local_search_linear_programming: bool | None = None
    use_local_search_nonlinear_programming: bool | None = None
    use_milp_raster: bool | None = None
    use_sequential_single_knapsack: bool | None = None
    use_sequential_value_correction: bool | None = None
    use_tree_search: bool | None = None
    use_tree_search_maximal_spaces: bool | None = None
    use_tree_search_periodic_packing: bool | None = None
    use_tree_search_relative_positions: bool | None = None
    # pyckingsolver: the child-process solve
    stall_timeout: float | None = None  # stop once no new solution came for this long
    first_solution_timeout: float | None = None  # stop if no solution came at all by then
    cancel: Any = None  # anything with .is_set(); once set the child is killed and OptimizeCancelled raised


def optimize(instance: Instance, parameters: OptimizeParameters | None = None, **overrides) -> Output:
    """Solve `instance`: `optimize(instance, time_limit=30)` sets parameters inline, on top of `parameters`. The
    output's solution is empty when nothing was found in time; a rejected instance or a crash raises RuntimeError,
    `cancel` OptimizeCancelled."""
    p = parameters or OptimizeParameters()
    d = instance.data
    if (p.reduction_parameters.reduce is None and "reduction_parameters" not in overrides
            and any("fixed_items" in b for b in d["bin_types"])):
        overrides["reduction_parameters"] = ReductionParameters(**{**vars(p.reduction_parameters), "reduce": False})
        # upstream's reduction drops the type mapping fixed items need, and the build throws
    if (d.get("objective") == Objective.Knapsack.value and any(t.get("copies_min", 0) > 0 for t in d["item_types"])
            and not any(getattr(p, f) for f in vars(p) if f.startswith("use_")) and not any(
                f.startswith("use_") for f in overrides)):
        overrides["use_tree_search"] = True  # auto-selection may pick maximal spaces, which ignores copies_min
    return solve("irregular", instance, p, overrides,
                 lambda text, metrics: Solution(json.loads(text) if text else None, metrics, instance))
