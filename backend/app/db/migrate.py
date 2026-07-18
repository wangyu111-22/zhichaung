from __future__ import annotations

from pathlib import Path

from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from sqlalchemy import inspect

from alembic import command
from app import models  # noqa: F401
from app.db.base import Base
from app.db.session import engine

BASELINE_REVISION = "7bd7709dd882"


def _alembic_config() -> Config:
    backend_root = Path(__file__).resolve().parents[2]
    config = Config(str(backend_root / "alembic.ini"))
    config.set_main_option("script_location", str(backend_root / "alembic"))
    return config


def upgrade_database() -> None:
    config = _alembic_config()
    inspector = inspect(engine)
    tables = set(inspector.get_table_names())
    with engine.connect() as connection:
        current_revision = MigrationContext.configure(connection).get_current_revision()
    is_legacy_database = bool(tables - {"alembic_version"}) and current_revision is None
    if is_legacy_database:
        # Older releases created tables at service startup. Complete any missing tables,
        # mark that schema as the migration baseline, then apply idempotent increments.
        Base.metadata.create_all(bind=engine)
        command.stamp(config, BASELINE_REVISION)
    command.upgrade(config, "head")


if __name__ == "__main__":
    upgrade_database()
