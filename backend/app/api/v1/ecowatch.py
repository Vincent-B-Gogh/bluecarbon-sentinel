"""EcoWatch API routes for STAC discovery, processing runs, layers, reports, and integrity checks."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, Query, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session as DBSession

from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.models.user import User
from app.schemas.ecowatch import (
    ManifestVerificationResponse,
    MonitoringRunCreateRequest,
    MonitoringRunDetail,
    MonitoringRunSummary,
    StacAcquisition,
    StacSearchRequest,
    StacSearchResponse,
)
from app.services.ecowatch import ecowatch_service, findings_service
from app.services.ecowatch.model_input_service import ModelInputProvider
from app.services.ecowatch.reference_service import GmwReferenceProvider
from app.services.ecowatch.stac_service import SUPPORTED_COLLECTION, StacProvider

router = APIRouter(prefix="/projects/{project_id}/ecowatch", tags=["ecowatch"])


def get_stac_provider_dep(settings: Settings = Depends(get_settings)) -> StacProvider:
    """Dependency wrapper so tests can inject a mock STAC provider cleanly."""
    return ecowatch_service.get_stac_provider(settings)


def get_gmw_provider_dep(settings: Settings = Depends(get_settings)) -> GmwReferenceProvider:
    """Dependency wrapper so tests can inject a mock GMW reference provider cleanly."""
    return ecowatch_service.get_gmw_provider(settings)


def get_model_input_provider_dep(settings: Settings = Depends(get_settings)) -> ModelInputProvider:
    """Dependency wrapper so tests can inject offline/synthetic 25-feature model inputs cleanly."""
    return ecowatch_service.get_model_input_provider(settings)


@router.post("/acquisitions/search", response_model=StacSearchResponse)
def search_acquisitions(
    project_id: str,
    payload: StacSearchRequest,
    db: DBSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
    provider: StacProvider = Depends(get_stac_provider_dep),
) -> StacSearchResponse:
    """Discover Sentinel-2 L2A acquisitions intersecting the project boundary."""
    return ecowatch_service.search_project_acquisitions(
        db,
        project_id=project_id,
        user=current_user,
        payload=payload,
        settings=settings,
        provider=provider,
    )


@router.get("/acquisitions/{item_id}", response_model=StacAcquisition)
def get_acquisition_detail(
    project_id: str,
    item_id: str,
    collection: str = Query(default=SUPPORTED_COLLECTION, min_length=1, max_length=64),
    db: DBSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
    provider: StacProvider = Depends(get_stac_provider_dep),
) -> StacAcquisition:
    """Inspect sanitized metadata for a single STAC acquisition."""
    return ecowatch_service.get_project_acquisition_detail(
        db,
        project_id=project_id,
        item_id=item_id,
        collection=collection,
        user=current_user,
        settings=settings,
        provider=provider,
    )


@router.post("/runs", response_model=MonitoringRunDetail, status_code=status.HTTP_201_CREATED)
def start_monitoring_run(
    project_id: str,
    payload: MonitoringRunCreateRequest,
    db: DBSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
    provider: StacProvider = Depends(get_stac_provider_dep),
    gmw_provider: GmwReferenceProvider = Depends(get_gmw_provider_dep),
    model_input_provider: ModelInputProvider = Depends(get_model_input_provider_dep),
) -> MonitoringRunDetail:
    """Execute a two-date EcoWatch analysis run and build evidence report + manifest."""
    return ecowatch_service.start_and_execute_run(
        db,
        project_id=project_id,
        user=current_user,
        payload=payload,
        settings=settings,
        provider=provider,
        gmw_provider=gmw_provider,
        model_input_provider=model_input_provider,
    )


@router.get("/runs", response_model=list[MonitoringRunSummary])
def list_monitoring_runs(
    project_id: str,
    db: DBSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[MonitoringRunSummary]:
    """List EcoWatch monitoring runs for a project."""
    return ecowatch_service.list_monitoring_runs(db, project_id=project_id, user=current_user)


@router.get("/runs/{run_id}", response_model=MonitoringRunDetail)
def get_monitoring_run(
    project_id: str,
    run_id: str,
    db: DBSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> MonitoringRunDetail:
    """Return full monitoring run details, statistics, and provenance."""
    return ecowatch_service.get_monitoring_run_detail(
        db, project_id=project_id, run_id=run_id, user=current_user, settings=settings
    )


@router.get("/runs/{run_id}/layers/{layer_name}")
def get_monitoring_layer(
    project_id: str,
    run_id: str,
    layer_name: str,
    format: Literal["png", "tif"] = Query(default="png"),
    db: DBSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> FileResponse:
    """Serve authorized Mercator PNG overlay or UTM GeoTIFF layer."""
    path, media_type, filename = ecowatch_service.resolve_run_layer_file(
        db,
        project_id=project_id,
        run_id=run_id,
        layer_name=layer_name,
        fmt=format,
        user=current_user,
        settings=settings,
    )
    return FileResponse(path=path, media_type=media_type, filename=filename)


@router.get("/runs/{run_id}/report.pdf")
def download_run_report(
    project_id: str,
    run_id: str,
    db: DBSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> FileResponse:
    """Download the EcoWatch monitoring PDF report."""
    path = ecowatch_service.resolve_run_report_file(
        db, project_id=project_id, run_id=run_id, user=current_user, settings=settings
    )
    return FileResponse(
        path=path,
        media_type="application/pdf",
        filename=f"ecowatch-report-{project_id}-{run_id}.pdf",
    )


@router.get("/runs/{run_id}/manifest")
def download_run_manifest(
    project_id: str,
    run_id: str,
    db: DBSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> FileResponse:
    """Download the canonical JSON evidence manifest."""
    path = ecowatch_service.resolve_run_manifest_file(
        db, project_id=project_id, run_id=run_id, user=current_user, settings=settings
    )
    return FileResponse(
        path=path,
        media_type="application/json",
        filename=f"ecowatch-manifest-{project_id}-{run_id}.json",
    )


@router.get("/runs/{run_id}/sample-plan")
def download_run_sample_plan(
    project_id: str,
    run_id: str,
    format: Literal["geojson", "csv"] = Query(default="geojson"),
    db: DBSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> FileResponse:
    """Download the stratified field-validation sample plan (SAMPLE_TARGET points only)."""
    path, media_type, filename = ecowatch_service.resolve_run_sample_plan_file(
        db, project_id=project_id, run_id=run_id, fmt=format, user=current_user, settings=settings
    )
    return FileResponse(path=path, media_type=media_type, filename=filename)


@router.get("/runs/{run_id}/findings")
def get_run_findings(
    project_id: str,
    run_id: str,
    db: DBSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> dict:
    """Return deterministic explainable findings, prioritized investigation queue, and IPCC Tier 1 screening."""
    detail = ecowatch_service.get_monitoring_run_detail(
        db, project_id=project_id, run_id=run_id, user=current_user, settings=settings
    )
    from app.models.project import Project

    proj = db.get(Project, project_id)
    return findings_service.build_findings_and_investigation_queue(
        project_id=project_id,
        run_id=run_id,
        boundary_version=detail.boundary_version,
        t1_item_id=detail.t1_item_id,
        t2_item_id=detail.t2_item_id,
        t1_date=detail.t1_acquired_at.isoformat()[:10] if detail.t1_acquired_at else None,
        t2_date=detail.t2_acquired_at.isoformat()[:10] if detail.t2_acquired_at else None,
        latitude=proj.latitude if proj else None,
        longitude=proj.longitude if proj else None,
        model_info=detail.model_info,
    )


@router.post("/runs/{run_id}/verify", response_model=ManifestVerificationResponse)
def verify_run_evidence(
    project_id: str,
    run_id: str,
    db: DBSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> ManifestVerificationResponse:
    """Recalculate SHA-256 hashes for the manifest and every recorded artifact."""
    return ecowatch_service.verify_monitoring_run_evidence(
        db, project_id=project_id, run_id=run_id, user=current_user, settings=settings
    )
