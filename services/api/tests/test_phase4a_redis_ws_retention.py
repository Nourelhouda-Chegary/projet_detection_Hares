"""Phase 4a tests: reliable Redis BLMOVE, crash recovery, DLQ, WS ticket, and purge."""

from __future__ import annotations

import json
import os
import uuid
from datetime import UTC, datetime, timedelta
from pathlib import Path

import pytest
import redis
from fastapi.testclient import TestClient
from starlette.websockets import WebSocketDisconnect

from safesite_api.services.redis_worker import RedisQueueConsumer
from safesite_api.services.retention_service import purge_old_evidence


def test_redis_reliable_queue_idempotency_crash_recovery_and_dlq(
    app: TestClient,
    redis_client: redis.Redis,  # type: ignore[type-arg]
    admin_token: str,
) -> None:
    cam = app.post(
        "/cameras",
        json={"name": "cam_redis", "source": "/videos/r.mp4", "location": "Dock"},
        headers={"Authorization": f"Bearer {admin_token}"},
    ).json()

    pushed_ws: list[dict[str, object]] = []
    consumer = RedisQueueConsumer(
        redis_client=redis_client,
        session_factory=app.app.state.session_factory,  # type: ignore[attr-defined]
        queue_name="safesite:incidents",
        on_incident_inserted=pushed_ws.append,
    )

    ev_id = str(uuid.uuid4())
    msg = json.dumps(
        {
            "kind": "incident",
            "event_id": ev_id,
            "camera_id": cam["id"],
            "type": "no_helmet",
            "track_id": 7,
            "confidence": 0.91,
            "occurred_at": datetime.now(UTC).isoformat(),
            "video_timestamp_s": 3.0,
            "image_path": f"cam_{cam['id']}/2026-11-30/{ev_id}.jpg",
            "model_name": "melihuzunoglu/ppe-detection",
            "model_version": "v1",
        }
    )

    # 1. Normal LPUSH + BLMOVE processing
    redis_client.lpush(consumer.queue_name, msg)
    assert consumer.process_one(timeout_s=1) is True
    assert redis_client.llen(consumer.processing_queue) == 0
    assert len(pushed_ws) == 1

    # 2. Replay same event_id -> DB ignores conflict, WS NOT pushed again
    redis_client.lpush(consumer.queue_name, msg)
    assert consumer.process_one(timeout_s=1) is True
    assert len(pushed_ws) == 1

    # 3. Crash simulation: message left in :processing before DB insert
    ev_id_2 = str(uuid.uuid4())
    msg_2 = json.dumps(
        {
            "kind": "incident",
            "event_id": ev_id_2,
            "camera_id": cam["id"],
            "type": "no_vest",
            "track_id": 8,
            "confidence": 0.88,
            "occurred_at": datetime.now(UTC).isoformat(),
            "image_path": f"cam_{cam['id']}/2026-11-30/{ev_id_2}.jpg",
        }
    )
    redis_client.lpush(consumer.processing_queue, msg_2)
    assert consumer.recover_processing() == 1
    assert redis_client.llen(consumer.processing_queue) == 0
    assert len(pushed_ws) == 2

    # 4. Invalid message -> moved to dead-letter and reflected in /metrics
    redis_client.lpush(consumer.queue_name, "{not-valid-json")
    assert consumer.process_one(timeout_s=1) is True
    assert redis_client.llen(consumer.dead_letter_queue) == 1

    metrics_resp = app.get("/metrics")
    assert metrics_resp.status_code == 200
    assert metrics_resp.json()["dead_letter_queue_size"] == 1


def test_websocket_requires_valid_ticket(app: TestClient, supervisor_token: str) -> None:
    # Missing or invalid ticket must be rejected (code 1008)
    with pytest.raises(WebSocketDisconnect), app.websocket_connect("/ws/alerts"):
        pass

    with (
        pytest.raises(WebSocketDisconnect),
        app.websocket_connect("/ws/alerts?token=bad-token"),
    ):
        pass

    # Valid ticket from POST /ws/ticket succeeds
    ticket_resp = app.post(
        "/ws/ticket",
        headers={"Authorization": f"Bearer {supervisor_token}"},
    )
    assert ticket_resp.status_code == 200
    ticket = ticket_resp.json()["ticket"]

    with app.websocket_connect(f"/ws/alerts?token={ticket}") as ws:
        assert ws is not None


def test_retention_purge_deletes_only_old_files(tmp_path: Path) -> None:
    storage = tmp_path / "incidents"
    storage.mkdir()
    gitkeep = storage / ".gitkeep"
    gitkeep.write_text("", encoding="utf-8")

    old_file = storage / "old.jpg"
    old_file.write_bytes(b"old")
    old_ts = (datetime.now(UTC) - timedelta(days=35)).timestamp()
    os.utime(old_file, (old_ts, old_ts))

    new_file = storage / "new.jpg"
    new_file.write_bytes(b"new")

    deleted = purge_old_evidence(storage, retention_days=30)
    assert deleted == 1
    assert not old_file.exists()
    assert new_file.exists()
    assert gitkeep.exists()
