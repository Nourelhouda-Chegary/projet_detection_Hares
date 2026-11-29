"""CLI pipeline for running SafeSite AI on a video file."""

from __future__ import annotations

import argparse
import json
import time
from dataclasses import asdict
from pathlib import Path

import cv2
import structlog

from safesite_inference.annotator import annotate_frame
from safesite_inference.config import ClassMappingFile, InferenceSettings, ZonesFile
from safesite_inference.detector import YoloPPEDetector
from safesite_inference.domain import (
    IncidentEngine,
    IncidentEvent,
    RuleConfig,
    VideoFrameClock,
    associate_ppe,
    check_zone_intrusions,
)
from safesite_inference.tracker import PersonTracker

logger = structlog.get_logger(__name__)


def run_video_pipeline(
    video_path: Path,
    mapping_path: Path,
    output_video_path: Path,
    report_json_path: Path,
    zones_path: Path | None = None,
    weights_override: Path | None = None,
    frame_skip: int = 1,
    conf_threshold: float = 0.45,
    imgsz: int = 640,
    min_duration: float = 3.0,
) -> dict[str, object]:
    """Process a video file end-to-end and write annotated video + JSON summary."""
    mapping = ClassMappingFile.from_json_file(mapping_path)
    weights = (
        weights_override
        or Path("ml/models") / mapping.model_repo.replace("/", "__") / mapping.weights_filename
    )
    zones = ZonesFile.from_json_file(zones_path).to_domain() if zones_path else []

    settings = InferenceSettings(
        conf_threshold=conf_threshold,
        imgsz=imgsz,
        frame_skip=frame_skip,
    )
    rules = RuleConfig(
        head_zone_ratio=settings.rules.head_zone_ratio,
        torso_top_ratio=settings.rules.torso_top_ratio,
        torso_bottom_ratio=settings.rules.torso_bottom_ratio,
        min_ppe_overlap_ratio=settings.rules.min_ppe_overlap_ratio,
        skip_helmet_if_top_clipped=settings.rules.skip_helmet_if_top_clipped,
        top_edge_margin_px=settings.rules.top_edge_margin_px,
        violation_duration_seconds=min_duration,
        incident_cooldown_seconds=settings.rules.incident_cooldown_seconds,
        flicker_window_size=settings.rules.flicker_window_size,
        flicker_min_violation_ratio=settings.rules.flicker_min_violation_ratio,
        compliance_grace_seconds=settings.rules.compliance_grace_seconds,
    )

    cap = cv2.VideoCapture(str(video_path))
    if not cap.isOpened():
        raise RuntimeError(f"Cannot open video: {video_path}")

    fps_natif = cap.get(cv2.CAP_PROP_FPS) or 25.0
    width = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    height = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))

    output_video_path.parent.mkdir(parents=True, exist_ok=True)
    report_json_path.parent.mkdir(parents=True, exist_ok=True)

    fourcc = cv2.VideoWriter_fourcc(*"mp4v")
    out_fps = max(1.0, fps_natif / frame_skip)
    writer = cv2.VideoWriter(str(output_video_path), fourcc, out_fps, (width, height))

    detector = YoloPPEDetector(
        weights_path=weights,
        class_mapping=mapping.class_mapping,
        conf_threshold=settings.conf_threshold,
        imgsz=settings.imgsz,
    )
    tracker = PersonTracker(fps_natif=fps_natif, frame_skip=settings.frame_skip)
    clock = VideoFrameClock(fps_natif=fps_natif)
    engine = IncidentEngine(config=rules, camera_id="cli")

    class_counts = {"person": 0, "helmet": 0, "vest": 0}
    all_incidents: list[IncidentEvent] = []
    unprotected_frames: list[dict[str, object]] = []
    track_first_seen: dict[int, float] = {}

    frame_index = 0
    frames_processed = 0
    t_start = time.perf_counter()

    try:
        while True:
            ret, frame = cap.read()
            if not ret:
                break

            if frame_index % settings.frame_skip != 0:
                frame_index += 1
                continue

            ts = clock.timestamp_for_frame(frame_index)
            detections = detector.detect(frame)
            for d in detections:
                class_counts[d.class_name] += 1

            persons = tracker.update(detections)
            for p in persons:
                if p.track_id not in track_first_seen:
                    track_first_seen[p.track_id] = round(ts, 3)
            ppe_statuses = associate_ppe(persons, detections, rules)
            intrusions = check_zone_intrusions(persons, zones)
            incidents = engine.update(ts, frame_index, persons, ppe_statuses, intrusions)
            all_incidents.extend(incidents)

            unprotected_ids = [
                p.track_id
                for p in persons
                if not ppe_statuses[p.track_id].has_helmet and not ppe_statuses[p.track_id].has_vest
            ]
            if unprotected_ids:
                unprotected_frames.append(
                    {
                        "frame_index": frame_index,
                        "timestamp_seconds": round(ts, 3),
                        "person_count": len(persons),
                        "unprotected_track_ids": unprotected_ids,
                    }
                )

            annotated = annotate_frame(
                frame=frame,
                persons=persons,
                detections=detections,
                ppe_statuses=ppe_statuses,
                intrusions=intrusions,
                zones=zones,
                incidents=incidents,
            )
            writer.write(annotated)
            frames_processed += 1
            frame_index += 1
    finally:
        cap.release()
        writer.release()

    elapsed_s = max(1e-6, time.perf_counter() - t_start)
    measured_fps = frames_processed / elapsed_s

    summary: dict[str, object] = {
        "video": str(video_path),
        "model_repo": mapping.model_repo,
        "fps_natif": fps_natif,
        "frame_skip": settings.frame_skip,
        "effective_tracker_fps": tracker.effective_fps,
        "total_frames_read": frame_index,
        "frames_processed": frames_processed,
        "elapsed_seconds": round(elapsed_s, 3),
        "measured_fps": round(measured_fps, 2),
        "detections_count": class_counts,
        "incidents_count": len(all_incidents),
        "incidents": [asdict(ev) for ev in all_incidents],
        "track_first_seen": {str(k): v for k, v in track_first_seen.items()},
        "unprotected_frames": unprotected_frames,
    }
    report_json_path.write_text(json.dumps(summary, indent=2), encoding="utf-8")
    logger.info(
        "video_pipeline_completed",
        measured_fps=summary["measured_fps"],
        incidents=len(all_incidents),
    )
    return summary


def main() -> None:
    parser = argparse.ArgumentParser(description="SafeSite AI Phase 2 CLI")
    parser.add_argument("--video", type=Path, required=True, help="Input video file")
    parser.add_argument("--mapping", type=Path, required=True, help="Class mapping JSON file")
    parser.add_argument("--output", type=Path, required=True, help="Output annotated MP4 path")
    parser.add_argument("--report", type=Path, required=True, help="Output JSON report path")
    parser.add_argument("--zones", type=Path, default=None, help="Optional zones.json file")
    parser.add_argument("--weights", type=Path, default=None, help="Optional weights override")
    parser.add_argument("--frame-skip", type=int, default=1, help="Process 1 out of N frames")
    parser.add_argument("--conf", type=float, default=0.45, help="Detection confidence threshold")
    parser.add_argument("--imgsz", type=int, default=640, help="Inference image size")
    parser.add_argument(
        "--min-duration",
        type=float,
        default=3.0,
        help="Minimum violation duration in seconds before raising an incident",
    )
    args = parser.parse_args()

    run_video_pipeline(
        video_path=args.video,
        mapping_path=args.mapping,
        output_video_path=args.output,
        report_json_path=args.report,
        zones_path=args.zones,
        weights_override=args.weights,
        frame_skip=args.frame_skip,
        conf_threshold=args.conf,
        imgsz=args.imgsz,
        min_duration=args.min_duration,
    )


if __name__ == "__main__":
    main()
