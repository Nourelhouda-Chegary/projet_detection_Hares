"""Live/looped stream worker: 720p resize, auto-reconnect, proof blur, Redis LPUSH."""

from __future__ import annotations

import json
import threading
import time
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

import cv2
import httpx
import numpy as np
import redis
import structlog

from safesite_inference.blurring import FaceBlurrer
from safesite_inference.config import ClassMappingFile, InferenceSettings
from safesite_inference.detector import YoloPPEDetector
from safesite_inference.domain import (
    IncidentEngine,
    PolygonZone,
    TrackedPerson,
    associate_ppe,
    check_zone_intrusions,
)
from safesite_inference.tracker import PersonTracker

logger = structlog.get_logger(__name__)


def resize_to_max_720p(frame: np.ndarray) -> np.ndarray:
    """Downscale frame to fit within 1280x720 (preserving aspect ratio) if larger."""
    h, w = frame.shape[:2]
    if h <= 720 and w <= 1280:
        return frame
    scale = min(1280.0 / w, 720.0 / h)
    new_w = max(1, int(round(w * scale)))
    new_h = max(1, int(round(h * scale)))
    return cv2.resize(frame, (new_w, new_h), interpolation=cv2.INTER_AREA)


def fetch_cameras_config(
    api_url: str,
    internal_token: str,
    fallback_path: Path | None = None,
) -> list[dict[str, Any]]:
    """Fetch active camera & normalized zone config from internal API, with optional fallback."""
    try:
        resp = httpx.get(
            f"{api_url.rstrip('/')}/internal/cameras-config",
            headers={"X-Internal-Token": internal_token},
            timeout=5.0,
        )
        resp.raise_for_status()
        data = resp.json()
        if isinstance(data, list):
            return data
    except Exception as exc:
        logger.warning("cameras_config_api_unreachable", error=str(exc))

    if fallback_path is not None and fallback_path.is_file():
        return list(json.loads(fallback_path.read_text(encoding="utf-8")))
    return []


class CameraStreamWorker:
    """Processes one camera source (RTSP, webcam, or looped video file) and pushes to Redis."""

    def __init__(
        self,
        *,
        camera_cfg: dict[str, Any],
        detector: YoloPPEDetector,
        model_name: str,
        model_version: str,
        redis_client: redis.Redis,  # type: ignore[type-arg]
        redis_queue: str,
        storage_dir: Path,
        blurrer: FaceBlurrer | None,
        settings: InferenceSettings,
        counter_flush_seconds: float = 10.0,
    ) -> None:
        self.camera_id = int(camera_cfg["id"])
        self.camera_name = str(camera_cfg["name"])
        self.source: str | int = (
            int(camera_cfg["source"])
            if str(camera_cfg["source"]).isdigit()
            else str(camera_cfg["source"])
        )
        self.raw_zones: list[dict[str, Any]] = list(camera_cfg.get("zones", []))
        self._detector = detector
        self._model_name = model_name
        self._model_version = model_version
        self._redis = redis_client
        self._redis_queue = redis_queue
        self._storage_dir = storage_dir
        self._blurrer = blurrer
        self._settings = settings
        self._counter_flush_seconds = counter_flush_seconds
        self._run_id = str(uuid.uuid4())

        self._stop_event = threading.Event()
        self._thread: threading.Thread | None = None
        self.fps_measured: float = 0.0
        self.last_latency_ms: float = 0.0
        self.incidents_emitted: int = 0

    def _zones_in_pixels(self, width: int, height: int) -> list[PolygonZone]:
        zones: list[PolygonZone] = []
        for z in self.raw_zones:
            pts = tuple((float(x) * width, float(y) * height) for x, y in z.get("points", []))
            if len(pts) >= 3:
                zones.append(
                    PolygonZone(
                        name=str(z["name"]),
                        zone_type=str(z.get("zone_type", "forbidden")),
                        points=pts,
                    )
                )
        return zones

    def _save_proof_image(
        self,
        frame: np.ndarray,
        persons: list[TrackedPerson],
        event_id: str,
        occurred_at: datetime,
    ) -> str:
        rel_path = f"cam_{self.camera_id}/{occurred_at.strftime('%Y-%m-%d')}/{event_id}.jpg"
        dest = self._storage_dir / rel_path
        dest.parent.mkdir(parents=True, exist_ok=True)
        to_save = self._blurrer.blur_proof_frame(frame, persons) if self._blurrer else frame
        cv2.imwrite(str(dest), to_save, [int(cv2.IMWRITE_JPEG_QUALITY), 85])
        return rel_path

    def start(self) -> None:
        if self._thread is not None and self._thread.is_alive():
            return
        self._stop_event.clear()
        self._thread = threading.Thread(
            target=self._run_loop, daemon=True, name=f"cam-{self.camera_id}"
        )
        self._thread.start()

    def stop(self) -> None:
        self._stop_event.set()
        if self._thread is not None:
            self._thread.join(timeout=5.0)

    def _run_loop(self) -> None:
        backoff = 1.0
        is_file = isinstance(self.source, str) and not self.source.startswith(
            ("rtsp://", "http://", "https://")
        )

        while not self._stop_event.is_set():
            cap = cv2.VideoCapture(self.source)
            if not cap.isOpened():
                logger.warning(
                    "stream_open_failed_retrying",
                    camera_id=self.camera_id,
                    backoff_s=backoff,
                )
                self._stop_event.wait(backoff)
                backoff = min(30.0, backoff * 2.0)
                continue

            backoff = 1.0
            fps_natif = cap.get(cv2.CAP_PROP_FPS) or 25.0
            tracker = PersonTracker(fps_natif=fps_natif, frame_skip=self._settings.frame_skip)
            engine = IncidentEngine(config=self._settings.rules, camera_id=str(self.camera_id))

            observed_tracks_hour: dict[datetime, set[tuple[str, int]]] = {}
            violating_tracks_hour: dict[datetime, set[tuple[str, int]]] = {}
            flushed_observed: dict[datetime, int] = {}
            flushed_violating: dict[datetime, int] = {}
            last_flush = time.monotonic()

            frame_index = 0
            start_wall = time.monotonic()

            try:
                while not self._stop_event.is_set():
                    t_frame_start = time.monotonic()
                    ret, raw_frame = cap.read()
                    if not ret:
                        if is_file:
                            cap.set(cv2.CAP_PROP_POS_FRAMES, 0)
                            frame_index = 0
                            start_wall = time.monotonic()
                            continue
                        logger.warning("stream_disconnected", camera_id=self.camera_id)
                        break

                    if frame_index % self._settings.frame_skip != 0:
                        frame_index += 1
                        if is_file:
                            sleep_dt = (1.0 / fps_natif) - (time.monotonic() - t_frame_start)
                            time.sleep(max(0.0, sleep_dt))
                        continue

                    frame = resize_to_max_720p(raw_frame)
                    h, w = frame.shape[:2]
                    zones = self._zones_in_pixels(w, h)

                    t0 = time.perf_counter()
                    detections = self._detector.detect(frame)
                    persons = tracker.update(detections)
                    ppe_statuses = associate_ppe(persons, detections, self._settings.rules)
                    intrusions = check_zone_intrusions(persons, zones)

                    ts_stream = time.monotonic() - start_wall
                    video_ts = (frame_index / fps_natif) if is_file else None
                    events = engine.update(
                        ts_stream, frame_index, persons, ppe_statuses, intrusions
                    )
                    dt = max(1e-6, time.perf_counter() - t0)
                    self.last_latency_ms = round(dt * 1000.0, 2)
                    self.fps_measured = round(1.0 / dt, 2)

                    now_utc = datetime.now(UTC)
                    bucket = now_utc.replace(minute=0, second=0, microsecond=0)
                    obs_set = observed_tracks_hour.setdefault(bucket, set())
                    for p in persons:
                        obs_set.add((self._run_id, p.track_id))

                    viol_set = violating_tracks_hour.setdefault(bucket, set())
                    person_by_id = {p.track_id: p for p in persons}

                    for ev in events:
                        viol_set.add((self._run_id, ev.track_id))
                        ev_id = str(uuid.uuid4())
                        rel_img = self._save_proof_image(frame, persons, ev_id, now_utc)
                        p_obj = person_by_id.get(ev.track_id)
                        bbox_dict = (
                            {
                                "x1": p_obj.bbox.x1,
                                "y1": p_obj.bbox.y1,
                                "x2": p_obj.bbox.x2,
                                "y2": p_obj.bbox.y2,
                            }
                            if p_obj
                            else None
                        )
                        zone_id = next(
                            (
                                int(z["id"])
                                for z in self.raw_zones
                                if z.get("name") == ev.zone_name and "id" in z
                            ),
                            None,
                        )
                        payload = {
                            "kind": "incident",
                            "event_id": ev_id,
                            "camera_id": self.camera_id,
                            "zone_id": zone_id,
                            "type": ev.violation_type,
                            "track_id": ev.track_id,
                            "confidence": ev.confidence,
                            "occurred_at": now_utc.isoformat(),
                            "video_timestamp_s": video_ts,
                            "image_path": rel_img,
                            "bbox": bbox_dict,
                            "model_name": self._model_name,
                            "model_version": self._model_version,
                        }
                        self._redis.lpush(self._redis_queue, json.dumps(payload))
                        self.incidents_emitted += 1

                    if (time.monotonic() - last_flush) >= self._counter_flush_seconds:
                        self._flush_counters(
                            observed_tracks_hour,
                            violating_tracks_hour,
                            flushed_observed,
                            flushed_violating,
                        )
                        last_flush = time.monotonic()

                    frame_index += 1
                    if is_file:
                        target_dt = self._settings.frame_skip / fps_natif
                        elapsed_frame = time.monotonic() - t_frame_start
                        if elapsed_frame < target_dt:
                            time.sleep(target_dt - elapsed_frame)
            finally:
                cap.release()

            if not self._stop_event.is_set() and not is_file:
                self._stop_event.wait(backoff)
                backoff = min(30.0, backoff * 2.0)

    def _flush_counters(
        self,
        observed_tracks_hour: dict[datetime, set[tuple[str, int]]],
        violating_tracks_hour: dict[datetime, set[tuple[str, int]]],
        flushed_observed: dict[datetime, int],
        flushed_violating: dict[datetime, int],
    ) -> None:
        for bucket, obs_set in observed_tracks_hour.items():
            total_obs = len(obs_set)
            total_viol = len(violating_tracks_hour.get(bucket, set()))
            delta_obs = max(0, total_obs - flushed_observed.get(bucket, 0))
            delta_viol = max(0, total_viol - flushed_violating.get(bucket, 0))
            if delta_obs == 0 and delta_viol == 0:
                continue
            flushed_observed[bucket] = total_obs
            flushed_violating[bucket] = total_viol
            batch = {
                "kind": "counter_batch",
                "batch_id": str(uuid.uuid4()),
                "camera_id": self.camera_id,
                "bucket_hour": bucket.isoformat(),
                "persons_observed": delta_obs,
                "persons_in_violation": delta_viol,
            }
            self._redis.lpush(self._redis_queue, json.dumps(batch))


def build_detector_from_env(
    mapping_path: Path,
    weights_path: Path,
    conf: float,
    imgsz: int,
) -> tuple[YoloPPEDetector, str]:
    mapping = ClassMappingFile.from_json_file(mapping_path)
    detector = YoloPPEDetector(
        weights_path=weights_path,
        class_mapping=mapping.class_mapping,
        conf_threshold=conf,
        imgsz=imgsz,
    )
    return detector, mapping.model_repo
