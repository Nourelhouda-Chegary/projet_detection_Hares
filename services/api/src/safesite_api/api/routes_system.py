"""Stats, internal inference endpoints, health, and metrics."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Annotated

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import select, text
from sqlalchemy.orm import Session

from safesite_api.api.deps import get_current_user, get_db, get_settings
from safesite_api.api.schemas import StatsOut
from safesite_api.infrastructure.config import Settings
from safesite_api.infrastructure.db.models import CameraModel, UserModel, ZoneModel
from safesite_api.services.counter_service import apply_counter_batch_idempotent
from safesite_api.services.stats_service import get_dashboard_stats

router = APIRouter(tags=["system"])


class CounterBatchIn(BaseModel):
    batch_id: uuid.UUID
    camera_id: int
    bucket_hour: datetime
    persons_observed: int = Field(ge=0)
    persons_in_violation: int = Field(ge=0)


class InternalZoneOut(BaseModel):
    id: int
    name: str
    zone_type: str
    points: list[list[float]]


class InternalCameraConfigOut(BaseModel):
    id: int
    name: str
    source: str
    location: str
    is_active: bool
    zones: list[InternalZoneOut]


def _require_internal_token(
    x_internal_token: Annotated[str | None, Header()] = None,
    settings: Settings = Depends(get_settings),  # noqa: B008
) -> None:
    if not x_internal_token or x_internal_token != settings.internal_api_token:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid internal API token",
        )


@router.get("/stats", response_model=StatsOut)
def read_stats(
    _: UserModel = Depends(get_current_user),  # noqa: B008
    db: Session = Depends(get_db),  # noqa: B008
) -> StatsOut:
    data = get_dashboard_stats(db)
    return StatsOut.model_validate(data)


@router.get("/internal/cameras-config", response_model=list[InternalCameraConfigOut])
def get_internal_cameras_config(
    _: None = Depends(_require_internal_token),  # noqa: B008
    db: Session = Depends(get_db),  # noqa: B008
) -> list[InternalCameraConfigOut]:
    cameras = db.scalars(select(CameraModel).where(CameraModel.is_active.is_(True))).all()
    result: list[InternalCameraConfigOut] = []
    for cam in cameras:
        zones = db.scalars(select(ZoneModel).where(ZoneModel.camera_id == cam.id)).all()
        result.append(
            InternalCameraConfigOut(
                id=cam.id,
                name=cam.name,
                source=cam.source,
                location=cam.location,
                is_active=cam.is_active,
                zones=[
                    InternalZoneOut(
                        id=z.id,
                        name=z.name,
                        zone_type=z.zone_type,
                        points=z.polygon_json,
                    )
                    for z in zones
                ],
            )
        )
    return result


@router.post("/internal/counters")
def ingest_camera_counters(
    payload: CounterBatchIn,
    _: None = Depends(_require_internal_token),  # noqa: B008
    db: Session = Depends(get_db),  # noqa: B008
) -> dict[str, object]:
    applied = apply_counter_batch_idempotent(
        db,
        batch_id=payload.batch_id,
        camera_id=payload.camera_id,
        bucket_hour=payload.bucket_hour,
        persons_observed=payload.persons_observed,
        persons_in_violation=payload.persons_in_violation,
    )
    return {"applied": applied, "batch_id": str(payload.batch_id)}


@router.get("/health")
def health(db: Session = Depends(get_db)) -> dict[str, str]:  # noqa: B008
    db.execute(text("SELECT 1"))
    return {"status": "ok"}


@router.get("/metrics")
def metrics(request: Request) -> dict[str, float | int]:
    snap = dict(request.app.state.metrics.snapshot())
    redis_client = getattr(request.app.state, "redis_client", None)
    dlq_key = f"{request.app.state.settings.redis_incident_queue}:dead-letter"
    dlq_size = 0
    if redis_client is not None:
        try:
            dlq_size = int(redis_client.llen(dlq_key))
        except Exception:
            dlq_size = -1
    snap["dead_letter_queue_size"] = dlq_size
    return snap
