"""Isolated SQLite + FastAPI TestClient fixtures for backend tests."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest
from alembic import command
from alembic.config import Config
from fastapi.testclient import TestClient

BACKEND_DIR = Path(__file__).resolve().parents[1]
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.core.config import Settings  # noqa: E402
from app.core.database import build_session_factory, get_db  # noqa: E402
from app.main import create_app  # noqa: E402


@pytest.fixture()
def test_settings(tmp_path: Path) -> Settings:
    db_file = tmp_path / "test_mrv.db"
    return Settings(
        bcs_env="test",
        bcs_database_url=f"sqlite:///{db_file.as_posix()}",
        bcs_cors_origins="http://localhost:5173,http://127.0.0.1:5173",
        bcs_cookie_secure=False,
        bcs_session_expire_minutes=60,
    )


@pytest.fixture()
def db_session_factory(test_settings: Settings):
    alembic_cfg = Config(str(BACKEND_DIR / "alembic.ini"))
    alembic_cfg.set_main_option("sqlalchemy.url", test_settings.bcs_database_url)
    command.upgrade(alembic_cfg, "head")

    engine, session_factory = build_session_factory(test_settings.bcs_database_url)
    try:
        yield session_factory
    finally:
        engine.dispose()


@pytest.fixture()
def db(db_session_factory):
    session = db_session_factory()
    try:
        yield session
    finally:
        session.close()


@pytest.fixture()
def client(test_settings: Settings, db_session_factory):
    from app.core.config import get_settings

    app = create_app(test_settings)

    def override_get_db():
        session = db_session_factory()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_settings] = lambda: test_settings

    with TestClient(app) as test_client:
        yield test_client


def make_client(test_settings: Settings, db_session_factory) -> TestClient:
    """Create an independent TestClient with its own cookie jar sharing the same test DB."""
    from app.core.config import get_settings

    app = create_app(test_settings)

    def override_get_db():
        session = db_session_factory()
        try:
            yield session
        finally:
            session.close()

    app.dependency_overrides[get_db] = override_get_db
    app.dependency_overrides[get_settings] = lambda: test_settings
    return TestClient(app)
