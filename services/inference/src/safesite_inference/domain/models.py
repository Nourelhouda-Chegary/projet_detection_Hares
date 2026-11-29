"""Pure domain data structures for PPE detection, tracking, zones, and incidents."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

CanonicalClass = Literal["person", "helmet", "vest"]
ViolationType = Literal["no_helmet", "no_vest", "zone_intrusion"]


@dataclass(frozen=True, slots=True)
class BoundingBox:
    """Axis-aligned 2D bounding box in pixel coordinates."""

    x1: float
    y1: float
    x2: float
    y2: float

    @property
    def width(self) -> float:
        return max(0.0, self.x2 - self.x1)

    @property
    def height(self) -> float:
        return max(0.0, self.y2 - self.y1)

    @property
    def area(self) -> float:
        return self.width * self.height

    def bottom_center(self) -> tuple[float, float]:
        """Return the bottom-center point (feet position) of the bounding box."""
        return ((self.x1 + self.x2) / 2.0, self.y2)

    def intersection_area(self, other: BoundingBox) -> float:
        """Return the intersection area with another bounding box."""
        ix1 = max(self.x1, other.x1)
        iy1 = max(self.y1, other.y1)
        ix2 = min(self.x2, other.x2)
        iy2 = min(self.y2, other.y2)
        if ix2 <= ix1 or iy2 <= iy1:
            return 0.0
        return (ix2 - ix1) * (iy2 - iy1)


@dataclass(frozen=True, slots=True)
class Detection:
    """Single object detection mapped to one of the 3 canonical classes."""

    bbox: BoundingBox
    class_name: CanonicalClass
    confidence: float


@dataclass(frozen=True, slots=True)
class TrackedPerson:
    """Person detection with a persistent ByteTrack identifier."""

    track_id: int
    bbox: BoundingBox
    confidence: float


@dataclass(frozen=True, slots=True)
class PolygonZone:
    """Polygonal zone in source video pixel coordinates."""

    name: str
    zone_type: str
    points: tuple[tuple[float, float], ...]


@dataclass(frozen=True, slots=True)
class PersonPPEStatus:
    """Result of geometric PPE association for a tracked person."""

    track_id: int
    has_helmet: bool
    has_vest: bool
    helmet_evaluated: bool = True
    helmet_confidence: float | None = None
    vest_confidence: float | None = None


@dataclass(frozen=True, slots=True)
class RuleConfig:
    """Configurable business rules for PPE association, flicker tolerance, and incidents."""

    head_zone_ratio: float = 0.30
    torso_top_ratio: float = 0.25
    torso_bottom_ratio: float = 0.75
    min_ppe_overlap_ratio: float = 0.40
    skip_helmet_if_top_clipped: bool = True
    top_edge_margin_px: float = 5.0
    violation_duration_seconds: float = 3.0
    incident_cooldown_seconds: float = 30.0
    flicker_window_size: int = 5
    flicker_min_violation_ratio: float = 0.60
    compliance_grace_seconds: float = 1.0


@dataclass(frozen=True, slots=True)
class IncidentEvent:
    """Confirmed safety incident produced by the business rule engine."""

    camera_id: str
    violation_type: ViolationType
    track_id: int
    confidence: float
    timestamp_seconds: float
    frame_index: int
    zone_name: str | None = None
