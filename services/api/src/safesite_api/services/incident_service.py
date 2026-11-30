"""Incident query, review, and idempotent insertion services."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy import func, select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from safesite_api.infrastructure.db.models import CameraModel, IncidentModel


def insert_incident_idempotent(
    session: Session,
    *,
    event_id: uuid.UUID,
    camera_id: int,
    zone_id: int | None,
    incident_type: str,
    track_id: int,
    confidence: float,
    occurred_at: datetime,
    video_timestamp_s: float | None,
    image_path: str,
    bbox: dict[str, float] | list[float] | None,
    model_name: str,
    model_version: str,
) -> bool:
    """Insert incident with ON CONFLICT (event_id) DO NOTHING. Return True if inserted."""
    stmt = (
        pg_insert(IncidentModel)
        .values(
            event_id=event_id,
            camera_id=camera_id,
            zone_id=zone_id,
            type=incident_type,
            track_id=track_id,
            confidence=confidence,
            occurred_at=occurred_at,
            video_timestamp_s=video_timestamp_s,
            image_path=image_path,
            bbox=bbox,
            model_name=model_name,
            model_version=model_version,
            status="nouveau",
        )
        .on_conflict_do_nothing(index_elements=["event_id"])
        .returning(IncidentModel.id)
    )
    inserted_id = session.scalar(stmt)
    session.commit()
    return inserted_id is not None


def list_incidents(
    session: Session,
    *,
    start_date: datetime | None = None,
    end_date: datetime | None = None,
    incident_type: str | None = None,
    camera_id: int | None = None,
    camera_name: str | None = None,
    status: str | None = None,
    limit: int = 20,
    offset: int = 0,
) -> tuple[list[IncidentModel], int]:
    """Return filtered incidents and total matching count for pagination."""
    stmt = select(IncidentModel)
    count_stmt = select(func.count()).select_from(IncidentModel)

    if camera_name is not None:
        stmt = stmt.join(CameraModel, IncidentModel.camera_id == CameraModel.id).where(
            CameraModel.name == camera_name
        )
        count_stmt = count_stmt.join(CameraModel, IncidentModel.camera_id == CameraModel.id).where(
            CameraModel.name == camera_name
        )
    if camera_id is not None:
        stmt = stmt.where(IncidentModel.camera_id == camera_id)
        count_stmt = count_stmt.where(IncidentModel.camera_id == camera_id)
    if incident_type is not None:
        stmt = stmt.where(IncidentModel.type == incident_type)
        count_stmt = count_stmt.where(IncidentModel.type == incident_type)
    if status is not None:
        stmt = stmt.where(IncidentModel.status == status)
        count_stmt = count_stmt.where(IncidentModel.status == status)
    if start_date is not None:
        stmt = stmt.where(IncidentModel.occurred_at >= start_date)
        count_stmt = count_stmt.where(IncidentModel.occurred_at >= start_date)
    if end_date is not None:
        stmt = stmt.where(IncidentModel.occurred_at <= end_date)
        count_stmt = count_stmt.where(IncidentModel.occurred_at <= end_date)

    total = int(session.scalar(count_stmt) or 0)
    rows = list(
        session.scalars(
            stmt.order_by(IncidentModel.occurred_at.desc(), IncidentModel.id.desc())
            .limit(limit)
            .offset(offset)
        ).all()
    )
    return rows, total


def review_incident(
    session: Session,
    *,
    incident_id: int,
    new_status: str,
    reviewer_id: int,
) -> IncidentModel | None:
    """Validate or reject an incident and record reviewer metadata."""
    incident = session.get(IncidentModel, incident_id)
    if incident is None:
        return None
    incident.status = new_status
    incident.reviewed_by = reviewer_id
    incident.reviewed_at = datetime.now(UTC)
    session.commit()
    session.refresh(incident)
    return incident
