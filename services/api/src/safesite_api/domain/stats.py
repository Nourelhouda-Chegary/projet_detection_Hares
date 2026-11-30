"""Pure domain statistics calculations."""

from __future__ import annotations

from safesite_api.domain.models import CounterAggregate


def compute_compliance_rate(aggregate: CounterAggregate) -> float | None:
    """Compute compliance rate in [0.0, 1.0], or None if no observations exist."""
    if aggregate.persons_observed <= 0:
        return None
    compliant = max(0, aggregate.persons_observed - aggregate.persons_in_violation)
    return round(compliant / aggregate.persons_observed, 4)
