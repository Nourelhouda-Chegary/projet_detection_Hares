"""Tests for ByteTrack cadence (fps_natif / frame_skip) and track_id stability."""

import pytest

from safesite_inference.domain import BoundingBox, Detection
from safesite_inference.tracker import PersonTracker


@pytest.mark.parametrize("frame_skip", [1, 5])
def test_tracker_effective_fps_and_id_stability(frame_skip: int) -> None:
    fps_natif = 30.0
    tracker = PersonTracker(fps_natif=fps_natif, frame_skip=frame_skip)
    assert tracker.effective_fps == max(1, round(fps_natif / frame_skip))

    observed_ids: list[int] = []
    # Simulate a person walking smoothly across 3 seconds (90 frames at 30 FPS)
    for frame_idx in range(0, 90, frame_skip):
        x = 100.0 + frame_idx * 1.5
        det = Detection(
            bbox=BoundingBox(x, 50.0, x + 80.0, 250.0),
            class_name="person",
            confidence=0.92,
        )
        tracked = tracker.update([det])
        if tracked:
            observed_ids.append(tracked[0].track_id)

    # Track ID should stabilize and remain consistent (single unique ID once initialized)
    assert len(observed_ids) > 0
    assert len(set(observed_ids)) == 1
