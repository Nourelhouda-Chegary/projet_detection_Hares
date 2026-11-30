"""Password hashing (Argon2), JWT auth, signed short-lived URLs, and login rate limiting."""

from __future__ import annotations

import threading
import time
from collections import defaultdict, deque
from datetime import UTC, datetime, timedelta
from typing import Any

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError

_password_hasher = PasswordHasher()


def hash_password(plain_password: str) -> str:
    """Hash a plaintext password using Argon2."""
    return _password_hasher.hash(plain_password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    """Verify a plaintext password against an Argon2 hash."""
    try:
        return _password_hasher.verify(hashed_password, plain_password)
    except VerifyMismatchError:
        return False


def create_access_token(
    *,
    subject: str,
    role: str,
    secret_key: str,
    algorithm: str = "HS256",
    expire_minutes: int = 60,
) -> str:
    """Issue a signed JWT access token for a user."""
    now = datetime.now(UTC)
    payload: dict[str, Any] = {
        "sub": subject,
        "role": role,
        "purpose": "auth",
        "iat": now,
        "exp": now + timedelta(minutes=expire_minutes),
    }
    return jwt.encode(payload, secret_key, algorithm=algorithm)


def decode_access_token(token: str, *, secret_key: str, algorithm: str = "HS256") -> dict[str, Any]:
    """Decode and validate an authentication JWT."""
    payload = jwt.decode(token, secret_key, algorithms=[algorithm])
    if payload.get("purpose") != "auth":
        raise jwt.InvalidTokenError("Invalid token purpose")
    return dict(payload)


def create_signed_path_token(
    *,
    relative_path: str,
    secret_key: str,
    purpose: str = "image",
    ttl_seconds: int = 180,
    algorithm: str = "HS256",
) -> str:
    """Create a short-lived token bound to a specific relative resource path."""
    now = datetime.now(UTC)
    payload: dict[str, Any] = {
        "path": relative_path,
        "purpose": purpose,
        "iat": now,
        "exp": now + timedelta(seconds=ttl_seconds),
    }
    return jwt.encode(payload, secret_key, algorithm=algorithm)


def verify_signed_path_token(
    *,
    token: str,
    expected_path: str,
    secret_key: str,
    purpose: str = "image",
    algorithm: str = "HS256",
) -> bool:
    """Verify a short-lived signed token matches the requested relative path."""
    try:
        payload = jwt.decode(token, secret_key, algorithms=[algorithm])
    except jwt.PyJWTError:
        return False
    return payload.get("purpose") == purpose and payload.get("path") == expected_path


class LoginRateLimiter:
    """In-memory sliding-window rate limiter for failed login attempts."""

    def __init__(self, max_attempts: int = 5, window_seconds: int = 60) -> None:
        self._max_attempts = max_attempts
        self._window_seconds = window_seconds
        self._failures: dict[str, deque[float]] = defaultdict(deque)
        self._lock = threading.Lock()

    def is_blocked(self, key: str) -> bool:
        now = time.monotonic()
        cutoff = now - self._window_seconds
        with self._lock:
            dq = self._failures[key]
            while dq and dq[0] < cutoff:
                dq.popleft()
            return len(dq) >= self._max_attempts

    def record_failure(self, key: str) -> None:
        now = time.monotonic()
        with self._lock:
            self._failures[key].append(now)

    def reset(self, key: str) -> None:
        with self._lock:
            self._failures.pop(key, None)
