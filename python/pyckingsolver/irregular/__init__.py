"""packingsolver's irregular problem (2D nesting of any shape), named as in upstream's `packingsolver.irregular`::

    import pyckingsolver.irregular as psi

    ib = psi.InstanceBuilder()
    ib.set_objective(psi.Objective.Knapsack)
    ib.add_bin_type(psi.build_rectangle(1000, 500))
    ib.add_item_type(psi.build_circle(40), copies=10)          # a native shape: exact arcs
    ib.add_item_type(shapely_polygon, copies=5,               # or a Shapely polygon
                     allowed_rotations=[(0, 0, False), (90, 90, False)])
    output = psi.optimize(ib.build(), time_limit=30)
"""

from pyckingsolver.wrapper.instance import (
    Instance, LeftoverValueType, LinearProgrammingSolver, Objective, OptimizationMode,
)
from pyckingsolver.wrapper.child import OptimizeCancelled
from pyckingsolver.wrapper.solve import Output
from pyckingsolver.irregular.instance import InstanceBuilder, LeftoverMode, LocalSearchWeightingScheme
from pyckingsolver.irregular.shape import (
    Point, Shape, ShapeElement, ShapeElementOrientation, ShapeElementType, ShapeWithHoles, build_circle,
    build_circular_arc, build_line_segment, build_path, build_rectangle, build_shape, build_square, build_triangle,
)
from pyckingsolver.irregular.shapely_adapter import from_shapely, to_shapely
from pyckingsolver.irregular.solve import (
    OptimizeParameters, ReductionParameters, Solution, SolutionBin, SolutionItem, optimize,
)

__all__ = [  # also what `import pyckingsolver as ps` puts at the top level
    "Instance", "InstanceBuilder", "LeftoverMode", "LeftoverValueType", "LinearProgrammingSolver",
    "LocalSearchWeightingScheme", "Objective", "OptimizationMode", "OptimizeCancelled", "OptimizeParameters", "Output",
    "Point", "ReductionParameters", "Shape", "ShapeElement", "ShapeElementOrientation", "ShapeElementType",
    "ShapeWithHoles", "Solution", "SolutionBin", "SolutionItem", "build_circle", "build_circular_arc",
    "build_line_segment", "build_path", "build_rectangle", "build_shape", "build_square", "build_triangle",
    "from_shapely", "optimize", "to_shapely",
]
