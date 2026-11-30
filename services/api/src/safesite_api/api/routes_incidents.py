"""Incidents query, review, signed image URL generation, and protected image serving."""

from __future__ import annotations

from datetime import datetime
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from safesite_api.api.deps import (
    get_current_user,
    get_db,
    get_settings,
    require_supervisor_or_admin,
)
from safesite_api.api.schemas import (
    IncidentListResponse,
    IncidentOut,
    IncidentReviewRequest,
    SignedUrlResponse,
)
from safesite_api.infrastructure.config import Settings
from safesite_api.infrastructure.db.models import IncidentModel, UserModel
from safesite_api.infrastructure.security import (
    create_signed_path_token,
    verify_signed_path_token,
)
from safesite_api.services.incident_service import list_incidents, review_incident

router = APIRouter(tags=["incidents"])


def _to_incident_out(row: IncidentModel) -> IncidentOut:
    return IncidentOut(
        id=row.id,
        event_id=row.event_id,
        camera_id=row.camera_id,
        zone_id=row.zone_id,
        type=row.type,
        track_id=row.track_id,
        confidence=row.confidence,
        occurred_at=row.occurred_at,
        video_timestamp_s=row.video_timestamp_s,
        image_path=row.image_path,
        bbox=row.bbox,
        model_name=row.model_name,
        model_version=row.model_version,
        status=row.status,
        reviewed_by=row.reviewed_by,
        reviewed_at=row.reviewed_at,
    )


@router.get("/incidents", response_model=IncidentListResponse)
def get_incidents(
    start_date: Annotated[datetime | None, Query()] = None,
    end_date: Annotated[datetime | None, Query()] = None,
    incident_type: str | None = Query(default=None, alias="type"),
    camera_id: int | None = Query(default=None),
    camera_name: str | None = Query(default=None),
    incident_status: str | None = Query(default=None, alias="status"),
    limit: int = Query(default=20, ge=1, le=200),
    offset: int = Query(default=0, ge=0),
    _: UserModel = Depends(get_current_user),  # noqa: B008
    db: Session = Depends(get_db),  # noqa: B008
) -> IncidentListResponse:
    rows, total = list_incidents(
        db,
        start_date=start_date,
        end_date=end_date,
        incident_type=incident_type,
        camera_id=camera_id,
        camera_name=camera_name,
        status=incident_status,
        limit=limit,
        offset=offset,
    )
    return IncidentListResponse(
        items=[_to_incident_out(r) for r in rows],
        total=total,
        limit=limit,
        offset=offset,
    )


@router.patch("/incidents/{incident_id}", response_model=IncidentOut)
def patch_incident(
    incident_id: int,
    payload: IncidentReviewRequest,
    request: Request,
    user: UserModel = Depends(require_supervisor_or_admin),  # noqa: B008
    db: Session = Depends(get_db),  # noqa: B008
) -> IncidentOut:
    updated = review_incident(
        db,
        incident_id=incident_id,
        new_status=payload.status,
        reviewer_id=user.id,
    )
    if updated is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Incident not found")
    request.app.state.metrics.inc_review(payload.status)
    return _to_incident_out(updated)


@router.get("/incidents/{incident_id}/image-url", response_model=SignedUrlResponse)
def get_incident_image_url(
    incident_id: int,
    _: UserModel = Depends(get_current_user),  # noqa: B008
    settings: Settings = Depends(get_settings),  # noqa: B008
    db: Session = Depends(get_db),  # noqa: B008
) -> SignedUrlResponse:
    incident = db.get(IncidentModel, incident_id)
    if incident is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Incident not found")

    rel_path = incident.image_path.lstrip("/")
    token = create_signed_path_token(
        relative_path=rel_path,
        secret_key=settings.jwt_secret_key,
        purpose="image",
        ttl_seconds=settings.signed_url_ttl_seconds,
        algorithm=settings.jwt_algorithm,
    )
    return SignedUrlResponse(
        url=f"/storage/incidents/{rel_path}?token={token}",
        expires_in_seconds=settings.signed_url_ttl_seconds,
    )


@router.get("/storage/incidents/{file_path:path}")
def serve_incident_image(
    file_path: str,
    token: str = Query(..., min_length=1),
    settings: Settings = Depends(get_settings),  # noqa: B008
) -> FileResponse:
    rel_path = file_path.lstrip("/")
    if not verify_signed_path_token(
        token=token,
        expected_path=rel_path,
        secret_key=settings.jwt_secret_key,
        purpose="image",
        algorithm=settings.jwt_algorithm,
    ):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid or expired signed image token",
        )

    storage_root = settings.incidents_storage_dir.resolve()
    candidate = (storage_root / Path(rel_path)).resolve()
    if not candidate.is_relative_to(storage_root) or candidate == storage_root:
        raise HTTPException(status_code=status.HTTP_403_FORBIDDEN, detail="Forbidden path")
    if not candidate.is_file():
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Image not found")

    return FileResponse(candidate)
