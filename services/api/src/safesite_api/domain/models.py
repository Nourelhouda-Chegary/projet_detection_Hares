"""Pure domain types and validation rules for SafeSite API."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal
from urllib.parse import urlparse, urlunparse

UserRole = Literal["admin", "superviseur"]
IncidentStatus = Literal["nouveau", "valide", "rejete"]
ViolationType = Literal["no_helmet", "no_vest", "zone_intrusion"]

VALID_ROLES: frozenset[str] = frozenset({"admin", "superviseur"})
VALID_INCIDENT_STATUSES: frozenset[str] = frozenset({"nouveau", "valide", "rejete"})
VALID_VIOLATION_TYPES: frozenset[str] = frozenset({"no_helmet", "no_vest", "zone_intrusion"})


def validate_normalized_polygon(points: list[tuple[float, float]]) -> list[tuple[float, float]]:
    """Validate that a polygon has >= 3 points with normalized coordinates in [0.0, 1.0]."""
    if len(points) < 3:
        raise ValueError("A polygonal zone requires at least 3 points")
    for x, y in points:
        if not (0.0 <= x <= 1.0 and 0.0 <= y <= 1.0):
            raise ValueError(
                f"Polygon coordinates must be normalized in [0.0, 1.0], got ({x}, {y})"
            )
    return points


def mask_source_credentials(source: str) -> str:
    """Mask user/password credentials in camera stream URLs (e.g. RTSP/HTTP)."""
    parsed = urlparse(source)
    if not parsed.scheme or (parsed.username is None and parsed.password is None):
        return source
    host = parsed.hostname or ""
    port_part = f":{parsed.port}" if parsed.port is not None else ""
    masked_netloc = f"***:***@{host}{port_part}"
    return urlunparse(
        (parsed.scheme, masked_netloc, parsed.path, parsed.params, parsed.query, parsed.fragment)
    )


@dataclass(frozen=True, slots=True)
class CounterAggregate:
    """Observed persons and persons in violation aggregated from camera_counters."""

    persons_observed: int
    persons_in_violation: int
