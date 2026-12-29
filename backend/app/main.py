"""FastAPI application entrypoint for BlueCarbon Sentinel."""

from __future__ import annotations

from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from app.api.v1.router import api_v1_router
from app.core.config import Settings, get_settings


def create_app(settings: Settings | None = None) -> FastAPI:
    """Construct and configure the FastAPI application."""
    cfg = settings or get_settings()
    application = FastAPI(
        title=cfg.bcs_app_name,
        version="0.1.0",
        description="BlueCarbon Sentinel MRV backend API (Milestone 2 foundation).",
    )

    application.add_middleware(
        CORSMiddleware,
        allow_origins=cfg.cors_origins_list,
        allow_credentials=True,
        allow_methods=["GET", "POST", "PATCH", "DELETE", "OPTIONS"],
        allow_headers=["Content-Type", "Accept"],
    )

    application.include_router(api_v1_router)
    return application


app = create_app()
