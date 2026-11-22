"""packingsolver's onedimensional problem (lengths cut from bars), named as in upstream's
`packingsolver.onedimensional`::

    import pyckingsolver.onedimensional as ps1

    ib = ps1.InstanceBuilder()
    ib.set_objective(ps1.Objective.BinPacking)
    ib.add_bin_type(6000, copies=10)
    ib.add_item_type(1500, copies=7)
    output = ps1.optimize(ib.build(), time_limit=30)
"""

from pyckingsolver._core.instance import Instance, LinearProgrammingSolver, Objective, OptimizationMode
from pyckingsolver._core.solve import OptimizeCancelled, Output
from pyckingsolver.onedimensional.instance import InstanceBuilder
from pyckingsolver.onedimensional.solve import (
    OptimizeParameters, ReductionParameters, Solution, SolutionBin, SolutionItem, optimize,
)
