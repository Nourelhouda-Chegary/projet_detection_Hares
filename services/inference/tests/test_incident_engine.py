"""Unit tests for IncidentEngine: video clock, frame-skip, flicker tolerance, and cooldown."""

import pytest

from safesite_inference.domain import (
    BoundingBox,
    IncidentEngine,
    PersonPPEStatus,
    RuleConfig,
    TrackedPerson,
    VideoFrameClock,
)


def _person(track_id: int = 1) -> TrackedPerson:
    return TrackedPerson(
        track_id=track_id, bbox=BoundingBox(0.0, 0.0, 100.0, 200.0), confidence=0.9
    )


def _status(
    track_id: int = 1, has_helmet: bool = False, has_vest: bool = True
) -> dict[int, PersonPPEStatus]:
    return {track_id: PersonPPEStatus(track_id=track_id, has_helmet=has_helmet, has_vest=has_vest)}


@pytest.mark.parametrize("frame_skip", [1, 5])
def test_three_second_violation_triggers_at_3s_with_and_without_frame_skip(frame_skip: int) -> None:
    fps = 30.0
    clock = VideoFrameClock(fps_natif=fps)
    config = RuleConfig(
        violation_duration_seconds=3.0,
        incident_cooldown_seconds=30.0,
        flicker_window_size=5,
        flicker_min_violation_ratio=0.6,
        compliance_grace_seconds=1.0,
    )
    engine = IncidentEngine(config=config, camera_id="cam_test")
    person = _person(1)

    triggered_at: list[float] = []
    # Simulate 4 seconds of video (frames 0..120)
    for frame_idx in range(0, 121, frame_skip):
        ts = clock.timestamp_for_frame(frame_idx)
        events = engine.update(
            timestamp_seconds=ts,
            frame_index=frame_idx,
            persons=[person],
            ppe_statuses=_status(1, has_helmet=False, has_vest=True),
            intrusions={},
        )
        for ev in events:
            if ev.violation_type == "no_helmet":
                triggered_at.append(ev.timestamp_seconds)

    assert len(triggered_at) == 1
    assert triggered_at[0] == pytest.approx(3.0, abs=1e-6)


def test_flicker_sliding_window_prevents_false_trigger() -> None:
    config = RuleConfig(
        violation_duration_seconds=2.0,
        flicker_window_size=5,
        flicker_min_violation_ratio=0.6,  # needs >= 3/5 violating frames
        compliance_grace_seconds=1.0,
    )
    engine = IncidentEngine(config=config)
    person = _person(1)

    # Alternate compliant / non-compliant so window ratio stays <= 0.4 or 0.6 briefly
    # Pattern: False, True, False, False, True -> ratio=0.4 < 0.6 -> never enters violation
    pattern = [False, True, False, False, True, False, False, True]
    events_all = []
    for idx, violating in enumerate(pattern):
        events = engine.update(
            timestamp_seconds=float(idx),
            frame_index=idx,
            persons=[person],
            ppe_statuses=_status(1, has_helmet=not violating, has_vest=True),
            intrusions={},
        )
        events_all.extend(events)

    assert events_all == []


def test_short_compliance_under_grace_period_does_not_reset_timer() -> None:
    config = RuleConfig(
        violation_duration_seconds=3.0,
        flicker_window_size=1,
        flicker_min_violation_ratio=1.0,
        compliance_grace_seconds=1.0,
    )
    engine = IncidentEngine(config=config)
    person = _person(1)

    # t=0.0, 1.0, 2.0: violating -> timer starts at 0.0
    # t=2.5: compliant for 0.5s (< 1.0s grace) -> timer MUST NOT reset
    # t=3.0: violating -> elapsed = 3.0 - 0.0 = 3.0 >= 3.0 -> triggers at 3.0!
    timeline = [
        (0.0, False),
        (1.0, False),
        (2.0, False),
        (2.5, True),
        (3.0, False),
    ]
    triggered = []
    for idx, (ts, has_helmet) in enumerate(timeline):
        events = engine.update(
            timestamp_seconds=ts,
            frame_index=idx,
            persons=[person],
            ppe_statuses=_status(1, has_helmet=has_helmet, has_vest=True),
            intrusions={},
        )
        triggered.extend(events)

    assert len(triggered) == 1
    assert triggered[0].timestamp_seconds == pytest.approx(3.0)


def test_long_compliance_resets_timer_and_cooldown_blocks_duplicates() -> None:
    config = RuleConfig(
        violation_duration_seconds=2.0,
        incident_cooldown_seconds=10.0,
        flicker_window_size=1,
        flicker_min_violation_ratio=1.0,
        compliance_grace_seconds=1.0,
    )
    engine = IncidentEngine(config=config)
    person = _person(1)

    # First: 0.0 violating, 1.5 compliant (>=1.0s since 0.0 -> resets!), 2.0 violating
    # Triggers at 4.0 (2.0s after reset at 2.0). Then 5.0..10.0 violating -> cooldown.
    # Triggers again at 14.0+!
    timeline = [
        (0.0, False),
        (1.5, True),  # 1.5s since last_violation(0.0) >= 1.0s -> reset
        (2.0, False),  # new start = 2.0
        (3.0, False),
        (4.0, False),  # trigger #1 at 4.0 (cooldown until 14.0)
        (6.0, False),
        (8.0, False),
        (12.0, False),  # still in cooldown (12.0 - 4.0 = 8.0 < 10.0)
        (14.0, False),  # cooldown elapsed, new start at 12.0 -> elapsed=2.0 -> trigger #2 at 14.0
    ]
    triggered = []
    for idx, (ts, has_helmet) in enumerate(timeline):
        events = engine.update(
            timestamp_seconds=ts,
            frame_index=idx,
            persons=[person],
            ppe_statuses=_status(1, has_helmet=has_helmet, has_vest=True),
            intrusions={},
        )
        triggered.extend(events)

    assert [e.timestamp_seconds for e in triggered] == [pytest.approx(4.0), pytest.approx(14.0)]
