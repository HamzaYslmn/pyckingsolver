"""pyckingsolver: packingsolver's irregular (2D), box (3D) and onedimensional problems, used like upstream's own
`packingsolver` modules, with Shapely polygons welcome::

    import pyckingsolver as ps

    ib = ps.InstanceBuilder()                       # irregular, the default problem
    ib.set_objective(ps.Objective.Knapsack)
    ib.add_bin_type(ps.build_rectangle(1000, 500))
    ib.add_item_type(shapely_polygon, copies=5)
    output = ps.optimize(ib.build(), time_limit=30)

    ps.box.InstanceBuilder()                        # 3D boxes
    ps.onedimensional.InstanceBuilder()             # lengths in bars

Each module has the same five names: `InstanceBuilder`, `OptimizeParameters`, `optimize`, `Output`, `Solution`.
"""

from pyckingsolver import box, irregular, onedimensional
from pyckingsolver.irregular import *  # noqa: F403  the irregular names at the top level

__version__ = "0.12.1"
