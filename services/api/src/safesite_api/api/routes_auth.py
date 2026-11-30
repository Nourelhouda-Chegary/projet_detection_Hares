"""Authentication routes."""

from __future__ import annotations

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from safesite_api.api.deps import get_db, get_rate_limiter, get_settings
from safesite_api.api.schemas import LoginRequest, TokenResponse, UserOut
from safesite_api.infrastructure.config import Settings
from safesite_api.infrastructure.db.models import UserModel
from safesite_api.infrastructure.security import (
    LoginRateLimiter,
    create_access_token,
    verify_password,
)

router = APIRouter(prefix="/auth", tags=["auth"])


@router.post("/login", response_model=TokenResponse)
def login(
    payload: LoginRequest,
    request: Request,
    settings: Settings = Depends(get_settings),  # noqa: B008
    rate_limiter: LoginRateLimiter = Depends(get_rate_limiter),  # noqa: B008
    db: Session = Depends(get_db),  # noqa: B008
) -> TokenResponse:
    client_ip = request.client.host if request.client else "unknown"
    rate_key = f"{client_ip}:{payload.email.lower()}"

    if rate_limiter.is_blocked(rate_key):
        raise HTTPException(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            detail="Too many failed login attempts. Try again later.",
        )

    user = db.scalar(select(UserModel).where(UserModel.email == payload.email))
    if user is None or not verify_password(payload.password, user.hashed_password):
        rate_limiter.record_failure(rate_key)
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password",
        )

    rate_limiter.reset(rate_key)
    token = create_access_token(
        subject=user.email,
        role=user.role,
        secret_key=settings.jwt_secret_key,
        algorithm=settings.jwt_algorithm,
        expire_minutes=settings.jwt_expire_minutes,
    )
    role_literal = "admin" if user.role == "admin" else "superviseur"
    return TokenResponse(
        access_token=token,
        user=UserOut(id=user.id, name=user.name, email=user.email, role=role_literal),
    )
