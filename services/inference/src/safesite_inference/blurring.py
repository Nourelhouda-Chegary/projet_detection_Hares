"""Proof-image face blurring (Loi 09-08): OpenCV YuNet with top-25% person-box fallback."""

from __future__ import annotations

from pathlib import Path

import cv2
import numpy as np

from safesite_inference.domain import TrackedPerson


def _blur_region(img: np.ndarray, x1: int, y1: int, x2: int, y2: int) -> None:
    h, w = img.shape[:2]
    cx1, cy1 = max(0, x1), max(0, y1)
    cx2, cy2 = min(w, x2), min(h, y2)
    if cx2 <= cx1 or cy2 <= cy1:
        return
    roi = img[cy1:cy2, cx1:cx2]
    kw = max(15, (cx2 - cx1) // 3 | 1)
    kh = max(15, (cy2 - cy1) // 3 | 1)
    img[cy1:cy2, cx1:cx2] = cv2.GaussianBlur(roi, (kw, kh), 0)


class FaceBlurrer:
    """Applies YuNet face blurring on proof images, falling back to top 25% of person boxes."""

    def __init__(
        self,
        yunet_model_path: Path | None = None,
        score_threshold: float = 0.6,
    ) -> None:
        self._yunet_path = yunet_model_path
        self._score_threshold = score_threshold
        self._detector: cv2.FaceDetectorYN | None = None

    def _detect_faces(self, frame: np.ndarray) -> list[tuple[int, int, int, int]]:
        if self._yunet_path is None or not self._yunet_path.is_file():
            return []
        h, w = frame.shape[:2]
        if self._detector is None:
            self._detector = cv2.FaceDetectorYN.create(
                str(self._yunet_path),
                "",
                (w, h),
                score_threshold=self._score_threshold,
            )
        else:
            self._detector.setInputSize((w, h))

        _, faces = self._detector.detect(frame)
        if faces is None or len(faces) == 0:
            return []
        boxes: list[tuple[int, int, int, int]] = []
        for row in faces:
            fx, fy, fw, fh = int(row[0]), int(row[1]), int(row[2]), int(row[3])
            boxes.append((fx, fy, fx + fw, fy + fh))
        return boxes

    def blur_proof_frame(self, frame: np.ndarray, persons: list[TrackedPerson]) -> np.ndarray:
        """Return a copy of frame with faces blurred (YuNet, or top 25% person fallback)."""
        out = frame.copy()
        face_boxes = self._detect_faces(out)
        if face_boxes:
            for x1, y1, x2, y2 in face_boxes:
                _blur_region(out, x1, y1, x2, y2)
            return out

        for person in persons:
            px1, py1 = int(person.bbox.x1), int(person.bbox.y1)
            px2 = int(person.bbox.x2)
            head_y2 = int(person.bbox.y1 + person.bbox.height * 0.25)
            _blur_region(out, px1, py1, px2, head_y2)
        return out
