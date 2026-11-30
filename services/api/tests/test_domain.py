"""Unit tests for isolated API domain rules."""

import pytest

from safesite_api.domain import (
    CounterAggregate,
    compute_compliance_rate,
    mask_source_credentials,
    validate_normalized_polygon,
)


def test_validate_normalized_polygon() -> None:
    pts = [(0.1, 0.2), (0.8, 0.2), (0.8, 0.9)]
    assert validate_normalized_polygon(pts) == pts

    with pytest.raises(ValueError):
        validate_normalized_polygon([(0.1, 0.2), (0.5, 0.5)])

    with pytest.raises(ValueError):
        validate_normalized_polygon([(0.1, 0.2), (1.2, 0.2), (0.5, 0.5)])


def test_mask_source_credentials() -> None:
    assert (
        mask_source_credentials("rtsp://admin:s3cr3t@192.168.1.10:554/stream1")
        == "rtsp://***:***@192.168.1.10:554/stream1"
    )
    assert mask_source_credentials("/app/videos/site.mp4") == "/app/videos/site.mp4"


def test_compute_compliance_rate() -> None:
    assert compute_compliance_rate(CounterAggregate(0, 0)) is None
    assert compute_compliance_rate(CounterAggregate(100, 25)) == 0.75
