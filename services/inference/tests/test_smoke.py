"""Smoke tests for safesite_inference."""

import safesite_inference
from safesite_inference import domain


def test_package_importable() -> None:
    """Verify the inference package and domain module are importable."""
    assert safesite_inference is not None
    assert domain is not None
