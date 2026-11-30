"""Tests for JWT/internal secret validation, login rate limiting, health, and metrics."""

import uuid
from datetime import UTC, datetime

import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError

from safesite_api.infrastructure.config import Settings


def test_settings_refuses_default_or_same_secrets() -> None:
    with pytest.raises(ValidationError):
        Settings(
            JWT_SECRET_KEY="change-me-in-production-use-a-long-random-string",
            INTERNAL_API_TOKEN="distinct-internal-secret-token-32",
        )
    with pytest.raises(ValidationError):
        Settings(
            JWT_SECRET_KEY="same-secret-value-at-least-32-chars",
            INTERNAL_API_TOKEN="same-secret-value-at-least-32-chars",
        )


def test_login_and_rate_limiting(app: TestClient) -> None:
    ok = app.post(
        "/auth/login",
        json={"email": "admin@test.local", "password": "AdminPassword123!"},
    )
    assert ok.status_code == 200
    assert ok.json()["user"]["role"] == "admin"

    for _ in range(5):
        bad = app.post(
            "/auth/login",
            json={"email": "admin@test.local", "password": "wrong"},
        )
        assert bad.status_code == 401

    blocked = app.post(
        "/auth/login",
        json={"email": "admin@test.local", "password": "AdminPassword123!"},
    )
    assert blocked.status_code == 429


def test_health_metrics_and_internal_endpoints(app: TestClient, admin_token: str) -> None:
    h = app.get("/health")
    assert h.status_code == 200
    assert h.json() == {"status": "ok"}

    m = app.get("/metrics")
    assert m.status_code == 200
    assert "dead_letter_queue_size" in m.json()

    cam = app.post(
        "/cameras",
        json={"name": "cam_int", "source": "/videos/int.mp4", "location": "Gate"},
        headers={"Authorization": f"Bearer {admin_token}"},
    ).json()

    assert app.get("/internal/cameras-config").status_code == 401
    cfg_resp = app.get(
        "/internal/cameras-config",
        headers={"X-Internal-Token": "pytest-internal-api-token-distinct-32!"},
    )
    assert cfg_resp.status_code == 200
    assert len(cfg_resp.json()) == 1

    batch_id = str(uuid.uuid4())
    payload = {
        "batch_id": batch_id,
        "camera_id": cam["id"],
        "bucket_hour": datetime.now(UTC).isoformat(),
        "persons_observed": 10,
        "persons_in_violation": 2,
    }
    assert (
        app.post(
            "/internal/counters",
            json=payload,
            headers={"X-Internal-Token": "pytest-internal-api-token-distinct-32!"},
        ).json()["applied"]
        is True
    )
    assert (
        app.post(
            "/internal/counters",
            json=payload,
            headers={"X-Internal-Token": "pytest-internal-api-token-distinct-32!"},
        ).json()["applied"]
        is False
    )
