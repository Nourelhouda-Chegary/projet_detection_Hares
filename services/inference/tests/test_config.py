"""Unit tests for Pydantic zones.json validation and ClassMappingFile."""

import json
from pathlib import Path

import pytest
from pydantic import ValidationError

from safesite_inference.config import ClassMappingFile, ZonesFile


def test_zones_json_valid(tmp_path: Path) -> None:
    payload = {
        "zones": [
            {
                "name": "excavator_zone",
                "type": "forbidden",
                "points": [[100, 100], [400, 100], [400, 350], [100, 350]],
            }
        ]
    }
    p = tmp_path / "zones.json"
    p.write_text(json.dumps(payload), encoding="utf-8")

    zf = ZonesFile.from_json_file(p)
    domain_zones = zf.to_domain()
    assert len(domain_zones) == 1
    assert domain_zones[0].name == "excavator_zone"
    assert domain_zones[0].zone_type == "forbidden"
    assert len(domain_zones[0].points) == 4


def test_zones_json_rejects_fewer_than_3_points() -> None:
    with pytest.raises(ValidationError):
        ZonesFile.model_validate(
            {"zones": [{"name": "bad", "type": "forbidden", "points": [[0, 0], [10, 10]]}]}
        )


def test_class_mapping_rejects_negative_target() -> None:
    with pytest.raises(ValidationError):
        ClassMappingFile.model_validate(
            {
                "model_repo": "example/repo",
                "weights_filename": "best.pt",
                "license": "MIT",
                "raw_model_names": {"0": "no_helmet"},
                "class_mapping": {"no_helmet": "no_helmet"},
            }
        )
