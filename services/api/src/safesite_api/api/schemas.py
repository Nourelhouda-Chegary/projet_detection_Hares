"""Pydantic v2 request and response schemas for SafeSite API."""

from __future__ import annotations

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, Field, field_validator

from safesite_api.domain import mask_source_credentials, validate_normalized_polygon


class LoginRequest(BaseModel):
    email: str = Field(min_length=3)
    password: str = Field(min_length=1)


class UserOut(BaseModel):
    id: int
    name: str
    email: str
    role: Literal["admin", "superviseur"]


class TokenResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    user: UserOut


class CameraCreate(BaseModel):
    name: str = Field(min_length=1, max_length=120)
    source: str = Field(min_length=1, max_length=512)
    location: str = Field(default="", max_length=255)
    is_active: bool = True


class CameraUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    source: str | None = Field(default=None, min_length=1, max_length=512)
    location: str | None = Field(default=None, max_length=255)
    is_active: bool | None = None


class CameraOut(BaseModel):
    id: int
    name: str
    source: str
    location: str
    is_active: bool
    created_at: datetime

    @field_validator("source", mode="before")
    @classmethod
    def mask_source(cls, value: str) -> str:
        return mask_source_credentials(value)


class ZoneCreate(BaseModel):
    camera_id: int
    name: str = Field(min_length=1, max_length=120)
    points: list[tuple[float, float]] = Field(min_length=3)
    zone_type: Literal["forbidden"] = "forbidden"

    @field_validator("points")
    @classmethod
    def check_normalized(cls, value: list[tuple[float, float]]) -> list[tuple[float, float]]:
        return validate_normalized_polygon(value)


class ZoneUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    points: list[tuple[float, float]] | None = Field(default=None, min_length=3)
    zone_type: Literal["forbidden"] | None = None

    @field_validator("points")
    @classmethod
    def check_normalized(
        cls, value: list[tuple[float, float]] | None
    ) -> list[tuple[float, float]] | None:
        if value is not None:
            return validate_normalized_polygon(value)
        return value


class ZoneOut(BaseModel):
    id: int
    camera_id: int
    camera_name: str
    name: str
    points: list[list[float]]
    zone_type: str
    created_at: datetime


class IncidentOut(BaseModel):
    id: int
    event_id: uuid.UUID
    camera_id: int
    zone_id: int | None
    type: str
    track_id: int
    confidence: float
    occurred_at: datetime
    video_timestamp_s: float | None
    image_path: str
    bbox: dict[str, Any] | list[float] | None
    model_name: str
    model_version: str
    status: str
    reviewed_by: int | None
    reviewed_at: datetime | None


class IncidentListResponse(BaseModel):
    items: list[IncidentOut]
    total: int
    limit: int
    offset: int


class IncidentReviewRequest(BaseModel):
    status: Literal["valide", "rejete"]


class SignedUrlResponse(BaseModel):
    url: str
    expires_in_seconds: int


class StatsOut(BaseModel):
    compliance_rate: float | None
    persons_observed: int
    persons_in_violation: int
    total_incidents: int
    by_status: dict[str, int]
    by_type: dict[str, int]
    by_camera: dict[str, int]
    by_zone: dict[str, int]
