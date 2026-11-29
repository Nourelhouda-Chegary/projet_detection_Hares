"""Pydantic configuration and zones.json validation for the inference service."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field, field_validator

from safesite_inference.domain import CanonicalClass, PolygonZone, RuleConfig


class ZoneConfig(BaseModel):
    """Single polygonal zone in source video pixel coordinates."""

    name: str = Field(min_length=1)
    type: Literal["forbidden"] = "forbidden"
    points: list[tuple[float, float]] = Field(min_length=3)

    def to_domain(self) -> PolygonZone:
        return PolygonZone(
            name=self.name,
            zone_type=self.type,
            points=tuple(self.points),
        )


class ZonesFile(BaseModel):
    """Validated structure of zones.json."""

    zones: list[ZoneConfig] = Field(default_factory=list)

    @classmethod
    def from_json_file(cls, path: Path) -> ZonesFile:
        data = json.loads(path.read_text(encoding="utf-8"))
        return cls.model_validate(data)

    def to_domain(self) -> list[PolygonZone]:
        return [z.to_domain() for z in self.zones]


class ClassMappingFile(BaseModel):
    """Mapping from raw model class names to the 3 canonical SafeSite classes."""

    model_repo: str
    weights_filename: str
    license: str
    raw_model_names: dict[int, str]
    class_mapping: dict[str, CanonicalClass]

    @field_validator("class_mapping")
    @classmethod
    def validate_canonical_targets(
        cls, value: dict[str, CanonicalClass]
    ) -> dict[str, CanonicalClass]:
        allowed = {"person", "helmet", "vest"}
        for target in value.values():
            if target not in allowed:
                raise ValueError(f"Unsupported canonical class: {target}")
        return value

    @classmethod
    def from_json_file(cls, path: Path) -> ClassMappingFile:
        data = json.loads(path.read_text(encoding="utf-8"))
        return cls.model_validate(data)


class InferenceSettings(BaseModel):
    """Runtime settings for video inference."""

    conf_threshold: float = Field(default=0.45, ge=0.05, le=1.0)
    imgsz: int = Field(default=640, ge=160)
    frame_skip: int = Field(default=1, ge=1)
    rules: RuleConfig = Field(default_factory=RuleConfig)
