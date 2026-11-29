"""Geometric association between tracked persons and PPE (helmet, vest)."""

from __future__ import annotations

from safesite_inference.domain.models import (
    BoundingBox,
    Detection,
    PersonPPEStatus,
    RuleConfig,
    TrackedPerson,
)


def head_region(person_bbox: BoundingBox, head_zone_ratio: float) -> BoundingBox:
    """Return the upper head sub-region of a person's bounding box."""
    head_y2 = person_bbox.y1 + person_bbox.height * head_zone_ratio
    return BoundingBox(x1=person_bbox.x1, y1=person_bbox.y1, x2=person_bbox.x2, y2=head_y2)


def torso_region(
    person_bbox: BoundingBox,
    torso_top_ratio: float,
    torso_bottom_ratio: float,
) -> BoundingBox:
    """Return the torso sub-region of a person's bounding box."""
    torso_y1 = person_bbox.y1 + person_bbox.height * torso_top_ratio
    torso_y2 = person_bbox.y1 + person_bbox.height * torso_bottom_ratio
    return BoundingBox(x1=person_bbox.x1, y1=torso_y1, x2=person_bbox.x2, y2=torso_y2)


def overlap_ratio(ppe_bbox: BoundingBox, target_region: BoundingBox) -> float:
    """Return the fraction of ppe_bbox area contained inside target_region."""
    if ppe_bbox.area <= 0.0:
        return 0.0
    return ppe_bbox.intersection_area(target_region) / ppe_bbox.area


def _best_matching_ppe(
    region: BoundingBox,
    candidates: list[Detection],
    min_overlap: float,
) -> Detection | None:
    best: Detection | None = None
    best_score = 0.0
    for det in candidates:
        ratio = overlap_ratio(det.bbox, region)
        if ratio >= min_overlap and (
            ratio > best_score
            or (ratio == best_score and best is not None and det.confidence > best.confidence)
        ):
            best = det
            best_score = ratio
    return best


def associate_ppe(
    persons: list[TrackedPerson],
    detections: list[Detection],
    config: RuleConfig,
) -> dict[int, PersonPPEStatus]:
    """Associate detected helmets and vests to tracked persons using overlap ratio."""
    helmets = [d for d in detections if d.class_name == "helmet"]
    vests = [d for d in detections if d.class_name == "vest"]

    statuses: dict[int, PersonPPEStatus] = {}
    for person in persons:
        top_clipped = (
            config.skip_helmet_if_top_clipped and person.bbox.y1 <= config.top_edge_margin_px
        )
        h_region = head_region(person.bbox, config.head_zone_ratio)
        t_region = torso_region(person.bbox, config.torso_top_ratio, config.torso_bottom_ratio)

        matched_helmet = (
            None
            if top_clipped
            else _best_matching_ppe(h_region, helmets, config.min_ppe_overlap_ratio)
        )
        matched_vest = _best_matching_ppe(t_region, vests, config.min_ppe_overlap_ratio)

        statuses[person.track_id] = PersonPPEStatus(
            track_id=person.track_id,
            has_helmet=True if top_clipped else (matched_helmet is not None),
            has_vest=matched_vest is not None,
            helmet_evaluated=not top_clipped,
            helmet_confidence=matched_helmet.confidence if matched_helmet else None,
            vest_confidence=matched_vest.confidence if matched_vest else None,
        )
    return statuses
