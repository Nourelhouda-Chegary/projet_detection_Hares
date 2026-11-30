"""Reliable Redis BLMOVE worker for incidents and counter batches."""

from __future__ import annotations

import json
import threading
import uuid
from collections.abc import Callable
from datetime import datetime
from typing import Any

import redis
import structlog
from pydantic import BaseModel, Field, ValidationError
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session, sessionmaker

from safesite_api.services.counter_service import apply_counter_batch_idempotent
from safesite_api.services.incident_service import insert_incident_idempotent

logger = structlog.get_logger(__name__)


class RedisIncidentMessage(BaseModel):
    kind: str = "incident"
    event_id: uuid.UUID
    camera_id: int
    zone_id: int | None = None
    type: str
    track_id: int
    confidence: float
    occurred_at: datetime
    video_timestamp_s: float | None = None
    image_path: str
    bbox: dict[str, float] | list[float] | None = None
    model_name: str = ""
    model_version: str = ""


class RedisCounterBatchMessage(BaseModel):
    kind: str = "counter_batch"
    batch_id: uuid.UUID
    camera_id: int
    bucket_hour: datetime
    persons_observed: int = Field(ge=0)
    persons_in_violation: int = Field(ge=0)


class RedisQueueConsumer:
    """Reliable Redis consumer using BLMOVE -> :processing -> DB -> LREM / :dead-letter."""

    def __init__(
        self,
        *,
        redis_client: redis.Redis,  # type: ignore[type-arg]
        session_factory: sessionmaker[Session],
        queue_name: str = "safesite:incidents",
        on_incident_inserted: Callable[[dict[str, Any]], None] | None = None,
    ) -> None:
        self._redis = redis_client
        self._session_factory = session_factory
        self.queue_name = queue_name
        self.processing_queue = f"{queue_name}:processing"
        self.dead_letter_queue = f"{queue_name}:dead-letter"
        self._on_incident_inserted = on_incident_inserted
        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None

    def recover_processing(self) -> int:
        """Re-process any leftover messages in :processing from a prior crash."""
        items = self._redis.lrange(self.processing_queue, 0, -1)
        count = 0
        for raw_bytes in items:
            raw = (
                raw_bytes.decode("utf-8")
                if isinstance(raw_bytes, (bytes, bytearray))
                else str(raw_bytes)
            )
            self.process_raw_message(raw)
            count += 1
        return count

    def process_one(self, timeout_s: int = 1) -> bool:
        """Atomically move one message from main queue to :processing and handle it."""
        raw_bytes = self._redis.blmove(
            self.queue_name,
            self.processing_queue,
            timeout=timeout_s,
            src="RIGHT",
            dest="LEFT",
        )
        if raw_bytes is None:
            return False
        raw = (
            raw_bytes.decode("utf-8")
            if isinstance(raw_bytes, (bytes, bytearray))
            else str(raw_bytes)
        )
        self.process_raw_message(raw)
        return True

    def process_raw_message(self, raw: str) -> None:
        """Parse, persist idempotently, and ack (:processing LREM) or dead-letter."""
        try:
            payload = json.loads(raw)
            if not isinstance(payload, dict):
                raise ValueError("Payload must be a JSON object")
            kind = payload.get("kind", "incident")
            if kind == "counter_batch":
                msg_c = RedisCounterBatchMessage.model_validate(payload)
                with self._session_factory() as session:
                    apply_counter_batch_idempotent(
                        session,
                        batch_id=msg_c.batch_id,
                        camera_id=msg_c.camera_id,
                        bucket_hour=msg_c.bucket_hour,
                        persons_observed=msg_c.persons_observed,
                        persons_in_violation=msg_c.persons_in_violation,
                    )
            elif kind == "incident":
                msg_i = RedisIncidentMessage.model_validate(payload)
                with self._session_factory() as session:
                    inserted = insert_incident_idempotent(
                        session,
                        event_id=msg_i.event_id,
                        camera_id=msg_i.camera_id,
                        zone_id=msg_i.zone_id,
                        incident_type=msg_i.type,
                        track_id=msg_i.track_id,
                        confidence=msg_i.confidence,
                        occurred_at=msg_i.occurred_at,
                        video_timestamp_s=msg_i.video_timestamp_s,
                        image_path=msg_i.image_path,
                        bbox=msg_i.bbox,
                        model_name=msg_i.model_name,
                        model_version=msg_i.model_version,
                    )
                if inserted and self._on_incident_inserted is not None:
                    self._on_incident_inserted(
                        {
                            "event_id": str(msg_i.event_id),
                            "camera_id": msg_i.camera_id,
                            "zone_id": msg_i.zone_id,
                            "type": msg_i.type,
                            "track_id": msg_i.track_id,
                            "confidence": msg_i.confidence,
                            "occurred_at": msg_i.occurred_at.isoformat(),
                            "video_timestamp_s": msg_i.video_timestamp_s,
                            "image_path": msg_i.image_path,
                            "model_name": msg_i.model_name,
                            "model_version": msg_i.model_version,
                        }
                    )
            else:
                raise ValueError(f"Unknown message kind: {kind}")
        except (json.JSONDecodeError, ValidationError, ValueError, IntegrityError) as exc:
            logger.warning("redis_message_dead_lettered", error=str(exc))
            self._redis.lpush(self.dead_letter_queue, raw)
            self._redis.lrem(self.processing_queue, 1, raw)
            return

        self._redis.lrem(self.processing_queue, 1, raw)

    def start_background(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(target=self._run_loop, daemon=True, name="redis-worker")
        self._thread.start()

    def stop_background(self) -> None:
        self._stop_event.set()
        if self._thread is not None:
            self._thread.join(timeout=5.0)

    def _run_loop(self) -> None:
        try:
            recovered = self.recover_processing()
            if recovered:
                logger.info("redis_processing_recovered", count=recovered)
        except Exception as exc:
            logger.error("redis_recovery_failed", error=str(exc))

        while not self._stop_event.is_set():
            try:
                self.process_one(timeout_s=1)
            except Exception as exc:
                logger.error("redis_worker_error", error=str(exc))
                self._stop_event.wait(1.0)
