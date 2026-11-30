"""Idempotent additive UPSERT for camera_counters using batch_id."""

from __future__ import annotations

import uuid
from datetime import UTC, datetime

from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.orm import Session

from safesite_api.infrastructure.db.models import AppliedCounterBatchModel, CameraCounterModel


def apply_counter_batch_idempotent(
    session: Session,
    *,
    batch_id: uuid.UUID,
    camera_id: int,
    bucket_hour: datetime,
    persons_observed: int,
    persons_in_violation: int,
) -> bool:
    """Apply a counter batch once; return True if applied, False if duplicate batch_id."""
    normalized_bucket = bucket_hour.astimezone(UTC).replace(minute=0, second=0, microsecond=0)

    batch_stmt = (
        pg_insert(AppliedCounterBatchModel)
        .values(batch_id=batch_id, applied_at=datetime.now(UTC))
        .on_conflict_do_nothing(index_elements=["batch_id"])
        .returning(AppliedCounterBatchModel.batch_id)
    )
    inserted_batch = session.scalar(batch_stmt)
    if inserted_batch is None:
        session.rollback()
        return False

    counter_stmt = (
        pg_insert(CameraCounterModel)
        .values(
            camera_id=camera_id,
            bucket_hour=normalized_bucket,
            persons_observed=persons_observed,
            persons_in_violation=persons_in_violation,
        )
        .on_conflict_do_update(
            constraint="uq_camera_counters_camera_bucket",
            set_={
                "persons_observed": CameraCounterModel.persons_observed + persons_observed,
                "persons_in_violation": (
                    CameraCounterModel.persons_in_violation + persons_in_violation
                ),
            },
        )
    )
    session.execute(counter_stmt)
    session.commit()
    return True
