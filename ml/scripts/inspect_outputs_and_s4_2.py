"""Inspect existing outputs/*/*_report.json and extract S4_2 frame + feet coordinates."""

from __future__ import annotations

import json
from pathlib import Path

import cv2

from safesite_inference.config import ClassMappingFile
from safesite_inference.detector import YoloPPEDetector


def main() -> None:
    out_dir = Path("/app/outputs")
    for model in ("melihuzunoglu", "hansung"):
        print(f"=== {model} existing incidents ===")
        for rep in sorted((out_dir / model).glob("*_report.json")):
            data = json.loads(rep.read_text(encoding="utf-8"))
            print(
                f"{rep.stem}: fps={data['measured_fps']} "
                f"counts={data['detections_count']} "
                f"incidents={data['incidents']}"
            )

    # Extract frame 0 and middle frame from S4_2.mp4 and detect person feet positions
    s4_2 = Path("/app/tests/data/S4_2.mp4")
    cap = cv2.VideoCapture(str(s4_2))
    total = int(cap.get(cv2.CAP_PROP_FRAME_COUNT))
    w = int(cap.get(cv2.CAP_PROP_FRAME_WIDTH))
    h = int(cap.get(cv2.CAP_PROP_FRAME_HEIGHT))
    print(f"S4_2.mp4: {w}x{h}, {total} frames")

    mapping = ClassMappingFile.from_json_file(
        Path("/app/ml/configs/mapping_melihuzunoglu_ppe.json")
    )
    detector = YoloPPEDetector(
        weights_path="/app/ml/models/melihuzunoglu__ppe-detection/best.pt",
        class_mapping=mapping.class_mapping,
        conf_threshold=0.45,
        imgsz=640,
    )

    frame_idx = 0
    saved = False
    while True:
        ret, frame = cap.read()
        if not ret:
            break
        if frame_idx == total // 2 and not saved:
            cv2.imwrite(str(out_dir / "S4_2_frame.jpg"), frame)
            saved = True
        if frame_idx % 15 == 0:
            dets = [d for d in detector.detect(frame) if d.class_name == "person"]
            feet = [d.bbox.bottom_center() for d in dets]
            print(f"  S4_2 frame {frame_idx}: feet={[(round(x,1), round(y,1)) for x, y in feet]}")
        frame_idx += 1
    cap.release()


if __name__ == "__main__":
    main()
