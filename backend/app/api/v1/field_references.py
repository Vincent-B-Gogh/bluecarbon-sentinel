"""API routes for FieldTrace Lite observation creation, bulk import, review, and evaluation."""

from __future__ import annotations

from typing import Literal

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile, status
from sqlalchemy.orm import Session as DBSession

from app.core.config import Settings, get_settings
from app.core.database import get_db
from app.core.dependencies import get_current_user
from app.models.user import User
from app.schemas.field_reference import (
    FieldReferenceCreateRequest,
    FieldReferenceEvaluationResult,
    FieldReferenceImportSummary,
    FieldReferenceRecord,
    FieldReferenceReviewRequest,
    FieldValidationEligibilitySummary,
)
from app.services import field_reference_service

router = APIRouter(prefix="/projects/{project_id}/field-references", tags=["field-references"])


@router.post("", response_model=FieldReferenceRecord, status_code=status.HTTP_201_CREATED)
def create_field_reference(
    project_id: str,
    payload: FieldReferenceCreateRequest,
    db: DBSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> FieldReferenceRecord:
    """Create a single field-reference observation (always starts as UNREVIEWED)."""
    return field_reference_service.create_field_reference(
        db,
        project_id=project_id,
        user=current_user,
        payload=payload,
    )


@router.post("/import", response_model=FieldReferenceImportSummary, status_code=status.HTTP_201_CREATED)
async def import_field_reference_file(
    project_id: str,
    file: UploadFile = File(...),
    source_format: Literal["csv", "geojson"] = Form(...),
    db: DBSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> FieldReferenceImportSummary:
    """Import CSV or GeoJSON point field-reference observations (always initially UNREVIEWED)."""
    raw = await file.read()
    return field_reference_service.import_field_references(
        db,
        project_id=project_id,
        user=current_user,
        raw_bytes=raw,
        source_format=source_format,
        filename=file.filename,
    )


@router.get("", response_model=list[FieldReferenceRecord])
def list_field_references(
    project_id: str,
    review_status: str | None = Query(default=None),
    observation_method: str | None = Query(default=None),
    db: DBSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> list[FieldReferenceRecord]:
    """List private field-reference observations for an authorized project member."""
    return field_reference_service.list_field_references(
        db,
        project_id=project_id,
        user=current_user,
        review_status=review_status,
        observation_method=observation_method,
    )


@router.get("/eligibility", response_model=FieldValidationEligibilitySummary)
def get_field_validation_eligibility(
    project_id: str,
    db: DBSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> FieldValidationEligibilitySummary:
    """Return local field-validation availability and review eligibility status."""
    return field_reference_service.summarize_field_validation_eligibility(
        db, project_id=project_id, user=current_user
    )


@router.post("/evaluate", response_model=FieldReferenceEvaluationResult)
def evaluate_field_references(
    project_id: str,
    run_id: str = Query(..., min_length=1, max_length=64),
    max_temporal_mismatch_days: int = Query(default=180, ge=1, le=1825),
    max_sample_distance_m: float = Query(default=100.0, gt=0.0, le=5000.0),
    db: DBSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
    settings: Settings = Depends(get_settings),
) -> FieldReferenceEvaluationResult:
    """Evaluate eligible accepted field references against a completed run's 10 m U-Net raster."""
    return field_reference_service.evaluate_field_references_against_run(
        db,
        project_id=project_id,
        run_id=run_id,
        user=current_user,
        settings=settings,
        max_temporal_mismatch_days=max_temporal_mismatch_days,
        max_sample_distance_m=max_sample_distance_m,
    )


@router.patch("/{reference_id}/review", response_model=FieldReferenceRecord)
def review_field_reference(
    project_id: str,
    reference_id: str,
    payload: FieldReferenceReviewRequest,
    db: DBSession = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> FieldReferenceRecord:
    """Record an explicit review decision (ACCEPTED/REJECTED or REVIEWED_ELIGIBLE/EXCLUDED)."""
    return field_reference_service.review_field_reference(
        db,
        project_id=project_id,
        reference_id=reference_id,
        payload=payload,
        user=current_user,
    )
