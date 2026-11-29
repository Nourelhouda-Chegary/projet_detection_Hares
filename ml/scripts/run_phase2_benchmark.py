"""Run both Hugging Face PPE models across all test videos and save benchmark results."""

from __future__ import annotations

import argparse
import json
from pathlib import Path

import cv2

from safesite_inference.cli import run_video_pipeline

MODELS = [
    ("melihuzunoglu", Path("/app/ml/configs/mapping_melihuzunoglu_ppe.json")),
    ("hansung", Path("/app/ml/configs/mapping_hansung_yolov8_ppe.json")),
]


def inspect_videos(videos: list[Path]) -> None:
    for v in videos:
        cap = cv2.VideoCapture(str(v))
        frames = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
        fps = cap.get(cv2.CAP_PROP_FPS) or 0.0
        w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
        h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
        cap.release()
        dur = frames / fps if fps > 0 else 0.0
        print(f"{v.name}: {frames} frames @ {fps:.2f} fps ({dur:.1f}s) [{w}x{h}]")


def main() -> None:
    parser = argparse.ArgumentParser(description="Run Phase 2 benchmark on tests/data/*.mp4")
    parser.add_argument("--data-dir", type=Path, default=Path("/app/tests/data"))
    parser.add_argument("--out-dir", type=Path, default=Path("/app/outputs"))
    parser.add_argument("--frame-skip", type=int, default=1)
    parser.add_argument("--inspect-only", action="store_true")
    args = parser.parse_args()

    videos = sorted(args.data_dir.glob("*.mp4"))
    if not videos:
        raise SystemExit(f"No .mp4 files found in {args.data_dir}")

    if args.inspect_only:
        inspect_videos(videos)
        return

    results: list[dict[str, object]] = []
    for video in videos:
        for model_slug, mapping_path in MODELS:
            out_model_dir = args.out_dir / model_slug
            out_video = out_model_dir / f"{video.stem}_annotated.mp4"
            out_report = out_model_dir / f"{video.stem}_report.json"
            print(f"Running {model_slug} on {video.name} (frame_skip={args.frame_skip})...")
            summary = run_video_pipeline(
                video_path=video,
                mapping_path=mapping_path,
                output_video_path=out_video,
                report_json_path=out_report,
                frame_skip=args.frame_skip,
            )
            counts = summary["detections_count"]
            unprot = summary["unprotected_frames"]
            row = {
                "video": video.name,
                "model": model_slug,
                "fps_natif": summary["fps_natif"],
                "frame_skip": summary["frame_skip"],
                "frames_processed": summary["frames_processed"],
                "measured_fps": summary["measured_fps"],
                "person": counts["person"],  # type: ignore[index]
                "helmet": counts["helmet"],  # type: ignore[index]
                "vest": counts["vest"],  # type: ignore[index]
                "incidents_count": summary["incidents_count"],
                "unprotected_frames_count": len(unprot),  # type: ignore[arg-type]
            }
            results.append(row)
            print(f"  -> {row}")

    summary_path = args.out_dir / "benchmark_summary.json"
    summary_path.write_text(json.dumps(results, indent=2), encoding="utf-8")
    print(f"Saved full summary to {summary_path}")


if __name__ == "__main__":
    main()
