"""Stateful incident engine with duration threshold, flicker tolerance, and cooldown."""

from __future__ import annotations

from collections import deque
from dataclasses import dataclass, field

from safesite_inference.domain.models import (
    IncidentEvent,
    PersonPPEStatus,
    PolygonZone,
    RuleConfig,
    TrackedPerson,
    ViolationType,
)


@dataclass(slots=True)
class _ViolationState:
    recent_observations: deque[bool]
    violation_start_ts: float | None = None
    last_violation_ts: float | None = None
    last_incident_ts: float | None = None


@dataclass(slots=True)
class IncidentEngine:
    """Evaluates tracked persons against PPE and zone rules to emit confirmed incidents."""

    config: RuleConfig
    camera_id: str = "cli"
    _states: dict[tuple[int, ViolationType], _ViolationState] = field(
        default_factory=dict, init=False, repr=False
    )

    def update(
        self,
        timestamp_seconds: float,
        frame_index: int,
        persons: list[TrackedPerson],
        ppe_statuses: dict[int, PersonPPEStatus],
        intrusions: dict[int, list[PolygonZone]],
    ) -> list[IncidentEvent]:
        """Advance state for the current frame timestamp and return newly confirmed incidents."""
        events: list[IncidentEvent] = []

        for person in persons:
            status = ppe_statuses.get(person.track_id)
            entered_zones = intrusions.get(person.track_id, [])

            checks: list[tuple[ViolationType, bool, str | None]] = [
                (
                    "no_helmet",
                    status is not None and status.helmet_evaluated and not status.has_helmet,
                    None,
                ),
                ("no_vest", status is not None and not status.has_vest, None),
                (
                    "zone_intrusion",
                    len(entered_zones) > 0,
                    entered_zones[0].name if entered_zones else None,
                ),
            ]

            for vtype, raw_violating, zone_name in checks:
                event = self._evaluate_single(
                    track_id=person.track_id,
                    violation_type=vtype,
                    raw_violating=raw_violating,
                    confidence=person.confidence,
                    timestamp_seconds=timestamp_seconds,
                    frame_index=frame_index,
                    zone_name=zone_name,
                )
                if event is not None:
                    events.append(event)

        return events

    def _evaluate_single(
        self,
        track_id: int,
        violation_type: ViolationType,
        raw_violating: bool,
        confidence: float,
        timestamp_seconds: float,
        frame_index: int,
        zone_name: str | None,
    ) -> IncidentEvent | None:
        key = (track_id, violation_type)
        state = self._states.get(key)
        if state is None:
            state = _ViolationState(
                recent_observations=deque(maxlen=max(1, self.config.flicker_window_size))
            )
            self._states[key] = state

        state.recent_observations.append(raw_violating)
        ratio = sum(state.recent_observations) / len(state.recent_observations)
        is_violating = ratio >= self.config.flicker_min_violation_ratio

        if is_violating:
            if state.violation_start_ts is None:
                state.violation_start_ts = timestamp_seconds
            state.last_violation_ts = timestamp_seconds

            elapsed = timestamp_seconds - state.violation_start_ts
            if elapsed >= self.config.violation_duration_seconds:
                in_cooldown = (
                    state.last_incident_ts is not None
                    and (timestamp_seconds - state.last_incident_ts)
                    < self.config.incident_cooldown_seconds
                )
                if not in_cooldown:
                    state.last_incident_ts = timestamp_seconds
                    state.violation_start_ts = None
                    return IncidentEvent(
                        camera_id=self.camera_id,
                        violation_type=violation_type,
                        track_id=track_id,
                        confidence=confidence,
                        timestamp_seconds=timestamp_seconds,
                        frame_index=frame_index,
                        zone_name=zone_name,
                    )
            return None

        # Compliant according to sliding window: reset only if grace period elapsed
        if state.violation_start_ts is not None and state.last_violation_ts is not None:
            compliant_duration = timestamp_seconds - state.last_violation_ts
            if compliant_duration >= self.config.compliance_grace_seconds:
                state.violation_start_ts = None

        return None
