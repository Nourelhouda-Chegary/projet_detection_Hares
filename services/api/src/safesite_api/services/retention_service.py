"""Evidence retention purge service (Loi 09-08 compliance)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from pathlib import Path


def purge_old_evidence(
    storage_dir: Path,
    retention_days: int,
    *,
    now: datetime | None = None,
) -> int:
    """Delete stored incident proof files older than retention_days. Return deleted count."""
    if not storage_dir.exists():
        return 0
    ref_time = now if now is not None else datetime.now(UTC)
    cutoff_ts = (ref_time - timedelta(days=retention_days)).timestamp()

    deleted = 0
    for path in storage_dir.rglob("*"):
        if not path.is_file() or path.name == ".gitkeep":
            continue
        if path.stat().st_mtime < cutoff_ts:
            path.unlink()
            deleted += 1
    return deleted
