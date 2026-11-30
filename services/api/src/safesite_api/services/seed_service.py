"""Database seeding helpers (admin user from environment variables only)."""

from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from safesite_api.infrastructure.config import Settings
from safesite_api.infrastructure.db.models import UserModel
from safesite_api.infrastructure.security import hash_password


def seed_initial_admin(session: Session, settings: Settings) -> UserModel | None:
    """Create initial admin user if ADMIN_EMAIL and ADMIN_PASSWORD are set and missing."""
    if not settings.admin_email or not settings.admin_password:
        return None

    existing = session.scalar(select(UserModel).where(UserModel.email == settings.admin_email))
    if existing is not None:
        return existing

    admin = UserModel(
        name=settings.admin_name,
        email=settings.admin_email,
        hashed_password=hash_password(settings.admin_password),
        role="admin",
    )
    session.add(admin)
    session.commit()
    session.refresh(admin)
    return admin
