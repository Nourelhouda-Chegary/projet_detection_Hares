"""Ultralytics YOLO11/YOLOv8 detector adapter restricted to 3 canonical classes."""

from __future__ import annotations

from pathlib import Path
from typing import Any

import numpy as np
from ultralytics import YOLO

from safesite_inference.domain import BoundingBox, CanonicalClass, Detection


class YoloPPEDetector:
    """Loads a .pt or .onnx YOLO model and emits only person/helmet/vest detections."""

    def __init__(
        self,
        weights_path: str | Path,
        class_mapping: dict[str, CanonicalClass],
        conf_threshold: float = 0.45,
        imgsz: int = 640,
    ) -> None:
        self._model = YOLO(str(weights_path))
        self._class_mapping = {k.lower(): v for k, v in class_mapping.items()}
        self._conf_threshold = conf_threshold
        self._imgsz = imgsz

    @property
    def raw_names(self) -> dict[int, str]:
        """Return raw class ID -> name dictionary from the loaded model."""
        names: Any = self._model.names
        if isinstance(names, dict):
            return {int(k): str(v) for k, v in names.items()}
        return {idx: str(name) for idx, name in enumerate(names)}

    def detect(self, frame: np.ndarray) -> list[Detection]:
        """Run inference on a BGR frame and return canonical detections only."""
        results = self._model.predict(
            source=frame,
            conf=self._conf_threshold,
            imgsz=self._imgsz,
            verbose=False,
        )
        if not results:
            return []

        result = results[0]
        boxes = result.boxes
        if boxes is None or len(boxes) == 0:
            return []

        raw_names = self.raw_names
        detections: list[Detection] = []
        xyxy_list = boxes.xyxy.cpu().tolist()
        conf_list = boxes.conf.cpu().tolist()
        cls_list = boxes.cls.cpu().tolist()

        for xyxy, conf, cls_id in zip(xyxy_list, conf_list, cls_list, strict=True):
            raw_label = raw_names.get(int(cls_id), "").lower()
            canonical = self._class_mapping.get(raw_label)
            if canonical is None:
                continue
            detections.append(
                Detection(
                    bbox=BoundingBox(
                        x1=float(xyxy[0]),
                        y1=float(xyxy[1]),
                        x2=float(xyxy[2]),
                        y2=float(xyxy[3]),
                    ),
                    class_name=canonical,
                    confidence=float(conf),
                )
            )
        return detections
