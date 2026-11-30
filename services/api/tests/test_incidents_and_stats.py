"""Integration tests for incident idempotency, filters, review, signed URLs, and stats."""

import uuid
from datetime import UTC, datetime, timedelta

import jwt
from fastapi.testclient import TestClient
from sqlalchemy.orm import Session

from safesite_api.infrastructure.config import Settings
from safesite_api.infrastructure.db.models import CameraCounterModel
from safesite_api.services.incident_service import insert_incident_idempotent


def test_incident_idempotency_filters_review_signed_url_and_stats(
    app: TestClient,
    db_session: Session,
    settings: Settings,
    admin_token: str,
    supervisor_token: str,
) -> None:
    cam = app.post(
        "/cameras",
        json={"name": "cam_zone_a", "source": "/videos/a.mp4", "location": "Zone A"},
        headers={"Authorization": f"Bearer {admin_token}"},
    ).json()

    # Prepare a fake proof image on shared storage
    rel_img = "cam_zone_a/proof_1.jpg"
    img_file = settings.incidents_storage_dir / rel_img
    img_file.parent.mkdir(parents=True, exist_ok=True)
    img_file.write_bytes(b"fake-jpeg-bytes")

    ev_id = uuid.uuid4()
    now = datetime.now(UTC)
    inserted_first = insert_incident_idempotent(
        db_session,
        event_id=ev_id,
        camera_id=cam["id"],
        zone_id=None,
        incident_type="no_helmet",
        track_id=1,
        confidence=0.92,
        occurred_at=now,
        video_timestamp_s=3.0,
        image_path=rel_img,
        bbox={"x1": 10.0, "y1": 20.0, "x2": 100.0, "y2": 200.0},
        model_name="melihuzunoglu/ppe-detection",
        model_version="v1",
    )
    inserted_second = insert_incident_idempotent(
        db_session,
        event_id=ev_id,
        camera_id=cam["id"],
        zone_id=None,
        incident_type="no_helmet",
        track_id=1,
        confidence=0.92,
        occurred_at=now,
        video_timestamp_s=3.0,
        image_path=rel_img,
        bbox={"x1": 10.0, "y1": 20.0, "x2": 100.0, "y2": 200.0},
        model_name="melihuzunoglu/ppe-detection",
        model_version="v1",
    )
    assert inserted_first is True
    assert inserted_second is False

    # Filter & pagination check
    resp = app.get(
        "/incidents",
        params={"type": "no_helmet", "camera_name": "cam_zone_a", "status": "nouveau", "limit": 10},
        headers={"Authorization": f"Bearer {supervisor_token}"},
    )
    assert resp.status_code == 200
    body = resp.json()
    assert body["total"] == 1
    assert len(body["items"]) == 1
    inc_id = body["items"][0]["id"]

    # Supervisor validates the incident
    patch_resp = app.patch(
        f"/incidents/{inc_id}",
        json={"status": "valide"},
        headers={"Authorization": f"Bearer {supervisor_token}"},
    )
    assert patch_resp.status_code == 200
    assert patch_resp.json()["status"] == "valide"
    assert patch_resp.json()["reviewed_by"] is not None

    # Signed image URL + protected serving + anti-traversal
    url_resp = app.get(
        f"/incidents/{inc_id}/image-url",
        headers={"Authorization": f"Bearer {supervisor_token}"},
    )
    assert url_resp.status_code == 200
    signed_url = url_resp.json()["url"]

    img_ok = app.get(signed_url)
    assert img_ok.status_code == 200
    assert img_ok.content == b"fake-jpeg-bytes"

    img_bad_tok = app.get(f"/storage/incidents/{rel_img}?token=invalid")
    assert img_bad_tok.status_code == 401

    # Expired signed URL token -> 401
    expired_tok = jwt.encode(
        {
            "path": rel_img,
            "purpose": "image",
            "exp": datetime.now(UTC) - timedelta(seconds=10),
        },
        settings.jwt_secret_key,
        algorithm=settings.jwt_algorithm,
    )
    img_expired = app.get(f"/storage/incidents/{rel_img}?token={expired_tok}")
    assert img_expired.status_code == 401

    # Path traversal with a valid signed token -> 403/404 (never serves outside storage)
    outside_secret = settings.incidents_storage_dir.parent / "secret.txt"
    outside_secret.write_text("do-not-leak", encoding="utf-8")
    trav_rel = "../secret.txt"
    trav_tok = jwt.encode(
        {
            "path": trav_rel,
            "purpose": "image",
            "exp": datetime.now(UTC) + timedelta(seconds=60),
        },
        settings.jwt_secret_key,
        algorithm=settings.jwt_algorithm,
    )
    img_trav = app.get(f"/storage/incidents/{trav_rel}?token={trav_tok}")
    assert img_trav.status_code in (401, 403, 404)

    # Stats from camera_counters
    bucket = now.replace(minute=0, second=0, microsecond=0) - timedelta(hours=1)
    db_session.add(
        CameraCounterModel(
            camera_id=cam["id"],
            bucket_hour=bucket,
            persons_observed=100,
            persons_in_violation=20,
        )
    )
    db_session.commit()

    stats_resp = app.get("/stats", headers={"Authorization": f"Bearer {supervisor_token}"})
    assert stats_resp.status_code == 200
    stats = stats_resp.json()
    assert stats["persons_observed"] == 100
    assert stats["persons_in_violation"] == 20
    assert stats["compliance_rate"] == 0.8
    assert stats["by_status"]["valide"] == 1
