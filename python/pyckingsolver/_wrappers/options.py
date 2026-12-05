"""Upstream's tuning options for each problem, every field (`Job.Options`, what `solve(**options)` takes): None keeps
upstream's default. The drift check in the tests holds them to upstream's bound fields."""

from __future__ import annotations

import enum
import math
from collections.abc import Callable
from dataclasses import dataclass, field

from pyckingsolver._wrappers.child import ChildParameters
from pyckingsolver._wrappers.solve import Output
from pyckingsolver.job import LinearProgrammingSolver, OptimizationMode


class Direction(str, enum.Enum):
    """The tree search's packing direction (`tree_search_directions`)."""
    X = "X"
    """Pack along x."""
    Y = "Y"
    """Pack along y."""
    Any = "Any"
    """Try both."""


class LocalSearchWeightingScheme(str, enum.Enum):
    """How the local search raises overlap penalties (`local_search_weighting_scheme`)."""
    Multiplicative = "multiplicative"
    """Penalties grow by multiplying."""
    Additive = "additive"
    """Penalties grow by adding."""


@dataclass
class IrregularReduction:
    """`packingsolver.irregular.ReductionParameters`."""
    merge_identical_items: bool | None = None
    reduce: bool | None = None
    remove_dominated_bin_types: bool | None = None
    remove_negative_profit_items: bool | None = None


@dataclass
class IrregularOptions(ChildParameters):
    """`packingsolver.irregular.OptimizeParameters`."""
    time_limit: float = math.inf
    verbosity_level: int = 0
    new_solution_callback: Callable[[Output], None] | None = None  # f(output) on each new best solution
    reduction_parameters: IrregularReduction = field(default_factory=IrregularReduction)
    anytime_sequential_value_correction_subproblem_local_search_initial_maximum_number_of_moves_factor: int | None = None
    anytime_sequential_value_correction_subproblem_tree_search_initial_queue_size: int | None = None
    anytime_sequential_value_correction_subproblem_tree_search_maximal_spaces_initial_queue_size: int | None = None
    anytime_sequential_value_correction_subproblem_tree_search_periodic_packing_initial_queue_size: int | None = None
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
    not_anytime_sequential_value_correction_number_of_iterations: int | None = None
    not_anytime_sequential_value_correction_subproblem_local_search_maximum_number_of_moves_factor: int | None = None
    not_anytime_sequential_value_correction_subproblem_tree_search_maximal_spaces_queue_size: int | None = None
    not_anytime_sequential_value_correction_subproblem_tree_search_periodic_packing_queue_size: int | None = None
    not_anytime_sequential_value_correction_subproblem_tree_search_queue_size: int | None = None
    not_anytime_tree_search_maximal_spaces_queue_size: int | None = None
    not_anytime_tree_search_periodic_packing_queue_size: int | None = None
    not_anytime_tree_search_queue_size: int | None = None
    optimization_mode: OptimizationMode | None = None
    periodic_packing_copies_threshold: int | None = None
    periodic_packing_max_items_threshold: int | None = None
    sequential_value_correction_initial_profit_relative_space_factor: float | None = None
    sequential_value_correction_maximum_number_of_iterations_without_improvement: int | None = None
    sequential_value_correction_minimum_fill_rate_spread: float | None = None
    sequential_value_correction_restrict_bin_types: bool | None = None
    sequential_value_correction_scarce_item_types_profit_factor_exponent: float | None = None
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
    use_sequential_value_correction: bool | None = None
    use_tree_search: bool | None = None
    use_tree_search_maximal_spaces: bool | None = None
    use_tree_search_periodic_packing: bool | None = None
    use_tree_search_relative_positions: bool | None = None


@dataclass
class BoxReduction:
    """`packingsolver.box.ReductionParameters`."""
    lift_item_dimensions: bool | None = None
    merge_identical_items: bool | None = None
    reduce: bool | None = None
    reduce_full_bin_items: bool | None = None
    reduce_perfect_pairs: bool | None = None
    remove_dominated_bin_types: bool | None = None
    remove_dominated_items: bool | None = None
    remove_negative_profit_items: bool | None = None
    remove_redundant_rotations: bool | None = None


@dataclass
class BoxOptions(ChildParameters):
    """`packingsolver.box.OptimizeParameters`."""
    time_limit: float = math.inf
    verbosity_level: int = 0
    new_solution_callback: Callable[[Output], None] | None = None  # f(output) on each new best solution
    reduction_parameters: BoxReduction = field(default_factory=BoxReduction)
    column_generation_subproblem_tree_search_maximal_spaces_queue_size: int | None = None
    column_generation_subproblem_tree_search_queue_size: int | None = None
    json_search_tree_path: str | None = None
    linear_programming_solver_name: LinearProgrammingSolver | None = None
    log_path: str | None = None
    log_to_stderr: bool | None = None
    many_item_type_copies_factor: int | None = None
    many_items_in_bins_threshold: int | None = None
    many_items_in_bins_threshold_2: int | None = None
    maximum_size_of_the_solution_pool: int | None = None
    memory_limit_megabytes: int | None = None
    messages_path: str | None = None
    messages_to_stdout: bool | None = None
    mps_prefix: str | None = None
    not_anytime_dichotomic_search_subproblem_tree_search_queue_size: int | None = None
    not_anytime_sequential_value_correction_number_of_iterations: int | None = None
    not_anytime_sequential_value_correction_subproblem_tree_search_maximal_spaces_queue_size: int | None = None
    not_anytime_sequential_value_correction_subproblem_tree_search_queue_size: int | None = None
    not_anytime_tree_search_maximal_spaces_queue_size: int | None = None
    not_anytime_tree_search_queue_size: int | None = None
    optimization_mode: OptimizationMode | None = None
    sequential_value_correction_initial_profit_relative_space_factor: float | None = None
    sequential_value_correction_maximum_number_of_iterations_without_improvement: int | None = None
    sequential_value_correction_minimum_fill_rate_spread: float | None = None
    sequential_value_correction_restrict_bin_types: bool | None = None
    sequential_value_correction_scarce_item_types_profit_factor_exponent: float | None = None
    tree_search_guides: list[int] | None = None
    use_column_generation: bool | None = None
    use_dichotomic_search: bool | None = None
    use_dual_feasible_functions: bool | None = None
    use_sequential_value_correction: bool | None = None
    use_tree_search: bool | None = None
    use_tree_search_maximal_spaces: bool | None = None


@dataclass
class OneDimensionalReduction:
    """`packingsolver.onedimensional.ReductionParameters`."""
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
class OneDimensionalOptions(ChildParameters):
    """`packingsolver.onedimensional.OptimizeParameters`."""
    time_limit: float = math.inf
    verbosity_level: int = 0
    new_solution_callback: Callable[[Output], None] | None = None  # f(output) on each new best solution
    reduction_parameters: OneDimensionalReduction = field(default_factory=OneDimensionalReduction)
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
    not_anytime_sequential_value_correction_number_of_iterations: int | None = None
    not_anytime_sequential_value_correction_subproblem_tree_search_queue_size: int | None = None
    not_anytime_tree_search_queue_size: int | None = None
    optimization_mode: OptimizationMode | None = None
    sequential_value_correction_initial_profit_relative_space_factor: float | None = None
    sequential_value_correction_maximum_number_of_iterations_without_improvement: int | None = None
    sequential_value_correction_minimum_fill_rate_spread: float | None = None
    sequential_value_correction_restrict_bin_types: bool | None = None
    sequential_value_correction_scarce_item_types_profit_factor_exponent: float | None = None
    tree_search_guides: list[int] | None = None
    use_column_generation: bool | None = None
    use_dichotomic_search: bool | None = None
    use_dual_feasible_functions: bool | None = None
    use_milp_assignment: bool | None = None
    use_sequential_value_correction: bool | None = None
    use_tree_search: bool | None = None


@dataclass
class RectangleReduction:
    """`packingsolver.rectangle.ReductionParameters`."""
    enlarge_both_items: bool | None = None
    enlarge_wide_tall_items: bool | None = None
    lift_item_dimensions: bool | None = None
    maximum_number_of_rounds: int | None = None
    merge_identical_items: bool | None = None
    reduce: bool | None = None
    reduce_full_bin_items: bool | None = None
    reduce_perfect_pairs: bool | None = None
    remove_dominated_bin_types: bool | None = None
    remove_dominated_items: bool | None = None
    remove_negative_profit_items: bool | None = None
    remove_redundant_rotations: bool | None = None
    subproblem_queue_size: int | None = None


@dataclass
class RectangleOptions(ChildParameters):
    """`packingsolver.rectangle.OptimizeParameters`."""
    time_limit: float = math.inf
    verbosity_level: int = 0
    new_solution_callback: Callable[[Output], None] | None = None  # f(output) on each new best solution
    reduction_parameters: RectangleReduction = field(default_factory=RectangleReduction)
    benders_decomposition_subproblem_tree_search_queue_size: int | None = None
    benders_decomposition_subproblem_use_benders_decomposition_contiguity: bool | None = None
    benders_decomposition_subproblem_use_tree_search_packing_classes: bool | None = None
    column_generation_subproblem_tree_search_maximal_spaces_queue_size: int | None = None
    column_generation_subproblem_tree_search_queue_size: int | None = None
    json_search_tree_path: str | None = None
    linear_programming_solver_name: LinearProgrammingSolver | None = None
    log_path: str | None = None
    log_to_stderr: bool | None = None
    many_item_type_copies_factor: int | None = None
    many_items_in_bins_threshold: int | None = None
    many_items_in_section_threshold: int | None = None
    maximum_size_of_the_solution_pool: int | None = None
    memory_limit_megabytes: int | None = None
    messages_path: str | None = None
    messages_to_stdout: bool | None = None
    mps_prefix: str | None = None
    not_anytime_benders_decomposition_contiguity_number_of_iterations: int | None = None
    not_anytime_benders_decomposition_number_of_iterations: int | None = None
    not_anytime_dichotomic_search_subproblem_tree_search_queue_size: int | None = None
    not_anytime_sequential_value_correction_number_of_iterations: int | None = None
    not_anytime_sequential_value_correction_subproblem_tree_search_maximal_spaces_queue_size: int | None = None
    not_anytime_sequential_value_correction_subproblem_tree_search_queue_size: int | None = None
    not_anytime_tree_search_maximal_spaces_queue_size: int | None = None
    not_anytime_tree_search_queue_size: int | None = None
    optimization_mode: OptimizationMode | None = None
    sequential_value_correction_initial_profit_relative_space_factor: float | None = None
    sequential_value_correction_maximum_number_of_iterations_without_improvement: int | None = None
    sequential_value_correction_minimum_fill_rate_spread: float | None = None
    sequential_value_correction_restrict_bin_types: bool | None = None
    sequential_value_correction_scarce_item_types_profit_factor_exponent: float | None = None
    tree_search_directions: list[Direction] | None = None
    tree_search_guides: list[int] | None = None
    use_bar_relaxation: bool | None = None
    use_benders_decomposition: bool | None = None
    use_benders_decomposition_contiguity: bool | None = None
    use_column_generation: bool | None = None
    use_conservative_scales: bool | None = None
    use_dichotomic_search: bool | None = None
    use_dual_feasible_functions: bool | None = None
    use_sequential_value_correction: bool | None = None
    use_tree_search: bool | None = None
    use_tree_search_maximal_spaces: bool | None = None
    use_tree_search_packing_classes: bool | None = None


@dataclass
class RectangleGuillotineReduction:
    """`packingsolver.rectangleguillotine.ReductionParameters`."""
    lift_item_dimensions: bool | None = None
    merge_identical_items: bool | None = None
    reduce: bool | None = None
    reduce_full_bin_items: bool | None = None
    reduce_perfect_pairs: bool | None = None
    remove_dominated_bin_types: bool | None = None
    remove_dominated_items: bool | None = None
    remove_negative_profit_items: bool | None = None
    remove_redundant_rotations: bool | None = None


@dataclass
class RectangleGuillotineOptions(ChildParameters):
    """`packingsolver.rectangleguillotine.OptimizeParameters`."""
    time_limit: float = math.inf
    verbosity_level: int = 0
    new_solution_callback: Callable[[Output], None] | None = None  # f(output) on each new best solution
    reduction_parameters: RectangleGuillotineReduction = field(default_factory=RectangleGuillotineReduction)
    column_generation_subproblem_tree_search_maximal_spaces_queue_size: int | None = None
    column_generation_subproblem_tree_search_queue_size: int | None = None
    json_search_tree_path: str | None = None
    linear_programming_solver_name: LinearProgrammingSolver | None = None
    log_path: str | None = None
    log_to_stderr: bool | None = None
    many_item_type_copies_factor: int | None = None
    many_items_in_bins_threshold: int | None = None
    many_items_in_bins_threshold_2: int | None = None
    maximum_size_of_the_solution_pool: int | None = None
    memory_limit_megabytes: int | None = None
    messages_path: str | None = None
    messages_to_stdout: bool | None = None
    mps_prefix: str | None = None
    not_anytime_dichotomic_search_subproblem_tree_search_queue_size: int | None = None
    not_anytime_sequential_value_correction_number_of_iterations: int | None = None
    not_anytime_sequential_value_correction_subproblem_tree_search_maximal_spaces_queue_size: int | None = None
    not_anytime_sequential_value_correction_subproblem_tree_search_queue_size: int | None = None
    not_anytime_tree_search_hypergraph_infinite_copies_maximum_array_size: int | None = None
    not_anytime_tree_search_maximal_spaces_queue_size: int | None = None
    not_anytime_tree_search_queue_size: int | None = None
    optimization_mode: OptimizationMode | None = None
    sequential_value_correction_initial_profit_relative_space_factor: float | None = None
    sequential_value_correction_maximum_number_of_iterations_without_improvement: int | None = None
    sequential_value_correction_minimum_fill_rate_spread: float | None = None
    sequential_value_correction_restrict_bin_types: bool | None = None
    sequential_value_correction_scarce_item_types_profit_factor_exponent: float | None = None
    tree_search_guides: list[int] | None = None
    use_benders_decomposition: bool | None = None
    use_column_generation: bool | None = None
    use_column_generation_strips: bool | None = None
    use_dichotomic_search: bool | None = None
    use_dual_feasible_functions: bool | None = None
    use_sequential_strips_onedimensional: bool | None = None
    use_sequential_value_correction: bool | None = None
    use_tree_search: bool | None = None
    use_tree_search_hypergraph: bool | None = None
    use_tree_search_hypergraph_infinite_copies: bool | None = None
    use_tree_search_maximal_spaces: bool | None = None


@dataclass
class BoxStacksReduction:
    """`packingsolver.boxstacks.ReductionParameters`."""
    lift_item_dimensions: bool | None = None
    merge_identical_items: bool | None = None
    reduce: bool | None = None
    remove_dominated_bin_types: bool | None = None
    remove_dominated_items: bool | None = None
    remove_negative_profit_items: bool | None = None
    remove_redundant_rotations: bool | None = None


@dataclass
class BoxStacksOptions(ChildParameters):
    """`packingsolver.boxstacks.OptimizeParameters`."""
    time_limit: float = math.inf
    verbosity_level: int = 0
    new_solution_callback: Callable[[Output], None] | None = None  # f(output) on each new best solution
    reduction_parameters: BoxStacksReduction = field(default_factory=BoxStacksReduction)
    anytime_sequential_onedimensional_rectangle_rectangle_initial_queue_size: int | None = None
    anytime_tree_search_initial_queue_size: int | None = None
    column_generation_subproblem_tree_search_queue_size: int | None = None
    json_search_tree_path: str | None = None
    linear_programming_solver_name: LinearProgrammingSolver | None = None
    log_path: str | None = None
    log_to_stderr: bool | None = None
    maximum_size_of_the_solution_pool: int | None = None
    memory_limit_megabytes: int | None = None
    messages_path: str | None = None
    messages_to_stdout: bool | None = None
    mps_prefix: str | None = None
    not_anytime_sequential_onedimensional_rectangle_rectangle_tree_search_queue_size: int | None = None
    not_anytime_sequential_value_correction_number_of_iterations: int | None = None
    not_anytime_sequential_value_correction_subproblem_rectangle_tree_search_queue_size: int | None = None
    not_anytime_sequential_value_correction_subproblem_tree_search_queue_size: int | None = None
    not_anytime_tree_search_queue_size: int | None = None
    optimization_mode: OptimizationMode | None = None
    sequential_value_correction_initial_profit_relative_space_factor: float | None = None
    sequential_value_correction_maximum_number_of_iterations_without_improvement: int | None = None
    sequential_value_correction_minimum_fill_rate_spread: float | None = None
    sequential_value_correction_restrict_bin_types: bool | None = None
    sequential_value_correction_scarce_item_types_profit_factor_exponent: float | None = None
    tree_search_guides: list[int] | None = None
    use_box_bounds: bool | None = None
