"""Exact shapes for `Nesting`: arcs stay arcs for the solver. A Shapely polygon works anywhere a shape does::

    pk.shapes.circle(40)                                   # centred at the origin
    pk.shapes.rectangle(100, 50)
    pk.shapes.polygon([(0, 0), (100, 0), (100, 50, 1), (100, 100), (0, 100)])   # (x, y, 1): an arc's centre
"""

from __future__ import annotations

import enum
import math
from dataclasses import dataclass, field
from typing import Any

from shapely.geometry import Polygon

__all__ = ["Point", "Shape", "ShapeWithHoles", "circle", "from_shapely", "path", "polygon", "rectangle", "square",
           "to_shapely", "triangle"]

ARC_SEGMENTS = 64  # segments per full turn when an arc becomes a polyline


class ShapeElementType(str, enum.Enum):
    LineSegment = "LineSegment"
    CircularArc = "CircularArc"


class ShapeElementOrientation(str, enum.Enum):
    Anticlockwise = "Anticlockwise"
    Clockwise = "Clockwise"
    Full = "Full"


@dataclass
class Point:
    x: float = 0.0
    y: float = 0.0

    def to_json(self) -> dict[str, float]:
        return {"x": self.x, "y": self.y}


@dataclass
class ShapeElement:
    type: ShapeElementType = ShapeElementType.LineSegment
    start: Point = field(default_factory=Point)
    end: Point = field(default_factory=Point)
    center: Point = field(default_factory=Point)
    orientation: ShapeElementOrientation = ShapeElementOrientation.Anticlockwise

    def radius(self) -> float:
        return math.dist((self.start.x, self.start.y), (self.center.x, self.center.y))

    def sweep(self) -> float:
        """The signed angle an arc turns through (anticlockwise positive); 0 for a segment."""
        if self.type == ShapeElementType.LineSegment:
            return 0.0
        if self.orientation == ShapeElementOrientation.Full:
            return 2 * math.pi
        c = self.center
        a = math.atan2(self.end.y - c.y, self.end.x - c.x) - math.atan2(self.start.y - c.y, self.start.x - c.x)
        if self.orientation == ShapeElementOrientation.Anticlockwise:
            return a % (2 * math.pi) or 2 * math.pi
        return -((-a) % (2 * math.pi) or 2 * math.pi)

    def to_json(self) -> dict[str, Any]:
        out = {"type": self.type.value, "start": self.start.to_json(), "end": self.end.to_json()}
        if self.type == ShapeElementType.CircularArc:
            out["center"], out["orientation"] = self.center.to_json(), self.orientation.value
        return out


@dataclass
class Shape:
    elements: list[ShapeElement] = field(default_factory=list)
    is_path: bool = False

    def is_circle(self) -> bool:
        return len(self.elements) == 1 and self.elements[0].orientation == ShapeElementOrientation.Full

    def is_polygon(self) -> bool:
        return all(e.type == ShapeElementType.LineSegment for e in self.elements)

    def compute_area(self) -> float:
        """Signed area (anticlockwise positive): the shoelace over the chords plus each arc's circular segment."""
        area = 0.0
        for e in self.elements:
            area += (e.start.x * e.end.y - e.end.x * e.start.y) / 2
            if (t := e.sweep()):
                area += e.radius() ** 2 * (t - math.sin(t)) / 2
        return area

    def to_json(self) -> dict[str, Any]:
        if self.is_circle():
            e = self.elements[0]
            return {"type": "circle", "x": e.center.x, "y": e.center.y, "radius": e.radius()}
        if self.is_polygon():  # the compact form for an all-segment shape
            return {"type": "polygon", "vertices": [e.start.to_json() for e in self.elements]}
        return {"type": "general", "elements": [e.to_json() for e in self.elements]}


@dataclass
class ShapeWithHoles:
    shape: Shape = field(default_factory=Shape)
    holes: list[Shape] = field(default_factory=list)

    def compute_area(self) -> float:
        return abs(self.shape.compute_area()) - sum(abs(h.compute_area()) for h in self.holes)

    def to_json(self) -> dict[str, Any]:
        out = self.shape.to_json()
        if self.holes:
            out["holes"] = [h.to_json() for h in self.holes]
        return out


AnyShape = Polygon | Shape | ShapeWithHoles  # a native shape (exact arcs) or a Shapely polygon


def _segment(start: Point, end: Point) -> ShapeElement:
    return ShapeElement(ShapeElementType.LineSegment, start, end)


def polygon(points, is_path: bool = False) -> Shape:
    """From `(x, y)` vertices, with `(x, y, 1)` / `(x, y, -1)` the centre of an anticlockwise / clockwise arc from the
    previous vertex to the next, as upstream; or from a list of `ShapeElement`."""
    pts = list(points)
    if pts and isinstance(pts[0], ShapeElement):
        return Shape(pts, is_path)
    vertices = [i for i, p in enumerate(pts) if len(p) == 2 or not p[2]]
    elements = []
    for k, i in enumerate(vertices[:len(vertices) - is_path]):
        j = vertices[(k + 1) % len(vertices)]
        a, b = Point(*pts[i][:2]), Point(*pts[j][:2])
        between = pts[i + 1:j] if j > i else pts[i + 1:]
        if between:
            c = between[0]
            orientation = ShapeElementOrientation.Anticlockwise if c[2] > 0 else ShapeElementOrientation.Clockwise
            elements.append(ShapeElement(ShapeElementType.CircularArc, a, b, Point(c[0], c[1]), orientation))
        else:
            elements.append(_segment(a, b))
    return Shape(elements, is_path)


def path(points) -> Shape:
    return polygon(points, is_path=True)


def triangle(p1: Point, p2: Point, p3: Point) -> Shape:
    return polygon([(p.x, p.y) for p in (p1, p2, p3)])


def rectangle(*args: float) -> Shape:
    """`rectangle(x, y)` from the origin, or `rectangle(x_min, x_max, y_min, y_max)`."""
    x0, x1, y0, y1 = (0.0, args[0], 0.0, args[1]) if len(args) == 2 else args
    return polygon([(x0, y0), (x1, y0), (x1, y1), (x0, y1)])


def square(size_length: float) -> Shape:
    return rectangle(size_length, size_length)


def circle(radius: float, center: Point | None = None) -> Shape:
    """A full circle: one arc, exact for the solver (centred on the origin unless `center`)."""
    c = center or Point()
    start = Point(c.x + radius, c.y)
    return Shape([ShapeElement(ShapeElementType.CircularArc, start, start, c, ShapeElementOrientation.Full)])


# MARK: Shapely in and out: a Shapely polygon goes straight to the solver's JSON, a native shape comes back sampled


def from_shapely(polygon: Polygon) -> ShapeWithHoles:
    return ShapeWithHoles(_shape(polygon.exterior), [_shape(r) for r in polygon.interiors])


def to_shapely(shape: Shape | ShapeWithHoles, segments: int = ARC_SEGMENTS) -> Polygon:
    if isinstance(shape, Shape):
        return Polygon(_coords(shape, segments))
    return Polygon(_coords(shape.shape, segments), [_coords(h, segments) for h in shape.holes])


def shape_json(shape: AnyShape) -> dict[str, Any]:
    """The solver's JSON for a shape. A Shapely polygon: every ring anticlockwise, holes too, no closing vertex, Z
    dropped."""
    if not isinstance(shape, Polygon):
        return shape.to_json()
    out: dict[str, Any] = {"type": "polygon", "vertices": [{"x": x, "y": y} for x, y in _ccw(shape.exterior)]}
    if shape.interiors:
        out["holes"] = [{"type": "polygon", "vertices": [{"x": x, "y": y} for x, y in _ccw(r)]}
                        for r in shape.interiors]
    return out


def _ccw(ring) -> list[tuple[float, float]]:
    pts = [(c[0], c[1]) for c in list(ring.coords)[:-1]]
    return pts if ring.is_ccw else pts[::-1]


def _shape(ring) -> Shape:
    pts = _ccw(ring)
    return Shape([_segment(Point(*a), Point(*b)) for a, b in zip(pts, pts[1:] + pts[:1])])


def _coords(shape: Shape, segments: int) -> list[tuple[float, float]]:
    coords: list[tuple[float, float]] = []
    for e in shape.elements:
        if e.type == ShapeElementType.LineSegment:
            coords.append((e.start.x, e.start.y))
            continue
        a0 = math.atan2(e.start.y - e.center.y, e.start.x - e.center.x)
        t, r = e.sweep(), e.radius()
        n = max(2, math.ceil(abs(t) / (2 * math.pi) * segments))
        coords += [(e.center.x + r * math.cos(a0 + t * k / n), e.center.y + r * math.sin(a0 + t * k / n))
                   for k in range(n)]
    return coords
