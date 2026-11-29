"""Pure-Python polygonal zone intrusion detection using the feet point."""

from __future__ import annotations

from safesite_inference.domain.models import PolygonZone, TrackedPerson


def _point_on_segment(
    px: float,
    py: float,
    ax: float,
    ay: float,
    bx: float,
    by: float,
    eps: float = 1e-9,
) -> bool:
    cross = (px - ax) * (by - ay) - (py - ay) * (bx - ax)
    if abs(cross) > eps:
        return False
    return (
        min(ax, bx) - eps <= px <= max(ax, bx) + eps
        and min(ay, by) - eps <= py <= max(ay, by) + eps
    )


def point_in_polygon(
    point: tuple[float, float],
    polygon: tuple[tuple[float, float], ...],
) -> bool:
    """Return True if point is inside or on the boundary of the polygon."""
    if len(polygon) < 3:
        return False

    px, py = point
    inside = False
    n = len(polygon)
    for i in range(n):
        ax, ay = polygon[i]
        bx, by = polygon[(i + 1) % n]
        if _point_on_segment(px, py, ax, ay, bx, by):
            return True
        if (ay > py) != (by > py):
            x_intersect = (bx - ax) * (py - ay) / (by - ay) + ax
            if px < x_intersect:
                inside = not inside
    return inside


def check_zone_intrusions(
    persons: list[TrackedPerson],
    zones: list[PolygonZone],
) -> dict[int, list[PolygonZone]]:
    """Return forbidden zones entered by each tracked person (feet point)."""
    forbidden_zones = [z for z in zones if z.zone_type == "forbidden"]
    intrusions: dict[int, list[PolygonZone]] = {}
    for person in persons:
        feet = person.bbox.bottom_center()
        entered = [zone for zone in forbidden_zones if point_in_polygon(feet, zone.points)]
        if entered:
            intrusions[person.track_id] = entered
    return intrusions
