"""pyckingsolver: packing and cutting, solved by packingsolver. Describe a job, `solve()` it, read back where each of
your things went::

    import pyckingsolver as pk

    job = pk.Nesting(pk.Objective.BinPacking, spacing=5)
    job.add_sheet(3000, 1500, count=10)
    job.add_part(bracket_polygon, count=12, key="BR-7", rotations=[0, 90, 180, 270])
    result = job.solve(time_limit=30)
    for sheet in result.sheets:
        for p in sheet.parts:
            print(p.key, p.x, p.y, p.angle, p.polygon)

The six jobs: `Nesting` (any shapes on sheets), `RectanglePacking`, `GuillotineCutting` (plates cut edge to edge),
`BarCutting` (pieces from bars), `BoxPacking` (boxes in containers), `BoxStacking` (boxes in stacks, e.g. a truck).
"""

from pyckingsolver import shapes
from pyckingsolver._wrappers.child import Cancelled
from pyckingsolver.bars import BarCutting
from pyckingsolver.boxes import BoxPacking, BoxStacking
from pyckingsolver.job import LeftoverValueType, Objective, Result
from pyckingsolver.nesting import Nesting
from pyckingsolver.rectangles import GuillotineCutting, RectanglePacking

__all__ = ["BarCutting", "BoxPacking", "BoxStacking", "Cancelled", "GuillotineCutting", "LeftoverValueType",
           "Nesting", "Objective", "RectanglePacking", "Result", "shapes"]
__version__ = "1.0.7"
