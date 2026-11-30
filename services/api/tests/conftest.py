"""Pytest fixtures for SafeSite API integration tests against real PostgreSQL 16 & Redis."""

from __future__ import annotations

import os
from collections.abc import Generator
from pathlib import Path
from urllib.parse import urlparse, urlunparse

import psycopg
import pytest
import redis
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient
from sqlalchemy import text
from sqlalchemy.orm import Session

from safesite_api.api.main import create_app
from safesite_api.infrastructure.config import Settings
from safesite_api.infrastructure.db.models import UserModel
from safesite_api.infrastructure.security import hash_password

DEFAULT_TEST_DB_URL = (
    "postgresql+psycopg://safesite:safesite_dev_password@localhost:5432/safesite_test"
)
DEFAULT_TEST_REDIS_URL = "redis://localhost:6379/1"
TEST_JWT_SECRET = "pytest-super-secret-jwt-key-32-bytes!"
TEST_INTERNAL_TOKEN = "pytest-internal-api-token-distinct-32!"


def _ensure_test_database_exists(db_url: str) -> None:
    """Create the target test database if it does not exist yet."""
    parsed = urlparse(db_url.replace("postgresql+psycopg://", "postgresql://"))
    target_db = parsed.path.lstrip("/")
    admin_url = urlunparse(("postgresql", parsed.netloc, "/postgres", "", "", ""))
    with psycopg.connect(admin_url, autocommit=True) as conn, conn.cursor() as cur:
        cur.execute("SELECT 1 FROM pg_database WHERE datname = %s", (target_db,))
        if cur.fetchone() is None:
            cur.execute(f'CREATE DATABASE "{target_db}"')


def get_alembic_config(db_url: str) -> Config:
    api_root = Path(__file__).resolve().parents[1]
    cfg = Config(str(api_root / "alembic.ini"))
    cfg.set_main_option("script_location", str(api_root / "alembic"))
    cfg.set_main_option("sqlalchemy.url", db_url)
    return cfg


@pytest.fixture(scope="session")
def test_db_url() -> str:
    url = os.environ.get("DATABASE_URL", DEFAULT_TEST_DB_URL)
    _ensure_test_database_exists(url)
    os.environ["DATABASE_URL"] = url
    command.upgrade(get_alembic_config(url), "head")
    return url


@pytest.fixture(scope="session")
def test_redis_url() -> str:
    return os.environ.get("REDIS_URL", DEFAULT_TEST_REDIS_URL)


@pytest.fixture()
def settings(test_db_url: str, test_redis_url: str, tmp_path: Path) -> Settings:
    storage_dir = tmp_path / "incidents"
    storage_dir.mkdir(parents=True, exist_ok=True)
    return Settings(
        DATABASE_URL=test_db_url,
        REDIS_URL=test_redis_url,
        ENABLE_REDIS_WORKER=False,
        JWT_SECRET_KEY=TEST_JWT_SECRET,
        INTERNAL_API_TOKEN=TEST_INTERNAL_TOKEN,
        INCIDENTS_STORAGE_DIR=storage_dir,
        ADMIN_EMAIL="admin@test.local",
        ADMIN_PASSWORD="AdminPassword123!",
        ADMIN_NAME="Admin Test",
        CORS_ORIGINS="http://localhost:5173",
    )


@pytest.fixture()
def redis_client(test_redis_url: str) -> Generator[redis.Redis, None, None]:  # type: ignore[type-arg]
    client = redis.Redis.from_url(test_redis_url)
    client.flushdb()
    yield client
    client.flushdb()
    client.close()


@pytest.fixture()
def app(settings: Settings) -> Generator[TestClient, None, None]:
    application = create_app(settings)
    with application.state.session_factory() as session:
        session.execute(
            text(
                "TRUNCATE TABLE applied_counter_batches, notifications, camera_counters, "
                "incidents, zones, cameras, users RESTART IDENTITY CASCADE"
            )
        )
        session.commit()
    with TestClient(application) as client:
        yield client


@pytest.fixture()
def db_session(app: TestClient) -> Generator[Session, None, None]:
    session_factory = app.app.state.session_factory  # type: ignore[attr-defined]
    with session_factory() as session:
        yield session


@pytest.fixture()
def admin_token(app: TestClient) -> str:
    resp = app.post(
        "/auth/login",
        json={"email": "admin@test.local", "password": "AdminPassword123!"},
    )
    assert resp.status_code == 200
    return str(resp.json()["access_token"])


@pytest.fixture()
def supervisor_token(app: TestClient, db_session: Session) -> str:
    sup = UserModel(
        name="Sup Test",
        email="sup@test.local",
        hashed_password=hash_password("SupPassword123!"),
        role="superviseur",
    )
    db_session.add(sup)
    db_session.commit()
    resp = app.post(
        "/auth/login",
        json={"email": "sup@test.local", "password": "SupPassword123!"},
    )
    assert resp.status_code == 200
    return str(resp.json()["access_token"])
