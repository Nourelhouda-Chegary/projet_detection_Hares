"""Smoke tests for safesite_api."""

import safesite_api
from safesite_api import domain


def test_package_importable() -> None:
    """Verify the API package and domain module are importable."""
    assert safesite_api is not None
    assert domain is not None
