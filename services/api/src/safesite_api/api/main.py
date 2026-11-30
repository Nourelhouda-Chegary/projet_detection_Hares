"""FastAPI application factory for SafeSite AI."""

from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from typing import Any

import redis
import structlog
from fastapi import FastAPI, Request, Response
from fastapi.middleware.cors import CORSMiddleware

from safesite_api.api.routes_auth import router as auth_router
from safesite_api.api.routes_cameras import router as cameras_router
from safesite_api.api.routes_incidents import router as incidents_router
from safesite_api.api.routes_system import router as system_router
from safesite_api.api.routes_ws import router as ws_router
from safesite_api.api.routes_zones import router as zones_router
from safesite_api.infrastructure.config import Settings
from safesite_api.infrastructure.db.session import create_db_engine, create_session_factory
from safesite_api.infrastructure.metrics import ApiMetrics
from safesite_api.infrastructure.security import LoginRateLimiter
from safesite_api.infrastructure.ws_manager import AlertConnectionManager
from safesite_api.services.redis_worker import RedisQueueConsumer
from safesite_api.services.retention_service import purge_old_evidence
from safesite_api.services.seed_service import seed_initial_admin

logger = structlog.get_logger(__name__)


def create_app(settings: Settings | None = None) -> FastAPI:
    """Create and configure the FastAPI application."""
    cfg = settings if settings is not None else Settings()  # type: ignore[call-arg]
    engine = create_db_engine(cfg.database_url)
    session_factory = create_session_factory(engine)
    ws_manager = AlertConnectionManager()
    redis_client = redis.Redis.from_url(cfg.redis_url)

    app = FastAPI(title="SafeSite AI API", version="0.1.0")

    @asynccontextmanager
    async def lifespan(application: FastAPI) -> AsyncIterator[None]:
        loop = asyncio.get_running_loop()

        def _push_ws(payload: dict[str, Any]) -> None:
            asyncio.run_coroutine_threadsafe(ws_manager.broadcast_json(payload), loop)

        with session_factory() as session:
            admin = seed_initial_admin(session, cfg)
            if admin is not None:
                logger.info("initial_admin_ready", email=admin.email)

        purged = purge_old_evidence(cfg.incidents_storage_dir, cfg.retention_days)
        if purged:
            logger.info("old_evidence_purged", count=purged, retention_days=cfg.retention_days)

        worker: RedisQueueConsumer | None = None
        if cfg.enable_redis_worker:
            worker = RedisQueueConsumer(
                redis_client=redis_client,
                session_factory=session_factory,
                queue_name=cfg.redis_incident_queue,
                on_incident_inserted=_push_ws,
            )
            worker.start_background()
            application.state.redis_worker = worker

        yield

        if worker is not None:
            worker.stop_background()
        redis_client.close()
        engine.dispose()

    app.router.lifespan_context = lifespan
    app.state.settings = cfg
    app.state.engine = engine
    app.state.session_factory = session_factory
    app.state.metrics = ApiMetrics()
    app.state.ws_manager = ws_manager
    app.state.redis_client = redis_client
    app.state.rate_limiter = LoginRateLimiter(
        max_attempts=cfg.login_rate_limit_attempts,
        window_seconds=cfg.login_rate_limit_window_seconds,
    )

    app.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origin_list,
        allow_credentials=True,
        allow_methods=["*"],
        allow_headers=["*"],
    )

    @app.middleware("http")
    async def metrics_middleware(
        request: Request,
        call_next: Callable[[Request], Awaitable[Response]],
    ) -> Response:
        app.state.metrics.inc_requests()
        try:
            response = await call_next(request)
        except Exception:
            app.state.metrics.inc_errors()
            raise
        if response.status_code >= 500:
            app.state.metrics.inc_errors()
        return response

    app.include_router(auth_router)
    app.include_router(cameras_router)
    app.include_router(zones_router)
    app.include_router(incidents_router)
    app.include_router(ws_router)
    app.include_router(system_router)
    return app
