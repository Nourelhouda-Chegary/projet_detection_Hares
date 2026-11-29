"""Download both Hugging Face PPE models into ml/models/ and print model.names."""

from __future__ import annotations

import json
from pathlib import Path

from huggingface_hub import hf_hub_download
from ultralytics import YOLO

MODELS = [
    ("melihuzunoglu/ppe-detection", "best.pt"),
    ("Hansung-Cho/yolov8-ppe-detection", "best.pt"),
]


def main() -> None:
    base_dir = Path("/app/ml/models")
    base_dir.mkdir(parents=True, exist_ok=True)
    summary: dict[str, dict[int, str]] = {}

    for repo_id, filename in MODELS:
        target_dir = base_dir / repo_id.replace("/", "__")
        target_dir.mkdir(parents=True, exist_ok=True)
        local_path = hf_hub_download(
            repo_id=repo_id,
            filename=filename,
            local_dir=str(target_dir),
        )
        model = YOLO(local_path)
        names = model.names
        parsed = (
            {int(k): str(v) for k, v in names.items()}
            if isinstance(names, dict)
            else {i: str(v) for i, v in enumerate(names)}
        )
        summary[repo_id] = parsed
        print(f"=== {repo_id} ({local_path}) ===")
        print(json.dumps(parsed, indent=2))


if __name__ == "__main__":
    main()
