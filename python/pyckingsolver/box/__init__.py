"""packingsolver's box problem (3D boxes in 3D bins), named as in upstream's `packingsolver.box`::

    import pyckingsolver.box as psb

    ib = psb.InstanceBuilder()
    ib.set_objective(psb.Objective.BinPacking)
    ib.add_bin_type(10, 10, 10, copies=10)
    ib.add_item_type(5, 5, 5, copies=9, rotations=[psb.Rotation.XYZ, psb.Rotation.YXZ])
    output = psb.optimize(ib.build(), time_limit=30)
"""

from pyckingsolver.wrapper.instance import (
    Instance, LeftoverValueType, LinearProgrammingSolver, Objective, OptimizationMode,
)
from pyckingsolver.wrapper.child import OptimizeCancelled
from pyckingsolver.wrapper.solve import Output
from pyckingsolver.box.instance import InstanceBuilder, LeftoverMode, Rotation
from pyckingsolver.box.solve import (
    OptimizeParameters, Point, ReductionParameters, Solution, SolutionBin, SolutionItem, optimize,
)
