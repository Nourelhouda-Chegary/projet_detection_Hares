"""Isolated business domain logic for PPE detection, tracking, and zone rules."""

from safesite_inference.domain.clock import Clock, VideoFrameClock, WallClock
from safesite_inference.domain.incident_engine import IncidentEngine
from safesite_inference.domain.models import (
    BoundingBox,
    CanonicalClass,
    Detection,
    IncidentEvent,
    PersonPPEStatus,
    PolygonZone,
    RuleConfig,
    TrackedPerson,
    ViolationType,
)
from safesite_inference.domain.ppe_association import (
    associate_ppe,
    head_region,
    overlap_ratio,
    torso_region,
)
from safesite_inference.domain.zones import check_zone_intrusions, point_in_polygon

__all__ = [
    "BoundingBox",
    "CanonicalClass",
    "Clock",
    "Detection",
    "IncidentEngine",
    "IncidentEvent",
    "PersonPPEStatus",
    "PolygonZone",
    "RuleConfig",
    "TrackedPerson",
    "VideoFrameClock",
    "ViolationType",
    "WallClock",
    "associate_ppe",
    "check_zone_intrusions",
    "head_region",
    "overlap_ratio",
    "point_in_polygon",
    "torso_region",
]
