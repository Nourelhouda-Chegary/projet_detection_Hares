"""Unit tests for polygonal zone intrusion detection."""

from safesite_inference.domain import (
    BoundingBox,
    PolygonZone,
    TrackedPerson,
    check_zone_intrusions,
    point_in_polygon,
)


def test_point_in_polygon_basic_and_boundary() -> None:
    square = ((0.0, 0.0), (100.0, 0.0), (100.0, 100.0), (0.0, 100.0))
    assert point_in_polygon((50.0, 50.0), square) is True
    assert point_in_polygon((0.0, 50.0), square) is True
    assert point_in_polygon((150.0, 50.0), square) is False


def test_check_zone_intrusions_uses_feet_point() -> None:
    zone = PolygonZone(
        name="crane_area",
        zone_type="forbidden",
        points=((100.0, 100.0), (300.0, 100.0), (300.0, 300.0), (100.0, 300.0)),
    )
    # Feet at (200, 250) -> inside
    p_in = TrackedPerson(track_id=1, bbox=BoundingBox(150.0, 50.0, 250.0, 250.0), confidence=0.9)
    # Head inside, but feet at (200, 350) -> outside
    p_out = TrackedPerson(track_id=2, bbox=BoundingBox(150.0, 150.0, 250.0, 350.0), confidence=0.9)

    intrusions = check_zone_intrusions([p_in, p_out], [zone])
    assert 1 in intrusions
    assert intrusions[1][0].name == "crane_area"
    assert 2 not in intrusions
