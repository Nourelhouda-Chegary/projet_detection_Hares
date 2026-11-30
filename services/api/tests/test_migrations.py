"""Alembic upgrade head -> downgrade base -> upgrade head test."""

from alembic import command
from sqlalchemy import inspect

from conftest import get_alembic_config
from safesite_api.infrastructure.db.session import create_db_engine


def test_alembic_upgrade_and_downgrade_cycle(test_db_url: str) -> None:
    cfg = get_alembic_config(test_db_url)
    command.upgrade(cfg, "head")
    command.downgrade(cfg, "base")

    engine = create_db_engine(test_db_url)
    try:
        tables_after_down = set(inspect(engine).get_table_names())
        assert "incidents" not in tables_after_down
        assert "camera_counters" not in tables_after_down

        command.upgrade(cfg, "head")
        tables_after_up = set(inspect(engine).get_table_names())
        assert {
            "users",
            "cameras",
            "zones",
            "incidents",
            "notifications",
            "camera_counters",
        }.issubset(tables_after_up)
    finally:
        engine.dispose()
