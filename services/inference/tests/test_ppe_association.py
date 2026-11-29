"""Unit tests for geometric PPE association using overlap ratio."""

from safesite_inference.domain import (
    BoundingBox,
    Detection,
    RuleConfig,
    TrackedPerson,
    associate_ppe,
    overlap_ratio,
)


def test_overlap_ratio_partial_and_full() -> None:
    region = BoundingBox(0.0, 0.0, 100.0, 60.0)
    inside = BoundingBox(20.0, 10.0, 60.0, 50.0)
    half_inside = BoundingBox(80.0, 10.0, 120.0, 50.0)
    outside = BoundingBox(150.0, 10.0, 190.0, 50.0)

    assert overlap_ratio(inside, region) == 1.0
    assert overlap_ratio(half_inside, region) == 0.5
    assert overlap_ratio(outside, region) == 0.0


def test_associate_ppe_uses_overlap_threshold() -> None:
    # Person: width=100, height=200 -> head y=[20, 80], torso y=[70, 170]
    person = TrackedPerson(track_id=1, bbox=BoundingBox(0.0, 20.0, 100.0, 220.0), confidence=0.95)
    # Helmet mostly inside head region (accepted at 0.40)
    helmet = Detection(
        bbox=BoundingBox(30.0, 25.0, 70.0, 65.0), class_name="helmet", confidence=0.9
    )
    # Vest mostly outside torso region (only 20% overlap -> rejected at 0.40)
    vest_far = Detection(
        bbox=BoundingBox(80.0, 80.0, 180.0, 140.0), class_name="vest", confidence=0.85
    )

    config = RuleConfig(min_ppe_overlap_ratio=0.40)
    statuses = associate_ppe([person], [helmet, vest_far], config)

    assert statuses[1].has_helmet is True
    assert statuses[1].helmet_confidence == 0.9
    assert statuses[1].has_vest is False
    assert statuses[1].vest_confidence is None


def test_associate_ppe_multi_person_isolation() -> None:
    p1 = TrackedPerson(track_id=1, bbox=BoundingBox(0.0, 20.0, 100.0, 220.0), confidence=0.9)
    p2 = TrackedPerson(track_id=2, bbox=BoundingBox(300.0, 20.0, 400.0, 220.0), confidence=0.9)
    helmet_p2 = Detection(
        bbox=BoundingBox(325.0, 25.0, 375.0, 65.0), class_name="helmet", confidence=0.88
    )
    vest_p1 = Detection(
        bbox=BoundingBox(20.0, 80.0, 80.0, 160.0), class_name="vest", confidence=0.91
    )

    statuses = associate_ppe([p1, p2], [helmet_p2, vest_p1], RuleConfig())
    assert statuses[1].has_helmet is False
    assert statuses[1].has_vest is True
    assert statuses[2].has_helmet is True
    assert statuses[2].has_vest is False


def test_top_clipped_person_skips_helmet_evaluation() -> None:
    # Person touching the top edge (y1=2.0 <= top_edge_margin_px=5.0)
    person_clipped = TrackedPerson(
        track_id=10, bbox=BoundingBox(50.0, 2.0, 150.0, 200.0), confidence=0.92
    )
    config = RuleConfig(skip_helmet_if_top_clipped=True, top_edge_margin_px=5.0)
    statuses = associate_ppe([person_clipped], [], config)

    assert statuses[10].helmet_evaluated is False
    assert statuses[10].has_helmet is True
    assert statuses[10].has_vest is False
