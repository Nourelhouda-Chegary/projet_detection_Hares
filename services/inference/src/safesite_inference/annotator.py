"""OpenCV frame annotator for persons, PPE, polygonal zones, and active incidents."""

from __future__ import annotations

import cv2
import numpy as np

from safesite_inference.domain import (
    Detection,
    IncidentEvent,
    PersonPPEStatus,
    PolygonZone,
    TrackedPerson,
)


def annotate_frame(
    frame: np.ndarray,
    persons: list[TrackedPerson],
    detections: list[Detection],
    ppe_statuses: dict[int, PersonPPEStatus],
    intrusions: dict[int, list[PolygonZone]],
    zones: list[PolygonZone],
    incidents: list[IncidentEvent],
) -> np.ndarray:
    """Draw zones, PPE detections, tracked persons, and incident alerts on a copy of frame."""
    canvas = frame.copy()

    # Draw forbidden zones
    for zone in zones:
        pts = np.array(zone.points, dtype=np.int32).reshape((-1, 1, 2))
        cv2.polylines(canvas, [pts], isClosed=True, color=(0, 0, 255), thickness=2)
        if zone.points:
            zx, zy = int(zone.points[0][0]), int(zone.points[0][1]) - 8
            cv2.putText(
                canvas,
                f"ZONE: {zone.name}",
                (zx, max(20, zy)),
                cv2.FONT_HERSHEY_SIMPLEX,
                0.6,
                (0, 0, 255),
                2,
            )

    # Draw helmets and vests
    for det in detections:
        if det.class_name == "person":
            continue
        color = (255, 200, 0) if det.class_name == "helmet" else (0, 220, 255)
        x1, y1, x2, y2 = map(int, (det.bbox.x1, det.bbox.y1, det.bbox.x2, det.bbox.y2))
        cv2.rectangle(canvas, (x1, y1), (x2, y2), color, 2)
        cv2.putText(
            canvas,
            f"{det.class_name} {det.confidence:.2f}",
            (x1, max(15, y1 - 5)),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.5,
            color,
            1,
        )

    # Draw tracked persons and compliance status
    for person in persons:
        status = ppe_statuses.get(person.track_id)
        in_zone = person.track_id in intrusions
        compliant = status is not None and status.has_helmet and status.has_vest and not in_zone
        color = (0, 200, 0) if compliant else (0, 0, 255)
        x1, y1, x2, y2 = map(int, (person.bbox.x1, person.bbox.y1, person.bbox.x2, person.bbox.y2))
        cv2.rectangle(canvas, (x1, y1), (x2, y2), color, 2)

        flags: list[str] = [f"ID:{person.track_id}"]
        if status and not status.has_helmet:
            flags.append("NO_HELMET")
        if status and not status.has_vest:
            flags.append("NO_VEST")
        if in_zone:
            flags.append("INTRUSION")

        cv2.putText(
            canvas,
            " | ".join(flags),
            (x1, max(20, y1 - 8)),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.55,
            color,
            2,
        )

    # Draw incident banner if any occurred on this frame
    for idx, ev in enumerate(incidents):
        cv2.putText(
            canvas,
            f"INCIDENT: {ev.violation_type} (ID={ev.track_id} @ {ev.timestamp_seconds:.1f}s)",
            (15, 30 + idx * 28),
            cv2.FONT_HERSHEY_SIMPLEX,
            0.7,
            (0, 0, 255),
            2,
        )

    return canvas
