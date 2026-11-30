"""Unit tests for FaceBlurrer (YuNet + top-25% fallback) and 720p resize."""

from pathlib import Path

import numpy as np

from safesite_inference.blurring import FaceBlurrer
from safesite_inference.domain import BoundingBox, TrackedPerson
from safesite_inference.stream_runner import resize_to_max_720p


def test_blur_fallback_blurs_top_25_percent_of_person() -> None:
    frame = np.zeros((400, 400, 3), dtype=np.uint8)
    # Sharp pattern in top 25% of person box (y=100..150) and bottom (y=250..300)
    frame[100:150, 100:200] = 255
    frame[120:130, 140:160] = 0
    frame[250:300, 100:200] = 255
    frame[270:280, 140:160] = 0

    person = TrackedPerson(
        track_id=1, bbox=BoundingBox(100.0, 100.0, 200.0, 300.0), confidence=0.95
    )
    blurrer = FaceBlurrer(yunet_model_path=Path("/nonexistent/yunet.onnx"))
    blurred = blurrer.blur_proof_frame(frame, [person])

    # Top 25% region should be modified (blurred), bottom region untouched
    assert not np.array_equal(blurred[100:150, 100:200], frame[100:150, 100:200])
    assert np.array_equal(blurred[250:300, 100:200], frame[250:300, 100:200])


def test_resize_to_max_720p() -> None:
    frame_4k = np.zeros((2160, 3840, 3), dtype=np.uint8)
    resized = resize_to_max_720p(frame_4k)
    assert resized.shape[:2] == (720, 1280)

    frame_small = np.zeros((432, 768, 3), dtype=np.uint8)
    untouched = resize_to_max_720p(frame_small)
    assert untouched.shape[:2] == (432, 768)
