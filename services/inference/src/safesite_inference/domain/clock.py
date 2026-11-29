"""Injectable time sources for video files (frame-based) and live streams."""

from __future__ import annotations

import time
from dataclasses import dataclass
from typing import Protocol


class Clock(Protocol):
    """Protocol for obtaining timestamps in seconds."""

    def timestamp_for_frame(self, frame_index: int) -> float:
        """Return timestamp in seconds for the given source frame index."""
        ...


@dataclass(frozen=True, slots=True)
class VideoFrameClock:
    """Deterministic clock based on native video FPS: timestamp = frame_index / fps_natif."""

    fps_natif: float

    def __post_init__(self) -> None:
        if self.fps_natif <= 0:
            raise ValueError(f"fps_natif must be > 0, got {self.fps_natif}")

    def timestamp_for_frame(self, frame_index: int) -> float:
        """Compute exact video timestamp regardless of frame-skipping."""
        if frame_index < 0:
            raise ValueError(f"frame_index must be >= 0, got {frame_index}")
        return frame_index / self.fps_natif


class WallClock:
    """Monotonic wall-clock time source for live camera/RTSP streams."""

    def __init__(self, start_time: float | None = None) -> None:
        self._start = time.monotonic() if start_time is None else start_time

    def timestamp_for_frame(self, frame_index: int) -> float:
        """Return elapsed monotonic seconds since stream start."""
        _ = frame_index
        return time.monotonic() - self._start
