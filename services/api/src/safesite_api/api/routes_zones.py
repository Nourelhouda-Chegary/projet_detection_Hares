"""Polygonal zone CRUD routes (normalized [0, 1] coordinates)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from safesite_api.api.deps import get_current_user, get_db, require_admin
from safesite_api.api.schemas import ZoneCreate, ZoneOut, ZoneUpdate
from safesite_api.infrastructure.db.models import CameraModel, UserModel, ZoneModel

router = APIRouter(prefix="/zones", tags=["zones"])


def _to_zone_out(zone: ZoneModel, camera_name: str) -> ZoneOut:
    return ZoneOut(
        id=zone.id,
        camera_id=zone.camera_id,
        camera_name=camera_name,
        name=zone.name,
        points=zone.polygon_json,
        zone_type=zone.zone_type,
        created_at=zone.created_at,
    )


@router.get("", response_model=list[ZoneOut])
def list_zones(
    camera_id: int | None = Query(default=None),
    _: UserModel = Depends(get_current_user),  # noqa: B008
    db: Session = Depends(get_db),  # noqa: B008
) -> list[ZoneOut]:
    stmt = select(ZoneModel, CameraModel.name).join(
        CameraModel, ZoneModel.camera_id == CameraModel.id
    )
    if camera_id is not None:
        stmt = stmt.where(ZoneModel.camera_id == camera_id)
    rows = db.execute(stmt.order_by(ZoneModel.id)).all()
    return [_to_zone_out(z, cam_name) for z, cam_name in rows]


@router.post("", response_model=ZoneOut, status_code=status.HTTP_201_CREATED)
def create_zone(
    payload: ZoneCreate,
    _: UserModel = Depends(require_admin),  # noqa: B008
    db: Session = Depends(get_db),  # noqa: B008
) -> ZoneOut:
    cam = db.get(CameraModel, payload.camera_id)
    if cam is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Camera not found")

    zone = ZoneModel(
        camera_id=payload.camera_id,
        name=payload.name,
        polygon_json=[[float(x), float(y)] for x, y in payload.points],
        zone_type=payload.zone_type,
    )
    db.add(zone)
    db.commit()
    db.refresh(zone)
    return _to_zone_out(zone, cam.name)


@router.put("/{zone_id}", response_model=ZoneOut)
def update_zone(
    zone_id: int,
    payload: ZoneUpdate,
    _: UserModel = Depends(require_admin),  # noqa: B008
    db: Session = Depends(get_db),  # noqa: B008
) -> ZoneOut:
    zone = db.get(ZoneModel, zone_id)
    if zone is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Zone not found")
    if payload.name is not None:
        zone.name = payload.name
    if payload.points is not None:
        zone.polygon_json = [[float(x), float(y)] for x, y in payload.points]
    if payload.zone_type is not None:
        zone.zone_type = payload.zone_type
    db.commit()
    db.refresh(zone)
    cam = db.get(CameraModel, zone.camera_id)
    return _to_zone_out(zone, cam.name if cam else "")


@router.delete("/{zone_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_zone(
    zone_id: int,
    _: UserModel = Depends(require_admin),  # noqa: B008
    db: Session = Depends(get_db),  # noqa: B008
) -> None:
    zone = db.get(ZoneModel, zone_id)
    if zone is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Zone not found")
    db.delete(zone)
    db.commit()
