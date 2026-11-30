"""WebSocket ticket issuance and /ws/alerts endpoint."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

import jwt
from fastapi import APIRouter, Depends, Query, WebSocket, WebSocketDisconnect
from pydantic import BaseModel

from safesite_api.api.deps import get_current_user, get_settings
from safesite_api.infrastructure.config import Settings
from safesite_api.infrastructure.db.models import UserModel

router = APIRouter(tags=["websocket"])


class WsTicketResponse(BaseModel):
    ticket: str
    expires_in_seconds: int


@router.post("/ws/ticket", response_model=WsTicketResponse)
def create_ws_ticket(
    user: UserModel = Depends(get_current_user),  # noqa: B008
    settings: Settings = Depends(get_settings),  # noqa: B008
) -> WsTicketResponse:
    now = datetime.now(UTC)
    ticket = jwt.encode(
        {
            "sub": user.email,
            "role": user.role,
            "purpose": "ws",
            "iat": now,
            "exp": now + timedelta(seconds=settings.ws_ticket_ttl_seconds),
        },
        settings.jwt_secret_key,
        algorithm=settings.jwt_algorithm,
    )
    return WsTicketResponse(ticket=ticket, expires_in_seconds=settings.ws_ticket_ttl_seconds)


@router.websocket("/ws/alerts")
async def ws_alerts(
    websocket: WebSocket,
    token: str | None = Query(default=None),
) -> None:
    settings: Settings = websocket.app.state.settings
    if not token:
        await websocket.close(code=1008)
        return
    try:
        payload = jwt.decode(
            token,
            settings.jwt_secret_key,
            algorithms=[settings.jwt_algorithm],
        )
        if payload.get("purpose") != "ws":
            await websocket.close(code=1008)
            return
    except jwt.PyJWTError:
        await websocket.close(code=1008)
        return

    manager = websocket.app.state.ws_manager
    await manager.connect(websocket)
    try:
        while True:
            await websocket.receive_text()
    except WebSocketDisconnect:
        await manager.disconnect(websocket)
