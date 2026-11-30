"""Download OpenCV Zoo YuNet ONNX model and verify its SHA-256 checksum."""

from __future__ import annotations

import hashlib
import urllib.request
from pathlib import Path

YUNET_URL = (
    "https://github.com/opencv/opencv_zoo/raw/main/models/"
    "face_detection_yunet/face_detection_yunet_2023mar.onnx"
)
YUNET_SHA256 = "8f2383e4dd3cfbb4553ea8718107fc0423210dc964f9f4280604804ed2552fa4"


def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(65536), b""):
            h.update(chunk)
    return h.hexdigest()


def main() -> None:
    target = Path("/app/ml/models/yunet/face_detection_yunet_2023mar.onnx")
    if not Path("/app/ml").exists():
        target = Path("ml/models/yunet/face_detection_yunet_2023mar.onnx")
    target.parent.mkdir(parents=True, exist_ok=True)

    if target.exists():
        digest = sha256_file(target)
        if digest == YUNET_SHA256:
            print(f"YuNet already present and verified: {target} (sha256={digest})")
            return
        print(f"Existing file hash mismatch ({digest}), re-downloading...")
        target.unlink()

    tmp = target.with_suffix(".onnx.tmp")
    print(f"Downloading YuNet from {YUNET_URL}...")
    urllib.request.urlretrieve(YUNET_URL, tmp)
    digest = sha256_file(tmp)
    if digest != YUNET_SHA256:
        tmp.unlink(missing_ok=True)
        raise SystemExit(
            f"SHA-256 verification FAILED! expected={YUNET_SHA256}, got={digest}"
        )
    tmp.replace(target)
    print(f"YuNet downloaded and verified: {target} (sha256={digest})")


if __name__ == "__main__":
    main()
