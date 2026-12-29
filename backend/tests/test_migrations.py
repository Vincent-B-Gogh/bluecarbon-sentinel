"""Alembic migration reproducibility and health endpoint tests."""

from __future__ import annotations

from pathlib import Path

from alembic import command
from alembic.config import Config
from sqlalchemy import inspect

from app.core.database import create_db_engine

BACKEND_DIR = Path(__file__).resolve().parents[1]


def test_alembic_upgrade_and_downgrade_on_fresh_sqlite(tmp_path: Path):
    db_file = tmp_path / "migrations_check.db"
    url = f"sqlite:///{db_file.as_posix()}"

    alembic_cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    alembic_cfg.set_main_option("sqlalchemy.url", url)

    command.upgrade(alembic_cfg, "head")
    engine = create_db_engine(url)
    try:
        tables = set(inspect(engine).get_table_names())
        assert {
            "users",
            "sessions",
            "projects",
            "project_memberships",
            "project_boundaries",
            "monitoring_runs",
            "reference_layers",
            "alembic_version",
        } <= tables
    finally:
        engine.dispose()

    command.downgrade(alembic_cfg, "base")
    engine = create_db_engine(url)
    try:
        tables_after = set(inspect(engine).get_table_names())
        assert tables_after <= {"alembic_version"}
    finally:
        engine.dispose()

    command.upgrade(alembic_cfg, "head")


def test_health_endpoint(client):
    res = client.get("/api/v1/health")
    assert res.status_code == 200
    body = res.json()
    assert body["status"] == "ok"
    assert body["database"] == "ok"
