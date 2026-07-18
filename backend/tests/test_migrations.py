from __future__ import annotations

import os
import sqlite3
import subprocess
import sys
from pathlib import Path

BACKEND_ROOT = Path(__file__).resolve().parents[1]
BASELINE_REVISION = "7bd7709dd882"
HEAD_REVISION = "2a47a7a5c3e1"


def _run(database: Path, *args: str) -> None:
    env = {**os.environ, "DATABASE_URL": f"sqlite:///{database.as_posix()}"}
    subprocess.run(
        [sys.executable, "-m", *args],
        cwd=BACKEND_ROOT,
        env=env,
        check=True,
        capture_output=True,
        text=True,
    )


def _assert_head_schema(database: Path) -> None:
    with sqlite3.connect(database) as connection:
        revision = connection.execute("SELECT version_num FROM alembic_version").fetchone()
        columns = {
            row[1]
            for row in connection.execute(
                "PRAGMA table_info(learning_resource_interactions)"
            ).fetchall()
        }
        tables = {
            row[0]
            for row in connection.execute(
                "SELECT name FROM sqlite_master WHERE type = 'table'"
            ).fetchall()
        }
    assert revision == (HEAD_REVISION,)
    assert "record_id" in columns
    assert "model_call_audits" in tables


def test_migration_runner_upgrades_fresh_database(tmp_path: Path) -> None:
    database = tmp_path / "fresh.db"

    _run(database, "app.db.migrate")

    _assert_head_schema(database)


def test_migration_runner_adopts_legacy_create_all_database(tmp_path: Path) -> None:
    database = tmp_path / "legacy.db"
    _run(database, "alembic", "upgrade", BASELINE_REVISION)
    _run(database, "alembic", "stamp", "base")

    _run(database, "app.db.migrate")

    _assert_head_schema(database)
