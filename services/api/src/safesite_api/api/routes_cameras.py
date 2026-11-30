"""Camera CRUD routes (admin writes, authenticated reads, masked credentials)."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from safesite_api.api.deps import get_current_user, get_db, require_admin
from safesite_api.api.schemas import CameraCreate, CameraOut, CameraUpdate
from safesite_api.infrastructure.db.models import CameraModel, UserModel

router = APIRouter(prefix="/cameras", tags=["cameras"])


def _to_camera_out(cam: CameraModel) -> CameraOut:
    return CameraOut(
        id=cam.id,
        name=cam.name,
        source=cam.source,
        location=cam.location,
        is_active=cam.is_active,
        created_at=cam.created_at,
    )


@router.get("", response_model=list[CameraOut])
def list_cameras(
    _: UserModel = Depends(get_current_user),  # noqa: B008
    db: Session = Depends(get_db),  # noqa: B008
) -> list[CameraOut]:
    cameras = db.scalars(select(CameraModel).order_by(CameraModel.id)).all()
    return [_to_camera_out(c) for c in cameras]


@router.post("", response_model=CameraOut, status_code=status.HTTP_201_CREATED)
def create_camera(
    payload: CameraCreate,
    _: UserModel = Depends(require_admin),  # noqa: B008
    db: Session = Depends(get_db),  # noqa: B008
) -> CameraOut:
    cam = CameraModel(
        name=payload.name,
        source=payload.source,
        location=payload.location,
        is_active=payload.is_active,
    )
    db.add(cam)
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="Camera name already exists"
        ) from exc
    db.refresh(cam)
    return _to_camera_out(cam)


@router.put("/{camera_id}", response_model=CameraOut)
def update_camera(
    camera_id: int,
    payload: CameraUpdate,
    _: UserModel = Depends(require_admin),  # noqa: B008
    db: Session = Depends(get_db),  # noqa: B008
) -> CameraOut:
    cam = db.get(CameraModel, camera_id)
    if cam is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Camera not found")
    if payload.name is not None:
        cam.name = payload.name
    if payload.source is not None:
        cam.source = payload.source
    if payload.location is not None:
        cam.location = payload.location
    if payload.is_active is not None:
        cam.is_active = payload.is_active
    try:
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT, detail="Camera name already exists"
        ) from exc
    db.refresh(cam)
    return _to_camera_out(cam)


@router.delete("/{camera_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_camera(
    camera_id: int,
    _: UserModel = Depends(require_admin),  # noqa: B008
    db: Session = Depends(get_db),  # noqa: B008
) -> None:
    cam = db.get(CameraModel, camera_id)
    if cam is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Camera not found")
    db.delete(cam)
    db.commit()
