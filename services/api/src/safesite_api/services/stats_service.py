"""Statistics aggregation service backed by camera_counters and incidents."""

from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from safesite_api.domain import CounterAggregate, compute_compliance_rate
from safesite_api.infrastructure.db.models import (
    CameraCounterModel,
    CameraModel,
    IncidentModel,
    ZoneModel,
)


def get_dashboard_stats(session: Session) -> dict[str, object]:
    """Compute compliance rate from camera_counters and incident breakdowns."""
    counter_row = session.execute(
        select(
            func.coalesce(func.sum(CameraCounterModel.persons_observed), 0),
            func.coalesce(func.sum(CameraCounterModel.persons_in_violation), 0),
        )
    ).one()
    persons_observed = int(counter_row[0])
    persons_in_violation = int(counter_row[1])
    compliance_rate = compute_compliance_rate(
        CounterAggregate(
            persons_observed=persons_observed,
            persons_in_violation=persons_in_violation,
        )
    )

    total_incidents = int(session.scalar(select(func.count()).select_from(IncidentModel)) or 0)

    by_status = {
        str(k): int(v)
        for k, v in session.execute(
            select(IncidentModel.status, func.count()).group_by(IncidentModel.status)
        ).all()
    }
    by_type = {
        str(k): int(v)
        for k, v in session.execute(
            select(IncidentModel.type, func.count()).group_by(IncidentModel.type)
        ).all()
    }
    by_camera = {
        str(k): int(v)
        for k, v in session.execute(
            select(CameraModel.name, func.count())
            .join(IncidentModel, IncidentModel.camera_id == CameraModel.id)
            .group_by(CameraModel.name)
        ).all()
    }
    by_zone = {
        str(k): int(v)
        for k, v in session.execute(
            select(ZoneModel.name, func.count())
            .join(IncidentModel, IncidentModel.zone_id == ZoneModel.id)
            .group_by(ZoneModel.name)
        ).all()
    }

    return {
        "compliance_rate": compliance_rate,
        "persons_observed": persons_observed,
        "persons_in_violation": persons_in_violation,
        "total_incidents": total_incidents,
        "by_status": by_status,
        "by_type": by_type,
        "by_camera": by_camera,
        "by_zone": by_zone,
    }
