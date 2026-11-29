"""Print tracked feet positions on S4_2.mp4 at t=0, 1, 3, 5..6.4s."""

from __future__ import annotations

from pathlib import Path

import cv2

from safesite_inference.config import ClassMappingFile
from safesite_inference.detector import YoloPPEDetector
from safesite_inference.tracker import PersonTracker


def main() -> None:
    video = Path("/app/tests/data/S4_2.mp4")
    cap = cv2.VideoCapture(str(video))
    fps = cap.get(cv2.CAP_PROP_FPS) or 25.0
    mapping = ClassMappingFile.from_json_file(
        Path("/app/ml/configs/mapping_melihuzunoglu_ppe.json")
    )
    detector = YoloPPEDetector(
        weights_path="/app/ml/models/melihuzunoglu__ppe-detection/best.pt",
        class_mapping=mapping.class_mapping,
        conf_threshold=0.45,
        imgsz=640,
    )
    tracker = PersonTracker(fps_natif=fps, frame_skip=5)

    frame_idx = 0
    while True:
        ret, frame = cap.read()
        if not ret:
            break
        if frame_idx % 5 == 0:
            ts = frame_idx / fps
            dets = detector.detect(frame)
            persons = tracker.update(dets)
            if ts in (0.0, 1.0, 3.0, 6.0) or ts >= 4.8:
                pts = [
                    (p.track_id, round(p.bbox.bottom_center()[0], 1), round(p.bbox.bottom_center()[1], 1))
                    for p in persons
                ]
                print(f"frame={frame_idx} t={ts:.2f}s feet={pts}")
        frame_idx += 1
    cap.release()


if __name__ == "__main__":
    main()
