"""Simple in-memory JSON metrics for /metrics."""

from __future__ import annotations

import threading
import time


class ApiMetrics:
    """Thread-safe runtime counters exposed by GET /metrics."""

    def __init__(self) -> None:
        self._started_at = time.monotonic()
        self._lock = threading.Lock()
        self.requests_total = 0
        self.errors_total = 0
        self.incidents_validated = 0
        self.incidents_rejected = 0

    def inc_requests(self) -> None:
        with self._lock:
            self.requests_total += 1

    def inc_errors(self) -> None:
        with self._lock:
            self.errors_total += 1

    def inc_review(self, status: str) -> None:
        with self._lock:
            if status == "valide":
                self.incidents_validated += 1
            elif status == "rejete":
                self.incidents_rejected += 1

    def snapshot(self) -> dict[str, float | int]:
        with self._lock:
            return {
                "uptime_seconds": round(time.monotonic() - self._started_at, 2),
                "requests_total": self.requests_total,
                "errors_total": self.errors_total,
                "incidents_validated": self.incidents_validated,
                "incidents_rejected": self.incidents_rejected,
            }
