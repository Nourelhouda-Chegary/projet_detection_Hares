"""FastAPI service wrapper for inference health, metrics, and stream workers."""

from __future__ import annotations

import os
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from pathlib import Path

import redis
import structlog
from fastapi import FastAPI

from safesite_inference.blurring import FaceBlurrer
from safesite_inference.config import InferenceSettings
from safesite_inference.stream_runner import (
    CameraStreamWorker,
    build_detector_from_env,
    fetch_cameras_config,
)

logger = structlog.get_logger(__name__)


def create_inference_app() -> FastAPI:
    api_url = os.environ.get("API_URL", "http://api:8000")
    internal_token = os.environ.get("INTERNAL_API_TOKEN", "")
    redis_url = os.environ.get("REDIS_URL", "redis://redis:6379/0")
    redis_queue = os.environ.get("REDIS_INCIDENT_QUEUE", "safesite:incidents")
    storage_dir = Path(os.environ.get("INCIDENTS_STORAGE_DIR", "/app/storage/incidents"))
    mapping_path = Path(
        os.environ.get("MODEL_MAPPING_PATH", "/app/ml/configs/mapping_melihuzunoglu_ppe.json")
    )
    weights_path = Path(
        os.environ.get("MODEL_PATH", "/app/ml/models/melihuzunoglu__ppe-detection/best.pt")
    )
    model_version = os.environ.get("MODEL_VERSION", "provisional-v1")
    yunet_path = Path(
        os.environ.get(
            "YUNET_MODEL_PATH",
            "/app/ml/models/yunet/face_detection_yunet_2023mar.onnx",
        )
    )
    blur_faces = os.environ.get("BLUR_FACES", "true").lower() == "true"
    conf = float(os.environ.get("INFERENCE_CONF_THRESHOLD", "0.45"))
    imgsz = int(os.environ.get("INFERENCE_IMG_SIZE", "640"))
    frame_skip = int(os.environ.get("INFERENCE_FRAME_SKIP", "5"))
    fallback_cfg = os.environ.get("CAMERAS_CONFIG_FALLBACK")

    workers: list[CameraStreamWorker] = []
    redis_client = redis.Redis.from_url(redis_url)

    @asynccontextmanager
    async def lifespan(app: FastAPI) -> AsyncIterator[None]:
        settings = InferenceSettings(conf_threshold=conf, imgsz=imgsz, frame_skip=frame_skip)
        detector, model_name = build_detector_from_env(mapping_path, weights_path, conf, imgsz)
        blurrer = FaceBlurrer(yunet_model_path=yunet_path) if blur_faces else None

        cameras = fetch_cameras_config(
            api_url=api_url,
            internal_token=internal_token,
            fallback_path=Path(fallback_cfg) if fallback_cfg else None,
        )
        for cam in cameras:
            w = CameraStreamWorker(
                camera_cfg=cam,
                detector=detector,
                model_name=model_name,
                model_version=model_version,
                redis_client=redis_client,
                redis_queue=redis_queue,
                storage_dir=storage_dir,
                blurrer=blurrer,
                settings=settings,
            )
            w.start()
            workers.append(w)

        logger.info("inference_service_started", active_cameras=len(workers))
        yield
        for w in workers:
            w.stop()
        redis_client.close()

    app = FastAPI(title="SafeSite AI Inference", version="0.1.0", lifespan=lifespan)

    @app.get("/health")
    def health() -> dict[str, object]:
        return {"status": "ok", "active_cameras": len(workers)}

    @app.get("/metrics")
    def metrics() -> dict[str, object]:
        return {
            "active_cameras": len(workers),
            "incidents_emitted": sum(w.incidents_emitted for w in workers),
            "cameras": {
                w.camera_name: {
                    "fps": w.fps_measured,
                    "latency_ms": w.last_latency_ms,
                    "incidents_emitted": w.incidents_emitted,
                }
                for w in workers
            },
        }

    return app


app = create_inference_app()
