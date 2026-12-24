"""Boxes and circles on the ground, in feet, and the distance between them."""

from dataclasses import dataclass
from math import cos, hypot, radians, sin


@dataclass(frozen=True, slots=True)
class Box:
    """w goes along x and d along y before the box is turned."""

    x: float
    y: float
    w: float
    d: float
    turn: float = 0

    def corners(self) -> list[tuple[float, float]]:
        c, s = cos(radians(self.turn)), sin(radians(self.turn))
        half = ((-self.w / 2, -self.d / 2), (self.w / 2, -self.d / 2), (self.w / 2, self.d / 2), (-self.w / 2, self.d / 2))
        return [(self.x + px * c - py * s, self.y + px * s + py * c) for px, py in half]

    def grown(self, by: float) -> Box:
        return Box(self.x, self.y, self.w + 2 * by, self.d + 2 * by, self.turn)


@dataclass(frozen=True, slots=True)
class Circle:
    x: float
    y: float
    r: float


Shape = Box | Circle


def turned(x: float, y: float, turn: float) -> tuple[float, float]:
    """Turns a point around the origin. Positive turns go clockwise on the drawing, because y points down."""
    if turn % 360 == 0:
        return x, y
    c, s = cos(radians(turn)), sin(radians(turn))
    return x * c - y * s, x * s + y * c


def reach(shape: Shape) -> float:
    """Radius of a circle around the shape."""
    return shape.r if isinstance(shape, Circle) else hypot(shape.w, shape.d) / 2


def bounds(shape: Shape) -> tuple[float, float, float, float]:
    if isinstance(shape, Circle):
        return shape.x - shape.r, shape.y - shape.r, shape.x + shape.r, shape.y + shape.r
    points = shape.corners()
    xs, ys = [p[0] for p in points], [p[1] for p in points]
    return min(xs), min(ys), max(xs), max(ys)


def gap(a: Shape, b: Shape) -> float:
    """Free distance between two shapes in feet. Zero or less means that they touch or overlap."""
    if isinstance(a, Circle) and isinstance(b, Circle):
        return hypot(a.x - b.x, a.y - b.y) - a.r - b.r
    if isinstance(a, Circle):
        return _circle_box(a, b)  # type: ignore[arg-type]
    if isinstance(b, Circle):
        return _circle_box(b, a)
    if a.turn % 90 == 0 and b.turn % 90 == 0:
        return _straight_boxes(a, b)
    return _turned_boxes(a, b)


def _circle_box(circle: Circle, box: Box) -> float:
    x, y = turned(circle.x - box.x, circle.y - box.y, -box.turn)
    dx, dy = abs(x) - box.w / 2, abs(y) - box.d / 2
    inside = min(max(dx, dy), 0)
    return hypot(max(dx, 0), max(dy, 0)) + inside - circle.r


def _straight_boxes(a: Box, b: Box) -> float:
    aw, ad = (a.w, a.d) if a.turn % 180 == 0 else (a.d, a.w)
    bw, bd = (b.w, b.d) if b.turn % 180 == 0 else (b.d, b.w)
    dx, dy = abs(a.x - b.x) - (aw + bw) / 2, abs(a.y - b.y) - (ad + bd) / 2
    return hypot(dx, dy) if dx > 0 and dy > 0 else max(dx, dy)


def _turned_boxes(a: Box, b: Box) -> float:
    """Looks for a line that separates the boxes. If there is one, the distance is measured from corner to edge."""
    pa, pb = a.corners(), b.corners()
    best = -float("inf")
    for box in (a, b):
        for angle in (box.turn, box.turn + 90):
            ux, uy = cos(radians(angle)), sin(radians(angle))
            sa, sb = [x * ux + y * uy for x, y in pa], [x * ux + y * uy for x, y in pb]
            best = max(best, min(sb) - max(sa), min(sa) - max(sb))
    if best <= 0:
        return best
    return min(min(_to_edge(p, pb) for p in pa), min(_to_edge(p, pa) for p in pb))


def _to_edge(point: tuple[float, float], polygon: list[tuple[float, float]]) -> float:
    px, py = point
    best = float("inf")
    for (ax, ay), (bx, by) in zip(polygon, polygon[1:] + polygon[:1], strict=True):
        length = (bx - ax) ** 2 + (by - ay) ** 2
        t = max(0.0, min(1.0, ((px - ax) * (bx - ax) + (py - ay) * (by - ay)) / length))
        best = min(best, hypot(px - ax - t * (bx - ax), py - ay - t * (by - ay)))
    return best


def sticks_out(shape: Shape, box: Box) -> float:
    """How far a shape reaches over the edge of a box. Zero or less means that it is completely inside."""
    points = [(shape.x, shape.y)] if isinstance(shape, Circle) else shape.corners()
    extra = shape.r if isinstance(shape, Circle) else 0.0
    worst = -float("inf")
    for px, py in points:
        x, y = turned(px - box.x, py - box.y, -box.turn)
        worst = max(worst, abs(x) + extra - box.w / 2, abs(y) + extra - box.d / 2)
    return worst
