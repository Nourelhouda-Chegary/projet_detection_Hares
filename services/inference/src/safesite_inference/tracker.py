"""ByteTrack person tracker configured with effective FPS (fps_natif / frame_skip)."""

from __future__ import annotations

from dataclasses import dataclass
from types import SimpleNamespace

import numpy as np
from ultralytics.trackers.byte_tracker import BYTETracker

from safesite_inference.domain import BoundingBox, Detection, TrackedPerson


@dataclass
class _DetectionsAdapter:
    """Minimal NumPy-backed detections object compatible with Ultralytics BYTETracker."""

    xywh: np.ndarray
    conf: np.ndarray
    cls: np.ndarray

    def __len__(self) -> int:
        return int(self.conf.shape[0])

    def __getitem__(self, mask: np.ndarray) -> _DetectionsAdapter:
        return _DetectionsAdapter(
            xywh=self.xywh[mask],
            conf=self.conf[mask],
            cls=self.cls[mask],
        )


class PersonTracker:
    """Tracks person detections across frames using ByteTrack at effective cadence."""

    def __init__(
        self,
        fps_natif: float,
        frame_skip: int = 1,
        lost_track_buffer: int = 30,
        track_activation_threshold: float = 0.25,
        minimum_matching_threshold: float = 0.8,
    ) -> None:
        if fps_natif <= 0:
            raise ValueError(f"fps_natif must be > 0, got {fps_natif}")
        if frame_skip < 1:
            raise ValueError(f"frame_skip must be >= 1, got {frame_skip}")

        self.effective_fps = max(1, round(fps_natif / frame_skip))
        effective_buffer = max(1, round(lost_track_buffer * self.effective_fps / 30.0))
        args = SimpleNamespace(
            track_high_thresh=max(track_activation_threshold, 0.25),
            track_low_thresh=0.1,
            new_track_thresh=track_activation_threshold,
            track_buffer=effective_buffer,
            match_thresh=minimum_matching_threshold,
            fuse_score=True,
            gmc_method=None,
            frame_rate=self.effective_fps,
        )
        self._tracker = BYTETracker(args=args)

    def update(self, detections: list[Detection]) -> list[TrackedPerson]:
        """Update ByteTrack with person detections and return TrackedPerson list."""
        person_dets = [d for d in detections if d.class_name == "person"]
        if not person_dets:
            empty = _DetectionsAdapter(
                xywh=np.empty((0, 4), dtype=np.float32),
                conf=np.empty((0,), dtype=np.float32),
                cls=np.empty((0,), dtype=np.float32),
            )
            self._tracker.update(empty, img=None)
            return []

        xywh = np.array(
            [
                [
                    (d.bbox.x1 + d.bbox.x2) / 2.0,
                    (d.bbox.y1 + d.bbox.y2) / 2.0,
                    d.bbox.width,
                    d.bbox.height,
                ]
                for d in person_dets
            ],
            dtype=np.float32,
        )
        conf = np.array([d.confidence for d in person_dets], dtype=np.float32)
        cls = np.zeros(len(person_dets), dtype=np.float32)

        tracked = self._tracker.update(_DetectionsAdapter(xywh=xywh, conf=conf, cls=cls), img=None)
        if tracked is None or len(tracked) == 0:
            return []

        result: list[TrackedPerson] = []
        for row in tracked:
            x1, y1, x2, y2, track_id, score = (
                float(row[0]),
                float(row[1]),
                float(row[2]),
                float(row[3]),
                int(row[4]),
                float(row[5]),
            )
            result.append(
                TrackedPerson(
                    track_id=track_id,
                    bbox=BoundingBox(x1, y1, x2, y2),
                    confidence=score,
                )
            )
        return result
